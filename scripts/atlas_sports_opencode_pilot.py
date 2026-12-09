"""WSL-only real inference pilot with a confined OpenCode 2.0.31 ACP process."""
from __future__ import annotations

import argparse
from http.server import BaseHTTPRequestHandler
import json
import os
from pathlib import Path
from queue import Queue
import socketserver
import subprocess
import sys
import tempfile
from threading import Event, Thread
import time
from urllib.request import Request, ProxyHandler, build_opener


MODEL = "qwen3.5:9b"
NAMES = {"atlas_" + name for name in ("career_context", "data_coverage", "match_stats", "player_progress", "verify_evidence")}
MEMORY_KEYS = ("type", "claim", "recommendation", "status", "recommendation_execution", "scope",
               "source_revision", "evidence", "contradictory_evidence", "previous_hypothesis")
PROMPT = """Investigue para a comissão do Plymouth, em português. Use exclusivamente as ferramentas Atlas.
Escopo obrigatório: workspace sports-pilot, career_id 1, season_index 1. Compare snapshot_id
118 (hipótese inicial) com 119 (corte observado) para fixture_id 1723. Descubra o contexto
da carreira e verifique cobertura (limite pequeno, 3 itens). Investigue o resultado e métricas da
partida nos dois cortes. Busque uma evidência que contradiga a hipótese de que o resultado já era
conhecido em 118. Chame verify_evidence com a referência exata do resultado no corte 119.
Responda com até 180 palavras, citando IDs e corte. Declare limitações da cobertura, formule
uma recomendação prática e indique o que seria necessário para confirmá-la. Trate o resultado
da verificação como fato apenas se a ferramenta confirmar. Não use fatos de outros cortes.
Faça uma chamada por vez e aguarde o resultado antes de chamar a próxima ferramenta.
"""
EARLY = """No workspace sports-pilot, career_id 1, season_index 1, snapshot_id 118, consulte apenas
match_stats da fixture_id 1723, limit 1. Redija um cartão de hipótese esportiva anterior à confirmação.
Use um objeto JSON com claim (até 160 caracteres), recommendation (até 160 caracteres),
status 'open', e reference, o objeto completo evidence_refs retornado para o resultado ainda
indisponível. Descreva o conhecimento disponível neste corte. Não assuma placar ou que a
recomendação foi executada. Responda apenas com o objeto JSON, sem bloco Markdown.
"""


def memory_context(card):
    return ("\nConsidere também esta hipótese anterior, mediada pelo avaliador. "
            "Separe sua recomendação anterior de qualquer ação realmente executada. "
            + json.dumps({key: card[key] for key in MEMORY_KEYS}, ensure_ascii=False))


class Relay(BaseHTTPRequestHandler):
    def log_message(self, *_args):
        pass

    def do_POST(self):
        if self.path != "/v1/chat/completions" or not 0 < int(self.headers.get("Content-Length", 0)) < 2_000_000:
            self.send_error(403)
            return
        payload = json.loads(self.rfile.read(int(self.headers["Content-Length"])))
        tools = sorted(tool.get("function", {}).get("name", "") for tool in payload.get("tools", []))
        with self.server.guard:
            accepted = (payload.get("model") == MODEL and set(tools) <= NAMES and len(self.server.calls) < 16)
            call = {"model_requested": payload.get("model"), "tools_available": tools, "allowed": accepted}
            self.server.calls.append(call)
        if not accepted:
            self.send_error(403)
            return
        payload["max_tokens"] = min(900, payload.get("max_tokens") or 900)
        if payload.get("stream"):
            payload["stream_options"] = {"include_usage": True}
        started = time.monotonic()
        req = Request(self.server.endpoint, data=json.dumps(payload).encode(), headers={"Content-Type": "application/json"})
        try:
            with build_opener(ProxyHandler({})).open(req, timeout=180) as upstream:
                media_type = upstream.headers.get("Content-Type", "application/json")
                self.send_response(200)
                self.send_header("Content-Type", media_type)
                self.end_headers()
                for line in upstream:
                    frame = line.removeprefix(b"data: ").strip()
                    if frame.startswith(b"{"):
                        part = json.loads(frame)
                        if part.get("model"):
                            call["model_observed"] = part["model"]
                        if part.get("usage"):
                            call["usage"] = part["usage"]
                    self.wfile.write(line)
                    self.wfile.flush()
        except (OSError, ValueError) as exc:
            call["transport_error"] = type(exc).__name__
        finally:
            call["duration_s"] = round(time.monotonic() - started, 3)


