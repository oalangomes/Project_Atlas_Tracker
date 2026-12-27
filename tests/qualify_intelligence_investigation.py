"""Commission investigation and CU-03 trials against an existing stopped ARGILA H."""
import argparse
from contextlib import closing
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from threading import Event
from time import monotonic

from atlas.intelligence import Department
from atlas.intelligence_engine import EngineError
from atlas.intelligence_investigation import open_investigation, verify_claim
from scripts.qualify_intelligence_window import ClosedAuthority, closed_file


QUESTIONS = {
    "short": "Qual é o clube gerido e qual é a data do corte? Use apenas a identificação inicial já disponível.",
    "depth": ("Na lateral esquerda, consulte os inscritos LB e confira os minutos mensais de Jack MacKenzie "
              "(ID 258523) em dezembro de 2026. O que recomenda?"),
    "guided": ("Na lateral esquerda, quem está inscrito e quantos minutos Jack MacKenzie (ID 258523) "
               "disputou em dezembro de 2026? Recomende uma ação para o próximo jogo em uma frase curta, "
               "sem repetir números nem citar nomes na recomendação."),
}


def control(service, scope):
    event = Event()
    cut = service._cut(scope, event)
    with open_investigation(service.database, scope, event, service.authority, cut,
                            "Qual a taxa de passes-chave de Robertson?", immutable=service.checkpoint) as investigation:
        answer = investigation.consult({"fonte": "taxas", "jogador": 259677, "motivo": "Conferir amostra"})
        facts = investigation.packet.facts
        ref, = [key for key in answer["dados"] if facts[key]["dados"]["metrica"] == "key_passes_per90"]
        accepted = {"ref": ref, **facts[ref]["dados"]}
        verify_claim(accepted, facts)
        wrong = accepted | {"amostra": accepted["amostra"] | {"minutos_pareados": 402}}
        try:
            verify_claim(wrong, facts)
        except EngineError as exc:
            if str(exc) != "claim_mismatch":
                raise
            return {"accepted": accepted, "rejected": wrong, "reason": str(exc),
                    "proof": investigation.packet.evidence["Q1"]["provenance"]}
        raise AssertionError("Mismatched minutes accepted")


def complete(service, body):
    job = service.submit(body)
    worker = service.worker
    if worker:
        worker.join()
    return service.detail(job["id"], body["career_id"])


def run(service, scope, case, model):
    started = monotonic()
    edition = complete(service, {"agent": "commission", "career_id": scope["career_id"],
                                 "snapshot_id": scope["snapshot_id"], "model": model, "question": QUESTIONS[case]})
    result = edition.get("result", {})
    record = {k: edition.get(k) for k in ("id", "question", "model", "status", "error", "qualification",
                                          "investigation_stats", "consultations", "product_sha256", "context")}
    record["elapsed_ms"] = round(1000 * (monotonic() - started))
    record["result"] = result
    if edition["status"] == "completed":
        verified = result["investigation"]["verified"]
        record["observations"] = {k: edition["facts"][k] for k in verified}
        if case == "short":
            record["observed"] = result["investigation"]["calls"] == 0 and {"F1", "F2"} <= set(verified)
        else:
            observations = [f["dados"] for f in record["observations"].values()]
            registered = {o["entidade"] for o in observations
                          if o["metrica"] == "posicao_elenco" and o["valor"] == "LB"}
            minutes = any(o["entidade"] == 258523 and o["metrica"] == "minutos" and o["periodo"] == "2026-12"
                          and o["valor"] == 367 and o["amostra"]["jogos"] == 4 and o["cobertura"] == "partial"
                          for o in observations)
            record["observed"] = (registered == {254899, 258523} and minutes
                                  and any(s["title"] == "Recomendação" for s in result["sections"]))
    else:
        record["observed"] = False
    return record


WINDOW_TURNS = (
    ("question", "A janela está fechando. Mantemos o elenco?"),
    ("observation", "Contra o Stoke, Ítalo atuou pela direita. Isso muda sua avaliação da zaga, de Wiredu e de Ibrahim?"),
    ("preference", "Preocupa-me a esquerda. Na direita temos jovens e quero dar oportunidades à base com o orçamento que temos."),
    ("retrospective", "O que aconteceu com Taylor Allen (EA 248328) e Mauro Mbandi (EA 460028)? "
                      "Confira o profissional e a academia no corte posterior e reveja o parecer."),
)


def window(service, model):
    """Replay the agreed surrogate cut. Record evidence and stop a broken chain."""
    request = {"career_id": 1, "snapshot_id": 137, "agent": "commission", "model": model}
    editions = []
    for kind, question in WINDOW_TURNS:
        body = request | {"turn_kind": kind, "question": question}
        if editions:
            body["previous_id"] = editions[-1]["id"]
        if kind == "retrospective":
            body["outcome_snapshot_id"] = 184
        edition = complete(service, body)
        editions.append(edition)
        print(kind, edition["status"], edition.get("error"), edition.get("investigation_stats"), flush=True)
        if edition["status"] != "completed":
            break
    return editions


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--authority", type=Path, required=True)
    parser.add_argument("--opencode", type=Path, required=True)
    parser.add_argument("--model", required=True)
    parser.add_argument("--case", choices=(*QUESTIONS, "both", "control", "window"), default="both")
    parser.add_argument("--timeout", type=int, default=420)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.output.resolve().is_relative_to(args.authority.resolve()) or args.output.exists():
        parser.error("Choose a new evidence file outside the workspace.")
    authority = ClosedAuthority(args.authority)
    generation = authority.current()
    if generation.format != "H" or authority.workspace_id() != "ws_f5151a33099c":
        parser.error("Requires the existing ARGILA H generation.")
    files = (authority.registry, generation.path)
    before = list(map(closed_file, files))
    scope = dict(workspace=authority.workspace_id(), career_id=1, season_index=2, snapshot_id=184)
    with TemporaryDirectory() as tmp, closing(Department(
            generation.path, scope["workspace"], Path(tmp), authority=authority, checkpoint=True,
            executable=args.opencode, models=(args.model,), timeout=args.timeout)) as service:
        if args.case == "window":
            output = {"workspace": scope["workspace"], "editions": window(service, args.model)}
        else:
            output = {"scope": scope, "ct04": control(service, scope)}
            for case in QUESTIONS:
                if args.case == case or (args.case == "both" and case in ("short", "depth")):
                    record = output[case] = run(service, scope, case, args.model)
                    print(case, record["status"], record["error"], record["investigation_stats"], flush=True)
    if authority.current() != generation or list(map(closed_file, files)) != before:
        raise RuntimeError("generation_changed")
    with args.output.open("x", encoding="utf-8") as stream:
        json.dump(output, stream, ensure_ascii=False, indent=2)
    if any(not output[k]["observed"] for k in QUESTIONS if k in output):
        raise SystemExit(1)
    if args.case == "window" and not (len(output["editions"]) == 4
                                      and output["editions"][-1]["status"] == "completed"):
        raise SystemExit(1)


if __name__ == "__main__":
    main()
