"""Explicit, scoped ai-memory page I/O for longitudinal hypotheses."""
from contextlib import closing
import json
import os
from pathlib import Path
from shutil import which
from threading import Event

from scripts.atlas_sports_mcp import SportsTools, ToolError, open_read

from .intelligence_process import run_process
from .player_analyst_claims import UnsupportedClaim, observed_metric, render_claim
from .player_identity import player_identities


class MemoryFailure(Exception):
    pass


class PlayerMemory:
    def __init__(self, binary, store, directory, env, scope, player):
        self.scope, self.player = scope, player
        self.directory = directory / "memory-io"
        self.directory.mkdir()
        git = which("git.exe" if os.name == "nt" else "git")
        if not git:
            raise MemoryFailure()
        self.env = {**env, "PATH": os.pathsep.join((str(Path(git).resolve().parent), env["PATH"])),
                    "GIT_CONFIG_NOSYSTEM": "1", "GIT_TERMINAL_PROMPT": "0"}
        self.workspace = scope["workspace"]
        self.project = f'career-{scope["career_id"]}'
        store = Path(store).resolve(strict=True)
        if not store.is_dir():
            raise MemoryFailure()
        config = self.directory / "memory.toml"
        config.write_text('embedding_provider = "none"\n[dream]\nenabled = false\n', encoding="utf-8")
        binary = Path(binary).resolve(strict=True)
        if not binary.is_file() or (os.name == "nt" and binary.suffix.lower() != ".exe"):
            raise MemoryFailure()
        self.command = [str(binary), "serve", "--transport", "stdio", "--no-watcher",
                        "--data-dir", str(store), "--config", str(config), "--workspace", self.workspace,
                        "--project", self.project]

    def _path(self, snapshot_id):
        return f'players/{self.player}/grounded/{snapshot_id}.md'

    def _pages(self, operations):
        messages = [{"id": 1, "method": "initialize", "params": {
            "protocolVersion": "2025-11-25", "capabilities": {}, "clientInfo": {"name": "atlas", "version": "1"}}},
            {"method": "notifications/initialized"}]
        paths = {}
        for number, (action, snapshot_id, extra) in enumerate(operations, 2):
            path = self._path(snapshot_id)
            paths[number] = path
            messages.append({"id": number, "method": "tools/call", "params": {
                "name": f"memory_{action}_page", "arguments": {
                    "workspace": self.workspace, "project": self.project, "path": path, **extra}}})
        payload = b"".join(json.dumps({"jsonrpc": "2.0", **message}).encode() + b"\n" for message in messages)
        process = run_process(self.command, self.directory, self.env, 10, payload=payload)
        if process.returncode:
            raise MemoryFailure()
        replies = {message["id"]: message for line in process.stdout.splitlines() if line.strip()
                   if "id" in (message := json.loads(line))}
        if replies.get(1, {}).get("result", {}).get("serverInfo") != {"name": "ai-memory", "version": "3.7.4"}:
            raise MemoryFailure()
        for number, path in paths.items():
            response = replies.get(number, {})
            if response.get("error") == {
                "code": -32602,
                "message": f"page {path} not found in resolved scope {self.workspace}/{self.project}",
            }:
                yield None
                continue
            result = response.get("result", {})
            if result.get("isError") is not False:
                raise MemoryFailure()
            page = json.loads(result["content"][0]["text"])
            if page.get("path") != path or page.get("truncated"):
                raise MemoryFailure()
            yield page

    def recall(self, catalog, *, same_club_season=False):
        with closing(open_read(catalog.database, Event(), immutable=catalog.immutable)) as conn:
            cut = catalog._scope(conn, self.scope)
            identity = player_identities(conn, cut, [self.player]).get(self.player)
            if not identity:
                return []
            candidates = conn.execute("""SELECT id, season_index FROM snapshots
                WHERE career_id=? AND (import_sequence,id)<=(?,?)
                AND (NOT ? OR (managed_team_ea_id=? AND season_index=?))
                ORDER BY import_sequence DESC,id DESC LIMIT 12""",
                (cut["career_id"], cut["import_sequence"], cut["id"], same_club_season,
                 cut["managed_team_ea_id"], cut["season_index"])).fetchall()
        cuts = [(sid, season) for sid, season in candidates if identity.includes(sid)][:6]
        if not cuts:
            return []
        pages = self._pages([("read", sid, {"max_chars": 4000}) for sid, _ in cuts])
        notes = []
        # Use a local, read-only replay of the original cut to check references and identity.
        for (sid, season), page in zip(cuts, pages, strict=True):
            if page is None:
                continue
            note = json.loads(page["body"])
            source = {**self.scope, "snapshot_id": sid, "season_index": season}
            if not isinstance(note, dict) or note.get("scope") != source or note.get("identity") != identity.key:
                continue
            history = SportsTools(catalog.database, self.workspace, cut["career_id"], sid, player=self.player,
                                  assessment=catalog.assessment, immutable=catalog.immutable)
            try:
                dossier = history.call("player_dossier", {**source, "player_id": self.player}, Event())
                evidence = {row["item_id"]: row for row in dossier["items"]}
                insight = render_claim(note.get("proposal"), evidence)
            except (ToolError, UnsupportedClaim):
                continue
            refs = [evidence[key]["evidence_refs"][0] for key in insight["evidence_ids"]]
            if insight["kind"] == "hypothesis" and refs == note.get("references"):
                metric = note["proposal"]["metric"]
                baseline = evidence[insight["evidence_ids"][0]]
                notes.append({"kind": "hypothesis", "scope": source, "identity": identity.key,
                              "text": insight["text"], "references": refs, "metric": metric,
                              "baseline": observed_metric(baseline, metric)[1],
                              "baseline_source": baseline["metric_id"]})
        return notes[:3]

    def record(self, hypothesis, rows):
        evidence = {row["item_id"]: row for row in rows}
        note = {"proposal": hypothesis, "scope": self.scope,
                "identity": evidence["profile"]["temporal_identity"]["key"],
                "references": [evidence[key]["evidence_refs"][0] for key in hypothesis["evidence_ids"]]}
        page, = self._pages([("write", self.scope["snapshot_id"], {
            "body": json.dumps(note, ensure_ascii=False), "create_only": True})])
        return bool(page and page.get("checkpoint"))


