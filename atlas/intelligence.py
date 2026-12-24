"""Workspace-scoped dossier jobs. OpenCode owns inference; Atlas owns evidence and review."""
from concurrent.futures import CancelledError
from contextlib import closing, ExitStack
from datetime import datetime, timezone
from hashlib import sha256
from html import escape
import json
import logging
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import threading
from uuid import uuid4

from .intelligence_context import Cut, EditionContext, VERSION as CONTEXT_VERSION
from .intelligence_conversation import MAX_TURNS, TURN_FIELDS, brief, validate_turn
from .intelligence_memory import DepartmentMemory
from .intelligence_process import isolated_env
from scripts.atlas_sports_mcp import SportsTools, ToolError, open_read

LOG = logging.getLogger(__name__)
TITLES = {
    "player": "Inteligência Individual",
    "match": "Inteligência da Partida",
    "squad": "Inteligência do Elenco",
    "tactical": "Inteligência Tática",
    "scout": "Scouting",
    "director": "Planejamento e Direção Esportiva",
    "commission": "Parecer Integrado da Comissão Técnica",
}
SCOPE = ("workspace", "career_id", "season_index", "snapshot_id")
CUT_FIELDS = ("club", "career_date", "import_sequence", "source_hash", "imported_at")
ACTIVE = ("queued", "running")
DEFAULT_MODELS = ("gpt-oss:20b", "qwen3.5:9b")
DEFAULT_TIMEOUT = 600


def now():
    return datetime.now(timezone.utc).isoformat()


def encode(data):
    return json.dumps(data, ensure_ascii=False, allow_nan=False, sort_keys=True, indent=2)


def write(path, text):
    temp = path.with_suffix(".tmp")
    temp.write_text(text, encoding="utf-8")
    temp.replace(path)


def validate(body, models):
    if not isinstance(body, dict) or not isinstance(body.get("agent"), str) or body["agent"] not in TITLES:
        raise ValueError("invalid_agent")
    if body.get("model") not in models:
        raise ValueError("invalid_model")
    ids = {"career_id", "snapshot_id"}
    if body["agent"] in ("player", "scout"):
        ids.add("player_id")
        if "comparison_id" in body:
            ids.add("comparison_id")
            if body.get("player_id") == body["comparison_id"]:
                raise ValueError("invalid_comparison")
    elif body["agent"] == "match":
        ids.add("fixture_id")
    allowed = ids | {"agent", "model"}
    if "question" in body:
        question = body["question"]
        if (body["agent"] != "commission" or not isinstance(question, str)
                or len(question.strip()) < 3 or len(question) > 1200 or "\x00" in question):
            raise ValueError("invalid_question")
        allowed.add("question")
    elif body["agent"] in ("commission", "director") and type(body.get("include_experimental")) is bool:
        allowed.add("include_experimental")
    validate_turn(body, allowed, ids)
    allowed |= ids
    if set(body) != allowed or any(
            type(body[k]) is not int or not 0 < body[k] < 2**63 for k in ids):
        raise ValueError("invalid_context")


