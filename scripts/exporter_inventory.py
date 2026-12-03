"""Read-only inventory of distributed/installed Lua exporters; never executes Lua."""
from __future__ import annotations

import argparse
import csv
import hashlib
import json
from pathlib import Path
import re


EXPORTERS = {
    "autoCapture": ("FC26_AutoCapture_v1.1.1.lua", "VERSION"),
    "snapshot": ("FC26_Snapshot_v1.1.0.lua", "EXPORTER_VERSION"),
    "matchStats": ("FC26_MatchStatsExport_v1.1.0.lua", "VERSION"),
}


def _constant(source: str, name: str) -> str | None:
    match = re.search(r"^local\s+" + re.escape(name) + r"\s*=\s*['\"]([^'\"]+)['\"]", source, re.M)
    return match[1] if match else None


def _metadata(source: str, constant: str) -> dict:
    header = re.match(r"-- FC26 \S+ v(\S+)", source.lstrip("\ufeff"))
    version = _constant(source, constant)
    return {"runtimeVersion": version, "headerVersion": header[1] if header else None,
            "metadataConsistent": bool(version and header and version == header[1])}


def _script(path: Path, constant: str, *, embedded: bool = False) -> dict:
    if not path.is_file():
        return {"path": str(path.resolve()), "exists": False, "metadataConsistent": False}
    raw = path.read_bytes()
    source = raw.decode("utf-8-sig")
    result = {"path": str(path.resolve()), "exists": True, "bytes": len(raw),
              "sha256": hashlib.sha256(raw).hexdigest(), **_metadata(source, constant)}
    if embedded:
        result["embedded"] = {}
        for key, block, declared, version_key in (
            ("snapshot", "EMBEDDED_EXPORTER_SOURCE", "EMBEDDED_EXPORTER_VERSION", "EXPORTER_VERSION"),
            ("matchStats", "MATCH_STATS_EXPORTER_SOURCE", "EMBEDDED_MATCH_STATS_VERSION", "VERSION"),
        ):
            match = re.search(r"local\s+" + re.escape(block) + r"\s*=\s*\[(=*)\[(.*?)\]\1\]", source, re.S)
            info = _metadata(match[2].lstrip("\r\n"), version_key) if match else _metadata("", version_key)
            info["declaredVersion"] = _constant(source, declared)
            info["metadataConsistent"] = bool(info["metadataConsistent"] and
                                               info["runtimeVersion"] == info["declaredVersion"])
            result["embedded"][key] = info
        result["metadataConsistent"] &= all(info["metadataConsistent"] for info in result["embedded"].values())
    return result


def inventory(repository: Path, installed_directory: Path | None = None,
              monitor_log: Path | None = None) -> dict:
    """Compare bytes and declarations, keeping historical logs apart from activation."""
    if installed_directory is not None and not installed_directory.is_dir():
        raise ValueError("Installed directory does not exist")
    result = {"schemaVersion": "atlas-exporter-inventory-v1", "exporters": {},
              "runtime": {"validation": "not_validated", "lastMonitorStart": None,
                          "logReplacementCharacters": 0}}
    for key, (name, constant) in EXPORTERS.items():
        source = _script(repository / "exporter" / name, constant, embedded=key == "autoCapture")
        entry = {"filename": name, "source": source, "installed": None, "installedBytesMatch": None}
        if installed_directory is not None:
            installed = _script(installed_directory / name, constant, embedded=key == "autoCapture")
            entry["installed"] = installed
            entry["installedBytesMatch"] = bool(source["exists"] and installed["exists"] and
                                                source["sha256"] == installed["sha256"])
        result["exporters"][key] = entry
    if monitor_log is not None:
        # Some historical logs mix UTF-8 and legacy game strings. Replacement is
        # explicit evidence of undecodable text, never a claim of clean input.
        with monitor_log.open(encoding="utf-8-sig", errors="replace", newline="") as stream:
            for row in csv.DictReader(stream):
                for value in row.values():
                    values = value if isinstance(value, list) else [value]
                    result["runtime"]["logReplacementCharacters"] += sum(
                        str(item or "").count("\ufffd") for item in values)
                if row.get("event") != "monitor_started":
                    continue
                versions = dict(re.findall(r"(?:^|;)\s*(version|embedded_exporter|embedded_matchstats)=([^;]+)",
                                           row.get("details") or ""))
                result["runtime"]["lastMonitorStart"] = {"timestamp": row.get("real_timestamp"),
                                                            "versions": versions,
                                                            "scope": "historical_log_only"}
    result["sourceMetadataConsistent"] = all(e["source"]["metadataConsistent"] for e in result["exporters"].values())
    return result


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--installed-directory", type=Path)
    parser.add_argument("--monitor-log", type=Path)
    parser.add_argument("--check", action="store_true", help="Exit 1 for missing/different installed bytes or inconsistent source metadata")
    args = parser.parse_args()
    try:
        result = inventory(Path(__file__).resolve().parents[1], args.installed_directory, args.monitor_log)
    except (OSError, ValueError) as exc:
        parser.error(str(exc))
    print(json.dumps(result, indent=2, ensure_ascii=False))
    good = result["sourceMetadataConsistent"] and all(e["installedBytesMatch"] is not False
                                                     for e in result["exporters"].values())
    return 1 if args.check and not good else 0


if __name__ == "__main__":
    raise SystemExit(main())
