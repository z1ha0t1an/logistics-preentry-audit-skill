#!/usr/bin/env node

import process from 'node:process';
import { createRequire } from 'node:module';
import fs from 'node:fs/promises';
import path from 'node:path';
import { spawn } from 'node:child_process';
import { fileURLToPath } from 'node:url';

const __filename = fileURLToPath(import.meta.url);
const __dirname = path.dirname(__filename);
const PROJECT_ROOT = path.resolve(__dirname, '..');
const DEFAULT_ENV_PATH = path.join(PROJECT_ROOT, '.env');
const DEFAULT_DEDUP_STORE_PATH = path.join(PROJECT_ROOT, 'build', 'runtime', 'processed-message-ids.json');
const DEFAULT_MESSAGE_DEDUP_TTL_MS = 12 * 60 * 60 * 1000;
const DEFAULT_MESSAGE_EXPIRY_MS = 30 * 60 * 1000;
const require = createRequire(import.meta.url);
const Lark = loadLarkSdk();

function loadLarkSdk() {
  const configuredPath = process.env.FEISHU_SDK_PACKAGE;
  if (configuredPath) {
    return require(configuredPath);
  }
  try {
    return require('@larksuiteoapi/node-sdk');
  } catch (error) {
    const detail = error instanceof Error ? error.message : String(error);
    throw new Error(
      `Cannot load @larksuiteoapi/node-sdk from project dependencies. ` +
        `Run "npm install" in the repository root before starting the Feishu service. ` +
        `Original error: ${detail}`,
    );
  }
}

function parseDotEnv(content) {
  const values = {};
  for (const rawLine of content.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith('#')) {
      continue;
    }
    const separatorIndex = line.indexOf('=');
    if (separatorIndex <= 0) {
      continue;
    }
    const key = line.slice(0, separatorIndex).trim();
    let value = line.slice(separatorIndex + 1).trim();
    if (
      (value.startsWith('"') && value.endsWith('"')) ||
      (value.startsWith("'") && value.endsWith("'"))
    ) {
      value = value.slice(1, -1);
    }
    values[key] = value;
  }
  return values;
}

async function loadEnvFile(envPath = DEFAULT_ENV_PATH) {
  try {
    const content = await fs.readFile(envPath, 'utf8');
    return parseDotEnv(content);
  } catch (error) {
    if (error && typeof error === 'object' && error.code === 'ENOENT') {
      return {};
    }
    throw error;
  }
}

function parseArgs(argv) {
  const result = {
    once: false,
    timeoutSec: undefined,
    loggerLevel: undefined,
    saveDir: undefined,
    processInbound: false,
    materialsRoot: undefined,
  };

  for (let index = 0; index < argv.length; index += 1) {
    const current = argv[index];
    if (current === '--help' || current === '-h') {
      result.help = true;
      continue;
    }
    if (current === '--once') {
      result.once = true;
      continue;
    }
    if (current === '--process-inbound') {
      result.processInbound = true;
      continue;
    }
    if (current === '--app-id') {
      result.appId = argv[index + 1];
      index += 1;
      continue;
    }
    if (current === '--app-secret') {
      result.appSecret = argv[index + 1];
      index += 1;
      continue;
    }
    if (current === '--chat-id') {
      result.chatId = argv[index + 1];
      index += 1;
      continue;
    }
    if (current === '--chat-ids') {
      result.chatIds = argv[index + 1];
      index += 1;
      continue;
    }
    if (current === '--match-type') {
      result.matchType = argv[index + 1];
      index += 1;
      continue;
    }
    if (current === '--verification-token') {
      result.verificationToken = argv[index + 1];
      index += 1;
      continue;
    }
    if (current === '--encrypt-key') {
      result.encryptKey = argv[index + 1];
      index += 1;
      continue;
    }
    if (current === '--timeout-sec') {
      result.timeoutSec = Number(argv[index + 1]);
      index += 1;
      continue;
    }
    if (current === '--logger-level') {
      result.loggerLevel = argv[index + 1];
      index += 1;
      continue;
    }
    if (current === '--save-dir') {
      result.saveDir = argv[index + 1];
      index += 1;
      continue;
    }
    if (current === '--materials-root') {
      result.materialsRoot = argv[index + 1];
      index += 1;
      continue;
    }
    if (current === '--python-command') {
      result.pythonCommand = argv[index + 1];
      index += 1;
      continue;
    }
    if (current === '--dedup-store') {
      result.dedupStore = argv[index + 1];
      index += 1;
      continue;
    }
    if (current === '--dedup-ttl-ms') {
      result.dedupTtlMs = Number(argv[index + 1]);
      index += 1;
      continue;
    }
    if (current === '--message-expiry-ms') {
      result.messageExpiryMs = Number(argv[index + 1]);
      index += 1;
      continue;
    }
    throw new Error(`Unknown argument: ${current}`);
  }

  return result;
}

