'use strict';

const assert = require('assert');
const http = require('http');
const { createBridgeServer } = require('../server');

function httpGet(url) {
  return new Promise((resolve, reject) => {
    http
      .get(url, (res) => {
        let data = '';
        res.on('data', (chunk) => (data += chunk));
        res.on('end', () => resolve({ status: res.statusCode, body: data }));
      })
      .on('error', reject);
  });
}

function waitForMessage(ws, predicate, timeoutMs = 3000) {
  return new Promise((resolve, reject) => {
    const timer = setTimeout(() => {
      ws.removeEventListener('message', onMsg);
      reject(new Error('Timed out waiting for WebSocket message'));
    }, timeoutMs);

    function onMsg(event) {
      const parsed = JSON.parse(event.data);
      if (predicate(parsed)) {
        clearTimeout(timer);
        ws.removeEventListener('message', onMsg);
        resolve(parsed);
      }
    }
    ws.addEventListener('message', onMsg);
  });
}

function openWS(url) {
  return new Promise((resolve, reject) => {
    const ws = new WebSocket(url);
    ws.addEventListener('open', () => resolve(ws));
    ws.addEventListener('error', (err) => reject(err));
  });
}

async function runTests() {
  const bridge = createBridgeServer({ port: 0, host: '127.0.0.1' });
  await bridge.start();
  const { port } = bridge.httpServer.address();
  const baseUrl = `http://127.0.0.1:${port}`;
  const wsBase = `ws://127.0.0.1:${port}/ws`;

  try {
    // 1. Verify HTTP static files & health endpoint
    const indexRes = await httpGet(`${baseUrl}/`);
    assert.strictEqual(indexRes.status, 200);
    assert.ok(indexRes.body.includes('Sakura Bridge'), 'index.html should contain Sakura Bridge');

    const cssRes = await httpGet(`${baseUrl}/styles.css`);
    assert.strictEqual(cssRes.status, 200);

    const jsRes = await httpGet(`${baseUrl}/app.js`);
    assert.strictEqual(jsRes.status, 200);

    const healthRes = await httpGet(`${baseUrl}/api/health`);
    assert.strictEqual(healthRes.status, 200);
    assert.strictEqual(JSON.parse(healthRes.body).ok, true);

    // 2. Connect UI and Extension over WebSocket
    const uiWs = await openWS(`${wsBase}?role=ui`);
    const snapshot = await waitForMessage(uiWs, (m) => m.type === 'state_snapshot');
    assert.strictEqual(snapshot.extensionConnected, false);

    const statusPromise = waitForMessage(uiWs, (m) => m.type === 'bridge_status' && m.extensionConnected === true);
    const extWs = await openWS(`${wsBase}?role=extension`);
    const statusMsg = await statusPromise;
    assert.strictEqual(statusMsg.extensionConnected, true);

    // 3. Test Extension -> UI chat_sync with multi-byte UTF-8 & >125 byte payload
    const longReply =
      '🌸 *Cherry blossoms drift softly through the evening air.* '.repeat(5) +
      '"Welcome back to the tea house! How was your day?"';
    const chatUpdatePromise = waitForMessage(uiWs, (m) => m.type === 'chat_update');
    extWs.send(
      JSON.stringify({
        type: 'chat_sync',
        tabId: 42,
        chatId: 'dmDCgmq',
        url: 'https://www.sakura.fm/chat/dmDCgmq',
        personaName: 'Kazuko',
        personaAvatar: '',
        messages: [{ id: 'm1', role: 'persona', text: longReply }],
        isStreaming: false,
      })
    );
    const chatUpdate = await chatUpdatePromise;
    assert.strictEqual(chatUpdate.chat.personaName, 'Kazuko');
    assert.strictEqual(chatUpdate.chat.messages[0].text, longReply);

    // 4. Test UI -> Extension send_message -> inject_message -> send_result
    const injectPromise = waitForMessage(extWs, (m) => m.type === 'inject_message');
    uiWs.send(
      JSON.stringify({
        type: 'send_message',
        requestId: 'req-123',
        chatId: 'dmDCgmq',
        text: 'Hello Kazuko! 🌸',
      })
    );
    const injected = await injectPromise;
    assert.strictEqual(injected.text, 'Hello Kazuko! 🌸');
    assert.strictEqual(injected.tabId, 42);

    const resultPromise = waitForMessage(uiWs, (m) => m.type === 'send_result' && m.requestId === 'req-123');
    extWs.send(
      JSON.stringify({
        type: 'send_result',
        requestId: 'req-123',
        chatId: 'dmDCgmq',
        ok: true,
      })
    );
    const sendResult = await resultPromise;
    assert.strictEqual(sendResult.ok, true);

    // 5. Test selector_picked roundtrip
    const selPromise = waitForMessage(uiWs, (m) => m.type === 'selectors_updated' && m.pickedField === 'inputBox');
    extWs.send(
      JSON.stringify({
        type: 'selector_picked',
        field: 'inputBox',
        selector: 'textarea.chat-input',
      })
    );
    const selMsg = await selPromise;
    assert.strictEqual(selMsg.selectors.inputBox, 'textarea.chat-input');

    uiWs.close();
    extWs.close();
    console.log('✅ All Sakura Bridge end-to-end tests passed!');
  } finally {
    await bridge.stop();
  }
}

runTests().catch((err) => {
  console.error('❌ Test failed:', err);
  process.exit(1);
});
