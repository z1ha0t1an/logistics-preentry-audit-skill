from __future__ import annotations

import argparse
import json

from .intake import ingest_inbound_file


def main() -> None:
    parser = argparse.ArgumentParser(description="Classify and process one inbound logistics file.")
    parser.add_argument("input_file", help="Path to a downloaded inbound file.")
    parser.add_argument("--materials-root", help="Root directory containing long-lived materials.")
    parser.add_argument("--pretty", action="store_true", help="Pretty-print JSON output.")
    args = parser.parse_args()
    result = ingest_inbound_file(args.input_file, materials_root=args.materials_root)
    print(json.dumps(result, ensure_ascii=False, indent=2 if args.pretty else None))


if __name__ == "__main__":
    main()
