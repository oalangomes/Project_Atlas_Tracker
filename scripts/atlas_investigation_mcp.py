"""Single-session stdio bridge. Only the parent holds the pinned SportsKnowledge reader."""
from pathlib import Path
import re
import sys
import time

if __package__ in (None, ""):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from atlas.intelligence_process import json_object
from atlas.positions import CANONICAL_POSITIONS
from atlas.report_rates import RATE_GROUPS
from scripts.atlas_sports_mcp import POSITIVE, Stdio, ToolError, encode, object_schema, validate


OPTIONS = {
    "elenco": ("posicao",), "base": ("posicao",), "tatica": ("posicao",),
    "perfil": ("jogador",), "comissao": ("jogador",), "taxas": ("jogador",),
    "desempenho": ("jogador", "mes"), "evolucao": ("jogador", "mes"),
    "partida": ("partida",), "transferencias": ("jogador",), "mes": ("mes",),
    "cobertura": (), "jogos": ("mes",), "buscar": ("nome",), "pe": ("jogador",),
    "situacao": ("jogador", "etapa"),
    "fundamento": ("jogador", "fundamento", "periodo"),
}
DESCRIPTIONS = {
    "elenco": "Inscritos profissionais pela posição nominal (ex. LB).",
    "base": "Inscrições da academia por posição (ex. LB), sem garantia de promoção.",
    "tatica": "Função do preset ativo na folha padrão, por posição.",
    "perfil": "Cadastro atual pelo ID do atleta.",
    "comissao": "Nota ponderada da Comissão na temporada pelo ID do atleta.",
    "taxas": "Taxas por 90 com minutos pareados, mediana e percentuais de notas ≥7, ≥8 e ≥9 na temporada pelo ID.",
    "desempenho": "Minutos, nota, mediana, % ≥7, ≥8 e ≥9, posições, taxas e GER médio em campo dos dois times nas atuações. ID e mes YYYY-MM.",
    "evolucao": "Delta de overall do mês. ID do jogador e mes YYYY-MM.",
    "partida": "Posições observadas no pós-jogo pelo ID da partida.",
    "transferencias": "Eventos de mercado detectados na temporada pelo ID do atleta.",
    "mes": "Gols e GER médio em campo do nosso time e dos rivais no mês YYYY-MM, com cobertura.",
    "cobertura": "Grupos de adequação nativos, profundidade e opções que podem se repetir entre setores.",
    "jogos": "Descobrir IDs das partidas concluídas do clube em um mês YYYY-MM.",
    "buscar": "Localizar ID de um jogador do clube por fragmento literal do nome.",
    "pe": "Pé dominante e nota de perna ruim, como campos distintos.",
    "situacao": "Consultar a inscrição de um atleta neste corte, na base ou no profissional.",
    "fundamento": "Indicadores individuais de um fundamento por fonte, inclusive save. Total, por jogo, "
                  "por minuto, por 90, minutos e cobertura. Período: temporada, YYYY-MM ou YYYY-MM/YYYY-MM.",
}
SCHEMA = object_schema({
    "motivo": {"type": "string", "minLength": 3, "maxLength": 240},
    "fonte": {"type": "string", "enum": list(OPTIONS)},
    "posicao": {"type": "string", "enum": sorted(CANONICAL_POSITIONS)},
    "mes": {"type": "string", "minLength": 7, "maxLength": 7},
    "jogador": POSITIVE, "partida": POSITIVE, "nome": {"type": "string", "minLength": 3, "maxLength": 60},
    "etapa": {"type": "string", "enum": ["base", "profissional"]},
    "fundamento": {"type": "string", "enum": list(RATE_GROUPS)},
    "periodo": {"type": "string", "minLength": 7, "maxLength": 15},
}, ("motivo", "fonte"))


def check(args):
    if not validate(args, SCHEMA) or len(args["motivo"].strip()) < 3:
        raise ToolError("invalid_arguments")
    fields = set(args) - {"motivo", "fonte"}
    if fields != set(OPTIONS[args["fonte"]]):
        raise ToolError("invalid_arguments")
    if "mes" in args and not re.fullmatch("[0-9]{4}-(0[1-9]|1[0-2])", args["mes"]):
        raise ToolError("invalid_arguments")
    if "periodo" in args and args["periodo"] != "temporada":
        month = r"[0-9]{4}-(?:0[1-9]|1[0-2])"
        if not re.fullmatch(fr"{month}(?:/{month})?", args["periodo"]):
            raise ToolError("invalid_arguments")
    if "nome" in args and (len(args["nome"].strip()) < 3 or "\x00" in args["nome"]):
        raise ToolError("invalid_arguments")


class Bridge:
    def __init__(self, directory):
        self.directory = directory

    def describe(self, name):
        fields = ("motivo", *OPTIONS[name])
        schema = object_schema({key: SCHEMA["properties"][key] for key in fields}, fields)
        return {"name": name, "description": DESCRIPTIONS[name] + " Indique a dúvida em motivo.",
                "inputSchema": schema, "annotations": {"readOnlyHint": True, "destructiveHint": False}}

    def call(self, name, args, cancelled):
        if name not in OPTIONS or not validate(args, self.describe(name)["inputSchema"]):
            raise ToolError("invalid_arguments")
        args = args | {"fonte": name}
        check(args)
        # Stdio serializes calls. Atomic hand-off never exposes a partial request.
        pending = self.directory / "request.tmp"
        pending.write_bytes(encode(args))
        pending.replace(self.directory / "request.json")
        answer = self.directory / "answer.json"
        until = time.monotonic() + 25
        while not answer.exists():
            if cancelled.wait(0.025) or time.monotonic() > until:
                raise ToolError("consultation_interrupted")
        raw = answer.read_bytes()
        answer.unlink()
        return json_object(raw)


class SerialStdio(Stdio):
    """OpenCode may batch reads. Drain each before dispatching the next on the same revision."""

    def message(self, msg):
        super().message(msg)
        task = self.pending
        if task:
            task[2].join()


if __name__ == "__main__":
    SerialStdio(Bridge(Path(sys.argv[1])), sys.stdout.buffer, tuple(OPTIONS)).serve(sys.stdin.buffer)
