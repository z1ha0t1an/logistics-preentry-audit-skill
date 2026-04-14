$ErrorActionPreference = "Stop"

$RootDir = Split-Path -Parent $PSScriptRoot
$BinDir = Join-Path $env:USERPROFILE ".local\bin"
$CodexSkillLink = Join-Path $env:USERPROFILE ".codex\skills\logistics-preentry-audit"
$OpenClawSkillLink = Join-Path $env:USERPROFILE ".openclaw\skills\logistics-preentry-audit"
$LauncherPath = Join-Path $BinDir "logistics-preentry-audit.cmd"
$PythonExe = Join-Path $RootDir ".venv\Scripts\python.exe"

if (-not (Get-Command node -ErrorAction SilentlyContinue)) {
  throw "node is required but was not found on PATH."
}

if (-not (Get-Command py -ErrorAction SilentlyContinue) -and -not (Get-Command python -ErrorAction SilentlyContinue)) {
  throw "Python is required but was not found on PATH."
}

if (Get-Command py -ErrorAction SilentlyContinue) {
  py -m venv (Join-Path $RootDir ".venv")
} else {
  python -m venv (Join-Path $RootDir ".venv")
}

& $PythonExe -m pip install --upgrade pip setuptools wheel
& $PythonExe -m pip install --no-build-isolation .

New-Item -ItemType Directory -Force $BinDir | Out-Null
New-Item -ItemType Directory -Force (Split-Path -Parent $CodexSkillLink) | Out-Null
New-Item -ItemType Directory -Force (Split-Path -Parent $OpenClawSkillLink) | Out-Null

$linkTargets = @(
  @{ Link = $CodexSkillLink; Target = $RootDir },
  @{ Link = $OpenClawSkillLink; Target = $RootDir }
)

foreach ($entry in $linkTargets) {
  if (Test-Path $entry.Link) {
    Remove-Item $entry.Link -Recurse -Force
  }
  try {
    New-Item -ItemType SymbolicLink -Path $entry.Link -Target $entry.Target | Out-Null
  } catch {
    Copy-Item -Recurse -Force $entry.Target $entry.Link
  }
}

@"
@echo off
node "$RootDir\bin\logistics-preentry-audit.mjs" %*
"@ | Set-Content -Path $LauncherPath -Encoding ASCII

Write-Host "Windows bootstrap complete."
Write-Host "CLI: logistics-preentry-audit <uploaded-preentry.pdf> --message-only"
Write-Host "Python environment: $RootDir\.venv"
Write-Host "Reference materials directory: $RootDir\materials"
