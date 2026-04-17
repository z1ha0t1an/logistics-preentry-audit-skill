---
name: logistics-preentry-audit
description: Audit a logistics pre-entry PDF against the customs-detail Excel and the matching customs dossier PDF, then produce a concise Chinese audit conclusion. Use this skill whenever an uploaded PDF looks like a logistics pre-entry sheet, customs pre-entry sheet, or similar shipping / declaration draft and the user wants to verify it against long-lived reference materials such as 报关明细, 报关资料, IV NO mappings, or customs dossier PDFs.
---

# Logistics Pre-entry Audit

Audit one uploaded pre-entry PDF and return either:

- a fixed Chinese chat reply template (`--message-only`)
- or structured JSON for debugging (`--pretty`)

## Inputs

- One uploaded pre-entry PDF for the current run
- Reference materials stored under `<project-root>/materials` by default

Reference materials include:

- customs-detail Excel workbooks
- customs dossier PDFs named like `{IV NO}报关资料&申报要素.pdf`

Do not treat uploaded pre-entry PDFs as part of the materials directory.

## Recommended Command

Preferred launcher:

```bash
logistics-preentry-audit <uploaded-preentry.pdf> --message-only
```

Forced project-local Python environment:

```bash
PYTHONPATH=src /Users/tzh/Projects/logistics-preentry-audit/.venv/bin/python -m logistics_preentry_audit <uploaded-preentry.pdf> --message-only
```

Do not use bare `python3 -m logistics_preentry_audit ...`, because it may resolve to the system interpreter instead of the project `.venv` and trigger missing-dependency errors.

## Materials Root

- Default: `<project-root>/materials`
- Override with `--materials-root <dir>`
- Or set `LOGISTICS_PREENTRY_MATERIALS_ROOT`

The tool recursively searches that root for:

- the customs-detail Excel
- the matching customs dossier PDF

## Workflow

1. Confirm the input is a single uploaded pre-entry PDF.
2. Extract order numbers from the filename and PDF text.
3. Resolve `订单号 -> IV NO` from the customs-detail Excel.
4. Locate the matching customs dossier PDF.
5. Compare core fields and line items.
6. Return the fixed Chinese result template for chat usage.

## Response Rules

- For chat replies, send the `--message-only` output as-is.
- Do not rewrite the template into conversational prose.
- Do not append filler such as “如果你要，我也可以…”.
- If files cannot be resolved, name the missing artifact explicitly.
- If the PDF has no text layer, say OCR is currently unsupported.

## Current Scope

- Text-layer PDFs only
- No OCR
- No batch mode
- Current line-item comparison covers name, quantity, unit price, and amount
