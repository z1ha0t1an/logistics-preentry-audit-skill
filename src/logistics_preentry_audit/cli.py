from __future__ import annotations

import argparse
import json

from .audit_flow import run_audit
from .message_template import build_completion_message


def main() -> None:
    parser = argparse.ArgumentParser(description="Audit a logistics pre-entry PDF against Excel and customs dossier PDF.")
    parser.add_argument("preentry_file", help="Path to a single pre-entry PDF.")
    parser.add_argument("--excel", help="Path to the customs detail Excel.")
    parser.add_argument("--customs-dir", help="Directory containing customs dossier PDFs.")
    parser.add_argument("--materials-root", help="Root directory containing reference materials.")
    parser.add_argument("--audit-root", dest="materials_root_legacy", help=argparse.SUPPRESS)
    parser.add_argument("--pretty", action="store_true", help="Pretty-print JSON output.")
    parser.add_argument("--message-only", action="store_true", help="Print only the completion message template output.")
    args = parser.parse_args()
    result = run_audit(
        args.preentry_file,
        excel_path=args.excel,
        customs_dir=args.customs_dir,
        materials_root=args.materials_root or args.materials_root_legacy,
    )
    if args.message_only:
        print(result.get("completion_message") or build_completion_message(result))
    else:
        print(json.dumps(result, ensure_ascii=False, indent=2 if args.pretty else None))
