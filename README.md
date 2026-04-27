# Logistics Pre-entry Audit

This repository is now a small service-oriented project with two clear entrypoints:

- a Python audit core for one-off file processing
- a standalone Feishu listener service for 7x24 group-file intake

The Feishu service receives group file messages, stores only long-lived customs dossiers, routes pre-entry PDFs through extractor-specific parsing, runs the audit, and replies with Feishu cards.

## Runtime Modes

### 1. Single-file audit

Use this when you want to debug one pre-entry PDF locally:

```bash
logistics-preentry-audit "/path/to/uploaded-preentry.pdf" --message-only
```

### 2. Feishu listener service

Use this for the long-running production workflow:

```bash
npm run service:feishu
```

That service:

- listens to one configured Feishu group
- downloads inbound file messages to `build/inbound/`
- stores only files whose names contain `报关资料&申报要素`
- ignores appendix pages and unrelated files
- routes `BAZUS...pdf` and `JYC...报关 xxC.pdf` through different pre-entry extractors
- replies with Feishu cards

## What It Checks

- `订单号 -> IV NO` resolution when the pre-entry uses BAZUS order-number routing
- direct `IV NO / 合同号` resolution when the pre-entry uses the BAIYUE naming pattern
- core totals: IV NO, carton count, gross weight, net weight, total quantity, total amount
- party fields: consignee and shipper / seller
- line items: product name, quantity, unit price, amount

Current limitations:

- text-layer PDFs only
- no OCR
- tailored to the current BAZUS and BAIYUE pre-entry formats in this repo

## Configuration

The service reads its runtime configuration from `.env` at the repository root.

Start from [.env.example](./.env.example):

```bash
cp .env.example .env
```

Required values:

- `FEISHU_APP_ID`
- `FEISHU_APP_SECRET`
- `FEISHU_CHAT_IDS`

Common defaults are already provided for:

- `FEISHU_PROCESS_INBOUND=true`
- `FEISHU_MATCH_TYPE=file`
- `FEISHU_SAVE_DIR=build/inbound`
- `FEISHU_MATERIALS_ROOT=materials`

Command-line flags still work, but `.env` is the primary configuration surface.

`FEISHU_CHAT_IDS` is a comma-separated allowlist. The service listens to all listed groups and always replies using the current message's own `chat_id` / `message_id`, so replies do not cross between groups.

## Reference Materials Directory

The cross-machine rule is simple:

```text
<project-root>/materials
```

That directory stores only the long-lived comparison objects:

- customs-detail Excel files
- customs dossier PDFs

Do **not** store uploaded pre-entry PDFs there. The service treats pre-entry PDFs as transient inbound files and archives them under `build/archive/preentry/`.

The CLI and wrapper both default to `<project-root>/materials` when `--materials-root` is omitted.

## Quick Start

Use a local working copy for development, service runtime, or Windows packaging.

### macOS / Linux

```bash
git clone https://github.com/z1ha0t1an/logistics-preentry-audit-skill.git
cd logistics-preentry-audit-skill
sh scripts/bootstrap-local.sh
npm install
```

### Windows PowerShell

```powershell
git clone https://github.com/z1ha0t1an/logistics-preentry-audit-skill.git
cd logistics-preentry-audit-skill
powershell -ExecutionPolicy Bypass -File .\scripts\bootstrap-windows.ps1
npm install
```

Both bootstrap scripts:

- create a project-local `.venv`
- install Python dependencies into that `.venv`
- install or expose the `logistics-preentry-audit` CLI

## CLI Usage

### Standard chat-style output

```bash
logistics-preentry-audit "/path/to/uploaded-preentry.pdf" --message-only
```

### Structured JSON / debugging output

```bash
logistics-preentry-audit "/path/to/uploaded-preentry.pdf" --pretty
```

### Explicit reference-materials directory

```bash
logistics-preentry-audit "/path/to/uploaded-preentry.pdf" \
  --materials-root "/path/to/logistics-preentry-audit/materials" \
  --message-only
```

## Example Output

```text
【物流预录单核对结果】
结论：通过
处理建议：可继续后续流程

核对摘要：
- 订单号：BAZUS001172517
- IV NO / 合同号：JYC2026-4-17-27-13
- 箱数：3
- 毛重/净重：37.5 / 34.5
- 总数量/总金额：6 / 111.78
- 收货人/发货人：一致
- 商品明细：共1条

商品明细：
- 明细1（宠物垫）：一致；数量 6，单价 18.63，金额 111.78

差异项：
- 无
```

## Extractor Routing

Pre-entry parsing is intentionally split by source format:

- `preentry_bazus_v1`
  for `BAZUS...pdf` files, using the existing pypdf-based extractor
- `preentry_baiyue_v1`
  for `JYC...报关 xxC.pdf` files, using a dedicated `pdftotext`-based extractor
- `customs_dossier_v1`
  for files whose names contain `报关资料&申报要素`

This routing is extractor-driven. There is no global text-extraction fallback shared across all pre-entry formats.

## Skill Packaging

This repository root is the canonical public skill package.

Standard skill-facing files live at:

- [SKILL.md](./SKILL.md)
- [agents/openai.yaml](./agents/openai.yaml)

The legacy compatibility copy under `.codex/skills/logistics-preentry-audit/` is still present for older local setups, but the repository root is the preferred public install target.

## Repository Layout

```text
.
├── SKILL.md
├── agents/openai.yaml
├── README.md
├── package.json
├── pyproject.toml
├── .env.example
├── bin/
├── scripts/
├── src/logistics_preentry_audit/
└── tests/
```

## Development

Run tests from the project root:

```bash
PYTHONPATH=src .venv/bin/python3 -m unittest tests.test_audit
```

Run the wrapper directly:

```bash
node bin/logistics-preentry-audit.mjs "/path/to/uploaded-preentry.pdf" --message-only
```

Run the Feishu listener service:

```bash
npm run service:feishu
```

## Stable local environment

This project is intended to run from the project-local `.venv`, not the system Python.

Recommended one-time setup:

```bash
cd /Users/tzh/Projects/logistics-preentry-audit
sh scripts/bootstrap-local.sh
```

After that, use either of these stable entry points:

```bash
logistics-preentry-audit "/path/to/uploaded-preentry.pdf" --message-only
```

or

```bash
/Users/tzh/Projects/logistics-preentry-audit/.venv/bin/python -m logistics_preentry_audit "/path/to/uploaded-preentry.pdf" --message-only
```

The launcher now treats a healthy project-local `.venv` as read-only at runtime. On normal runs it only performs a fast import check, then executes the audit immediately without reinstalling dependencies. If `.venv` is missing the audit package or required dependencies such as `pypdf` and `openpyxl`, it repairs the local environment and then runs the audit from that same `.venv`. If the local `pip` inside `.venv` is itself broken, the launcher rebuilds `.venv` and retries automatically.

Avoid running the audit with bare `python3 -m logistics_preentry_audit ...`, because that may hit the system interpreter instead of the project environment and cause missing-dependency errors.

## Publishing Notes

The repository intentionally excludes local business fixtures and secrets from version control:

- `.env`
- `materials/`
- `sample file/`

That keeps the public repo reusable while requiring each machine to supply its own reference materials under `<project-root>/materials`.
