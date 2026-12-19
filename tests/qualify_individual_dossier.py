"""Build Robertson's factual dossier and challenge the Atlas evidence consumer."""
import argparse
from copy import deepcopy
import json
from pathlib import Path

from atlas.individual_dossier import DossierEvidence, DossierEvidenceError, opencode_pages
from atlas.player_analyst import _json_object
from tests.qualify_sports_mcp_evolution import FIXTURE, PERIODS, PLAYER, SCOPE, checksum, native, session


def _queries(call, evidence):
    player = {"player_id": PLAYER}

    def collect(tool, **filters):
        args = SCOPE | filters
        cursor, ids, pages = None, {}, []
        while True:
            page = call(tool, args | ({"cursor": cursor} if cursor else {}))
            ids.update(evidence.capture(tool, page))
            pages.append(page)
            cursor = page["data"]["next_cursor"]
            if cursor is None:
                return ids, pages

    profile, profile_pages = collect("get_player_profile", **player)
    attributes, _ = collect("get_player_profile", **player, section="attributes")
    summary, summary_pages = collect("get_player_performance", **player)
    appearances, appearance_pages = collect("get_player_performance", **player, section="appearances", limit=50)
    windows, _ = collect("compare_player_periods", **player, **PERIODS)
    club, _ = collect("get_data_quality_report")
    evolution, _ = collect("compare_snapshots", **player, earlier_snapshot_id=174)
    depth, _ = collect("get_current_squad", section="depth", position="CAM")
    peers = {peer: collect("compare_players", **player, other_player_id=int(peer))[0]
             for peer in depth if peer != str(PLAYER)}
    return {
        "profile": profile["profile"], "attributes": attributes["profile"], "summary": summary["summary"],
        "appearances": appearances, "windows": windows, "club": club["coverage"],
        "evolution": evolution["comparison"], "depth": depth, "peers": peers,
        "controls": {"profile": profile_pages[0], "summary": summary_pages[0], "appearances": appearance_pages},
    }


def _facts(evidence, ids):
    # This manifest defines the permitted source and path for each report slot.
    # The candidate supplies only these two keys and never supplies a number.
    summary = ids["summary"]
    slots = {
        "perfil": (ids["profile"], "value"),
        "atributos": (ids["attributes"], "value.attributes"),
        "historico": (summary, "value.snapshot_history"),
        "matchstats": (summary, "value.matchstats"),
        "uniao_partidas": (summary, "value.appearances"),
        "uniao_minutos": (summary, "value.minutes"),
        "uniao_nota": (summary, "value.averageRating"),
        "elegiveis": (summary, "denominator.eligible_fixtures"),
        "exports_clube": (ids["club"], "value.matchstats"),
        "evolucao": (ids["evolution"], "value.values"),
        "janela_anterior": (ids["windows"]["0"], "value"),
        "janela_recente": (ids["windows"]["1"], "value"),
    }
    slots.update({f"atuacao_{fixture}": (e, "value") for fixture, e in ids["appearances"].items()})
    slots.update({f"elenco_{player}": (e, "value") for player, e in ids["depth"].items()})
    slots.update({f"par_{other}_{player}": (e, "value.matchstats")
                  for other, comparison in ids["peers"].items() for player, e in comparison.items()})
    proposals = {slot: {"evidence_id": entry[0], "field": entry[1]} for slot, entry in slots.items()}
    proposals = _json_object(json.dumps(proposals))
    return {slot: evidence.resolve(proposals[slot], {entry}) for slot, entry in slots.items()}