def factual_highlights(facts):
    """Render only published values, with the native population alongside each rate."""
    def value(key):
        return facts.get(key, {}).get("dados", {})

    def show(number):
        if number is None:
            return "indisponível"
        return str(number).replace(".", ",")

    for key in ("perfil", "alternativa_perfil"):
        profile = value(key)
        if profile:
            yield (f"{escape(profile['display_name'] or 'sem nome')} · {escape(profile['team_name'] or 'sem clube informado')} · "
                   f"{profile['primary_position']} · overall {show(profile.get('overall'))}, "
                   f"potencial {show(profile.get('potential'))} (`{key}`).")
    commission = value("comissao")
    if "season_rating" in commission:
        yield (f"Comissão · nota ponderada {show(commission['season_rating'])} · "
               f"{commission['valid_form_games']} jogos válidos de {commission['appearances']} atuações, "
               f"{show(commission['minutes'])} min no histórico (`comissao`).")
    union = value("uniao")
    if union:
        yield (f"União por partida · nota aritmética {show(union['averageRating'])} em "
               f"{union['matchesWithRating']} atuações com nota · {show(union['minutes'])} min em "
               f"{union['matchesWithMinutes']} atuações com minutagem (`uniao`).")
    for key, source in facts.items():
        if key != "producao" and not (key.startswith("janela_") and key.endswith("_producao")):
            continue
        stats = source["dados"]
        period = f"{stats['from_date']} a {stats['through_date']}" if stats.get("from_date") else "temporada"
        rates = []
        for metric, label in (("key_passes_per90", "passes-chave"), ("npk_xg_per90", "NPK-xG"),
                              ("xa_per90", "xA"), ("shots_per90", "finalizações")):
            rate = stats.get("per90", {}).get(metric)
            if rate and rate.get("value") is not None and rate.get("minutes"):
                rates.append(f"{label} {show(rate['value'])} por 90 em {show(rate['minutes'])} min")
        if rates:
            yield f"MatchStats · {period} · " + " · ".join(rates) + f" (`{key}`)."
    keeper = value("goleiro")
    if keeper.get("saveRatePct") is not None:
        exposure = keeper["denominators"]["saveRatePct"]
        yield (f"Goleiro · {show(keeper['saveRatePct'])}% de defesas · {show(exposure['saves'])} defesas "
               f"em {show(exposure['opponentShotsOnTarget'])} finalizações no alvo, "
               f"{keeper['sample']['saveRate']} jogos conciliados (`goleiro`).")
    if keeper.get("savesPer90") is not None:
        yield (f"Goleiro · {show(keeper['savesPer90'])} defesas por 90 em "
               f"{show(keeper['denominators']['savesPer90']['minutes'])} min de "
               f"{keeper['sample']['savesPer90']} partidas (`goleiro`).")
    for key, label in (("tackles", "Desarmes"), ("interceptions", "Interceptações")):
        direct = value("defesa").get("direct", {}).get(key)
        if direct and direct.get("total") is not None:
            yield (f"{label} · {show(direct['total'])} em {direct['fixtures']} partidas, "
                   f"{show(direct['minutes'])} min · por 90 {show(direct.get('per90'))} (`defesa`).")
    match = value("partida")
    if match:
        yield (f"{match['date']} · {escape(match['competition_name'] or 'competição sem nome')} · "
               f"{escape(match['home_team_name'] or 'mandante')} {match['home_score']} × {match['away_score']} "
               f"{escape(match['away_team_name'] or 'visitante')} (`partida`).")
        for side in value("matchstats"):
            stats = side["stats"]
            yield (f"{escape(side['team_name'] or 'equipe')} · finalizações {show(stats.get('shots'))}, "
                   f"no alvo {show(stats.get('shots_on_target'))} · NPK-xG "
                   f"{show(stats.get('npk_expected_goals'))} (`matchstats`).")
    results = value("resultados")
    if results:
        scores, coverage = results["value"], results["denominator"]
        yield (f"{coverage['scores']} placares · vitórias {show(scores.get('wins'))}, "
               f"empates {show(scores.get('draws'))}, derrotas {show(scores.get('losses'))} · "
               f"MatchStats em {coverage['matchstats']} de {coverage['fixtures']} partidas (`resultados`).")
    for item in value("planejamento").get("positionBalance", []):
        yield (f"{item['group']} · {item['count']} atletas · overall médio {show(item.get('average_overall'))}, "
               f"idade média em anos {show(item.get('average_age'))} (`planejamento`).")
    for key, source in facts.items():
        if key.startswith("preset_"):
            preset = source["dados"]
            yield f"Folha {escape(preset['sheet'] or 'sem nome')} · preset ativo {escape(preset['name'] or 'sem nome')} (`{key}`)."


