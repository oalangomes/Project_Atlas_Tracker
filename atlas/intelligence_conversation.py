"""Commission turns reuse immutable dossier editions and their validated sources."""
import re

from .intelligence_engine import EngineError


KINDS = ("question", "observation", "preference", "retrospective")
TURN_FIELDS = ("turn_kind", "previous_id", "outcome_snapshot_id")
MAX_TURNS = 8
MARKER = re.compile(r"\{(F[1-9][0-9]*)\}")


def validate_turn(body, allowed, ids):
    if not any(key in body for key in TURN_FIELDS):
        return
    kind, previous = body.get("turn_kind"), body.get("previous_id")
    if ("question" not in body or kind not in KINDS or
            ("previous_id" in body and (not isinstance(previous, str)
                                      or not re.fullmatch("[a-f0-9]{32}", previous))) or
            (kind != "question" and previous is None)):
        raise ValueError("invalid_turn")
    allowed.add("turn_kind")
    if previous is not None:
        allowed.add("previous_id")
    if kind == "retrospective":
        ids.add("outcome_snapshot_id")
        allowed.add("outcome_snapshot_id")


def brief(edition, *, include_opinion):
    """Earlier prose is attributed context. Only this turn can issue factual references."""
    sections = edition["result"]["sections"]
    narrative = [s for s in sections if s["title"] not in ("Fatos verificados", "Comparação verificada")]
    return {
        "edition": edition["id"], "snapshot": edition["snapshot_id"], "date": edition["career_date"],
        "revision": edition["context"]["cut"]["data_revision"],
        "kind": edition["turn_kind"], "coach_statement": edition["question"],
        "editorial_status": edition["qualification"],
        "commission": [{"title": s["title"], "text": s["text"][:360] + ("…" if len(s["text"]) > 360 else "")}
                       for s in narrative[:6]] if include_opinion else [],
        "subjects": list(dict.fromkeys(
            (f["dados"]["entidade"], f["dados"]["nome"], f["dados"].get("identidade_temporal"))
            for key in edition["result"]["investigation"]["verified"] if (f := edition["facts"].get(key))
            and type(f["dados"]["entidade"]) is int and f["dados"]["metrica"] != "partida_concluida")),
    }


def commentary(response, refs, facts, *, kind, advice_requested, unsupported):
    """A qualitative section can name only subjects bound to its own references."""
    labels = {
        "interpretacao": "Interpretação", "hipotese": "Hipótese", "recomendacao": "Recomendação",
        "limite": "Limites e condição para rever", "revisao": "O que mudou no parecer",
        "manter": "Manter o elenco", "promover": "Avaliar promoção", "mercado": "Avaliar mercado",
    }
    if advice_requested and not ("recomendacao" in response or "limite" in response):
        raise EngineError("missing_recommendation")
    if kind in ("observation", "preference", "retrospective") and "revisao" not in response:
        raise EngineError("missing_revision")
    sections = []
    for key, title in labels.items():
        if key not in response:
            continue
        value = response[key]
        if (not isinstance(value, dict) or set(value) != {"texto", "refs"}
                or not isinstance(value["texto"], str) or not 0 < len(value["texto"].strip()) <= 800
                or not isinstance(value["refs"], list) or len(value["refs"]) > 12
                or any(not isinstance(ref, str) or ref not in refs for ref in value["refs"])
                or (not value["refs"] and key not in ("limite", "revisao"))):
            raise EngineError("invalid_narrative_references")
        text = value["texto"].strip()
        if unsupported.search(MARKER.sub("", text)) or set(MARKER.findall(text)) - set(value["refs"]):
            raise EngineError("unsupported_narrative")

        def subject(match):
            name = facts[match[1]]["dados"]["nome"]
            if not name:
                raise EngineError("invalid_narrative_references")
            return name

        sections.append({"title": title, "text": MARKER.sub(subject, text),
                         "refs": list(dict.fromkeys(value["refs"]))})
    return sections
