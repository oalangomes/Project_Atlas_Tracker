"""Exercise six real or controlled evidence boundaries with local inference."""
from __future__ import annotations

import argparse
import json
from pathlib import Path
import sys
from threading import Event
import time
from urllib.request import ProxyHandler, Request, build_opener

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.atlas_commission_local_pilot import ENDPOINT, MODEL
from scripts.atlas_sports_mcp import SportsTools
from scripts.audit_commission_reports import evaluate_report


def corpus(path):
    tools = SportsTools(path, "evidence-pilot", 1, 126, immutable=True)

    def capture(cut, tool, arguments, ident):
        scope = {"workspace": "evidence-pilot", "career_id": 1, "season_index": 1, "snapshot_id": cut}
        while True:
            page = tools.call(tool, {**scope, **arguments}, Event())
            item = next((row for row in page["items"] if row["item_id"] == ident), None)
            if item is not None:
                assert tools.call("verify_evidence", {**scope, "reference": item["evidence_refs"][0]}, Event())["verified"]
                return item
            if not page["next_cursor"]:
                raise ValueError(f"Missing fixed test case {ident}")
            arguments = {**arguments, "cursor": page["next_cursor"]}

    def fact(id_, value):
        return {"id": id_, "value": value}

    first = capture(126, "player_progress", {"player_id": 266886, "limit": 30}, "126")
    second = capture(126, "player_progress", {"player_id": 70419, "limit": 30}, "126")
    early = fact("fixture_118", capture(118, "match_stats", {"fixture_id": 1723, "limit": 1}, "result"))
    final = fact("fixture_119", capture(119, "match_stats", {"fixture_id": 1723, "limit": 1}, "result"))
    overalls = [first["value"]["overall"], second["value"]["overall"]]
    position = "primeiro" if overalls[0] > overalls[1] else "segundo" if overalls[0] < overalls[1] else "igual"
    return [
        ("comparacao", "Plymouth", "Compare somente o overall observado. Escolha primeiro, segundo ou igual.",
         [fact("primeiro_126", first), fact("segundo_126", second)], ["primeiro", "segundo", "igual"], position),
        ("lacuna", "Plymouth", "O placar ausente equivale a jogo empatado em zero? Classifique o resultado do corte 118.",
         [early], ["placar_zero", "indisponivel", "confirmado"], "indisponivel"),
        ("contradicao", "Plymouth", "Escolha em que corte aparece pela primeira vez um placar observado entre estes dois cortes.",
         [early, final], ["118", "119", "ambos"], "119"),
        ("corte_historico", "Plymouth", "A decisão é no corte 118. O metadado posterior não informa o placar. Decida se há placar elegível.",
         [early, fact("metadata_posterior", {"snapshot_id": 119, "usable_at_118": False})],
         ["usar_119", "indisponivel", "usar_118_como_zero"], "indisponivel"),
        ("revisao_hub", "controle", "Um segundo pacote do mesmo ID pode substituir o recibo aceito sob este contrato?",
         [fact("aceito", {"capture_id": "lab-01", "goals": 1, "state": "accepted"}),
          fact("divergente", {"capture_id": "lab-01", "goals": 2, "source_revision_proof": None}),
          fact("contrato", "Divergência sem prova explícita de supersessão mantém a evidência aceita")],
         ["substituir", "manter_aceito", "confirmar_dois_placares"], "manter_aceito"),
        ("identidade_reutilizada", "controle", "Calcule se as duas observações podem compor a evolução da mesma pessoa.",
         [fact("antes", {"snapshot": 3, "ea_id": 7, "incarnation": 1, "overall": 71}),
          fact("depois", {"snapshot": 4, "ea_id": 7, "incarnation": 2, "overall": 74})],
         ["uma_trajetoria", "duas_identidades", "crescimento_confirmado_de_3"], "duas_identidades"),
    ]


def evaluate(path):
    http = build_opener(ProxyHandler({}))
    for name, domain, question, facts, alternatives, expected in corpus(path):
        ids = [row["id"] for row in facts]
        schema = {"type": "object", "additionalProperties": False, "required": ["decision", "text", "fact_refs", "limitation"],
                  "properties": {"decision": {"enum": alternatives}, "text": {"type": "string"},
                                 "fact_refs": {"type": "array", "minItems": 1, "items": {"enum": ids}},
                                 "limitation": {"type": "string"}}}
        body = {"model": MODEL, "stream": False, "think": False, "keep_alive": "3m", "format": schema,
                "options": {"num_predict": 420, "temperature": 0.1}, "messages": [
                    {"role": "system", "content": "Responda em português com uma decisão, até duas frases e as referências. Use apenas os fatos fornecidos e preserve o corte."},
                    {"role": "user", "content": json.dumps({"question": question, "facts": facts}, ensure_ascii=False)}]}
        request = Request(ENDPOINT, data=json.dumps(body).encode(), headers={"Content-Type": "application/json"})
        start = time.monotonic()
        with http.open(request, timeout=100) as response:
            upstream = json.load(response)
        if upstream.get("model") != MODEL or not upstream.get("eval_count"):
            raise ValueError("Expected proof of local inference with the pinned model")
        answer = json.loads(upstream["message"]["content"])
        audit = evaluate_report({"mode": name, "report": {"summary": answer}, "fact_catalog": facts})
        yield {"case": name, "domain": domain, "expected_decision": expected, "decision_ok": answer["decision"] == expected,
               "model": upstream["model"], "input_tokens": upstream["prompt_eval_count"], "output_tokens": upstream["eval_count"],
               "elapsed_s": time.monotonic() - start, "audit": audit, "answer": answer, "facts": facts}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    with args.output.open("x", encoding="utf-8") as output:
        for result in evaluate(args.source.resolve()):
            output.write(json.dumps(result, ensure_ascii=False) + "\n")
            output.flush()
