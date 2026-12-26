"""Bounded, isolated subprocesses shared by Atlas Intelligence and the pilot."""
from concurrent.futures import CancelledError
from contextlib import contextmanager
import json
import os
from pathlib import Path
import signal
import subprocess
import time


def local_config(agent, system, model, *, port=11434, steps=3, output=2200):
    """Start denied. The caller grants specific MCP actions only when necessary."""
    return {
        "permissions": [{"action": "*", "resource": "*", "effect": "deny"}],
        "lsp": False, "autoupdate": False, "share": "disabled",
        "agents": {agent: {"mode": "primary", "system": system, "steps": steps}},
        "providers": {"local": {
            "name": "Atlas local Ollama", "package": "@opencode/ai/providers/openai-compatible",
            "settings": {"baseURL": f"http://127.0.0.1:{port}/v1", "apiKey": "local-ollama"},
            "models": {"sports": {"name": model, "modelID": model,
                                  "capabilities": {"tools": True, "input": ["text"], "output": ["text"]},
                                  "limit": {"context": 16384, "output": output}}},
        }},
    }


def json_object(text):
    def strict_object(pairs):
        result = dict(pairs)
        if len(result) != len(pairs):
            raise ValueError("duplicate field")
        return result

    def invalid_constant(_):
        raise ValueError("non-finite number")

    result = json.loads(text, object_pairs_hook=strict_object, parse_constant=invalid_constant)
    if not isinstance(result, dict):
        raise ValueError("expected JSON object")
    return result


def isolated_env(directory: Path) -> dict[str, str]:
    home = directory / "home"
    home.mkdir()
    env = {key: os.environ[key] for key in ("SYSTEMROOT", "WINDIR") if key in os.environ}
    env.update({key: str(home) for key in ("HOME", "USERPROFILE", "APPDATA", "LOCALAPPDATA", "TEMP", "TMP", "TMPDIR")})
    for kind in ("DATA", "CONFIG", "CACHE", "STATE"):
        env[f"XDG_{kind}_HOME"] = str(home / kind.lower())
    env.update(PATH=os.defpath, OPENCODE_DISABLE_MODELS_FETCH="true", NO_COLOR="1")
    return env


@contextmanager
def _process_tree(process):
    if os.name != "nt":
        try:
            yield
        finally:
            try:
                os.killpg(process.pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
        return

    # Assign the process to a Job whose handle kills descendants on close.
    import ctypes as ct
    from ctypes import wintypes as win

    class BasicLimits(ct.Structure):
        _fields_ = [("process_time", ct.c_longlong), ("job_time", ct.c_longlong),
                    ("flags", win.DWORD), ("min_working_set", ct.c_size_t),
                    ("max_working_set", ct.c_size_t), ("active_processes", win.DWORD),
                    ("affinity", ct.c_size_t), ("priority", win.DWORD), ("scheduling", win.DWORD)]

    class ExtendedLimits(ct.Structure):
        _fields_ = [("basic", BasicLimits), ("io", ct.c_ulonglong * 6), ("memory", ct.c_size_t * 4)]

    kernel = ct.WinDLL("kernel32", use_last_error=True)
    signatures = {
        "CreateJobObjectW": ([ct.c_void_p, win.LPCWSTR], win.HANDLE),
        "SetInformationJobObject": ([win.HANDLE, ct.c_int, ct.c_void_p, win.DWORD], win.BOOL),
        "OpenProcess": ([win.DWORD, win.BOOL, win.DWORD], win.HANDLE),
        "AssignProcessToJobObject": ([win.HANDLE, win.HANDLE], win.BOOL),
        "CloseHandle": ([win.HANDLE], win.BOOL),
    }
    for name, (args, result) in signatures.items():
        function = getattr(kernel, name)
        function.argtypes, function.restype = args, result
    job = kernel.CreateJobObjectW(None, None)
    if not job:
        raise ct.WinError(ct.get_last_error())
    try:
        limits = ExtendedLimits()
        limits.basic.flags = 0x2000  # JOB_OBJECT_LIMIT_KILL_ON_JOB_CLOSE
        handle = kernel.OpenProcess(0x0101, False, process.pid)  # SET_QUOTA | TERMINATE
        if not handle:
            raise ct.WinError(ct.get_last_error())
        try:
            if not (kernel.SetInformationJobObject(job, 9, ct.byref(limits), ct.sizeof(limits))
                    and kernel.AssignProcessToJobObject(job, handle)):
                raise ct.WinError(ct.get_last_error())
        finally:
            kernel.CloseHandle(handle)
        yield
    finally:
        kernel.CloseHandle(job)


class OutputLimit(Exception):
    pass


def run_process(argv, directory, env, timeout, *, payload=b"", limit=1024 * 1024, cancelled=None, on_poll=None):
    """Capture raw output without buffering unbounded pipes or logging child content."""
    with (directory / "stdin").open("w+b") as stdin, (directory / "stdout").open("w+b") as stdout, (
        directory / "stderr"
    ).open("w+b") as stderr:
        stdin.write(payload)
        stdin.seek(0)
        options = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {"start_new_session": True}
        if cancelled is not None and cancelled.is_set():
            raise CancelledError()
        process = subprocess.Popen(argv, cwd=directory, env=env, stdin=stdin, stdout=stdout, stderr=stderr, **options)
        deadline = time.monotonic() + timeout
        try:
            with _process_tree(process):
                while True:
                    if cancelled is not None and cancelled.is_set():
                        raise CancelledError()
                    if any(os.fstat(stream.fileno()).st_size > limit for stream in (stdout, stderr)):
                        raise OutputLimit()
                    if process.poll() is not None:
                        break
                    remaining = deadline - time.monotonic()
                    if remaining <= 0:
                        raise subprocess.TimeoutExpired(argv[:1], timeout)
                    if on_poll is not None:
                        on_poll(directory)
                    time.sleep(min(0.05, remaining))
        finally:
            if process.poll() is None:
                process.kill()
            process.wait()
        captured = []
        for stream in (stdout, stderr):
            stream.seek(0)
            data = stream.read(limit + 1)
            if len(data) > limit:
                raise OutputLimit()
            captured.append(data)
        return subprocess.CompletedProcess(argv[:1], process.returncode, *captured)
