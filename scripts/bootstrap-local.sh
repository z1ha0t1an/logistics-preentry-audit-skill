#!/usr/bin/env bash
set -euo pipefail

ROOT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
BIN_DIR="${HOME}/.local/bin"
CODEX_SKILL_LINK="${HOME}/.codex/skills/logistics-preentry-audit"
OPENCLAW_SKILL_LINK="${HOME}/.openclaw/skills/logistics-preentry-audit"
LAUNCHER_PATH="${BIN_DIR}/logistics-preentry-audit"

command -v node >/dev/null 2>&1 || {
  echo "node is required but was not found on PATH." >&2
  exit 1
}

command -v python3 >/dev/null 2>&1 || {
  echo "python3 is required but was not found on PATH." >&2
  exit 1
}

rm -rf "${ROOT_DIR}/.venv"
python3 -m venv "${ROOT_DIR}/.venv"
"${ROOT_DIR}/.venv/bin/python3" -m ensurepip --upgrade
"${ROOT_DIR}/.venv/bin/python3" -m pip install --upgrade pip setuptools wheel
"${ROOT_DIR}/.venv/bin/python3" -m pip install --no-build-isolation .
"${ROOT_DIR}/.venv/bin/python3" -c 'import setuptools, wheel, openpyxl, pypdf, logistics_preentry_audit'

mkdir -p "$BIN_DIR" "${HOME}/.codex/skills" "${HOME}/.openclaw/skills"
ln -sfn "$ROOT_DIR" "$CODEX_SKILL_LINK"
ln -sfn "$ROOT_DIR" "$OPENCLAW_SKILL_LINK"

cat > "$LAUNCHER_PATH" <<EOF
#!/usr/bin/env bash
set -euo pipefail
node "${ROOT_DIR}/bin/logistics-preentry-audit.mjs" "\$@"
EOF
chmod +x "$LAUNCHER_PATH"

echo "Local bootstrap complete."
echo "CLI:"
echo "  logistics-preentry-audit <uploaded-preentry.pdf> --materials-root \"${ROOT_DIR}/materials\" --message-only"
echo "Python environment:"
echo "  ${ROOT_DIR}/.venv"
echo "Skill links:"
echo "  Codex: $CODEX_SKILL_LINK"
echo "  OpenClaw: $OPENCLAW_SKILL_LINK"
echo "Reference materials directory:"
echo "  ${ROOT_DIR}/materials"