class DepartmentMemory(PlayerMemory):
    """Approved editorial history. Use the same scoped ai-memory transport as M2."""

    def _path(self, key):
        if isinstance(key, int):
            return super()._path(key)
        season, snapshot, agent, job_id = key
        return f"intelligence/{season}/{snapshot}/{agent}/{job_id}.md"

    @staticmethod
    def key(job):
        return job["season_index"], job["snapshot_id"], job["agent"], job["id"]

    @staticmethod
    def entry(job):
        keys = ("id", "agent", "workspace", "career_id", "season_index", "snapshot_id",
                "career_date", "identity", "club", "model", "review", "qualification", "source_hash", "product_sha256")
        entry = {**{key: job[key] for key in keys}, "sections": job["result"]["sections"]}
        if "context" in job:
            entry.update(context_version=job["context_version"], context=job["context"])
        return entry

    def publish(self, job):
        if job["status"] != "completed" or job["review"]["decision"] != "approved":
            raise MemoryFailure()
        page, = self._pages([("write", self.key(job), {
            "body": json.dumps(self.entry(job), ensure_ascii=False), "create_only": True})])
        if not page or not page.get("checkpoint"):
            raise MemoryFailure()
        return page["checkpoint"]

    def history(self, jobs):
        if not jobs:
            return []
        pages = self._pages([("read", self.key(job), {"max_chars": 30000}) for job in jobs])
        # Only an exact match with the locally reviewed edition can inform a later briefing.
        return [self.entry(job) for job, page in zip(jobs, pages, strict=True)
                if page and json.loads(page["body"]) == self.entry(job)]