function parseBoolean(value, fallback = false) {
  if (value == null || value === '') {
    return fallback;
  }
  const normalized = String(value).trim().toLowerCase();
  return ['1', 'true', 'yes', 'on'].includes(normalized);
}

function parseChatIds(value) {
  if (!value) {
    return [];
  }
  return String(value)
    .split(',')
    .map((item) => item.trim())
    .filter(Boolean);
}

function applyEnvDefaults(args, envValues) {
  const chatIds = parseChatIds(
    args.chatIds ||
      envValues.FEISHU_CHAT_IDS ||
      process.env.FEISHU_CHAT_IDS ||
      args.chatId ||
      envValues.FEISHU_CHAT_ID ||
      process.env.FEISHU_CHAT_ID,
  );
  return {
    ...args,
    appId: args.appId || envValues.FEISHU_APP_ID || process.env.FEISHU_APP_ID,
    appSecret: args.appSecret || envValues.FEISHU_APP_SECRET || process.env.FEISHU_APP_SECRET,
    chatIds,
    matchType: args.matchType || envValues.FEISHU_MATCH_TYPE || process.env.FEISHU_MATCH_TYPE,
    verificationToken:
      args.verificationToken ||
      envValues.FEISHU_VERIFICATION_TOKEN ||
      process.env.FEISHU_VERIFICATION_TOKEN,
    encryptKey: args.encryptKey || envValues.FEISHU_ENCRYPT_KEY || process.env.FEISHU_ENCRYPT_KEY,
    timeoutSec: Number(
      args.timeoutSec ??
        envValues.FEISHU_TIMEOUT_SEC ??
        process.env.FEISHU_TIMEOUT_SEC ??
        0,
    ),
    loggerLevel: args.loggerLevel || envValues.FEISHU_LOGGER_LEVEL || process.env.FEISHU_LOGGER_LEVEL || 'info',
    saveDir: args.saveDir || envValues.FEISHU_SAVE_DIR || process.env.FEISHU_SAVE_DIR || 'build/inbound',
    materialsRoot:
      args.materialsRoot ||
      envValues.FEISHU_MATERIALS_ROOT ||
      process.env.FEISHU_MATERIALS_ROOT ||
      'materials',
    pythonCommand:
      args.pythonCommand ||
      envValues.FEISHU_PYTHON_COMMAND ||
      process.env.FEISHU_PYTHON_COMMAND,
    dedupStore:
      args.dedupStore ||
      envValues.FEISHU_DEDUP_STORE ||
      process.env.FEISHU_DEDUP_STORE ||
      DEFAULT_DEDUP_STORE_PATH,
    dedupTtlMs: Number(
      args.dedupTtlMs ??
        envValues.FEISHU_DEDUP_TTL_MS ??
        process.env.FEISHU_DEDUP_TTL_MS ??
        DEFAULT_MESSAGE_DEDUP_TTL_MS,
    ),
    messageExpiryMs: Number(
      args.messageExpiryMs ??
        envValues.FEISHU_MESSAGE_EXPIRY_MS ??
        process.env.FEISHU_MESSAGE_EXPIRY_MS ??
        DEFAULT_MESSAGE_EXPIRY_MS,
    ),
    processInbound:
      args.processInbound ||
      parseBoolean(envValues.FEISHU_PROCESS_INBOUND ?? process.env.FEISHU_PROCESS_INBOUND, false),
  };
}

