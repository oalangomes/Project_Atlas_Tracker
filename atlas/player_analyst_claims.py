"""Render only conclusions that the Player Analyst can bind to observed data."""
from math import isfinite

from .player_attributes import ATTRIBUTE_KEYS


PROFILE_SCORES = {"overall": "overall", "potential": "potencial"}
MATCH_SCORES = {
    "game_rating": "nota de jogo", "minutes_played": "minutos", "goals": "gols",
    "assists": "assistências", "shots": "finalizações", "passes": "passes",
}
CONTEXT_FIELDS = {
    "team_name": "clube registrado", "primary_position": "posição nominal",
    "teamsheet_slot_label": "slot da folha gravada", "contract_valid_until": "contrato registrado até",
    "age": "idade no corte",
}
UNITS = {
    "overall": "rating_point", "potential": "rating_point", "game_rating": "match_rating",
    "minutes_played": "minute", "goals": "count", "assists": "count", "shots": "count", "passes": "count",
    "age": "year",
}


def metric_unit(metric):
    return "attribute_point" if metric.startswith("attribute.") else UNITS.get(metric)


class UnsupportedClaim(ValueError):
    pass


def observed_metric(row, metric):
    source, values = row["metric_id"], row["value"]
    if source == "player.match" and metric in MATCH_SCORES:
        label, value = MATCH_SCORES[metric], values.get(metric)
    elif source == "player.sample_usage" and metric == "minutes_played":
        label, value = "minutos observados na amostra MatchStats", values.get(metric)
    elif (source == "player.context" and metric in CONTEXT_FIELDS
          or source == "player.prior_profile" and metric == "team_name"):
        label, value = CONTEXT_FIELDS[metric], values.get(metric)
        if isinstance(value, str) and value.strip():
            return label, value
    elif source in {"player.profile", "player.rating_progress"} and metric in PROFILE_SCORES:
        label, value = PROFILE_SCORES[metric], values.get(metric)
    elif (source in {"player.profile", "player.prior_profile"} and metric.startswith("attribute.")
          and metric[10:] in ATTRIBUTE_KEYS):
        key = metric[10:]
        label, value = f"atributo {key}", values["attributes"].get(key)
    else:
        raise UnsupportedClaim("incompatible_metric")
    if type(value) not in (int, float) or not isfinite(value):
        raise UnsupportedClaim("unobserved_metric")
    return label, value


def render_claim(proposal, evidence):
    """Accept one operation on one metric and derive all text from cited rows."""
    if not isinstance(proposal, dict) or proposal.keys() != {"operation", "metric", "evidence_ids"}:
        raise UnsupportedClaim("invalid_proposal")
    operation, metric, ids = (proposal[key] for key in ("operation", "metric", "evidence_ids"))
    if operation not in ("observe", "trend", "follow_up", "recommend") or not isinstance(metric, str):
        raise UnsupportedClaim("invalid_proposal")
    expected = 2 if operation == "trend" else 1
    if not isinstance(ids, list) or len(ids) != expected or any(not isinstance(key, str) for key in ids):
        raise UnsupportedClaim("invalid_evidence_count")
    if any(key not in evidence for key in ids):
        raise UnsupportedClaim("unknown_evidence")
    rows = [evidence[key] for key in ids]
    label, first = observed_metric(rows[0], metric)
    kind = "interpretation"
    if operation == "trend":
        sources = [row["metric_id"] for row in rows]
        profile_pair = metric.startswith("attribute.") and sources == ["player.prior_profile", "player.profile"]
        club_pair = metric == "team_name" and sources == ["player.prior_profile", "player.context"]
        rating_pair = (metric in PROFILE_SCORES and sources == ["player.rating_progress"] * 2
                       and tuple(evidence).index(ids[0]) < tuple(evidence).index(ids[1]))
        if (not (profile_pair or rating_pair or club_pair)
                or rows[0]["temporal_identity"] != rows[1]["temporal_identity"]):
            raise UnsupportedClaim("incompatible_comparison")
        _, last = observed_metric(rows[1], metric)
        cuts = [row["source"]["snapshot_id"] for row in rows]
        if club_pair:
            text = (f"Clube observado · {first} no snapshot {cuts[0]} e {last} no snapshot {cuts[1]}. "
                    "Os cortes não comprovam a data ou a natureza de uma movimentação.")
        else:
            verb = "subiu" if last > first else "caiu" if last < first else "permaneceu estável"
            text = f"O {label} {verb} no recorte observado ({first} → {last}, snapshots {cuts[0]} e {cuts[1]})."
    else:
        source = rows[0]["metric_id"]
        where = {
            "player.profile": "no perfil", "player.context": "no snapshot",
            "player.rating_progress": f"no snapshot {ids[0]}",
            "player.prior_profile": f'no snapshot {rows[0]["source"].get("snapshot_id", "")}',
            "player.sample_usage": "na amostra",
        }.get(source, f'na partida {rows[0]["value"].get("fixture_id", "")}')
        value = str(first).replace(".", ",") if isinstance(first, float) else str(first)
        text = f"Registro {where} · {label} = {value}."
        if source == "player.sample_usage":
            minutes_sample = rows[0]["value"]
            text += f' Minutagem disponível em {minutes_sample["minutes_observed"]} de {minutes_sample["sample_matches"]} partidas da amostra.'
        if operation in ("follow_up", "recommend"):
            if source not in {"player.profile", "player.rating_progress", "player.match"}:
                raise UnsupportedClaim("incompatible_follow_up")
            kind = "hypothesis" if operation == "follow_up" else "recommendation"
            next_sample = ("nas próximas partidas com MatchStats" if source == "player.match"
                           else "nos próximos snapshots")
            text += (f" Acompanhar {label} {next_sample} para verificar se o valor se mantém."
                     if operation == "follow_up" else f" Priorizar nova observação de {label} {next_sample}.")
    return {"kind": kind, "text": text, "evidence_ids": ids}