def _controls(evidence, ids, facts, call):
    rejected = {}

    def reject(label, expected, action):
        try:
            action()
        except DossierEvidenceError as exc:
            if str(exc) == expected:
                rejected[label] = str(exc)
                return
            raise
        raise AssertionError(f"unexpected acceptance: {label}")

    anchor, field = ids["summary"], "value.snapshot_history.minutes"
    allowed = {(anchor, field)}
    valid = {"evidence_id": anchor, "field": field}
    reject("unknown_id", "unknown_evidence", lambda: evidence.resolve(valid | {"evidence_id": "E999"}, allowed))
    reject("wrong_item", "field_not_allowed",
           lambda: evidence.resolve(valid | {"evidence_id": ids["club"]}, allowed))
    reject("union_instead_of_history", "field_not_allowed",
           lambda: evidence.resolve(valid | {"field": "value.minutes"}, allowed))
    reject("candidate_supplied_value", "invalid_selector",
           lambda: evidence.resolve(valid | {"value": 980}, allowed))
    reject("missing_field", "field_missing",
           lambda: evidence.resolve(valid | {"field": "value.no_such_field"}, {(anchor, "value.no_such_field")}))

    def altered_summary(change, code):
        envelope = deepcopy(ids["controls"]["summary"])
        change(envelope)
        reject(code, {"bad_scope": "scope_mismatch", "bad_revision": "revision_changed",
                      "bad_receipt": "invalid_provenance", "bad_value": "mcp_value_mismatch",
                      "bad_origin": "mcp_value_mismatch"}[code],
               lambda: evidence.capture("get_player_performance", envelope))

    altered_summary(lambda p: p["context"].update(snapshot_id=178), "bad_scope")
    altered_summary(lambda p: p["context"].update(data_revision="0" * 64), "bad_revision")
    altered_summary(lambda p: p["provenance"][0].update(item_id="coverage"), "bad_receipt")
    altered_summary(lambda p: p["data"]["items"][0]["value"]["snapshot_history"].update(minutes=1602), "bad_value")
    altered_summary(lambda p: p["provenance"][0]["source"].update(kind="other"), "bad_origin")
    proof = evidence.receipt(anchor)
    # This positive reply remains valid after the altered-value test. The
    # replay comparison, not the receipt alone, rejects the substituted value.
    assert call("get_data_provenance", proof["request"])["data"]["verified"] is True
    swapped = proof["request"] | {"reference_id": facts["exports_clube"]["reference_id"]}
    wrong_reader = proof["request"] | {"tool": "player.performance.summary"}
    swapped_reply = call("get_data_provenance", swapped)
    reader_reply = call("get_data_provenance", wrong_reader)
    assert swapped_reply["data"]["verified"] is False
    assert reader_reply["error"]["code"] == "invalid_reference"
    rejected["swapped_reference_at_mcp"] = "verified_false"
    rejected["metric_id_used_as_reader_at_mcp"] = "invalid_reference"
    bad_proof = DossierEvidence(SCOPE, PLAYER,
                                lambda tool, args: swapped_reply if tool == "get_data_provenance" else call(tool, args))
    bad_id = bad_proof.capture("get_player_performance", ids["controls"]["summary"])["summary"]
    reject("unverified_receipt_blocks_value", "receipt_not_verified",
           lambda: bad_proof.resolve(valid | {"evidence_id": bad_id}, {(bad_id, field)}))
    assert evidence.resolve(valid, allowed)["value"] == 980
    ids_with_unknown_position = [fact["selector"]["evidence_id"] for key, fact in facts.items()
                                 if key.startswith("atuacao_") and fact["value"]["position"] is None]
    unknown = {"evidence_id": ids_with_unknown_position[0], "field": "value.position"}
    zero = {"evidence_id": anchor, "field": "value.matchstats.values.pk_goals"}
    assert evidence.resolve(unknown, {(unknown["evidence_id"], unknown["field"])})["value_status"] == "unavailable"
    zero_value = evidence.resolve(zero, {(anchor, zero["field"])})
    assert zero_value["value"] == 0 and zero_value["value_status"] == "available"
    return rejected