def markdown(job):
    lines = [f"# Dossiê de {TITLES[job['agent']]}", "",
             f"{escape(job['club_name'])} · {job['career_date']} · {job['workspace']} · "
             f"carreira {job['career_id']} · temporada {job['season_index']} · snapshot {job['snapshot_id']}",
             "", f"OpenCode · {job['result']['native_agent']} · {job['model']} · {job['created_at']}",
             "", f"Edição `{job['id']}` · agente experimental · produto {job['qualification']}", ""]
    if context := job.get("context"):
        lines += [f"Modo {context['mode']} · período {context['from_date']} a {context['through_date']} · "
                  f"importação {context['cut']['import_sequence']} · revisão `{context['cut']['data_revision']}`", ""]
    if investigation := job["result"].get("investigation"):
        title = {"observation": "Observação do treinador", "preference": "Preferência declarada pelo treinador",
                 "retrospective": "Pergunta retrospectiva"}.get(job.get("turn_kind"), "Pergunta do treinador")
        lines.extend(["## " + title, "", escape(investigation["question"]), "",
                      "## Consultas da Comissão", ""])
        for step in investigation["trace"]:
            lines.append(f"- {step['key']} · {step['tool']} · {escape(step['input']['motivo'])} · "
                         f"{step['status']} · {', '.join(step['refs'])}")
        if added := investigation.get("added_registrations"):
            lines.extend(["", "Inscrições complementadas pelo Atlas · " + ", ".join(added)])
        lines.append("")
    if previous := job.get("previous_id"):
        lines.extend([f"Edição anterior · `{previous}`", ""])
    if retrospective := job["result"].get("retrospective"):
        outcome = job["context"]["outcome"]
        lines.extend([f"## Retrospectiva · {job['career_date']} a {outcome['career_date']}", "",
                      f"Observações posteriores · snapshot {outcome['snapshot_id']} · revisão `{outcome['data_revision']}`.",
                      "Continuidade conferida pelo histórico local. O parecer original permanece na edição de origem.", "",
                      "### Trechos do parecer original da Comissão", ""])
        lines.extend(f"- {entry['title']} · {escape(entry['text'])}" for entry in retrospective["original"]["commission"])
        decision = retrospective["decision"]
        lines.extend(["", "### Decisão do treinador no registro consultado", "",
                      escape(decision["text"]) if decision else "Em aberto, sem confirmação registrada.", ""])
    if decision := job.get("coach_decision"):
        lines.extend(["## Decisão confirmada pelo treinador", "", escape(decision["text"]),
                      f"Confirmação registrada em {decision['confirmed_at']}.", ""])
    if job.get("has_candidate"):
        lines += ["## Texto recusado pelo Atlas", "",
                  "Material para auditoria. Não utilizar na decisão esportiva ou na memória.", ""]
        for finding in job["result"]["findings"]:
            lines.append(f"- {finding['section']} · `{finding['code']}`")
        lines.append("")
    if job.get("review"):
        review = job["review"]
        lines.extend([f"Revisão de {escape(review['reviewer'])} em {review['created_at']}",
                      "", escape(review["note"]), ""])
    for section in job["result"]["sections"]:
        lines.extend(["## " + escape(section["title"]), "", escape(section["text"]), "",
                      "Fontes da seção · " + ", ".join(f"`{escape(ref)}`" for ref in section["refs"]), ""])
    lines.extend(["## Limitações e cobertura", "",
                  "Interpretação experimental. O Atlas confere as referências. A leitura esportiva exige revisão.", ""])
    for warning in job["limitations"]:
        lines.extend(["- " + escape(str(warning))])
    if job["prior"]:
        lines.extend(["", "## Contexto anterior", ""])
        for note in job["prior"]:
            source = (f"{note['agent']} · {note['qualification']} · {note['id']}"
                      if "id" in note else note["text"])
            lines.append("- " + escape(source) +
                         f" · snapshot {note.get('snapshot_id') or note['scope']['snapshot_id']}")
    lines.extend(["", "## Bloco factual do Atlas", "",
                  f"Snapshot SHA-256 `{job['source_hash']}`. Proveniência por referência no JSON da edição.", ""])
    lines.extend("- " + line for line in factual_highlights(job["facts"]))
    lines.extend(["", "## Referências da investigação" if job.get("question") else "## Referências do briefing", ""])
    for label, fact in job["facts"].items():
        lines.extend(["### " + label, "", "```json", encode(fact).replace("```", "\\u0060"*3), "```", ""])
    return "\n".join(lines)


def digest(job):
    fields = {k: job[k] for k in ("request", "source_hash", "identity", "facts", "evidence",
                                 "limitations", "prior", "result")}
    if job.get("context_version") == CONTEXT_VERSION:
        fields.update(context_version=job["context_version"], context=job["context"])
    return sha256(encode(fields).encode()).hexdigest()


def _request(job):
    return {k: job[k] for k in ("agent", "model", "player_id", "fixture_id", "comparison_id",
                                 "include_experimental", "question", *TURN_FIELDS) if k in job}