function printHelp() {
  console.log(`Standalone Feishu group listener.

Usage:
  node scripts/feishu-listen.mjs [options]

Options:
  --process-inbound         Download file messages, call Python intake, and reply with a card
  --once                    Exit after the first matching message
  --chat-ids IDS            Comma-separated allowed chat IDs
  --match-type TYPE         Only emit messages of this Feishu type, e.g. file
  --verification-token STR  Optional Feishu verification token
  --encrypt-key STR         Optional Feishu encrypt key
  --timeout-sec N           Exit after N seconds without a matching message (default: 0 = no timeout)
  --logger-level LEVEL      SDK logger level: debug|info|warn|error (default: info)
  --save-dir DIR            Directory for downloaded inbound files (default: build/inbound)
  --materials-root DIR      Root directory for long-lived customs materials (default: materials)
  --python-command CMD      Python executable used for inbound intake (default: project .venv python)
  --dedup-store PATH        Persistent message dedup state file
  --dedup-ttl-ms N          Remember processed message IDs for this many ms (default: 43200000)
  --message-expiry-ms N     Ignore messages older than this many ms (default: 1800000)
  Settings can also be loaded from .env at the project root.
  --help, -h                Show this help
`);
}

function maskSecret(value) {
  if (!value) {
    return '';
  }
  if (value.length <= 8) {
    return '*'.repeat(value.length);
  }
  return `${value.slice(0, 4)}...${value.slice(-4)}`;
}

function safeJsonParse(raw) {
  try {
    return JSON.parse(raw);
  } catch {
    return null;
  }
}

function collectPostResourceKeys(parsed, resources) {
  if (!parsed || !parsed.zh_cn || !Array.isArray(parsed.zh_cn.content)) {
    return;
  }

  for (const line of parsed.zh_cn.content) {
    if (!Array.isArray(line)) {
      continue;
    }
    for (const element of line) {
      if (!element || typeof element !== 'object') {
        continue;
      }
      if (element.file_key) {
        resources.push({
          type: 'file',
          fileKey: element.file_key,
        });
      }
      if (element.image_key) {
        resources.push({
          type: 'image',
          fileKey: element.image_key,
        });
      }
    }
  }
}

function collectResources(messageType, content) {
  const parsed = safeJsonParse(content);
  const resources = [];

  if (!parsed) {
    return resources;
  }

  if (messageType === 'file' && parsed.file_key) {
    resources.push({
      type: 'file',
      fileKey: parsed.file_key,
      fileName: parsed.file_name || null,
    });
  }

  if (messageType === 'image' && parsed.image_key) {
    resources.push({
      type: 'image',
      fileKey: parsed.image_key,
    });
  }

  if (messageType === 'audio' && parsed.file_key) {
    resources.push({
      type: 'audio',
      fileKey: parsed.file_key,
    });
  }

  if ((messageType === 'media' || messageType === 'video') && parsed.file_key) {
    resources.push({
      type: 'media',
      fileKey: parsed.file_key,
      fileName: parsed.file_name || null,
    });
  }

  if (messageType === 'post') {
    collectPostResourceKeys(parsed, resources);
  }

  return resources;
}

function buildPreview(messageType, content) {
  const parsed = safeJsonParse(content);
  if (!parsed) {
    return content.slice(0, 200);
  }

  if (messageType === 'text') {
    return String(parsed.text || '').slice(0, 200);
  }

  if (messageType === 'file') {
    return `[file] ${parsed.file_name || ''}`.trim();
  }

  if (messageType === 'image') {
    return '[image]';
  }

  return JSON.stringify(parsed).slice(0, 200);
}

function resolveLoggerLevel(raw) {
  const normalized = String(raw || 'info').toLowerCase();
  switch (normalized) {
    case 'debug':
      return Lark.LoggerLevel.debug;
    case 'warn':
      return Lark.LoggerLevel.warn;
    case 'error':
      return Lark.LoggerLevel.error;
    case 'info':
    default:
      return Lark.LoggerLevel.info;
  }
}