def _markdown(facts):
    def value(field):
        return facts[field]["value"]

    def ref(field):
        return facts[field]["selector"]["evidence_id"]

    def br(number):
        return str(number).replace(".", ",")

    profile, history, match = (value(key) for key in ("perfil", "historico", "matchstats"))
    events = [value(key) for key in facts if key.startswith("atuacao_")]
    refs_by_position = [r["position"] for r in events]
    slot = value(f"elenco_{PLAYER}")["teamsheet_slot_label"]
    tiers = value("exports_clube")
    lines = [f'# {profile["display_name"]} · Dossiê factual de bancada', "",
             f'**{profile["team_name"]} · ARGILA H/179 · Temporada 2 · 17/12/2026.**', "",
             "Seleção definida pela bancada. Valores resolvidos pelo Atlas a partir do Sports MCP.",
             "Diagnóstico e recomendações estão no exemplar editorial do Robertson.", "",
             "## Perfil e utilização", "",
             f'- Overall **{profile["overall"]}**, potencial **{profile["potential"]}**, '
             f'posição primária **{profile["primary_position"]}**, alternativas '
             f'**{", ".join(profile["alternate_positions"])}**. [{ref("perfil")}]',
             f'- Slot salvo **{slot}**. [{ref(f"elenco_{PLAYER}")}]',
             f'- Posição registrada em **{len(events) - refs_by_position.count(None)}/{len(events)}** atuações. '
             f'CAM em **{refs_by_position.count("CAM")}** e posição indeterminada em **{refs_by_position.count(None)}**. '
             f'[{", ".join(ref(key) for key in facts if key.startswith("atuacao_"))}]', "",
             "## Desempenho por fonte", "", "| Fonte | Atuações | Minutos | Nota | Evidência |",
             "| --- | ---: | ---: | ---: | --- |",
             f'| Histórico importado | {history["recorded_fixtures"]} | {history["minutes"]} | '
             f'{br(history["weighted_rating_15_minutes"])} ponderada | {ref("historico")} |',
             f'| MatchStats completo | {match["covered_participants"]} | {match["values"]["minutes_played"]} | '
             f'— | {ref("matchstats")} |',
             f'| União por partida | {value("uniao_partidas")}/{value("elegiveis")} | {value("uniao_minutos")} | '
             f'{br(value("uniao_nota"))} aritmética | {ref("uniao_nota")} |', "",
             f'O clube tem {tiers["complete"]} exports completos, {tiers["partial"]} parcial e '
             f'{tiers["absent"]} ausente. [{ref("exports_clube")}]', "",
             "## Criação e finalização", "",
             f'- **{match["values"]["key_passes"]}** passes-chave, '
             f'**{br(match["per90"]["key_passes_per90"]["value"])} por 90**, '
             f'**{br(match["per90"]["xa_per90"]["value"])} xA por 90** e '
             f'**{br(match["per90"]["npk_xg_per90"]["value"])} NPK-xG por 90**. [{ref("matchstats")}]',
             "", "| Janela | Jogos MatchStats | Minutos | Passes-chave/90 | xA/90 | NPK-xG/90 | Evidência |",
             "| --- | ---: | ---: | ---: | ---: | ---: | --- |"]
    for key in ("janela_anterior", "janela_recente"):
        period = value(key)
        stats = period["matchstats"]
        rates = [br(stats["per90"][metric]["value"]) for metric in ("key_passes_per90", "xa_per90", "npk_xg_per90")]
        lines.append(f'| {period["from_date"]} a {period["through_date"]} | {stats["covered_participants"]} | '
                     f'{stats["values"]["minutes_played"]} | {" | ".join(rates)} | {ref(key)} |')
    cuts = value("evolucao")
    lines.extend(["", "## Evolução de cadastro", "",
                  f'Overall {cuts[0]["value"]} no corte {cuts[0]["snapshot_id"]} e {cuts[1]["value"]} '
                  f'no corte {cuts[1]["snapshot_id"]}. [{ref("evolucao")}]', "",
                  "## Pares nominais do elenco", "",
                  "Comparação descritiva, com as exposições de cada atleta. Posição efetiva e função dos pares não foram controladas.", "",
                  "| Jogador | MatchStats | Passes-chave/90 | xA/90 | NPK-xG/90 | Evidência |",
                  "| --- | --- | ---: | ---: | ---: | --- |"])
    for key in (slot for slot in facts if slot.startswith("elenco_") and slot != f"elenco_{PLAYER}"):
        peer = value(key)
        peer_id = peer["player_id"]
        peer_stats = f"par_{peer_id}_{peer_id}"
        stats = value(peer_stats)
        rates = [br(stats["per90"][metric]["value"]) for metric in ("key_passes_per90", "xa_per90", "npk_xg_per90")]
        lines.append(f'| {peer["display_name"]} | {stats["covered_participants"]} jogos · '
                     f'{stats["values"]["minutes_played"]} min | {" | ".join(rates)} | {ref(key)}, {ref(peer_stats)} |')
    lines.extend(["", "Cada identificador leva ao item, ao recibo original e à verificação em `bancada-h179.json`.", ""])
    return "\n".join(lines)


