'use strict';

const ext = typeof chrome !== 'undefined' ? chrome : browser;
const WS_URLS = [
  'ws://127.0.0.1:4782/ws?role=extension',
  'ws://localhost:4782/ws?role=extension',
];
const HTTP_BASE = 'http://127.0.0.1:4783';

let ws = null;
let wsIndex = 0;
let reconnectTimer = null;
let httpPollTimer = null;
let isConnected = false;
let transportMode = 'none'; // 'ws' | 'http' | 'none'
let lastError = '';
let savedSelectors = {
  messageItem: '',
  personaText: '',
  inputBox: '',
  sendButton: '',
};

function updateBadge(connected, mode = 'none') {
  isConnected = connected;
  transportMode = connected ? mode : 'none';
  try {
    ext.action.setBadgeText({ text: connected ? 'ON' : 'OFF' });
    ext.action.setBadgeBackgroundColor({
      color: connected ? '#ff699f' : '#5b5169',
    });
  } catch {
    // ignore
  }
}

function querySakuraTabs() {
  return new Promise((resolve) => {
    ext.tabs.query({ url: 'https://*.sakura.fm/*' }, (tabs) => {
      resolve(tabs || []);
    });
  });
}

function sendToTab(tabId, message) {
  return new Promise((resolve) => {
    try {
      ext.tabs.sendMessage(tabId, message, (resp) => {
        if (ext.runtime.lastError) {
          resolve(null);
          return;
        }
        resolve(resp || null);
      });
    } catch {
      resolve(null);
    }
  });
}

async function handleIncomingCommand(msg) {
  if (!msg || typeof msg !== 'object') return;

  if (msg.type === 'selectors_updated' && msg.selectors) {
    savedSelectors = { ...savedSelectors, ...msg.selectors };
    ext.storage.local.set({ sakuraSelectors: savedSelectors });
    const tabs = await querySakuraTabs();
    for (const tab of tabs) {
      sendToTab(tab.id, { type: 'selectors_updated', selectors: savedSelectors });
    }
    return;
  }

  if (msg.type === 'request_sync') {
    const tabs = await querySakuraTabs();
    for (const tab of tabs) {
      sendToTab(tab.id, { type: 'request_sync', selectors: savedSelectors });
    }
    return;
  }

  if (msg.type === 'inject_message') {
    const tabs = await querySakuraTabs();
    const target =
      tabs.find((t) => t.id === msg.tabId) ||
      tabs.find((t) => t.active) ||
      tabs[0];

    if (!target) {
      sendToBridge({
        type: 'send_result',
        requestId: msg.requestId,
        chatId: msg.chatId,
        ok: false,
        error: 'No open sakura.fm tab found in your browser.',
      });
      return;
    }

    const result = await sendToTab(target.id, {
      type: 'inject_message',
      requestId: msg.requestId,
      text: msg.text,
      selectors: savedSelectors,
    });

    if (!result) {
      sendToBridge({
        type: 'send_result',
        requestId: msg.requestId,
        chatId: msg.chatId,
        ok: false,
        error: 'Could not reach the sakura.fm tab. Try refreshing the sakura.fm page.',
      });
    }
    return;
  }

  if (msg.type === 'start_picker') {
    const tabs = await querySakuraTabs();
    const target =
      tabs.find((t) => t.id === msg.tabId) ||
      tabs.find((t) => t.active) ||
      tabs[0];
    if (target) {
      sendToTab(target.id, { type: 'start_picker', field: msg.field });
    }
  }
}

