"""Render the definition matrix without accessing career data or generating states."""
from __future__ import annotations

import argparse
from collections import Counter
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
if str(ROOT) not in sys.path:
    sys.path.insert(0, str(ROOT))

from atlas.indicator_catalog import indicator_catalog


def markdown() -> str:
    catalog = indicator_catalog()
    rows = catalog["indicators"]
    lines = ["# Matriz de indicadores e fontes do Atlas", "",
             "Gerada por `python scripts/generate_indicator_catalog.py`. Não editar à mão.", "",
             f"Contrato `{catalog['version']}` · **{len(rows)} definições**, "
             f"**{len(catalog['consumers'])} consumidores**. Definição não comprova cobertura em uma carreira.", "",
             "[Escopo, validação e lacunas](indicator-catalog.md) · [Backlog](backlog-consolidado.md)", "",
             "## Consumidores", "", "API é o contrato consumidor; apresentação é o ponto de entrada relacionado, "
             "sem prometer que cada cartão exibe todos os campos do payload.", "",
             "| ID | API | Produtor | Apresentação |", "| --- | --- | --- | --- |"]
    for key, value in catalog["consumers"].items():
        presentation = f"`{value['frontend']}:{value['presentation']}`" if value["frontend"] else "API sem tela direta neste recorte"
        lines.append(f"| {key} | `{value['api']}` | `{value['backend']}:{value['symbol']}` | {presentation} |")
    lines += ["", "## Fontes", "", "| ID / origem | Persistência | Elegibilidade |", "| --- | --- | --- |"]
    for key, value in catalog["sources"].items():
        lines.append(f"| {key} / {value['origin']} | {', '.join(value['tables'])} | {value['eligibility']} |")
    lines += ["", "## Cortes", "", *[f"- **{key}:** {value}" for key, value in catalog["cutoffs"].items()], ""]
    lines += ["## Versões dos produtores", "", *[f"- **{key}:** `{value}`" for key, value in catalog["producerVersions"].items()], ""]
    for family, count in sorted(Counter(row["family"] for row in rows).items()):
        lines += [f"## {family} ({count})", "", "| Campo / ID | Fonte / origem | Fórmula / unidade | Universo / corte | Consumidores | Referência / limite |", "| --- | --- | --- | --- | --- | --- |"]
        for row in rows:
            if row["family"] != family:
                continue
            def clean(value):
                return str(value).replace("|", "\\|").replace("\n", " ")
            lines.append("| " + " | ".join(map(clean, (
                f"`{row['field']}` / `{row['id']}`", f"{row['source']} / {row['origin']}",
                f"{row['formula']} / **{row['unit']}**", f"{row['universe']} / {row['cutoff']}",
                ", ".join(row['consumers']), f"`{row['reference']}`; {row['guard']}",
            ))) + " |")
        lines.append("")
    return "\n".join(lines)


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--check", action="store_true", help="fail on stale matrix without rewriting it")
    args = parser.parse_args()
    target = ROOT / "docs/indicator-catalog-matrix.md"
    expected = markdown()
    if args.check:
        if not target.exists() or target.read_text(encoding="utf-8") != expected:
            parser.exit(1, "Matriz desatualizada: execute python scripts/generate_indicator_catalog.py\n")
        print("Matriz de indicadores consistente com o catálogo.")
    else:
        target.write_text(expected, encoding="utf-8", newline="\n")
        print(f"Matriz gerada: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
