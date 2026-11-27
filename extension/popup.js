'use strict';

const ext = typeof chrome !== 'undefined' ? chrome : browser;

function refreshStatus() {
  ext.runtime.sendMessage({ type: 'popup_status' }, (res) => {
    const dot = document.getElementById('dot');
    const status = document.getElementById('status');
    const tabsInfo = document.getElementById('tabs-info');

    if (!res) {
      status.textContent = 'Bridge Offline';
      tabsInfo.textContent = 'Run ./start.sh in sakura-bridge';
      return;
    }

    dot.classList.toggle('on', Boolean(res.connected));
    status.textContent = res.connected
      ? `Connected (${res.mode === 'http' ? 'HTTP' : 'WS'})`
      : 'Local App Not Running';
    tabsInfo.textContent = !res.connected && res.error
      ? res.error
      : res.sakuraTabs > 0
        ? `${res.sakuraTabs} sakura.fm tab${res.sakuraTabs > 1 ? 's' : ''} detected`
        : 'Open a chat on sakura.fm to start';
  });
}

document.getElementById('open-app').addEventListener('click', () => {
  ext.tabs.create({ url: 'http://127.0.0.1:4782' });
});

document.getElementById('sync-now').addEventListener('click', () => {
  ext.runtime.sendMessage({ type: 'popup_sync' }, () => {
    refreshStatus();
  });
});

refreshStatus();