def scoped_config(cut):
    return {
        "permissions": [{"action": "*", "resource": "*", "effect": "deny"},
                        {"action": "integration.use", "resource": "atlas", "effect": "allow"},
                        {"action": "atlas_*", "resource": "*", "effect": "allow"}],
        "lsp": False, "model": "local/sports", "autoupdate": False, "share": "disabled",
        "mcp": {"servers": {"atlas": {"type": "local", "codemode": False,
            "command": ["/usr/bin/python3", "-B", "/probe.py", "--tap", "-m", "scripts.atlas_sports_mcp", "--database",
                        "/source.sqlite3", "--workspace", "sports-pilot", "--career-id", "1",
                        "--through-snapshot", str(cut), "--immutable"]}}},
        "providers": {"local": {"name": "Atlas local", "package": "@opencode/ai/providers/openai-compatible",
            "settings": {"baseURL": "http://127.0.0.1:17873/v1", "apiKey": "local-relay"},
            "models": {"sports": {"name": MODEL, "modelID": MODEL,
                "capabilities": {"tools": True, "input": ["text"], "output": ["text"]},
                "limit": {"context": 32768, "output": 900}}}}},
    }


def tap():
    def record(data):
        with open("/lab/mcp.jsonl", "a", encoding="utf-8") as stream:
            stream.write(json.dumps(data) + "\n")

    record({"launched": True})
    with open("/lab/mcp.stderr", "wb") as errors, subprocess.Popen(
            [sys.executable, "-B", *sys.argv[2:]], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=errors) as child:
        def forward():
            try:
                for raw in sys.stdin.buffer:
                    message = json.loads(raw)
                    record({"request": message.get("method"), "id": message.get("id"), "parameters": message.get("params")})
                    child.stdin.write(raw)
                    child.stdin.flush()
            finally:
                child.stdin.close()

        Thread(target=forward, daemon=True).start()
        for raw in child.stdout:
            record({"response": json.loads(raw)})
            sys.stdout.buffer.write(raw)
            sys.stdout.buffer.flush()


