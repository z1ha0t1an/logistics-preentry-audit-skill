from __future__ import annotations

import argparse
import json
import os
from pathlib import Path

from .compare import compare_records
from .excel_resolver import ExcelResolver
from .message_template import build_completion_message
from .models import Failure, to_dict
from .parsers import extract_order_numbers, parse_customs_pdf, parse_preentry
from .pdf_text import PdfTextError, extract_text


MATERIALS_ROOT_ENV = "LOGISTICS_PREENTRY_MATERIALS_ROOT"
LEGACY_AUDIT_ROOT_ENV = "LOGISTICS_PREENTRY_AUDIT_ROOT"


class PathResolutionError(RuntimeError):
    def __init__(self, reason_code: str, message: str) -> None:
        super().__init__(message)
        self.reason_code = reason_code


def resolve_materials_root(materials_root: str | None) -> Path | None:
    configured = (
        materials_root
        or os.environ.get(MATERIALS_ROOT_ENV)
        or os.environ.get(LEGACY_AUDIT_ROOT_ENV)
    )
    if not configured:
        return None
    return Path(configured).expanduser()


def _ensure_exists(path: Path, reason_code: str, label: str) -> Path:
    if not path.exists():
        raise PathResolutionError(reason_code, f"{label} not found: {path}")
    return path


def resolve_preentry_path(preentry_file: str) -> Path:
    input_path = Path(preentry_file).expanduser()
    if input_path.exists():
        return input_path
    raise PathResolutionError("input_file_not_found", f"Pre-entry PDF not found: {input_path}")


def resolve_excel_path(excel_path: str | None, materials_root: Path | None, preentry_path: Path) -> Path:
    if excel_path:
        return _ensure_exists(Path(excel_path).expanduser(), "excel_file_not_found", "Customs-detail Excel")
    if materials_root is not None:
        matches = sorted(
            path for path in materials_root.rglob("*.xlsx") if path.is_file() and not path.name.startswith("~$")
        )
        preferred = [path for path in matches if "报关明细" in path.name]
        candidates = preferred or matches
        if not candidates:
            raise PathResolutionError("excel_file_not_found", f"No Excel file found under materials root: {materials_root}")
        if len(candidates) > 1:
            raise PathResolutionError(
                "multiple_excel_candidates",
                f"Multiple Excel files matched under materials root {materials_root}: {[str(path) for path in candidates]}",
            )
        return candidates[0]

    parent = preentry_path.parent.parent
    inferred_excel = parent / "4-17 ship  宝通达" / "锦语澄-报关明细-4.10(1).xlsx"
    return inferred_excel


def resolve_customs_search_root(customs_dir: str | None, materials_root: Path | None, preentry_path: Path) -> Path:
    if customs_dir:
        return _ensure_exists(Path(customs_dir).expanduser(), "customs_dir_not_found", "Customs dossier directory")
    if materials_root is not None:
        return _ensure_exists(materials_root, "materials_root_not_found", "Materials root")

    parent = preentry_path.parent.parent
    return parent / "4-17 ship  宝通达"


def infer_defaults(
    preentry_path: Path,
    excel_path: str | None,
    customs_dir: str | None,
    materials_root: Path | None,
) -> tuple[Path, Path]:
    resolved_excel = resolve_excel_path(excel_path, materials_root, preentry_path)
    resolved_customs_root = resolve_customs_search_root(customs_dir, materials_root, preentry_path)
    return resolved_excel, resolved_customs_root


def resolve_customs_pdf(iv_no: str, customs_search_root: Path) -> Path:
    target_name = f"{iv_no}报关资料&申报要素.pdf"
    direct_match = customs_search_root / target_name
    if direct_match.exists():
        return direct_match

    matches = sorted(path for path in customs_search_root.rglob(target_name) if path.is_file())
    if not matches:
        raise PathResolutionError(
            "resolved_iv_no_missing_pdf",
            f"Could not find customs dossier PDF under {customs_search_root}: {target_name}",
        )
    if len(matches) > 1:
        raise PathResolutionError(
            "multiple_customs_pdf_candidates",
            f"Multiple customs dossier PDFs matched {target_name} under {customs_search_root}: {[str(path) for path in matches]}",
        )
    return matches[0]


