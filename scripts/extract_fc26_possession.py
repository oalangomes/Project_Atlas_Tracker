"""Produce or verify an FC26 possession package without opening SQLite."""
from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from atlas.extraction_package import PackageError
from atlas.fc26_possession_extraction import extract_possession_package, verify_possession_package


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    extract = commands.add_parser("extract")
    extract.add_argument("source", type=Path)
    extract.add_argument("--output-root", required=True, type=Path)
    verify = commands.add_parser("verify")
    verify.add_argument("package", type=Path)
    args = parser.parse_args()
    try:
        package = extract_possession_package(args.source, args.output_root) if args.command == "extract" else args.package
        validated = verify_possession_package(package)
    except (OSError, PackageError) as exc:
        parser.error(str(exc))
    print(json.dumps({"path": str(package), "package_id": validated.manifest["package_id"],
                      "record_count": len(validated.records)}))


if __name__ == "__main__":
    main()
