#!/usr/bin/env node

import { spawnSync } from 'node:child_process';
import { cpSync, existsSync, lstatSync, mkdirSync, rmSync, symlinkSync, unlinkSync, writeFileSync } from 'node:fs';
import os from 'node:os';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const projectRoot = path.resolve(__dirname, '..');
const localVenvPython = process.platform === 'win32'
  ? path.join(projectRoot, '.venv', 'Scripts', 'python.exe')
  : path.join(projectRoot, '.venv', 'bin', 'python3');
const argv = process.argv.slice(2);

if (argv[0] === 'install') {
  installSkill();
} else if (argv[0] === 'install-info') {
  printInstallInfo();
} else {
  runAudit(argv);
}

function runAudit(cliArgs) {
  const args = ['-m', 'logistics_preentry_audit', ...cliArgs];
  const env = {
    ...process.env,
    PYTHONPATH: process.env.PYTHONPATH
      ? `${path.join(projectRoot, 'src')}${path.delimiter}${process.env.PYTHONPATH}`
      : path.join(projectRoot, 'src'),
  };

  if (!env.LOGISTICS_PREENTRY_MATERIALS_ROOT) {
    env.LOGISTICS_PREENTRY_MATERIALS_ROOT = path.join(projectRoot, 'materials');
  }

  const pythonCommand = resolveAuditPython();
  const result = spawnSync(pythonCommand, args, {
    cwd: projectRoot,
    env,
    stdio: 'inherit',
  });

  if (result.error) {
    console.error(`Failed to launch ${pythonCommand}: ${result.error.message}`);
    process.exit(1);
  }

  process.exit(result.status ?? 1);
}

function installSkill() {
  const bootstrapPython = resolveBootstrapPython();
  const home = os.homedir();
  const codexSkillsDir = path.join(home, '.codex', 'skills');
  const openclawSkillsDir = path.join(home, '.openclaw', 'skills');
  const codexTarget = path.join(codexSkillsDir, 'logistics-preentry-audit');
  const openclawTarget = path.join(openclawSkillsDir, 'logistics-preentry-audit');
  const binDir = path.join(home, '.local', 'bin');
  const launcherPath = process.platform === 'win32'
    ? path.join(binDir, 'logistics-preentry-audit.cmd')
    : path.join(binDir, 'logistics-preentry-audit');

  ensureLocalVenv(bootstrapPython);
  mkdirSync(codexSkillsDir, { recursive: true });
  mkdirSync(openclawSkillsDir, { recursive: true });
  mkdirSync(binDir, { recursive: true });

  linkOrCopy(projectRoot, codexTarget);
  linkOrCopy(projectRoot, openclawTarget);
  writeLauncher(launcherPath);

  console.log('Skill installation complete.');
  console.log(`Codex skill: ${codexTarget}`);
  console.log(`OpenClaw skill: ${openclawTarget}`);
  console.log(`CLI launcher: ${launcherPath}`);
  console.log(`Python environment: ${path.join(projectRoot, '.venv')}`);
  console.log(`Reference materials directory: ${path.join(projectRoot, 'materials')}`);
}

function printInstallInfo() {
  console.log(JSON.stringify({
    projectRoot,
    pythonCommand,
    materialsRoot: path.join(projectRoot, 'materials'),
    codexSkillName: 'logistics-preentry-audit',
    openclawSkillName: 'logistics-preentry-audit',
  }, null, 2));
}

function linkOrCopy(source, target) {
  if (existsSync(target)) {
    const stat = lstatSync(target);
    if (stat.isSymbolicLink()) {
      unlinkSync(target);
    } else {
      rmSync(target, { recursive: true, force: true });
    }
  }
  try {
    symlinkSync(source, target, process.platform === 'win32' ? 'junction' : 'dir');
  } catch {
    cpSync(source, target, { recursive: true });
  }
}

function writeLauncher(launcherPath) {
  if (process.platform === 'win32') {
    writeFileSync(
      launcherPath,
      `@echo off\r\nnode "${path.join(projectRoot, 'bin', 'logistics-preentry-audit.mjs')}" %*\r\n`,
      'ascii',
    );
    return;
  }

  writeFileSync(
    launcherPath,
    `#!/usr/bin/env bash\nset -euo pipefail\nnode "${path.join(projectRoot, 'bin', 'logistics-preentry-audit.mjs')}" "$@"\n`,
    'utf8',
  );
  spawnSync('chmod', ['+x', launcherPath], { stdio: 'inherit' });
}

function resolveAuditPython() {
  if (process.env.LOGISTICS_PREENTRY_AUDIT_PYTHON) {
    return process.env.LOGISTICS_PREENTRY_AUDIT_PYTHON;
  }

  const bootstrapPython = resolveBootstrapPython();
  ensureAuditRuntime(bootstrapPython);
  return localVenvPython;
}