function sanitizeFileName(fileName, fallbackBaseName) {
  const candidate = String(fileName || fallbackBaseName || 'inbound-file').trim();
  const sanitized = candidate.replace(/[<>:"/\\|?*\u0000-\u001f]/g, '_');
  return sanitized || fallbackBaseName || 'inbound-file';
}

function inferExtension(contentType) {
  const mimeType = String(contentType || '').split(';', 1)[0].trim().toLowerCase();
  switch (mimeType) {
    case 'application/pdf':
      return '.pdf';
    case 'image/png':
      return '.png';
    case 'image/jpeg':
      return '.jpg';
    case 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet':
      return '.xlsx';
    case 'application/vnd.ms-excel':
      return '.xls';
    case 'application/msword':
      return '.doc';
    case 'application/vnd.openxmlformats-officedocument.wordprocessingml.document':
      return '.docx';
    default:
      return '';
  }
}

async function extractBuffer(response) {
  if (typeof response.getReadableStream === 'function') {
    const chunks = [];
    for await (const chunk of response.getReadableStream()) {
      chunks.push(Buffer.isBuffer(chunk) ? chunk : Buffer.from(chunk));
    }
    return Buffer.concat(chunks);
  }

  if (Buffer.isBuffer(response)) {
    return response;
  }

  if (Buffer.isBuffer(response?.data)) {
    return response.data;
  }

  throw new Error('Unable to extract binary data from Feishu response.');
}

async function downloadResource({ client, messageId, resource, saveDir }) {
  const response = await client.im.messageResource.get({
    path: {
      message_id: messageId,
      file_key: resource.fileKey,
    },
    params: {
      type: resource.type === 'image' ? 'image' : 'file',
    },
  });

  const buffer = await extractBuffer(response);
  const contentType = response?.headers?.['content-type'] || '';
  const fallbackExtension = inferExtension(contentType);
  const baseName = sanitizeFileName(
    resource.fileName,
    `${resource.type}-${resource.fileKey}${fallbackExtension}`,
  );
  const finalName =
    path.extname(baseName) || !fallbackExtension ? baseName : `${baseName}${fallbackExtension}`;
  const targetPath = path.resolve(saveDir, finalName);

  await fs.mkdir(path.dirname(targetPath), { recursive: true });
  await fs.writeFile(targetPath, buffer);

  return {
    ...resource,
    savedPath: targetPath,
    sizeBytes: buffer.length,
    contentType,
  };
}

function resolvePythonCommand(rawValue) {
  if (rawValue) {
    return path.resolve(PROJECT_ROOT, rawValue);
  }
  if (process.env.LOGISTICS_PREENTRY_AUDIT_PYTHON) {
    return process.env.LOGISTICS_PREENTRY_AUDIT_PYTHON;
  }
  const relativeDefault =
    process.platform === 'win32' ? '.venv/Scripts/python.exe' : '.venv/bin/python3';
  return path.resolve(PROJECT_ROOT, relativeDefault);
}

const seenMessageIds = new Map();

function pruneSeenMessages(now, ttlMs) {
  for (const [messageId, timestamp] of seenMessageIds.entries()) {
    if (now - timestamp > ttlMs) {
      seenMessageIds.delete(messageId);
    }
  }
}

async function loadDedupStore(storePath, ttlMs) {
  try {
    const raw = await fs.readFile(storePath, 'utf8');
    const parsed = JSON.parse(raw);
    const now = Date.now();
    for (const [messageId, timestamp] of Object.entries(parsed)) {
      if (typeof timestamp === 'number' && now - timestamp <= ttlMs) {
        seenMessageIds.set(messageId, timestamp);
      }
    }
  } catch (error) {
    if (!(error && typeof error === 'object' && error.code === 'ENOENT')) {
      throw error;
    }
  }
}

async function saveDedupStore(storePath, ttlMs) {
  const now = Date.now();
  pruneSeenMessages(now, ttlMs);
  await fs.mkdir(path.dirname(storePath), { recursive: true });
  await fs.writeFile(storePath, JSON.stringify(Object.fromEntries(seenMessageIds.entries()), null, 2), 'utf8');
}

async function shouldSkipMessage(messageId, storePath, ttlMs) {
  const now = Date.now();
  pruneSeenMessages(now, ttlMs);
  if (seenMessageIds.has(messageId)) {
    return true;
  }
  seenMessageIds.set(messageId, now);
  await saveDedupStore(storePath, ttlMs);
  return false;
}

function isMessageExpired(createTimeStr, expiryMs) {
  if (!createTimeStr || !Number.isFinite(expiryMs) || expiryMs <= 0) {
    return false;
  }
  const createTime = Number.parseInt(String(createTimeStr), 10);
  if (Number.isNaN(createTime)) {
    return false;
  }
  return Date.now() - createTime > expiryMs;
}

function runPythonIntake({ pythonCommand, downloadedPath, materialsRoot }) {
  return new Promise((resolve, reject) => {
    const child = spawn(
      pythonCommand,
      [
        '-m',
        'logistics_preentry_audit.inbound_cli',
        downloadedPath,
        '--materials-root',
        materialsRoot,
      ],
      {
        cwd: PROJECT_ROOT,
        env: {
          ...process.env,
          PYTHONPATH: process.env.PYTHONPATH
            ? `${path.join(PROJECT_ROOT, 'src')}${path.delimiter}${process.env.PYTHONPATH}`
            : path.join(PROJECT_ROOT, 'src'),
        },
        stdio: ['ignore', 'pipe', 'pipe'],
      },
    );

    let stdout = '';
    let stderr = '';
    child.stdout.on('data', (chunk) => {
      stdout += chunk.toString();
    });
    child.stderr.on('data', (chunk) => {
      stderr += chunk.toString();
    });
    child.on('error', (error) => {
      reject(error);
    });
    child.on('close', (code) => {
      if (code !== 0) {
        reject(
          new Error(
            `Python intake exited with code ${code}. stderr=${stderr.trim() || '-'} stdout=${stdout.trim() || '-'}`,
          ),
        );
        return;
      }
      try {
        resolve(JSON.parse(stdout));
      } catch (error) {
        reject(
          new Error(
            `Python intake returned invalid JSON: ${stdout.trim() || '-'} (${error instanceof Error ? error.message : String(error)})`,
          ),
        );
      }
    });
  });
}

function buildMarkdownCard(text) {
  return {
    schema: '2.0',
    config: {
      wide_screen_mode: true,
    },
    body: {
      elements: [
        {
          tag: 'markdown',
          content: text,
        },
      ],
    },
  };
}

async function replyCard({ client, messageId, text }) {
  await client.im.message.reply({
    path: {
      message_id: messageId,
    },
    data: {
      content: JSON.stringify(buildMarkdownCard(text)),
      msg_type: 'interactive',
      reply_in_thread: false,
    },
  });
}

function buildFailureReply(error, downloadedPath) {
  const fileName = downloadedPath ? path.basename(downloadedPath) : '-';
  return [
    '文件已收到，但处理失败',
    '',
    `文件名：${fileName}`,
    `异常：${error instanceof Error ? error.message : String(error)}`,
  ].join('\n');
}

async function main() {
  const envValues = await loadEnvFile();
  const args = applyEnvDefaults(parseArgs(process.argv.slice(2)), envValues);
  if (args.help) {
    printHelp();
    return;
  }

  if (!args.appId || !args.appSecret || !args.chatIds || args.chatIds.length === 0) {
    printHelp();
    throw new Error('Missing required arguments: --app-id, --app-secret, and at least one chat ID.');
  }

  if (!Number.isFinite(args.timeoutSec) || args.timeoutSec < 0) {
    throw new Error(`Invalid --timeout-sec value: ${args.timeoutSec}`);
  }

  const pythonCommand = resolvePythonCommand(args.pythonCommand);
  const materialsRoot = path.resolve(PROJECT_ROOT, args.materialsRoot);
  const saveDir = path.resolve(PROJECT_ROOT, args.saveDir);
  const dedupStorePath = path.resolve(PROJECT_ROOT, args.dedupStore);
  await loadDedupStore(dedupStorePath, args.dedupTtlMs);
  const allowedChatIds = new Set(args.chatIds);
  const client = new Lark.Client({
    appId: args.appId,
    appSecret: args.appSecret,
    domain: Lark.Domain.Feishu,
  });
  const dispatcher = new Lark.EventDispatcher({
    verificationToken: args.verificationToken || '',
    encryptKey: args.encryptKey || '',
  });

  const wsClient = new Lark.WSClient({
    appId: args.appId,
    appSecret: args.appSecret,
    domain: Lark.Domain.Feishu,
    loggerLevel: resolveLoggerLevel(args.loggerLevel),
  });

  let timeoutHandle = null;
  let closed = false;
  let activeMessageId = null;

  const closeAndExit = (code) => {
    if (closed) {
      return;
    }
    closed = true;
    if (timeoutHandle) {
      clearTimeout(timeoutHandle);
    }
    try {
      wsClient.close({ force: true });
    } catch {
      // ignore close errors
    }
    process.exit(code);
  };

  dispatcher.register({
    'im.message.receive_v1': async (data) => {
      const chatId = data?.message?.chat_id || '';
      if (!allowedChatIds.has(chatId)) {
        return;
      }

      const currentMessageId = data?.message?.message_id || '';
      if (currentMessageId && (await shouldSkipMessage(currentMessageId, dedupStorePath, args.dedupTtlMs))) {
        console.error(`Skipping duplicate message replay: ${currentMessageId}`);
        return;
      }
      if (isMessageExpired(data?.message?.create_time, args.messageExpiryMs)) {
        console.error(`Skipping expired message replay: ${currentMessageId || '-'} create_time=${data?.message?.create_time || '-'}`);
        return;
      }

      const messageType = data?.message?.message_type || '';
      if (args.matchType && messageType !== args.matchType) {
        return;
      }

      const content = data?.message?.content || '';
      const resources = collectResources(messageType, content);
      if (args.processInbound && resources.length === 0) {
        return;
      }

      const downloads = [];
      for (const resource of resources) {
        downloads.push(
          await downloadResource({
            client,
            messageId: data?.message?.message_id || '',
            resource,
            saveDir,
          }),
        );
      }
      const summary = {
        receivedAt: new Date().toISOString(),
        chatId,
        messageId: currentMessageId,
        messageType,
        senderOpenId: data?.sender?.sender_id?.open_id || '',
        threadId: data?.message?.thread_id || '',
        parentId: data?.message?.parent_id || '',
        rootId: data?.message?.root_id || '',
        preview: buildPreview(messageType, content),
        resources,
        downloads,
      };

      activeMessageId = summary.messageId;
      console.log(JSON.stringify(summary, null, 2));

      if (args.processInbound && downloads.length > 0) {
        try {
          const intakeResult = await runPythonIntake({
            pythonCommand,
            downloadedPath: downloads[0].savedPath,
            materialsRoot,
          });
          console.log(JSON.stringify({ intakeResult }, null, 2));
          if (intakeResult.action !== 'ignore' && intakeResult.reply_text) {
            await replyCard({
              client,
              messageId: summary.messageId,
              text: intakeResult.reply_text,
            });
          }
        } catch (error) {
          console.error(error instanceof Error ? error.stack || error.message : String(error));
          await replyCard({
            client,
            messageId: summary.messageId,
            text: buildFailureReply(error, downloads[0]?.savedPath),
          });
        }
      }

      if (args.once) {
        closeAndExit(0);
      }
    },
  });

  if (args.timeoutSec > 0) {
    timeoutHandle = setTimeout(() => {
      console.error(
        `Timed out after ${args.timeoutSec}s without receiving a message from allowed chats ${args.chatIds.join(',')}. activeMessageId=${activeMessageId || '-'}`,
      );
      closeAndExit(124);
    }, args.timeoutSec * 1000);
  }

  process.on('SIGINT', () => closeAndExit(130));
  process.on('SIGTERM', () => closeAndExit(143));

  console.error(
    `Starting standalone Feishu listener: appId=${args.appId}, chatIds=${args.chatIds.join(',')}, appSecret=${maskSecret(args.appSecret)}, timeoutSec=${args.timeoutSec}, once=${args.once}, matchType=${args.matchType || 'any'}, saveDir=${saveDir}, materialsRoot=${materialsRoot}, processInbound=${args.processInbound}, python=${pythonCommand}, dedupStore=${dedupStorePath}, dedupTtlMs=${args.dedupTtlMs}, messageExpiryMs=${args.messageExpiryMs}`,
  );
  wsClient.start({ eventDispatcher: dispatcher });
}

main().catch((error) => {
  console.error(error instanceof Error ? error.stack || error.message : String(error));
  process.exit(1);
});
