# Logistics Pre-entry Audit

Audit an uploaded logistics pre-entry PDF against two long-lived reference sources:

- the customs-detail Excel workbook
- the matching customs dossier PDF (`{IV NO}报关资料&申报要素.pdf`)

The project ships as:

- a Python audit core
- a cross-platform npm CLI wrapper: `logistics-preentry-audit`
- a standard skill package at the repository root for Codex/OpenClaw-style skill loaders

The result template is intentionally concise and group-chat friendly, with Chinese output designed for operational replies in Feishu and similar tools.

## What It Checks

- `订单号 -> IV NO` resolution from the customs-detail Excel
- core totals: IV NO, carton count, gross weight, net weight, total quantity, total amount
- party fields: consignee and shipper / seller
- line items: product name, quantity, unit price, amount

Current limitations:

- text-layer PDFs only
- no OCR
- single pre-entry file per run
- tailored to the current Excel / dossier patterns in this repo

## Reference Materials Directory

The cross-machine rule is simple:

```text
<project-root>/materials
```

That directory stores only the long-lived comparison objects:

- customs-detail Excel files
- customs dossier PDFs

Do **not** store uploaded pre-entry PDFs there. The pre-entry PDF is the transient input for each run.

The CLI and wrapper both default to `<project-root>/materials` when `--materials-root` is omitted.

## Quick Start

### Install from GitHub with npm

If you do not want to clone the repository manually, install directly from GitHub:

```bash
npm install -g github:z1ha0t1an/logistics-preentry-audit-skill
logistics-preentry-audit install
```

That command:

- installs the CLI package
- creates a package-local `.venv`
- installs Python dependencies into that `.venv`
- links or copies the repository-root skill into `~/.codex/skills/` and `~/.openclaw/skills/`
- creates a user-level CLI launcher

You still need a Python runtime available on the machine because the audit core is implemented in Python, but you no longer need to clone the repository manually just to register the skill.

The installer only fetches `setuptools` / `wheel` when the local `.venv` does not already have them.

### Clone-based install

Use this when you want a local working copy for development or customization.

### macOS / Linux

```bash
git clone https://github.com/z1ha0t1an/logistics-preentry-audit-skill.git
cd logistics-preentry-audit-skill
sh scripts/bootstrap-local.sh
```

### Windows PowerShell

```powershell
git clone https://github.com/z1ha0t1an/logistics-preentry-audit-skill.git
cd logistics-preentry-audit-skill
powershell -ExecutionPolicy Bypass -File .\scripts\bootstrap-windows.ps1
```

Both bootstrap scripts:

- create a project-local `.venv`
- install Python dependencies into that `.venv`
- install or expose the `logistics-preentry-audit` CLI
- link the repository root into `~/.codex/skills/` and `~/.openclaw/skills/`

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

The repository intentionally excludes local business fixtures from version control:

- `materials/`
- `sample file/`

That keeps the public repo reusable while requiring each machine to supply its own reference materials under `<project-root>/materials`.
