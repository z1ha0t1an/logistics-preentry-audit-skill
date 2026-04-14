#!/usr/bin/env node

import { spawnSync } from 'node:child_process';
import { existsSync } from 'node:fs';
import path from 'node:path';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const projectRoot = path.resolve(__dirname, '..');
const localVenvPython = process.platform === 'win32'
  ? path.join(projectRoot, '.venv', 'Scripts', 'python.exe')
  : path.join(projectRoot, '.venv', 'bin', 'python3');

const pythonCommand = process.env.LOGISTICS_PREENTRY_AUDIT_PYTHON || (existsSync(localVenvPython) ? localVenvPython : 'python3');
const args = ['-m', 'logistics_preentry_audit', ...process.argv.slice(2)];
const env = {
  ...process.env,
  PYTHONPATH: process.env.PYTHONPATH
    ? `${path.join(projectRoot, 'src')}${path.delimiter}${process.env.PYTHONPATH}`
    : path.join(projectRoot, 'src'),
};

if (!env.LOGISTICS_PREENTRY_MATERIALS_ROOT) {
  env.LOGISTICS_PREENTRY_MATERIALS_ROOT = path.join(projectRoot, 'materials');
}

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