async function sendToBridge(payload) {
  if (ws && ws.readyState === WebSocket.OPEN) {
    ws.send(JSON.stringify(payload));
    return true;
  }
  // HTTP fallback transport
  try {
    const res = await fetch(`${HTTP_BASE}/event`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
    if (res.ok) {
      const data = await res.json();
      if (!isConnected) {
        updateBadge(true, 'http');
        lastError = '';
      }
      if (Array.isArray(data.commands)) {
        for (const cmd of data.commands) {
          handleIncomingCommand(cmd);
        }
      }
      return true;
    }
  } catch (err) {
    lastError = err?.message || 'HTTP bridge unreachable';
  }
  return false;
}

async function pollHttpBridge() {
  if (ws && ws.readyState === WebSocket.OPEN) return;
  try {
    const res = await fetch(`${HTTP_BASE}/poll`, { cache: 'no-store' });
    if (res.ok) {
      const data = await res.json();
      const wasDisconnected = !isConnected;
      updateBadge(true, 'http');
      lastError = '';
      if (wasDisconnected) {
        const tabs = await querySakuraTabs();
        for (const tab of tabs) {
          sendToTab(tab.id, { type: 'request_sync', selectors: savedSelectors });
        }
      }
      if (Array.isArray(data.commands)) {
        for (const cmd of data.commands) {
          handleIncomingCommand(cmd);
        }
      }
      return;
    }
  } catch (err) {
    lastError = err?.message || 'App not reachable';
  }
  if (transportMode === 'http') {
    updateBadge(false);
  }
}

function startHttpFallbackPolling() {
  if (httpPollTimer) return;
  pollHttpBridge();
  httpPollTimer = setInterval(pollHttpBridge, 700);
}

function connectBridge() {
  if (ws && (ws.readyState === WebSocket.OPEN || ws.readyState === WebSocket.CONNECTING)) {
    return;
  }

  const url = WS_URLS[wsIndex % WS_URLS.length];
  wsIndex += 1;

  try {
    ws = new WebSocket(url);
  } catch (err) {
    lastError = err?.message || 'WebSocket constructor blocked';
    startHttpFallbackPolling();
    scheduleReconnect();
    return;
  }

  ws.addEventListener('open', async () => {
    lastError = '';
    if (httpPollTimer) {
      clearInterval(httpPollTimer);
      httpPollTimer = null;
    }
    updateBadge(true, 'ws');
    sendToBridge({
      type: 'extension_hello',
      browser: typeof browser !== 'undefined' ? 'firefox' : 'chromium',
    });
    const tabs = await querySakuraTabs();
    for (const tab of tabs) {
      sendToTab(tab.id, { type: 'request_sync', selectors: savedSelectors });
    }
  });

  ws.addEventListener('message', async (event) => {
    let msg;
    try {
      msg = JSON.parse(event.data);
    } catch {
      return;
    }
    await handleIncomingCommand(msg);
  });

  ws.addEventListener('close', () => {
    ws = null;
    if (transportMode !== 'http') {
      updateBadge(false);
    }
    startHttpFallbackPolling();
    scheduleReconnect();
  });

  ws.addEventListener('error', () => {
    lastError = 'WebSocket blocked or refused; trying HTTP bridge';
    startHttpFallbackPolling();
    try {
      ws?.close();
    } catch {
      // ignore
    }
  });
}

function scheduleReconnect() {
  if (reconnectTimer) return;
  reconnectTimer = setTimeout(() => {
    reconnectTimer = null;
    connectBridge();
  }, 4000);
}

// Listen to messages from content scripts and popup
ext.runtime.onMessage.addListener((msg, sender, sendResponse) => {
  if (!msg || typeof msg !== 'object') return;

  if (msg.type === 'chat_sync') {
    sendToBridge({
      ...msg,
      tabId: sender?.tab?.id ?? null,
    });
    sendResponse({ ok: isConnected });
    return true;
  }

  if (msg.type === 'send_result' || msg.type === 'selector_picked') {
    sendToBridge(msg);
    sendResponse({ ok: true });
    return true;
  }

  if (msg.type === 'popup_status') {
    querySakuraTabs().then((tabs) => {
      sendResponse({
        connected: isConnected,
        mode: transportMode,
        error: lastError,
        sakuraTabs: tabs.length,
      });
    });
    return true;
  }

  if (msg.type === 'popup_sync') {
    connectBridge();
    pollHttpBridge();
    querySakuraTabs().then((tabs) => {
      for (const tab of tabs) {
        sendToTab(tab.id, { type: 'request_sync', selectors: savedSelectors });
      }
      sendResponse({ ok: true, count: tabs.length });
    });
    return true;
  }
});

// Notify bridge when a sakura.fm tab closes
ext.tabs.onRemoved.addListener((tabId) => {
  sendToBridge({ type: 'tab_closed', tabId });
});

// Keep-alive alarm for MV3
try {
  ext.alarms.create('sakura-keepalive', { periodInMinutes: 0.5 });
  ext.alarms.onAlarm.addListener((alarm) => {
    if (alarm.name === 'sakura-keepalive') {
      if (!isConnected) {
        connectBridge();
        pollHttpBridge();
      }
    }
  });
} catch {
  // ignore
}

// Start immediately (and load saved selectors in parallel)
updateBadge(false);
connectBridge();
startHttpFallbackPolling();
try {
  ext.storage.local.get(['sakuraSelectors'], (res) => {
    if (res && res.sakuraSelectors) {
      savedSelectors = { ...savedSelectors, ...res.sakuraSelectors };
    }
  });
} catch {
  // ignore
}
