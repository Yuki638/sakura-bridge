'use strict';

const http = require('http');
const fs = require('fs');
const path = require('path');
const { WebSocketServer } = require('./ws-lite');

const PORT = Number(process.env.SAKURA_PORT || 4782);
const HOST = process.env.SAKURA_HOST || '127.0.0.1';
const PUBLIC_DIR = path.join(__dirname, 'public');
const DATA_DIR = path.join(__dirname, 'data');
const STATE_FILE = path.join(DATA_DIR, 'state.json');

const MIME_TYPES = {
  '.html': 'text/html; charset=utf-8',
  '.css': 'text/css; charset=utf-8',
  '.js': 'application/javascript; charset=utf-8',
  '.json': 'application/json; charset=utf-8',
  '.svg': 'image/svg+xml',
  '.png': 'image/png',
  '.ico': 'image/x-icon',
};

function ensureDataDir() {
  if (!fs.existsSync(DATA_DIR)) {
    fs.mkdirSync(DATA_DIR, { recursive: true });
  }
}

function loadPersistedState() {
  ensureDataDir();
  try {
    if (fs.existsSync(STATE_FILE)) {
      return JSON.parse(fs.readFileSync(STATE_FILE, 'utf8'));
    }
  } catch (err) {
    console.warn('[SakuraBridge] Failed to load state.json:', err.message);
  }
  return {
    selectors: {
      messageItem: '',
      personaText: '',
      inputBox: '',
      sendButton: '',
    },
    history: {},
  };
}

function savePersistedState(state) {
  ensureDataDir();
  try {
    fs.writeFileSync(STATE_FILE, JSON.stringify(state, null, 2), 'utf8');
  } catch (err) {
    console.warn('[SakuraBridge] Failed to save state.json:', err.message);
  }
}