def qualify(database, events=None):
    sha_before = checksum(database)
    with session(database, "--catalog", "evolution") as ask:
        def call(tool, args):
            return ask("tools/call", {"name": tool, "arguments": args})["result"]["structuredContent"]

        evidence = DossierEvidence(SCOPE, PLAYER, call)
        ids = _queries(call, evidence)
        facts = _facts(evidence, ids)
        rejected = _controls(evidence, ids, facts, call)
        receipts = {fact["selector"]["evidence_id"]: evidence.receipt(fact["selector"]["evidence_id"])
                    for fact in facts.values()}
        replay = []
        if events is not None:
            cli_evidence = DossierEvidence(SCOPE, PLAYER, call)
            for tool, page in opencode_pages(events.read_bytes()):
                try:
                    captured = cli_evidence.capture(tool, page)
                except DossierEvidenceError as exc:
                    if str(exc) != "mcp_value_mismatch":
                        raise
                    replay.append({"tool": tool, "status": "rejected", "reason": str(exc),
                                   "reference_ids": [row["reference_id"] for row in page["provenance"]]})
                    continue
                facts_from_event = [cli_evidence.resolve({"evidence_id": e, "field": "value"}, {(e, "value")})
                                    for e in captured.values()]
                replay.append({"tool": tool, "status": "verified", "resolved": facts_from_event,
                               "receipts": [cli_evidence.receipt(e) for e in captured.values()]})
    native_control = native(database)[str(PLAYER)]
    sha_after = checksum(database)
    assert sha_before == sha_after
    assert len(receipts) == 38 and len(ids["controls"]["appearances"]) == 2
    expected_history = native_control["appearances"], native_control["minutes"], native_control["season_rating"]
    history = facts["historico"]["value"]
    assert (history["recorded_fixtures"], history["minutes"], history["weighted_rating_15_minutes"]) == expected_history
    assert facts[f"atuacao_{FIXTURE}"]["value"]["detailedRating"] == 8.5
    return {"scope": SCOPE, "player_id": PLAYER, "sha256_before": sha_before, "sha256_after": sha_after,
            "data_revision": evidence.revision, "native_control": native_control, "facts": facts,
            "receipts": receipts, "negative_controls": rejected, "archived_cli_replay": replay}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--database", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--opencode-events", type=Path, help="Optional archived JSON event stream from the same sealed cut.")
    args = parser.parse_args()
    report = qualify(args.database, args.opencode_events)
    args.output.mkdir(parents=True, exist_ok=True)
    (args.output / "bancada-h179.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    (args.output / "bancada-h179.md").write_text(_markdown(report["facts"]), encoding="utf-8")
    verified = sum(event["status"] == "verified" for event in report["archived_cli_replay"])
    print(f'{len(report["facts"])} factual slots, {len(report["receipts"])} verified receipts, '
          f'{len(report["negative_controls"])} negative controls, '
          f'{verified}/{len(report["archived_cli_replay"])} archived CLI tool events verified.')


if __name__ == "__main__":
    main()
