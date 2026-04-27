from __future__ import annotations

import shutil
from pathlib import Path

from .audit_flow import default_materials_root, run_audit
from .extractors import (
    CUSTOMS_FILENAME_MARKER,
    DocumentExtractionError,
    looks_like_customs_dossier_filename,
    select_extractor,
)
from .models import to_dict


def _project_root() -> Path:
    return Path(__file__).resolve().parents[2]


def _default_archive_root() -> Path:
    return _project_root() / "build" / "archive"


def classify_inbound_file(file_path: str | Path) -> dict:
    path = Path(file_path)
    file_name = path.name
    if ("附加页" in file_name or "续页" in file_name) and not looks_like_customs_dossier_filename(path):
        return {
            "file_type": "unsupported",
            "action": "ignore",
            "reason": "filename contains appendix marker and is not a customs dossier",
        }
    if looks_like_customs_dossier_filename(path):
        return {
            "file_type": "customs_dossier_pdf",
            "action": "store_customs_dossier",
            "reason": f"filename contains {CUSTOMS_FILENAME_MARKER}",
        }

    try:
        selection = select_extractor(path)
    except DocumentExtractionError as exc:
        return {
            "file_type": "unsupported",
            "action": "ignore",
            "reason": str(exc),
        }

    return {
        "file_type": f"{selection.document_type}_pdf",
        "action": "store_customs_dossier" if selection.document_type == "customs_pdf" else "audit_preentry",
        "reason": selection.reason,
        "profile": selection.profile,
    }


def _store_customs_dossier(file_path: Path, materials_root: Path) -> dict:
    materials_dir = materials_root / "customs-dossiers"
    materials_dir.mkdir(parents=True, exist_ok=True)
    target_path = materials_dir / file_path.name
    shutil.copy2(file_path, target_path)
    record = None
    try:
        from .extractors import extract_document

        record, selection = extract_document(file_path, expected_type="customs_pdf")
    except DocumentExtractionError:
        selection = None
    iv_no = record.iv_no if record is not None else None
    profile = selection.profile if selection is not None else None
    reply_text = "\n".join(
        [
            "报关资料已收录",
            f"文件名：{file_path.name}",
            f"IV NO：{iv_no or '-'}",
            f"提取器：{profile or '未识别'}",
        ]
    )
    return {
        "action": "store_customs_dossier",
        "status": "stored",
        "file_name": file_path.name,
        "saved_path": str(target_path),
        "record": None if record is None else to_dict(record),
        "reply_text": reply_text,
    }


def _archive_preentry(file_path: Path) -> str:
    archive_dir = _default_archive_root() / "preentry"
    archive_dir.mkdir(parents=True, exist_ok=True)
    target_path = archive_dir / file_path.name
    shutil.copy2(file_path, target_path)
    return str(target_path)


def _build_audit_reply_text(audit_result: dict) -> str:
    completion_message = audit_result.get("completion_message")
    if completion_message:
        return completion_message

    failures = audit_result.get("failures", [])
    summary = audit_result.get("summary", {})
    primary_failure = failures[0]["human_message"] if failures else "未识别到具体失败原因"
    return "\n".join(
        [
            "【物流预录单核对结果】",
            f"结论：{summary.get('status', 'error')}",
            "处理建议：请人工复核",
            "",
            f"- 异常：{primary_failure}",
        ]
    )


def ingest_inbound_file(file_path: str | Path, materials_root: str | None = None) -> dict:
    path = Path(file_path).expanduser()
    materials = Path(materials_root).expanduser() if materials_root else default_materials_root()
    classification = classify_inbound_file(path)

    if classification["action"] == "ignore":
        return {
            "action": "ignore",
            "status": "ignored",
            "classification": classification,
        }

    if classification["action"] == "store_customs_dossier":
        result = _store_customs_dossier(path, materials)
        result["classification"] = classification
        return result

    audit_result = run_audit(str(path), materials_root=str(materials))
    audit_result["classification"] = classification
    audit_result["action"] = "audit_preentry"
    audit_result["archived_path"] = _archive_preentry(path)
    audit_result["reply_text"] = _build_audit_reply_text(audit_result)
    return audit_result