def inner():
    interfaces = json.loads(subprocess.check_output(["/usr/sbin/ip", "-j", "link"]))
    assert [item["ifname"] for item in interfaces] == ["lo"]
    assert not subprocess.check_output(["/usr/sbin/ip", "route"]).strip()
    case = os.environ["ATLAS_PILOT_CASE"]
    cancel_probe = os.environ.get("ATLAS_PILOT_CANCEL") == "1"
    Path("opencode.json").write_text(json.dumps(scoped_config(118 if case == "early" else 119)), encoding="utf-8")
    prompt = EARLY if case == "early" else PROMPT
    if cancel_probe:
        prompt = "Descreva em português quinze hipóteses longas para avaliar a movimentação num time fictício."
    anchor = Path("/lab/anchor.json")
    if case != "early" and anchor.is_file():
        prompt += memory_context(json.loads(anchor.read_text(encoding="utf-8")))
    result = {"network": "loopback_only", "events": []}
    relay = subprocess.Popen(["/usr/bin/socat", "TCP-LISTEN:17873,bind=127.0.0.1,reuseaddr,fork", "UNIX-CONNECT:/relay/provider.sock"])
    try:
        with subprocess.Popen(["/opencode", "acp"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as proc:
            messages = Queue()

            def pump():
                try:
                    for line in proc.stdout:
                        messages.put(json.loads(line))
                finally:
                    messages.put(None)

            Thread(target=pump, daemon=True).start()

            def write(message):
                proc.stdin.write(json.dumps({"jsonrpc": "2.0", **message}) + "\n")
                proc.stdin.flush()

            def call(id_, method, params, timeout):
                write({"id": id_, "method": method, "params": params})
                deadline = time.monotonic() + timeout
                while True:
                    message = messages.get(timeout=max(0, deadline - time.monotonic()))
                    if message is None:
                        raise RuntimeError("ACP exited before replying")
                    if message.get("method") == "session/update":
                        update = message["params"].get("update", {})
                        if update.get("sessionUpdate", "").startswith(("agent_message", "tool_call")):
                            result["events"].append(update)
                        if (cancel_probe and id_ == 4 and update.get("sessionUpdate") == "agent_message_chunk"
                                and not result.get("cancel_requested_after_generation")):
                            result["cancel_requested_after_generation"] = True
                            write({"method": "session/cancel", "params": {"sessionId": params["sessionId"]}})
                    elif "method" in message and "id" in message:
                        write({"id": message["id"], "error": {"code": -32601, "message": "Client callback disabled"}})
                    elif message.get("id") == id_:
                        return message

            try:
                result["initialize"] = call(1, "initialize", {"protocolVersion": 1, "clientCapabilities": {}}, 15)
                session = call(2, "session/new", {"cwd": "/lab/project", "mcpServers": []}, 45)
                options = session["result"].get("configOptions", [])
                result["selected_model"] = next((item.get("currentValue") for item in options if item.get("category") == "model"), None)
                if result["selected_model"] != "local/sports":
                    raise ValueError("Unexpected selected ACP model")
                trace = Path("/lab/mcp.jsonl")
                until = time.monotonic() + 8
                while time.monotonic() < until:
                    if trace.exists() and '"tools"' in trace.read_text():
                        break
                    time.sleep(0.1)
                else:
                    raise RuntimeError("MCP catalog did not start")
                session_id = session["result"]["sessionId"]
                result["warmup"] = call(3, "session/prompt", {"sessionId": session_id,
                                       "prompt": [{"type": "text", "text": "Responda só PRONTO. Aguarde a investigação."}]}, 120)
                result["prompt"] = call(4, "session/prompt", {"sessionId": session_id,
                                        "prompt": [{"type": "text", "text": prompt}]}, 480)
            except (KeyError, ValueError, RuntimeError) as exc:
                result["error"] = str(exc)
            finally:
                proc.stdin.close()
                try:
                    result["exit"] = proc.wait(timeout=10)
                except subprocess.TimeoutExpired:
                    proc.kill()
                    result["exit"] = proc.wait()
    finally:
        relay.terminate()
        relay.wait()
    trace = Path("/lab/mcp.jsonl")
    if trace.exists():
        result["mcp"] = [json.loads(line) for line in trace.read_text().splitlines()]
    errors = Path("/lab/mcp.stderr")
    if errors.exists():
        result["mcp_stderr"] = errors.read_text()[-1500:]
    print(json.dumps(result))


def approved_anchor(path, source):
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    from scripts.atlas_sports_mcp import SportsTools

    if path.stat().st_size > 4000:
        raise ValueError("Memory card exceeds the pilot limit")
    card = json.loads(path.read_text(encoding="utf-8"))
    scope = {"workspace": "sports-pilot", "career_id": 1, "season_index": 1, "snapshot_id": 118}
    tools = SportsTools(source, "sports-pilot", 1, 118, immutable=True)
    observed = tools.call("match_stats", {**scope, "fixture_id": 1723, "limit": 1}, Event())
    if (card.get("scope") != observed["scope"] or card.get("source_revision") != observed["source_revision"]
            or card.get("evidence") != observed["items"][0]["evidence_refs"]):
        raise ValueError("Memory card is outside the authorized historical evidence")
    return {key: card[key] for key in MEMORY_KEYS}


def outer(args):
    from threading import Lock

    class RelayServer(socketserver.ThreadingMixIn, socketserver.UnixStreamServer):
        daemon_threads = True

    source = args.source.resolve(strict=True)
    repo = Path(__file__).resolve().parents[1]
    runtime = args.opencode.resolve(strict=True)
    version = subprocess.check_output([str(runtime), "--version"], text=True).strip()
    if not version.endswith("2.0.31"):
        raise ValueError("Pin the OpenCode version used by the preceding ACP experiment")
    with tempfile.TemporaryDirectory(prefix="atlas-sports-live-") as tmp:
        lab, relay_dir = Path(tmp) / "lab", Path(tmp) / "relay"
        (lab / "project").mkdir(parents=True)
        relay_dir.mkdir()
        if args.anchor:
            if args.case == "early":
                raise ValueError("The initial session starts with empty memory")
            card = approved_anchor(args.anchor, source)
            (lab / "anchor.json").write_text(json.dumps(card, ensure_ascii=False), encoding="utf-8")
        with RelayServer(str(relay_dir / "provider.sock"), Relay) as server:
            server.endpoint = f"http://{args.ollama_host}:11434/v1/chat/completions"
            server.calls, server.guard = [], Lock()
            listener = Thread(target=server.serve_forever, daemon=True)
            listener.start()
            command = ["bwrap", "--unshare-net", "--unshare-pid", "--die-with-parent", "--clearenv",
                       "--ro-bind", "/usr", "/usr", "--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib",
                       "--symlink", "usr/lib64", "/lib64", "--proc", "/proc", "--dev", "/dev", "--tmpfs", "/tmp",
                       "--ro-bind", str(runtime), "/opencode", "--ro-bind", __file__, "/probe.py",
                       "--ro-bind", str(repo / "atlas"), "/repo/atlas", "--ro-bind", str(repo / "scripts"), "/repo/scripts",
                       "--ro-bind", str(source), "/source.sqlite3", "--ro-bind", str(relay_dir), "/relay",
                       "--bind", str(lab), "/lab", "--chdir", "/lab/project"]
            for key, value in {"HOME": "/lab", "PATH": "/usr/bin:/bin", "LANG": "C.UTF-8", "PYTHONPATH": "/repo",
                               "XDG_CONFIG_HOME": "/lab/config", "XDG_CACHE_HOME": "/lab/cache",
                               "XDG_DATA_HOME": "/lab/data", "XDG_STATE_HOME": "/lab/state",
                               "ATLAS_PILOT_CASE": args.case,
                               "ATLAS_PILOT_CANCEL": "1" if args.cancel_probe else "0",
                               "OPENCODE_DISABLE_MODELS_FETCH": "1", "OPENCODE_DISABLE_AUTOUPDATE": "1"}.items():
                command += ["--setenv", key, value]
            before = (source.stat().st_size, source.stat().st_mtime_ns)
            started = time.monotonic()
            completed = subprocess.run([*command, "python3", "-B", "/probe.py", "--inner"],
                                       capture_output=True, text=True, timeout=590)
            server.shutdown()
            data = json.loads(completed.stdout) if completed.returncode == 0 else {"failure": completed.stderr[-1500:]}
            data.update({"version": version, "provider_calls": server.calls, "sandbox_exit": completed.returncode,
                         "elapsed_s": round(time.monotonic() - started, 2),
                         "source_metadata_preserved": before == (source.stat().st_size, source.stat().st_mtime_ns)})
            args.output.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    if sys.argv[1:] == ["--inner"]:
        inner()
    elif sys.argv[1:2] == ["--tap"]:
        tap()
    else:
        from ipaddress import IPv4Address
        parser = argparse.ArgumentParser(description=__doc__)
        parser.add_argument("--source", type=Path, required=True)
        parser.add_argument("--opencode", type=Path, required=True)
        parser.add_argument("--ollama-host", type=IPv4Address, required=True)
        parser.add_argument("--case", choices=("early", "paired"), default="paired")
        parser.add_argument("--anchor", type=Path)
        parser.add_argument("--cancel-probe", action="store_true")
        parser.add_argument("--output", type=Path, required=True)
        args = parser.parse_args()
        if not args.ollama_host.is_private or args.ollama_host.is_unspecified:
            parser.error("Use the private WSL host address of the installed Ollama")
        outer(args)