function resolveBootstrapPython() {
  if (process.env.LOGISTICS_PREENTRY_AUDIT_PYTHON) {
    return process.env.LOGISTICS_PREENTRY_AUDIT_PYTHON;
  }

  const pinnedCandidates = process.platform === 'win32'
    ? []
    : [
        '/opt/homebrew/opt/python@3.14/bin/python3.14',
        '/opt/homebrew/bin/python3.14',
      ];

  for (const candidate of pinnedCandidates) {
    const probe = spawnSync(candidate, ['--version'], { stdio: 'ignore' });
    if (!probe.error && probe.status === 0) {
      return candidate;
    }
  }

  const candidates = process.platform === 'win32'
    ? ['py', 'python']
    : ['python3', 'python'];

  for (const candidate of candidates) {
    const probe = spawnSync(candidate, ['--version'], { stdio: 'ignore' });
    if (!probe.error && probe.status === 0) {
      return candidate;
    }
  }

  console.error('Python was not found on PATH. Set LOGISTICS_PREENTRY_AUDIT_PYTHON if needed.');
  process.exit(1);
}

function ensureLocalVenv(bootstrapPython) {
  const venvDir = path.join(projectRoot, '.venv');
  if (!existsSync(localVenvPython)) {
    createLocalVenv(bootstrapPython, venvDir);
  }
}

function createLocalVenv(bootstrapPython, venvDir) {
  const createVenv = spawnSync(bootstrapPython, ['-m', 'venv', venvDir], {
    cwd: projectRoot,
    stdio: 'inherit',
  });
  if (createVenv.error || createVenv.status !== 0) {
    console.error(`Failed to create virtual environment with ${bootstrapPython}.`);
    process.exit(createVenv.status ?? 1);
  }
}

function rebuildLocalVenv(bootstrapPython) {
  const venvDir = path.join(projectRoot, '.venv');
  rmSync(venvDir, { recursive: true, force: true });
  createLocalVenv(bootstrapPython, venvDir);
}

function ensureAuditRuntime(bootstrapPython) {
  ensureLocalVenv(bootstrapPython);

  const runtimeCheck = spawnSync(
    localVenvPython,
    ['-c', 'import setuptools, wheel, openpyxl, pypdf, logistics_preentry_audit'],
    { cwd: projectRoot, stdio: 'ignore' },
  );

  if (!runtimeCheck.error && runtimeCheck.status === 0) {
    return;
  }

  let installBuildDeps = spawnSync(localVenvPython, ['-m', 'pip', '--version'], {
    cwd: projectRoot,
    stdio: 'ignore',
  });

  if (installBuildDeps.error || installBuildDeps.status !== 0) {
    installBuildDeps = spawnSync(localVenvPython, ['-m', 'ensurepip', '--upgrade'], {
      cwd: projectRoot,
      stdio: 'inherit',
    });
  }
  if (installBuildDeps.error || installBuildDeps.status !== 0) {
    rebuildLocalVenv(bootstrapPython);
    installBuildDeps = spawnSync(localVenvPython, ['-m', 'ensurepip', '--upgrade'], {
      cwd: projectRoot,
      stdio: 'inherit',
    });
  }
  if (installBuildDeps.error || installBuildDeps.status !== 0) {
    console.error('Failed to repair pip in the local virtual environment.');
    process.exit(installBuildDeps.status ?? 1);
  }

  installBuildDeps = spawnSync(localVenvPython, ['-m', 'pip', 'install', '--upgrade', 'pip', 'setuptools', 'wheel'], {
    cwd: projectRoot,
    stdio: 'inherit',
  });
  if (installBuildDeps.error || installBuildDeps.status !== 0) {
    rebuildLocalVenv(bootstrapPython);
    const retryBuildDeps = spawnSync(localVenvPython, ['-m', 'ensurepip', '--upgrade'], {
      cwd: projectRoot,
      stdio: 'inherit',
    });
    if (retryBuildDeps.error || retryBuildDeps.status !== 0) {
      console.error('Failed to rebuild the local virtual environment.');
      process.exit(retryBuildDeps.status ?? 1);
    }
    installBuildDeps = spawnSync(localVenvPython, ['-m', 'pip', 'install', '--upgrade', 'pip', 'setuptools', 'wheel'], {
      cwd: projectRoot,
      stdio: 'inherit',
    });
  }
  if (installBuildDeps.error || installBuildDeps.status !== 0) {
    console.error('Failed to install pip/setuptools/wheel in the local virtual environment.');
    process.exit(installBuildDeps.status ?? 1);
  }

  const installPkg = spawnSync(localVenvPython, ['-m', 'pip', 'install', '--no-build-isolation', '.'], {
    cwd: projectRoot,
    stdio: 'inherit',
  });
  if (installPkg.error || installPkg.status !== 0) {
    console.error('Failed to install the Python audit core into the local virtual environment.');
    process.exit(installPkg.status ?? 1);
  }

  const finalCheck = spawnSync(
    localVenvPython,
    ['-c', 'import setuptools, wheel, openpyxl, pypdf, logistics_preentry_audit'],
    { cwd: projectRoot, stdio: 'ignore' },
  );
  if (finalCheck.error || finalCheck.status !== 0) {
    console.error('Local virtual environment is still missing required audit dependencies after repair.');
    process.exit(finalCheck.status ?? 1);
  }
}
