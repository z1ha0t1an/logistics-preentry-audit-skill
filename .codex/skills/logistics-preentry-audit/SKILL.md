---
name: logistics-preentry-audit
description: Audit a logistics pre-entry PDF against the customs-detail Excel and the matching customs dossier PDF, then produce a concise Chinese audit conclusion. Use when an agent receives a pre-entry PDF or similar attachment in a group chat, message thread, or shared folder and needs to verify whether the pre-entry sheet matches the customs-detail Excel and the corresponding customs dossier PDF. Trigger for requests about 预录单, 预录单核对, 报关资料核对, 报关明细比对, IV NO matching, or checking whether a specific logistics PDF can proceed.
---

# Logistics Pre-entry Audit

Audit one pre-entry PDF and return either a structured result or a group-friendly completion message.

## Workflow
- Confirm the input is a single uploaded pre-entry PDF. If multiple files are attached, pick the uploaded pre-entry PDF first and only continue when the target file is clear.
- Extract order numbers from file name and PDF text
- Resolve `订单号 -> IV NO` from the current Excel template
- Locate `{IV NO}报关资料&申报要素.pdf`
- Compare canonical fields and line items
- Prefer the message template for chat replies; use JSON when debugging, tracing, or explaining a mismatch in detail

## Default usage for chat replies
Run from the project root:

```bash
cd /Users/tzh/Projects/logistics-preentry-audit
PYTHONPATH=src python3 -m logistics_preentry_audit <preentry-pdf-path> --message-only
```

Use the printed Chinese message directly in the group unless the user explicitly asks for raw JSON or detailed trace output.

If the npm wrapper is installed locally, the equivalent command is:

```bash
logistics-preentry-audit <preentry-pdf-path> --message-only
```

## Materials root
- Prefer keeping reference materials under one root directory and passing it with `--materials-root`, or set `LOGISTICS_PREENTRY_MATERIALS_ROOT`.
- The root may contain nested subfolders; the tool will recursively find the customs-detail Excel and the matching customs dossier PDF.
- Do not treat the uploaded pre-entry PDF as part of the materials root. Pass the uploaded file path directly to the CLI each time.
- Cross-machine default materials root:
  `<project-root>/materials`
- Current machine example:
  `/Users/tzh/Projects/logistics-preentry-audit/materials`

Example:

```bash
cd /Users/tzh/Projects/logistics-preentry-audit
PYTHONPATH=src python3 -m logistics_preentry_audit <uploaded-preentry.pdf> --materials-root /path/to/audit-materials --message-only
```

## Detailed output
```bash
cd /Users/tzh/Projects/logistics-preentry-audit
PYTHONPATH=src python3 -m logistics_preentry_audit <preentry-pdf-path> --pretty
```

Optional overrides:
- `--materials-root <dir>` when reference materials are stored under one shared root directory
- `--excel <path>` when the customs-detail workbook is not at the default inferred path
- `--customs-dir <dir>` when the matching customs dossier PDFs are not in the default inferred directory

## Response rules
- For group-chat replies, use the `--message-only` output as the final reply text.
- Do not rewrite the message template into conversational prose.
- Do not append offers like “如果你要，我也可以…” unless the user explicitly asks for a longer explanation.
- If the audit fails because files cannot be resolved, say exactly which artifact is missing instead of guessing.
- If the PDF has no text layer, say the current tool cannot audit it and ask for a text-layer PDF or OCR result.

## Notes
- First version only supports text-layer PDFs
- No OCR
- No batch mode
- No alternate Excel templates