def _matches_context(job):
    # Older editions and requests interrupted before evidence collection have no context.
    if "context_version" not in job and "context" not in job:
        return True
    context = job.get("context")
    if job.get("context_version") != CONTEXT_VERSION or not isinstance(context, dict):
        return False
    cut = context.get("cut")
    entities = context.get("entities")
    return (isinstance(cut, dict) and all(job[k] == cut[k] for k in (*SCOPE, *CUT_FIELDS))
            and context["from_date"] == (job["period_start"] or job["career_date"])
            and context["through_date"] == job["career_date"]
            and isinstance(entities, list) and len(entities) == (2 if "comparison_id" in job else 1)
            and (job["status"] != "completed" or job["identity"] == entities[0]))


class Department:
    """One bounded serial queue per Atlas server. Artifacts survive a server restart."""

    def __init__(self, database, workspace, root, *, executable, port=11434, timeout=DEFAULT_TIMEOUT,
                 models=DEFAULT_MODELS, authority=None, checkpoint=False, memory=None):
        self.database, self.workspace, self.root = Path(database), workspace, Path(root)
        self.executable, self.port, self.timeout = executable, port, timeout
        self.models, self.authority, self.memory = tuple(models), authority, memory
        self.checkpoint = checkpoint
        self.disabled = None
        if not checkpoint and not authority:
            self.disabled = "Requer um workspace H com autoridade ativa."
        elif not executable or not Path(executable).is_file():
            self.disabled = "Configure o executável local do OpenCode."
        self.lock = threading.RLock()
        self.pending = {}
        self.worker = None
        self.jobs = {}
        for path in self.root.glob("*/job.json"):
            try:
                job = json.loads(path.read_text(encoding="utf-8"))
                if (job["workspace"] != workspace or job["id"] != path.parent.name
                        or not re.fullmatch("[a-f0-9]{32}", job["id"])):
                    continue
                if not _matches_context(job):
                    raise ValueError("edition_mismatch")
                if job["status"] in ACTIVE:
                    job.update(status="failed", error="server_restarted", finished_at=now())
                    self.save(job)
                self.jobs[job["id"]] = job
            except (OSError, ValueError, KeyError, TypeError):
                LOG.warning("invalid intelligence job metadata")

    def save(self, job):
        folder = self.root / job["id"]
        folder.mkdir(parents=True, exist_ok=True)
        write(folder / "job.json", encode(job))

    def catalog(self, career_id):
        with self.lock:
            return {"agents": [{"id": k, "title": v, "qualification": "experimental"} for k, v in TITLES.items()],
                    "memory": bool(self.memory), "models": list(self.models), "disabled_reason": self.disabled,
                    "jobs": sorted((j.copy() for j in self.jobs.values() if j["career_id"] == career_id),
                                   key=lambda j: j["created_at"], reverse=True)}

    def _job(self, key, career_id):
        job = self.jobs.get(key)
        if not job or job["career_id"] != career_id:
            raise ValueError("job_not_found")
        return job

    def detail(self, key, career_id, *, include_markdown=True):
        with self.lock:
            job = self._job(key, career_id).copy()
            if job["status"] == "completed" or job.get("has_candidate"):
                filename = "candidate.json" if job.get("has_candidate") else "dossier.json"
                product = json.loads((self.root / key / filename).read_text(encoding="utf-8"))
                if (product.get("context_version") != job.get("context_version")
                        or product.get("context") != job.get("context")
                        or product.get("request") != _request(job)
                        or any(product.get(k) != job.get(k) for k in SCOPE)
                        or digest(product) != job["product_sha256"] or product["id"] != key):
                    raise ValueError("edition_mismatch")
                job = {**product, **job}
                if include_markdown:
                    job["markdown"] = markdown(job)
            return job

    def submit(self, body):
        validate(body, self.models)
        if self.disabled:
            raise ValueError(self.disabled)
        with self.lock:
            if len(self.pending) >= 16:
                raise ValueError("queue_full")
            key = uuid4().hex
            job = {**body, "id": key, "workspace": self.workspace, "status": "queued",
                   "created_at": now(), "qualification": "experimental", "review": None,
                   "season_index": None, "schema": "atlas-intelligence/v1"}
            if job.get("turn_kind"):
                event = threading.Event()
                job.update(self._cut(job, event))
                self._conversation(job)
                if job.get("outcome_snapshot_id"):
                    job["pinned_outcome"] = self._cut(job | {"snapshot_id": job["outcome_snapshot_id"]}, event)
                    if (job["pinned_outcome"]["club"] != job["club"]
                            or job["pinned_outcome"]["season_index"] != job["season_index"]
                            or job["pinned_outcome"]["import_sequence"] < job["import_sequence"]
                            or job["outcome_snapshot_id"] == job["snapshot_id"]
                            or job["pinned_outcome"]["career_date"] <= job["career_date"]):
                        raise ValueError("invalid_outcome_cut")
            self.save(job)
            self.jobs[key] = job
            self.pending[key] = threading.Event()
            if not self.worker:
                self.worker = threading.Thread(target=self._drain, daemon=True, name="atlas-intelligence")
                self.worker.start()
            return job.copy()

    def cancel(self, key, career_id):
        with self.lock:
            job = self._job(key, career_id)
            if job["status"] in ACTIVE:
                self.pending[key].set()
                job.update(status="cancelled", error="cancelled", finished_at=now())
                self.save(job)
            return job.copy()

    def close(self):
        with self.lock:
            for key in list(self.pending):
                self.cancel(key, self.jobs[key]["career_id"])

    def _drain(self):
        while True:
            with self.lock:
                if not self.pending:
                    self.worker = None
                    return
                key = next(iter(self.pending))
                job, event = self.jobs[key], self.pending[key]
            try:
                if not event.is_set():
                    self._run(job, event)
            except Exception as exc:
                with self.lock:
                    if not event.is_set():
                        code = str(exc)
                        if isinstance(exc, subprocess.TimeoutExpired):
                            job.update(status="timeout", error="timeout")
                        elif isinstance(exc, CancelledError):
                            job.update(status="cancelled", error="cancelled")
                        else:
                            from .intelligence_engine import EngineError
                            if not isinstance(exc, (ToolError, EngineError, ValueError)) or not re.fullmatch(
                                    "[a-z_]{2,60}", code):
                                LOG.exception("intelligence job %s failed", key)
                                code = "analysis_failed"
                            job.update(status="failed", error=code)
                        job.update(finished_at=now())
                        try:
                            self.save(job)
                        except OSError:
                            LOG.exception("could not persist intelligence job")
            finally:
                with self.lock:
                    self.pending.pop(key, None)

    def _cut(self, job, event):
        if self.authority and (self.authority.workspace_id() != self.workspace or
                               self.authority.current().path != self.database.resolve()):
            raise ValueError("generation_changed")
        with closing(open_read(self.database, event, immutable=self.checkpoint)) as conn:
            row = conn.execute("""SELECT s.season_index, s.career_date, s.import_sequence, s.imported_at,
                s.content_hash AS source_hash, s.managed_team_ea_id AS club, s.managed_team_name AS club_name,
                (SELECT MIN(p.career_date) FROM snapshots p WHERE p.career_id=s.career_id
                 AND p.season_index=s.season_index AND p.managed_team_ea_id=s.managed_team_ea_id
                 AND (p.import_sequence,p.id)<=(s.import_sequence,s.id)) AS period_start
                FROM snapshots s WHERE s.id=? AND s.career_id=?""",
                (job["snapshot_id"], job["career_id"])).fetchone()
            if not row:
                raise ValueError("cut_unavailable")
            return dict(row)

    def _run(self, job, event):
        with ExitStack() as resources:
            self._analyze(job, event, resources)

    def _conversation(self, job):
        """Follow only the branch explicitly selected by the coach."""
        editions = []
        previous = job.get("previous_id")
        retrospective = job.get("turn_kind") == "retrospective"
        with self.lock:
            while previous:
                if len(editions) >= MAX_TURNS - 1:
                    raise ValueError("conversation_limit")
                other = self.detail(previous, job["career_id"], include_markdown=False)
                if (other["status"] != "completed" or other["qualification"] == "rejected"
                        or other.get("turn_kind") not in ("question", "observation", "preference")
                        or any(job[k] != other[k] for k in (*SCOPE, *CUT_FIELDS))):
                    raise ValueError("invalid_previous_edition")
                editions.append(other)
                previous = None if retrospective else other.get("previous_id")
        return editions

    def _analyze(self, job, event, resources):
        from .intelligence_engine import EngineError, execute
        from .intelligence_products import build_products

        request = _request(job)
        cut = self._cut(job, event)
        kind = job.get("turn_kind")
        if kind and any(job[k] != cut[k] for k in cut):
            raise ValueError("source_changed")
        previous = self._conversation(job) if kind else []
        evidence_scope = {k: job[k] for k in SCOPE} | {"season_index": cut["season_index"]}
        evidence_cut = cut
        if kind == "retrospective":
            evidence_scope = evidence_scope | {"snapshot_id": job["outcome_snapshot_id"]}
            evidence_cut = self._cut(evidence_scope, event)
            if evidence_cut != job["pinned_outcome"]:
                raise ValueError("source_changed")
        with self.lock:
            if event.is_set():
                return
            job.update(cut, status="running", started_at=now())
            self.save(job)
        scope = {k: job[k] for k in SCOPE}
        investigation = None
        if "question" in request:
            from .intelligence_investigation import open_investigation
            investigation = resources.enter_context(open_investigation(
                self.database, evidence_scope, event, self.authority, evidence_cut, request["question"],
                immutable=self.checkpoint))
            if kind:
                investigation.turn_kind = kind
                investigation.continuity = [brief(other, include_opinion=i < 2)
                                           for i, other in reversed(list(enumerate(previous)))]
            products = investigation.products
        else:
            products = build_products(self.database, scope, request, event, authority=self.authority)
        if event.is_set():
            return
        native_cut = Cut(**evidence_scope, **{k: evidence_cut[k] for k in CUT_FIELDS},
                         data_revision=products["evidence"]["contexto"]["context"]["data_revision"])
        entities = (products["identity"],)
        if alternative := products["evidence"].get("alternativa_perfil"):
            entities += (alternative["items"][0]["value"]["identity"]["key"],)
        period_start = cut["period_start"] or cut["career_date"]
        if kind == "retrospective":
            original = previous[0]
            anchor = Cut(**original["context"]["cut"])
            context = EditionContext(anchor, period_start, cut["career_date"], entities,
                                     mode="retrospective", decision_date=cut["career_date"],
                                     known_at=cut["imported_at"], outcome=native_cut,
                                     cut_evidence=f"edition:{original['id']}:{original['product_sha256']}")
            investigation.decision = original.get("coach_decision")
        else:
            # Live Evolution witnesses are local to each reader. Prior prose is
            # conversation context; all factual references are issued anew here.
            context = EditionContext(native_cut, period_start, cut["career_date"], entities)
        edition = {"context_version": CONTEXT_VERSION, "context": context.record()}
        with self.lock:
            if event.is_set():
                return
            job.update(edition)
            self.save(job)
        if investigation is not None:
            prior, status = [], "local_history" if previous else "disabled"
        else:
            prior, status = self._prior({**job, "identity": products["identity"]}, scope, event)
        # The M2 reader has re-opened the older snapshot and matched its proof.
        # Only its observed baseline belongs in the factual packet, never the opinion.
        grounded = [n for n in prior if n.get("baseline_source") and n.get("identity") == products["identity"]]
        if grounded:
            products["facts"]["memoria_verificada"] = {
                "fonte": "Atlas • perfil anterior revalidado no snapshot de origem",
                "dados": [{k: n[k] for k in ("scope", "metric", "baseline", "baseline_source")} for n in grounded]}
            products["evidence"]["memoria_verificada"] = {
                "tool": "player_dossier", "facts": ["memoria_verificada"],
                "observations": [{k: n[k] for k in ("scope", "identity", "references")} for n in grounded]}
        result = None
        try:
            result = execute(self.database, evidence_scope, request, products, prior, event, executable=self.executable,
                             port=self.port, timeout=self.timeout,
                             **({"investigation": investigation} if investigation is not None else {}))
        except EngineError as exc:
            # Never expose CLI logs, reasoning, tool events or malformed responses.
            if investigation is not None and exc.diagnostic:
                with self.lock:
                    job["contract_error"] = exc.diagnostic
            if self.checkpoint and exc.raw and investigation is None:
                audit = self.root / job["id"]
                (audit / "rejected.jsonl").write_bytes(exc.raw)
                write(audit / "audit.json", encode({**products, "prior": prior, "telemetry": exc.telemetry}))
            if exc.rejected and not event.is_set():
                failed = {**job, **products, "request": request, "prior": prior,
                          "result": {**exc.telemetry, **exc.rejected}}
                metadata = dict(status="failed", error=str(exc), finished_at=now(), memory_status=status,
                                qualification="rejected", has_candidate=True, product_sha256=digest(failed))
                with self.lock:
                    if not event.is_set():
                        self._store(failed | metadata)
                        job.update(metadata)
                        self.save(job)
                return
            raise
        finally:
            if investigation is not None:
                with self.lock:
                    job["investigation_stats"] = investigation.stats()
                    if event.is_set() or result is None:
                        job["consultations"] = investigation.trace
                    if event.is_set():
                        self.save(job)
        if event.is_set():
            return
        if cut != self._cut(job, event) or (kind == "retrospective" and
                                           evidence_cut != self._cut(evidence_scope, event)):
            raise ValueError("source_changed")
        if kind == "retrospective":
            result["retrospective"] = {"original": investigation.continuity[0],
                                      "decision": investigation.decision}
        product = {**job, **products, "request": request, "prior": prior, "result": result}
        metadata = dict(status="completed", finished_at=now(), memory_status=status,
                        identity=products["identity"], product_sha256=digest(product))
        product.update(metadata)
        with self.lock:
            if not event.is_set():
                if kind:
                    self._conversation(job)
                self._store(product)
                job.update(metadata)
                self.save(job)

    def _store(self, product):
        folder = self.root / product["id"]
        name = "candidate" if product.get("has_candidate") else "dossier"
        write(folder / (name + ".json"), encode(product))
        write(folder / (name + ".md"), markdown(product))

    def _sources(self, job, event):
        """Prefer reviewed editions. Experimental hypotheses require an explicit same-cut opt-in."""
        collective = job["agent"] in ("director", "commission")
        chosen = {}
        history = self.catalog(job["career_id"])["jobs"]
        history.sort(key=lambda j: (j["qualification"] == "approved", j.get("import_sequence", -1),
                                    j["created_at"]), reverse=True)
        for other in history:
            if other.get("turn_kind"):
                continue
            trial = (collective and job.get("include_experimental") and other["qualification"] == "experimental"
                     and other["snapshot_id"] == job["snapshot_id"] and other["agent"] != job["agent"])
            if (other["status"] != "completed" or (not trial and other["qualification"] != "approved")
                    or other["club"] != job["club"] or other["agent"] in chosen
                    or other["season_index"] != job["season_index"]
                    or (other["import_sequence"], other["snapshot_id"]) > (job["import_sequence"], job["snapshot_id"])
                    or other["career_date"] > job["career_date"]):
                continue
            if collective:
                # Other specialists must describe the current season and roster.
                if other["agent"] != job["agent"] and other["snapshot_id"] != job["snapshot_id"]:
                    continue
            elif other["agent"] != job["agent"] or other["identity"] != job["identity"]:
                continue
            elif "comparison_id" in other or "comparison_id" in job:
                # Legacy comparisons cannot prove the second player's temporal identity.
                if (not other.get("context") or not job.get("context")
                        or other["context"]["entities"] != job["context"]["entities"]):
                    continue
            try:
                if self._cut(other, event)["source_hash"] == other["source_hash"]:
                    chosen[other["agent"]] = self.detail(other["id"], other["career_id"])
            except (ValueError, KeyError, OSError):
                LOG.warning("skipping unavailable edition %s", other["id"])
        return list(chosen.values())

    def _memory(self, directory, scope, player):
        binary, store = self.memory
        return DepartmentMemory(binary, store, directory, isolated_env(directory), scope, player)

    def _prior(self, job, scope, event):
        sources = self._sources(job, event)
        status = "disabled"
        notes = []
        # The artifact is the approved product, not a second memory database.
        entries = [DepartmentMemory.entry(s) for s in sources if s["snapshot_id"] == job["snapshot_id"]]
        if self.memory:
            try:
                with TemporaryDirectory() as tmp:
                    memory = self._memory(Path(tmp), scope, job.get("player_id"))
                    history = memory.history([s for s in sources if s["qualification"] == "approved"])
                    if job.get("player_id"):
                        catalog = SportsTools(self.database, self.workspace, job["career_id"], job["snapshot_id"],
                                              player=job["player_id"], immutable=self.checkpoint, assessment=True)
                        notes = [n for n in memory.recall(catalog, same_club_season=True)
                                 if n["scope"]["snapshot_id"] != job["snapshot_id"]]
                    entries = list({e["id"]: e for e in [*entries, *history]}.values())
                    status = "recalled" if history or notes else "empty"
            except Exception:
                LOG.warning("ai-memory unavailable for %s", job["id"])
                status = "unavailable"
        for entry in entries:
            sections = entry.pop("sections")
            entry["review"] = entry["review"]["note"][:240] if entry["review"] else None
            entry["extracts"] = [s["text"][:260] for s in (
                (sections[1], *sections[-2:]) if len(sections) >= 3 else sections)]
            notes.append(entry)
        return notes, status

    def review(self, key, career_id, decision, reviewer, note):
        if decision not in ("approved", "rejected") or not all(
                isinstance(x, str) and x.strip() and len(x) <= n for x, n in ((reviewer, 100), (note, 1500))):
            raise ValueError("invalid_review")
        with self.lock:
            job = self._job(key, career_id)
            if job["status"] != "completed" or job["review"]:
                raise ValueError("not_reviewable")
            product = self.detail(key, career_id, include_markdown=False)
            product.pop("coach_decision", None)
            review = dict(decision=decision, reviewer=reviewer.strip(), note=note.strip(), created_at=now())
            product.update(qualification=decision, review=review)
            self._store(product)
            job.update(qualification=decision, review=review)
            self.save(job)
        if decision == "approved" and self.memory:
            try:
                with TemporaryDirectory() as tmp:
                    memory = self._memory(Path(tmp), {k: job[k] for k in SCOPE}, job.get("player_id"))
                    memory.publish(product)
                status = "recorded"
            except Exception:
                LOG.warning("could not record approved dossier %s", key)
                status = "write_failed"
            with self.lock:
                job.update(memory_status=status)
                self.save(job)
        return job.copy()

    def confirm_decision(self, key, career_id, text):
        if not isinstance(text, str) or not 3 <= len(text.strip()) <= 1200 or "\x00" in text:
            raise ValueError("invalid_decision")
        with self.lock:
            edition = self.detail(key, career_id, include_markdown=False)
            if (edition["status"] != "completed" or edition["qualification"] == "rejected"
                    or edition.get("turn_kind") not in ("question", "observation", "preference")
                    or edition.get("coach_decision")):
                raise ValueError("decision_not_confirmable")
            job = self._job(key, career_id)
            updated = job | {"coach_decision": {"text": text.strip(), "confirmed_at": now()}}
            self.save(updated)
            job.update(updated)
            return job.copy()