def run_audit(
    preentry_file: str,
    excel_path: str | None = None,
    customs_dir: str | None = None,
    materials_root: str | None = None,
) -> dict:
    failures: list[Failure] = []
    resolved_materials_root = resolve_materials_root(materials_root)
    resolution_trace: list[str] = []

    try:
        preentry_path = resolve_preentry_path(preentry_file)
        excel_path_resolved, customs_dir_resolved = infer_defaults(
            preentry_path,
            excel_path,
            customs_dir,
            resolved_materials_root,
        )
    except PathResolutionError as exc:
        failures.append(Failure(reason_code=exc.reason_code, human_message=str(exc)))
        return {
            "input_file": preentry_file,
            "failures": [to_dict(failure) for failure in failures],
            "summary": {"status": "error", "failure_codes": [failure.reason_code for failure in failures]},
        }

    resolution_trace.append(f"input={preentry_path}")
    if resolved_materials_root is not None:
        resolution_trace.append(f"materials_root={resolved_materials_root}")
    resolution_trace.append(f"excel={excel_path_resolved}")
    resolution_trace.append(f"customs_search_root={customs_dir_resolved}")

    try:
        preentry_text = extract_text(preentry_path)
    except PdfTextError as exc:
        failures.append(Failure(reason_code="input_pdf_no_text_layer", human_message=str(exc)))
        return {
            "input_file": str(preentry_path),
            "failures": [to_dict(failure) for failure in failures],
            "summary": {"status": "error", "failure_codes": [failure.reason_code for failure in failures]},
        }

    order_numbers = extract_order_numbers(preentry_path, preentry_text)
    if not order_numbers:
        failures.append(Failure(reason_code="order_number_not_extracted", human_message="Could not extract any order number from file name or PDF text."))
        return {
            "input_file": str(preentry_path),
            "failures": [to_dict(failure) for failure in failures],
            "summary": {"status": "error", "failure_codes": [failure.reason_code for failure in failures]},
        }
    resolution_trace.append(f"orders={order_numbers}")

    resolver = ExcelResolver(excel_path_resolved)
    matches = resolver.resolve_orders(order_numbers)
    if not matches:
        failures.append(Failure(reason_code="order_number_extracted_but_excel_no_match", human_message="No matching order rows were found in the Excel resolver."))
        return {
            "input_file": str(preentry_path),
            "resolution_trace": resolution_trace,
            "failures": [to_dict(failure) for failure in failures],
            "summary": {"status": "error", "failure_codes": [failure.reason_code for failure in failures]},
        }
    resolution_trace.append(f"excel_matches={[match.order_number for match in matches]}")

    iv_candidates = {match.iv_no for match in matches}
    if len(iv_candidates) != 1:
        failures.append(Failure(reason_code="multiple_excel_rows_multiple_iv_no", human_message=f"Excel resolved to multiple IV NO values: {sorted(iv_candidates)}"))
        return {
            "input_file": str(preentry_path),
            "resolution_trace": resolution_trace,
            "failures": [to_dict(failure) for failure in failures],
            "summary": {"status": "error", "failure_codes": [failure.reason_code for failure in failures]},
        }
    resolved_iv_no = next(iter(iv_candidates))
    resolution_trace.append(f"resolved_iv_no={resolved_iv_no}")
    matches = resolver.resolve_iv_group(resolved_iv_no)
    resolution_trace.append(f"iv_group_orders={[match.order_number for match in matches]}")

    try:
        customs_path = resolve_customs_pdf(resolved_iv_no, customs_dir_resolved)
    except PathResolutionError as exc:
        failures.append(Failure(reason_code=exc.reason_code, human_message=str(exc)))
        return {
            "input_file": str(preentry_path),
            "resolution_trace": resolution_trace,
            "failures": [to_dict(failure) for failure in failures],
            "summary": {"status": "error", "failure_codes": [failure.reason_code for failure in failures]},
        }
    resolution_trace.append(f"customs_pdf={customs_path}")

    excel_record = resolver.build_record(matches)
    preentry_record = parse_preentry(preentry_text, preentry_path, order_numbers)
    try:
        customs_text = extract_text(customs_path)
    except PdfTextError as exc:
        failures.append(Failure(reason_code="customs_pdf_parse_failed", human_message=str(exc)))
        return {
            "input_file": str(preentry_path),
            "resolution_trace": resolution_trace,
            "failures": [to_dict(failure) for failure in failures],
            "summary": {"status": "error", "failure_codes": [failure.reason_code for failure in failures]},
        }
    customs_record = parse_customs_pdf(customs_text, customs_path)

    result = to_dict(compare_records(str(preentry_path), preentry_record, excel_record, customs_record, failures, resolution_trace))
    result["completion_message"] = build_completion_message(result)
    return result



def main() -> None:
    parser = argparse.ArgumentParser(description="Audit a logistics pre-entry PDF against Excel and customs dossier PDF.")
    parser.add_argument("preentry_file", help="Path to a single pre-entry PDF.")
    parser.add_argument("--excel", help="Path to the customs detail Excel.")
    parser.add_argument("--customs-dir", help="Directory containing customs dossier PDFs.")
    parser.add_argument(
        "--materials-root",
        help=f"Root directory containing reference materials. Falls back to ${MATERIALS_ROOT_ENV} when omitted.",
    )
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


if __name__ == "__main__":
    main()
