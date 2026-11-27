(() => {
  'use strict';

  // ---- State ----
  const state = {
    ws: null,
    extensionConnected: false,
    demoMode: false,
    filter: 'all', // 'all' | 'persona'
    petalsEnabled: true,
    chats: new Map(), // chatId -> chat object
    activeChatId: null,
    selectors: {
      messageItem: '',
      personaText: '',
      inputBox: '',
      sendButton: '',
    },
    pendingRequests: new Map(),
  };

  // ---- DOM Refs ----
  const $ = (id) => document.getElementById(id);
  const el = {
    bridgeDot: $('bridge-dot'),
    bridgeStatusText: $('bridge-status-text'),
    bridgeStatusHint: $('bridge-status-hint'),
    personaCount: $('persona-count'),
    personaList: $('persona-list'),
    headerAvatar: $('header-avatar'),
    headerName: $('header-name'),
    headerBadge: $('header-badge'),
    headerUrl: $('header-url'),
    welcomeState: $('welcome-state'),
    messagesViewport: $('messages-viewport'),
    messagesList: $('messages-list'),
    typingIndicator: $('typing-indicator'),
    typingLabel: $('typing-label'),
    messageInput: $('message-input'),
    sendBtn: $('send-btn'),
    deliveryStatus: $('delivery-status'),
    charCount: $('char-count'),
    setupModal: $('setup-modal'),
    toastContainer: $('toast-container'),
    togglePetalsBtn: $('toggle-petals-btn'),
    toggleDemoBtn: $('toggle-demo-btn'),
  };

  // ---- Toast Helper ----
  function showToast(message, duration = 3000) {
    const node = document.createElement('div');
    node.className = 'toast';
    node.textContent = message;
    el.toastContainer.appendChild(node);
    setTimeout(() => {
      node.style.opacity = '0';
      node.style.transform = 'translateY(6px)';
      node.style.transition = '200ms ease';
      setTimeout(() => node.remove(), 220);
    }, duration);
  }

  // ---- Safe Roleplay / Markdown Formatting ----
  function escapeHtml(str) {
    return String(str)
      .replace(/&/g, '&amp;')
      .replace(/</g, '&lt;')
      .replace(/>/g, '&gt;')
      .replace(/"/g, '&quot;');
  }

  function formatMessageText(text) {
    let html = escapeHtml(text || '');
    // Bold **text**
    html = html.replace(/\*\*([^*]+)\*\*/g, '<strong>$1</strong>');
    // Roleplay italics *action*
    html = html.replace(/\*([^*\n]+)\*/g, '<em class="rp-action">*$1*</em>');
    return html;
  }

  // ---- WebSocket Bridge ----
  function connectWS() {
    const proto = location.protocol === 'https:' ? 'wss:' : 'ws:';
    const ws = new WebSocket(`${proto}//${location.host}/ws?role=ui`);
    state.ws = ws;

    ws.addEventListener('open', () => {
      updateBridgeStatus();
    });

    ws.addEventListener('message', (event) => {
      let msg;
      try {
        msg = JSON.parse(event.data);
      } catch {
        return;
      }
      handleServerEvent(msg);
    });

    ws.addEventListener('close', () => {
      state.ws = null;
      setTimeout(connectWS, 2000);
    });
  }

  function wsSend(payload) {
    if (state.ws && state.ws.readyState === WebSocket.OPEN) {
      state.ws.send(JSON.stringify(payload));
      return true;
    }
    return false;
  }

  function handleServerEvent(msg) {
    switch (msg.type) {
      case 'state_snapshot': {
        state.extensionConnected = Boolean(msg.extensionConnected);
        if (msg.selectors) {
          state.selectors = { ...state.selectors, ...msg.selectors };
          syncSelectorInputs();
        }
        if (Array.isArray(msg.chats)) {
          for (const chat of msg.chats) {
            state.chats.set(chat.chatId, chat);
          }
          if (!state.activeChatId && msg.chats.length > 0) {
            state.activeChatId = msg.chats[0].chatId;
          }
        }
        updateBridgeStatus();
        renderAll();
        break;
      }

      case 'bridge_status': {
        state.extensionConnected = Boolean(msg.extensionConnected);
        updateBridgeStatus();
        if (state.extensionConnected) {
          showToast('🌸 Browser extension connected!');
        }
        break;
      }

      case 'chat_update': {
        if (!msg.chat) return;
        const wasEmpty = state.chats.size === 0 || state.demoMode;
        if (state.demoMode && !msg.chat.isDemo) {
          state.demoMode = false;
          state.chats.delete('demo-kaede');
          el.toggleDemoBtn.classList.remove('active');
        }
        state.chats.set(msg.chat.chatId, msg.chat);
        if (wasEmpty || !state.activeChatId || !state.chats.has(state.activeChatId)) {
          state.activeChatId = msg.chat.chatId;
        }
        renderAll();
        break;
      }

      case 'chat_removed': {
        state.chats.delete(msg.chatId);
        if (state.activeChatId === msg.chatId) {
          const next = state.chats.keys().next().value || null;
          state.activeChatId = next;
        }
        renderAll();
        break;
      }

      case 'send_result': {
        if (msg.ok) {
          el.deliveryStatus.textContent = 'Sent to sakura.fm ✓';
        } else {
          el.deliveryStatus.textContent = msg.error || 'Could not paste into sakura.fm';
          showToast(`⚠ ${msg.error || 'Failed to send message'}`, 4200);
        }
        break;
      }

      case 'selectors_updated': {
        if (msg.selectors) {
          state.selectors = { ...state.selectors, ...msg.selectors };
          syncSelectorInputs();
          if (msg.pickedField) {
            showToast(`⌖ Calibrated "${msg.pickedField}" selector!`);
          }
        }
        break;
      }

      default:
        break;
    }
  }

  // ---- Rendering ----
  function updateBridgeStatus() {
    el.bridgeDot.classList.remove('connected', 'demo');
    if (state.extensionConnected) {
      el.bridgeDot.classList.add('connected');
      el.bridgeStatusText.textContent = 'Extension Connected';
      el.bridgeStatusHint.textContent =
        state.chats.size > 0
          ? `Live bridge active (${state.chats.size} chat${state.chats.size > 1 ? 's' : ''})`
          : 'Open a chat on sakura.fm to start streaming';
    } else if (state.demoMode) {
      el.bridgeDot.classList.add('demo');
      el.bridgeStatusText.textContent = 'Preview Mode Active';
      el.bridgeStatusHint.textContent = 'Simulated persona — load extension for live sakura.fm';
    } else {
      el.bridgeStatusText.textContent = 'Waiting for extension…';
      el.bridgeStatusHint.textContent = 'Open sakura.fm with the extension loaded';
    }
  }

  function renderSidebar() {
    const chats = Array.from(state.chats.values());
    el.personaCount.textContent = String(chats.length);

    if (chats.length === 0) {
      el.personaList.innerHTML =
        '<div class="empty-personas">No live sakura.fm tabs detected yet.</div>';
      return;
    }

    el.personaList.innerHTML = '';
    for (const chat of chats) {
      const btn = document.createElement('button');
      btn.className = `persona-item ${chat.chatId === state.activeChatId ? 'active' : ''}`;
      const lastMsg = chat.messages[chat.messages.length - 1];
      const previewText = lastMsg ? lastMsg.text : 'Listening for messages…';
      const avatarHtml = chat.personaAvatar
        ? `<img src="${escapeHtml(chat.personaAvatar)}" alt="" />`
        : escapeHtml((chat.personaName || 'S').slice(0, 1).toUpperCase());

      btn.innerHTML = `
        <div class="persona-item-avatar">${avatarHtml}</div>
        <div class="persona-item-info">
          <div class="persona-item-name">${escapeHtml(chat.personaName || 'Sakura Persona')}</div>
          <div class="persona-item-preview">${escapeHtml(previewText.slice(0, 56))}</div>
        </div>
      `;
      btn.addEventListener('click', () => {
        state.activeChatId = chat.chatId;
        renderAll();
      });
      el.personaList.appendChild(btn);
    }
  }

  function renderActiveChat() {
    const chat = state.chats.get(state.activeChatId);
    if (!chat) {
      el.welcomeState.classList.remove('hidden');
      el.messagesList.classList.add('hidden');
      el.typingIndicator.classList.add('hidden');
      el.headerName.textContent = 'Welcome to Sakura Bridge';
      el.headerBadge.textContent = 'Standby';
      el.headerUrl.textContent = 'Connect a sakura.fm chat tab to begin';
      el.headerAvatar.innerHTML = '<span class="avatar-fallback">🌸</span>';
      el.messageInput.disabled = true;
      el.sendBtn.disabled = true;
      el.deliveryStatus.textContent = 'Connect a persona or enable Preview Mode to chat';
      return;
    }

    el.welcomeState.classList.add('hidden');
    el.messagesList.classList.remove('hidden');
    el.messageInput.disabled = false;
    el.sendBtn.disabled = el.messageInput.value.trim().length === 0;

    // Header
    el.headerName.textContent = chat.personaName || 'Sakura Persona';
    el.headerBadge.textContent = chat.isDemo
      ? 'Preview Mode'
      : chat.isStreaming
      ? 'Writing…'
      : 'Synced Live';
    el.headerUrl.textContent = chat.url || 'sakura.fm';
    el.headerAvatar.innerHTML = chat.personaAvatar
      ? `<img src="${escapeHtml(chat.personaAvatar)}" alt="" />`
      : `<span class="avatar-fallback">${escapeHtml((chat.personaName || '🌸').slice(0, 1))}</span>`;

    // Filter messages
    const visibleMessages = chat.messages.filter((m) =>
      state.filter === 'persona' ? m.role === 'persona' : true
    );

    const wasNearBottom =
      el.messagesViewport.scrollHeight -
        el.messagesViewport.scrollTop -
        el.messagesViewport.clientHeight <
      140;

    el.messagesList.innerHTML = '';
    if (visibleMessages.length === 0) {
      const empty = document.createElement('div');
      empty.className = 'empty-personas';
      empty.textContent =
        state.filter === 'persona'
          ? 'No persona messages captured yet.'
          : 'Waiting for messages from this sakura.fm chat…';
      el.messagesList.appendChild(empty);
    } else {
      for (const m of visibleMessages) {
        const row = document.createElement('div');
        row.className = `msg-row ${m.role === 'user' ? 'user' : 'persona'}`;

        const senderName = m.role === 'user' ? 'You' : chat.personaName || 'Persona';
        row.innerHTML = `
          <div class="msg-sender">
            <span>${escapeHtml(senderName)}</span>
          </div>
          <div class="msg-bubble">
            <button class="msg-copy-btn" type="button">Copy</button>
            <div class="msg-content">${formatMessageText(m.text)}</div>
          </div>
        `;
        row.querySelector('.msg-copy-btn').addEventListener('click', () => {
          navigator.clipboard?.writeText(m.text || '');
          showToast('Copied message to clipboard');
        });
        el.messagesList.appendChild(row);
      }
    }

    // Streaming / typing indicator
    if (chat.isStreaming) {
      el.typingLabel.textContent = `${chat.personaName || 'Persona'} is writing…`;
      el.typingIndicator.classList.remove('hidden');
    } else {
      el.typingIndicator.classList.add('hidden');
    }

    if (wasNearBottom) {
      el.messagesViewport.scrollTop = el.messagesViewport.scrollHeight;
    }
  }

  function renderAll() {
    updateBridgeStatus();
    renderSidebar();
    renderActiveChat();
  }

  // ---- Sending Input to Sakura.fm (or Demo) ----
  function sendCurrentMessage() {
    const text = el.messageInput.value.trim();
    if (!text || !state.activeChatId) return;

    const chat = state.chats.get(state.activeChatId);
    if (!chat) return;

    el.messageInput.value = '';
    autoResizeTextarea();
    el.charCount.textContent = '0 chars';
    el.sendBtn.disabled = true;

    if (chat.isDemo) {
      runDemoReply(chat, text);
      return;
    }

    const requestId = `req-${Date.now()}-${Math.random().toString(36).slice(2, 7)}`;
    el.deliveryStatus.textContent = 'Pasting into sakura.fm…';

    // Optimistic local echo (will be reconciled on next DOM sync)
    chat.messages.push({
      id: requestId,
      role: 'user',
      text,
      timestamp: Date.now(),
    });
    renderActiveChat();
    el.messagesViewport.scrollTop = el.messagesViewport.scrollHeight;

    wsSend({
      type: 'send_message',
      requestId,
      chatId: chat.chatId,
      text,
    });
  }

  // ---- Interactive Preview / Demo Mode ----
  function enableDemoMode() {
    state.demoMode = true;
    el.toggleDemoBtn.classList.add('active');
    const demoChat = {
      chatId: 'demo-kaede',
      isDemo: true,
      url: 'sakura.fm/chat/preview',
      personaName: 'Kaede — Midnight Tea House',
      personaAvatar: '',
      isStreaming: false,
      lastUpdated: Date.now(),
      messages: [
        {
          id: 'd1',
          role: 'persona',
          text:
            '*Lantern light flickers softly against the shoji screen as petals drift past the open veranda.* "Oh, you made it just before the rain started. Sit by the warm hearth—I brewed roasted hojicha for us."',
        },
        {
          id: 'd2',
          role: 'user',
          text: '*I step inside and shake the rain from my coat.* "Smells amazing in here, Kaede."',
        },
        {
          id: 'd3',
          role: 'persona',
          text:
            '*She smiles warmly, sliding a ceramic cup across the low cedar table.* "Type anything below to test how your inputs flow right into your sakura.fm persona chat—and try switching themes or toggling Persona Only mode up top!"',
        },
      ],
    };
    state.chats.set(demoChat.chatId, demoChat);
    state.activeChatId = demoChat.chatId;
    el.deliveryStatus.textContent = 'Preview Mode ready — try sending a message';
    renderAll();
    el.messagesViewport.scrollTop = el.messagesViewport.scrollHeight;
  }

  function runDemoReply(chat, userText) {
    chat.messages.push({ id: `u-${Date.now()}`, role: 'user', text: userText });
    chat.isStreaming = true;
    el.deliveryStatus.textContent = 'Sent to preview persona ✓';
    renderAll();
    el.messagesViewport.scrollTop = el.messagesViewport.scrollHeight;

    const fullReply = `*Kaede tilts her head, listening intently to your words.* "You said: '${userText.slice(0, 80)}${userText.length > 80 ? '…' : ''}' — once your browser extension is connected, this exact reply will stream live straight from your open sakura.fm tab!"`;

    const replyMsg = { id: `p-${Date.now()}`, role: 'persona', text: '' };
    setTimeout(() => {
      chat.messages.push(replyMsg);
      let idx = 0;
      const timer = setInterval(() => {
        idx += 4;
        replyMsg.text = fullReply.slice(0, idx);
        if (idx >= fullReply.length) {
          clearInterval(timer);
          chat.isStreaming = false;
        }
        renderActiveChat();
      }, 28);
    }, 450);
  }

  // ---- Composer Helpers ----
  function autoResizeTextarea() {
    el.messageInput.style.height = 'auto';
    el.messageInput.style.height = `${Math.min(el.messageInput.scrollHeight, 150)}px`;
  }

  el.messageInput.addEventListener('input', () => {
    autoResizeTextarea();
    const len = el.messageInput.value.length;
    el.charCount.textContent = `${len} char${len === 1 ? '' : 's'}`;
    el.sendBtn.disabled = el.messageInput.value.trim().length === 0;
  });

  el.messageInput.addEventListener('keydown', (e) => {
    if (e.key === 'Enter' && !e.shiftKey) {
      e.preventDefault();
      sendCurrentMessage();
    }
  });

  el.sendBtn.addEventListener('click', sendCurrentMessage);

  $('wrap-action-btn').addEventListener('click', () => {
    const input = el.messageInput;
    if (input.disabled) return;
    const start = input.selectionStart;
    const end = input.selectionEnd;
    const val = input.value;
    const selected = val.slice(start, end) || 'action';
    input.value = `${val.slice(0, start)}*${selected}*${val.slice(end)}`;
    input.focus();
    input.setSelectionRange(start + 1, start + 1 + selected.length);
    input.dispatchEvent(new Event('input'));
  });

  // ---- Theme Switcher ----
  const savedTheme = localStorage.getItem('sakura_theme') || 'midnight';
  applyTheme(savedTheme);

  function applyTheme(theme) {
    document.documentElement.setAttribute('data-theme', theme);
    localStorage.setItem('sakura_theme', theme);
    document.querySelectorAll('.theme-btn').forEach((btn) => {
      btn.classList.toggle('active', btn.dataset.themeSet === theme);
    });
  }

  document.querySelectorAll('.theme-btn').forEach((btn) => {
    btn.addEventListener('click', () => applyTheme(btn.dataset.themeSet));
  });

  // ---- Filter Buttons ----
  document.querySelectorAll('.seg-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      state.filter = btn.dataset.filter;
      document.querySelectorAll('.seg-btn').forEach((b) =>
        b.classList.toggle('active', b === btn)
      );
      renderActiveChat();
    });
  });

  // ---- Header & Sidebar Buttons ----
  $('sync-btn').addEventListener('click', () => {
    wsSend({ type: 'request_sync', chatId: state.activeChatId });
    showToast('↻ Requested fresh sync from sakura.fm');
  });

  $('export-btn').addEventListener('click', () => {
    const chat = state.chats.get(state.activeChatId);
    if (!chat) return;
    const md = [
      `# ${chat.personaName}`,
      `> Exported from Sakura Bridge (${new Date().toLocaleString()})`,
      '',
      ...chat.messages.map(
        (m) => `**${m.role === 'user' ? 'You' : chat.personaName}:**\n${m.text}\n`
      ),
    ].join('\n');
    const blob = new Blob([md], { type: 'text/markdown;charset=utf-8' });
    const url = URL.createObjectURL(blob);
    const a = document.createElement('a');
    a.href = url;
    a.download = `${(chat.personaName || 'sakura-chat').replace(/[^a-z0-9-_]+/gi, '_')}.md`;
    a.click();
    URL.revokeObjectURL(url);
    showToast('↓ Exported chat to Markdown');
  });

  el.toggleDemoBtn.addEventListener('click', () => {
    if (state.demoMode) {
      state.demoMode = false;
      state.chats.delete('demo-kaede');
      el.toggleDemoBtn.classList.remove('active');
      state.activeChatId = state.chats.keys().next().value || null;
      renderAll();
    } else {
      enableDemoMode();
    }
  });

  $('welcome-demo-btn').addEventListener('click', enableDemoMode);

  // ---- Modal & Calibrator ----
  function openModal(tab = 'setup') {
    el.setupModal.classList.remove('hidden');
    switchModalTab(tab);
  }

  function closeModal() {
    el.setupModal.classList.add('hidden');
  }

  function switchModalTab(tab) {
    document.querySelectorAll('.modal-tab').forEach((t) =>
      t.classList.toggle('active', t.dataset.tab === tab)
    );
    $('tab-setup').classList.toggle('hidden', tab !== 'setup');
    $('tab-calibrator').classList.toggle('hidden', tab !== 'calibrator');
  }

  $('open-setup-btn').addEventListener('click', () => openModal('setup'));
  $('welcome-setup-btn').addEventListener('click', () => openModal('setup'));
  $('calibrate-btn').addEventListener('click', () => openModal('calibrator'));
  $('close-modal-btn').addEventListener('click', closeModal);
  el.setupModal.addEventListener('click', (e) => {
    if (e.target === el.setupModal) closeModal();
  });

  document.querySelectorAll('.modal-tab').forEach((t) => {
    t.addEventListener('click', () => switchModalTab(t.dataset.tab));
  });

  $('copy-path-btn').addEventListener('click', () => {
    navigator.clipboard?.writeText($('ext-path').textContent.trim());
    showToast('Copied extension path');
  });

  function syncSelectorInputs() {
    $('sel-messageItem').value = state.selectors.messageItem || '';
    $('sel-personaText').value = state.selectors.personaText || '';
    $('sel-inputBox').value = state.selectors.inputBox || '';
    $('sel-sendButton').value = state.selectors.sendButton || '';
  }

  $('save-selectors-btn').addEventListener('click', () => {
    const selectors = {
      messageItem: $('sel-messageItem').value.trim(),
      personaText: $('sel-personaText').value.trim(),
      inputBox: $('sel-inputBox').value.trim(),
      sendButton: $('sel-sendButton').value.trim(),
    };
    state.selectors = selectors;
    wsSend({ type: 'update_selectors', selectors });
    showToast('✓ Saved selector configuration');
    closeModal();
  });

  $('reset-selectors-btn').addEventListener('click', () => {
    const empty = { messageItem: '', personaText: '', inputBox: '', sendButton: '' };
    state.selectors = empty;
    syncSelectorInputs();
    wsSend({ type: 'update_selectors', selectors: empty });
    showToast('Reset selectors to Auto-detect');
  });

  document.querySelectorAll('.pick-btn').forEach((btn) => {
    btn.addEventListener('click', () => {
      if (!state.extensionConnected) {
        showToast('Connect the browser extension on sakura.fm first!');
        return;
      }
      wsSend({
        type: 'start_picker',
        field: btn.dataset.pick,
        chatId: state.activeChatId,
      });
      showToast('Switch to your sakura.fm tab and click the element to calibrate!', 4500);
    });
  });

  // ---- Ambient Falling Sakura Petals Canvas ----
  const canvas = $('petals-canvas');
  const ctx = canvas.getContext('2d');
  let petals = [];

  function resizeCanvas() {
    canvas.width = window.innerWidth;
    canvas.height = window.innerHeight;
  }
  window.addEventListener('resize', resizeCanvas);
  resizeCanvas();

  function createPetal(randomY = false) {
    return {
      x: Math.random() * canvas.width,
      y: randomY ? Math.random() * canvas.height : -20,
      size: 5 + Math.random() * 7,
      speedY: 0.4 + Math.random() * 0.7,
      speedX: -0.25 + Math.random() * 0.5,
      sway: Math.random() * Math.PI * 2,
      swaySpeed: 0.01 + Math.random() * 0.02,
      rot: Math.random() * Math.PI * 2,
      rotSpeed: -0.015 + Math.random() * 0.03,
      alt: Math.random() > 0.5,
    };
  }

  for (let i = 0; i < 24; i++) {
    petals.push(createPetal(true));
  }

  function animatePetals() {
    ctx.clearRect(0, 0, canvas.width, canvas.height);
    if (state.petalsEnabled) {
      const style = getComputedStyle(document.documentElement);
      const colorA = style.getPropertyValue('--petal-a').trim() || 'rgba(255,184,214,0.5)';
      const colorB = style.getPropertyValue('--petal-b').trim() || 'rgba(255,134,180,0.4)';

      for (const p of petals) {
        p.y += p.speedY;
        p.sway += p.swaySpeed;
        p.x += p.speedX + Math.sin(p.sway) * 0.45;
        p.rot += p.rotSpeed;

        if (p.y > canvas.height + 24 || p.x < -30 || p.x > canvas.width + 30) {
          Object.assign(p, createPetal(false));
        }

        ctx.save();
        ctx.translate(p.x, p.y);
        ctx.rotate(p.rot);
        ctx.fillStyle = p.alt ? colorA : colorB;
        ctx.beginPath();
        ctx.moveTo(0, -p.size);
        ctx.bezierCurveTo(p.size * 0.85, -p.size * 0.4, p.size * 0.65, p.size * 0.7, 0, p.size);
        ctx.bezierCurveTo(-p.size * 0.65, p.size * 0.7, -p.size * 0.85, -p.size * 0.4, 0, -p.size);
        ctx.fill();
        ctx.restore();
      }
    }
    requestAnimationFrame(animatePetals);
  }
  animatePetals();

  el.togglePetalsBtn.addEventListener('click', () => {
    state.petalsEnabled = !state.petalsEnabled;
    el.togglePetalsBtn.innerHTML = `<span class="icon">🌸</span> Petals: ${state.petalsEnabled ? 'On' : 'Off'}`;
  });

  // ---- Boot ----
  connectWS();
})();