function createBridgeServer({ port = PORT, host = HOST } = {}) {
  const persisted = loadPersistedState();

  // Active state in memory
  const uiClients = new Set();
  const extensionClients = new Set();
  // Map of tabId/chatId -> { tabId, chatId, url, personaName, personaAvatar, messages, isStreaming, lastUpdated }
  const activeChats = new Map();

  function safeSend(ws, payload) {
    if (ws && ws.readyState === 1) {
      ws.send(JSON.stringify(payload));
    }
  }

  function broadcastToUI(payload) {
    for (const ws of uiClients) {
      safeSend(ws, payload);
    }
  }

  function broadcastToExtensions(payload) {
    for (const ws of extensionClients) {
      safeSend(ws, payload);
    }
  }

  function getSnapshot() {
    return {
      type: 'state_snapshot',
      extensionConnected: extensionClients.size > 0,
      extensionCount: extensionClients.size,
      chats: Array.from(activeChats.values()).sort(
        (a, b) => (b.lastUpdated || 0) - (a.lastUpdated || 0)
      ),
      selectors: persisted.selectors,
    };
  }

  const httpServer = http.createServer((req, res) => {
    const urlObj = new URL(req.url, `http://${host}:${port}`);

    // Health / status endpoint
    if (urlObj.pathname === '/api/health') {
      res.writeHead(200, {
        'Content-Type': 'application/json',
        'Access-Control-Allow-Origin': '*',
      });
      res.end(
        JSON.stringify({
          ok: true,
          extensionConnected: extensionClients.size > 0,
          activeChats: activeChats.size,
          uiClients: uiClients.size,
        })
      );
      return;
    }

    // Serve static files from /public
    let reqPath = urlObj.pathname === '/' ? '/index.html' : urlObj.pathname;
    const safePath = path.normalize(reqPath).replace(/^(\.\.[/\\])+/, '');
    const fullPath = path.join(PUBLIC_DIR, safePath);

    if (!fullPath.startsWith(PUBLIC_DIR)) {
      res.writeHead(403);
      res.end('Forbidden');
      return;
    }

    fs.readFile(fullPath, (err, content) => {
      if (err) {
        res.writeHead(404, { 'Content-Type': 'text/plain' });
        res.end('Not Found');
        return;
      }
      const ext = path.extname(fullPath).toLowerCase();
      res.writeHead(200, {
        'Content-Type': MIME_TYPES[ext] || 'application/octet-stream',
        'Cache-Control': 'no-cache',
      });
      res.end(content);
    });
  });

  const wss = new WebSocketServer(httpServer, { path: '/ws' });

  wss.on('connection', (ws, _req, urlObj) => {
    const role = urlObj.searchParams.get('role') || 'ui';
    ws.role = role;

    if (role === 'extension') {
      extensionClients.add(ws);
      // Send saved custom selectors immediately to extension
      safeSend(ws, { type: 'selectors_updated', selectors: persisted.selectors });
      broadcastToUI({
        type: 'bridge_status',
        extensionConnected: true,
        extensionCount: extensionClients.size,
      });
    } else {
      uiClients.add(ws);
      safeSend(ws, getSnapshot());
    }

    ws.on('message', (raw) => {
      let msg;
      try {
        msg = JSON.parse(raw);
      } catch {
        return;
      }

      if (role === 'extension') {
        handleExtensionMessage(msg);
      } else {
        handleUIMessage(msg, ws);
      }
    });

    ws.on('close', () => {
      if (role === 'extension') {
        extensionClients.delete(ws);
        if (extensionClients.size === 0) {
          broadcastToUI({
            type: 'bridge_status',
            extensionConnected: false,
            extensionCount: 0,
          });
        }
      } else {
        uiClients.delete(ws);
      }
    });
  });

  function handleExtensionMessage(msg) {
    switch (msg.type) {
      case 'chat_sync': {
        const key = String(msg.chatId || msg.tabId || 'default');
        const entry = {
          tabId: msg.tabId ?? null,
          chatId: key,
          url: msg.url || '',
          personaName: msg.personaName || 'Sakura Persona',
          personaAvatar: msg.personaAvatar || '',
          personaSubtitle: msg.personaSubtitle || '',
          messages: Array.isArray(msg.messages) ? msg.messages : [],
          isStreaming: Boolean(msg.isStreaming),
          lastUpdated: Date.now(),
        };
        activeChats.set(key, entry);
        persisted.history[key] = {
          personaName: entry.personaName,
          personaAvatar: entry.personaAvatar,
          lastUpdated: entry.lastUpdated,
          messageCount: entry.messages.length,
        };
        savePersistedState(persisted);
        broadcastToUI({ type: 'chat_update', chat: entry });
        break;
      }

      case 'tab_closed': {
        for (const [key, chat] of activeChats.entries()) {
          if (chat.tabId === msg.tabId || key === msg.chatId) {
            activeChats.delete(key);
            broadcastToUI({ type: 'chat_removed', chatId: key });
          }
        }
        break;
      }

      case 'send_result': {
        broadcastToUI({
          type: 'send_result',
          requestId: msg.requestId,
          chatId: msg.chatId,
          ok: Boolean(msg.ok),
          error: msg.error || null,
        });
        break;
      }

      case 'selector_picked': {
        if (msg.field && typeof msg.selector === 'string') {
          persisted.selectors[msg.field] = msg.selector;
          savePersistedState(persisted);
          broadcastToUI({
            type: 'selectors_updated',
            selectors: persisted.selectors,
            pickedField: msg.field,
          });
          broadcastToExtensions({
            type: 'selectors_updated',
            selectors: persisted.selectors,
          });
        }
        break;
      }

      case 'extension_hello': {
        broadcastToUI({
          type: 'bridge_status',
          extensionConnected: true,
          extensionCount: extensionClients.size,
          browser: msg.browser || 'browser',
        });
        break;
      }

      default:
        break;
    }
  }

  function handleUIMessage(msg, ws) {
    switch (msg.type) {
      case 'send_message': {
        if (extensionClients.size === 0) {
          safeSend(ws, {
            type: 'send_result',
            requestId: msg.requestId,
            chatId: msg.chatId,
            ok: false,
            error: 'No browser extension connected. Open sakura.fm with the Sakura Bridge extension enabled.',
          });
          return;
        }
        const chat = activeChats.get(String(msg.chatId));
        broadcastToExtensions({
          type: 'inject_message',
          requestId: msg.requestId,
          chatId: msg.chatId,
          tabId: chat ? chat.tabId : null,
          text: String(msg.text || ''),
        });
        break;
      }

      case 'request_sync': {
        broadcastToExtensions({
          type: 'request_sync',
          chatId: msg.chatId || null,
        });
        break;
      }

      case 'update_selectors': {
        persisted.selectors = {
          ...persisted.selectors,
          ...(msg.selectors || {}),
        };
        savePersistedState(persisted);
        broadcastToExtensions({
          type: 'selectors_updated',
          selectors: persisted.selectors,
        });
        broadcastToUI({
          type: 'selectors_updated',
          selectors: persisted.selectors,
        });
        break;
      }

      case 'start_picker': {
        const chat = activeChats.get(String(msg.chatId));
        broadcastToExtensions({
          type: 'start_picker',
          field: msg.field,
          tabId: chat ? chat.tabId : null,
        });
        break;
      }

      default:
        break;
    }
  }

  return {
    httpServer,
    wss,
    start() {
      return new Promise((resolve) => {
        httpServer.listen(port, host, () => {
          resolve({ host, port });
        });
      });
    },
    stop() {
      return new Promise((resolve) => {
        wss.close();
        httpServer.close(() => resolve());
      });
    },
  };
}

if (require.main === module) {
  const bridge = createBridgeServer();
  bridge.start().then(({ host, port }) => {
    console.log(`\n  🌸 Sakura Bridge is blooming at http://${host}:${port}\n`);
    console.log(`     WebSocket endpoint: ws://${host}:${port}/ws`);
    console.log(`     Press Ctrl+C to stop.\n`);
  });
}

module.exports = { createBridgeServer };