def configured(database):
    from .paths import current_workspace_id, workspace_data_dir
    from scripts.atlas_sports_knowledge import ReadOnlyAuthority

    def setting(name, default=None):
        return os.environ.get("ATLAS_INTELLIGENCE_" + name, default)

    workspace = current_workspace_id()
    root = workspace_data_dir() / "intelligence"
    tools = Path(__file__).resolve().parents[1] / ".tools" / "windows"
    binary = Path(setting("MEMORY_BINARY", tools / "ai-memory-3.7.4" / "ai-memory.exe"))
    store = Path(setting("MEMORY_STORE", root / "ai-memory"))
    memory = None
    if binary.is_file():
        store.mkdir(parents=True, exist_ok=True)
        memory = binary, store
    authority = None
    if getattr(getattr(database, "generation", None), "format", None) == "H":
        authority = ReadOnlyAuthority(database.registry.directory)
    models = tuple(m.strip() for m in setting("MODELS", ",".join(DEFAULT_MODELS)).split(",") if m.strip())
    service = Department(database.path, workspace, root / "editions", authority=authority, memory=memory,
                         executable=Path(setting("OPENCODE", tools / "opencode-2.4.6" / "opencode.exe")),
                         port=int(setting("PORT", 11434)), timeout=int(setting("TIMEOUT", DEFAULT_TIMEOUT)), models=models)
    if setting("WORKSPACE", workspace) != workspace:
        service.disabled = "O workspace configurado diverge do workspace atual."
    return service
