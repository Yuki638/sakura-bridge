(() => {
  'use strict';

  const ext = typeof chrome !== 'undefined' ? chrome : browser;

  let customSelectors = {
    messageItem: '',
    personaText: '',
    inputBox: '',
    sendButton: '',
  };

  let lastSignature = '';
  let lastPersonaTextLen = 0;
  let isStreaming = false;
  let streamIdleTimer = null;
  let syncDebounceTimer = null;
  let pickerActive = false;

  // Load persisted selectors
  try {
    ext.storage.local.get(['sakuraSelectors'], (res) => {
      if (res && res.sakuraSelectors) {
        customSelectors = { ...customSelectors, ...res.sakuraSelectors };
      }
      scheduleSync(150);
    });
  } catch {
    // ignore
  }

  // ---- Chat Metadata Extraction ----
  function getChatId() {
    const match = location.pathname.match(/\/chat\/([^/?#]+)/i);
    if (match) return match[1];
    return location.pathname.replace(/[^a-z0-9_-]/gi, '') || 'sakura-home';
  }

  function isGenericTitle(str) {
    if (!str) return true;
    const s = str.trim();
    if (s.length < 1 || s.length > 70) return true;
    return /^(sakura(\s*ai)?|chat with ai.*|home|chats|messages|avatar|profile|logo|user|icon)$/i.test(s) ||
      /sakura\s*ai\s*\||chat with ai characters/i.test(s);
  }

  function getActiveSidebarItem() {
    const chatId = getChatId();
    if (!chatId || chatId === 'sakura-home') return null;
    const link =
      document.querySelector(`a[href*="${CSS.escape(chatId)}"]`) ||
      document.querySelector('[aria-current="page"]');
    return link || null;
  }

  function getPersonaName() {
    // 1. Check active sidebar item matching current chat URL
    const activeItem = getActiveSidebarItem();
    if (activeItem) {
      const textNodes = activeItem.querySelectorAll('h1, h2, h3, h4, p, span, div');
      for (const node of textNodes) {
        if (node.children.length > 0) continue;
        const txt = node.textContent?.trim();
        if (txt && !isGenericTitle(txt) && !/^\d+[smhdw]|^\d+mo$/i.test(txt)) {
          return txt;
        }
      }
    }

    // 2. Check character header / title selectors in main chat area
    const candidates = [
      'header h1',
      'header h2',
      'header h3',
      'main header h1',
      'main header h2',
      'main header span',
      'main h1',
      'main h2',
      '[class*="character" i] h1',
      '[class*="character" i] h2',
      '[class*="persona" i]',
      'a[href*="/character"]',
    ];
    for (const sel of candidates) {
      const nodes = document.querySelectorAll(sel);
      for (const node of nodes) {
        const txt = node?.textContent?.trim();
        if (txt && !isGenericTitle(txt)) {
          return txt;
        }
      }
    }

    // 3. Check alt text on character avatar images
    const imgs = document.querySelectorAll('main img, header img');
    for (const img of imgs) {
      const alt = (img.getAttribute('alt') || '').trim();
      if (alt && !isGenericTitle(alt)) {
        return alt;
      }
    }

    // 4. Fallback to cleaned document title
    const cleanedTitle = (document.title || '')
      .replace(/\s*[-|•]\s*sakura.*$/i, '')
      .trim();
    if (cleanedTitle && !isGenericTitle(cleanedTitle)) {
      return cleanedTitle;
    }
    return 'Sakura Persona';
  }

  function isValidAvatarImg(img) {
    if (!img) return false;
    const src = img.currentSrc || img.src || '';
    if (!src || src.startsWith('data:image/svg') || /\.svg(\?|$)/i.test(src)) return false;
    if (/logo|favicon|banner/i.test(src)) return false;
    const rect = img.getBoundingClientRect();
    return rect.width >= 24 && rect.width <= 160 && rect.height >= 24 && rect.height <= 160;
  }

  function getPersonaAvatar() {
    // 1. Active sidebar chat item avatar (matches current chatId)
    const activeItem = getActiveSidebarItem();
    if (activeItem) {
      const img = activeItem.querySelector('img');
      if (isValidAvatarImg(img)) {
        return img.currentSrc || img.src;
      }
    }

    // 2. Chat header or main chat pane avatar
    const scopedImgs = [
      ...document.querySelectorAll('main header img'),
      ...document.querySelectorAll('header img'),
      ...document.querySelectorAll('main img'),
      ...document.querySelectorAll('img'),
    ];
    for (const img of scopedImgs) {
      if (isValidAvatarImg(img)) {
        return img.currentSrc || img.src;
      }
    }
    return '';
  }

  // ---- Message Extraction (Custom Selector + Smart Auto-Detect) ----
  function isVisible(node) {
    if (!node || node.nodeType !== 1) return false;
    const style = window.getComputedStyle(node);
    if (style.display === 'none' || style.visibility === 'hidden' || style.opacity === '0') {
      return false;
    }
    const rect = node.getBoundingClientRect();
    return rect.width > 10 && rect.height > 10;
  }

  function deduplicateNested(nodes) {
    const arr = Array.from(nodes).filter(isVisible);
    return arr.filter((el) => !arr.some((other) => other !== el && el.contains(other)));
  }

  function inferRole(node, containerRect) {
    const attrStr = [
      node.getAttribute('data-role') || '',
      node.getAttribute('data-sender') || '',
      node.getAttribute('data-author') || '',
      node.className || '',
      node.parentElement?.className || '',
    ]
      .join(' ')
      .toLowerCase();

    if (/\b(user|human|self|outgoing|sent|justify-end|items-end|ml-auto|flex-row-reverse)\b/.test(attrStr)) {
      return 'user';
    }
    if (/\b(assistant|bot|ai|persona|character|incoming|justify-start|items-start)\b/.test(attrStr)) {
      return 'persona';
    }

    // Geometry fallback: right-aligned bubbles are typically the user
    if (containerRect && containerRect.width > 200) {
      const rect = node.getBoundingClientRect();
      const leftGap = rect.left - containerRect.left;
      const rightGap = containerRect.right - rect.right;
      if (leftGap > rightGap + 40) {
        return 'user';
      }
    }
    return 'persona';
  }

  function extractTextFromBubble(node) {
    let target = node;
    if (customSelectors.personaText) {
      const inner = node.querySelector(customSelectors.personaText);
      if (inner) target = inner;
    }
    // Clone and strip UI buttons/toolbars inside bubbles (copy, regenerate, etc.)
    const clone = target.cloneNode(true);
    clone.querySelectorAll('button, svg, time, [role="toolbar"], [aria-label*="copy" i]').forEach((n) => n.remove());
    return (clone.innerText || clone.textContent || '').replace(/\n{3,}/g, '\n\n').trim();
  }

  function extractMessages() {
    let nodes = [];

    if (customSelectors.messageItem) {
      try {
        nodes = deduplicateNested(document.querySelectorAll(customSelectors.messageItem));
      } catch {
        nodes = [];
      }
    }

    if (nodes.length === 0) {
      const strategies = [
        '[data-message-id]',
        '[data-testid*="message" i]',
        'main [class*="message" i]',
        'main [class*="chat-bubble" i]',
        'main .prose',
        'article',
      ];
      for (const sel of strategies) {
        const found = deduplicateNested(document.querySelectorAll(sel));
        const filtered = found.filter((el) => {
          if (el.closest('form, nav, header, footer')) return false;
          const txt = extractTextFromBubble(el);
          return txt.length > 0;
        });
        if (filtered.length > 0) {
          nodes = filtered;
          break;
        }
      }
    }

    const mainEl = document.querySelector('main') || document.body;
    const containerRect = mainEl.getBoundingClientRect();

    const messages = [];
    nodes.forEach((node, idx) => {
      const text = extractTextFromBubble(node);
      if (!text) return;
      const role = inferRole(node, containerRect);
      const id = node.getAttribute('data-message-id') || `msg-${idx}-${text.slice(0, 16)}`;
      messages.push({ id, role, text });
    });

    return messages;
  }

  function syncNow(force = false) {
    const messages = extractMessages();
    const personaName = getPersonaName();
    const personaAvatar = getPersonaAvatar();
    const chatId = getChatId();

    const lastPersona = [...messages].reverse().find((m) => m.role === 'persona');
    const currentLen = lastPersona ? lastPersona.text.length : 0;
    if (currentLen > lastPersonaTextLen && lastPersonaTextLen > 0) {
      isStreaming = true;
      clearTimeout(streamIdleTimer);
      streamIdleTimer = setTimeout(() => {
        isStreaming = false;
        syncNow(true);
      }, 1300);
    }
    lastPersonaTextLen = currentLen;

    const signature = JSON.stringify({
      chatId,
      personaName,
      isStreaming,
      count: messages.length,
      tail: messages.slice(-2).map((m) => `${m.role}:${m.text}`),
    });

    if (!force && signature === lastSignature) return;
    lastSignature = signature;

    try {
      ext.runtime.sendMessage({
        type: 'chat_sync',
        chatId,
        url: location.href,
        personaName,
        personaAvatar,
        messages,
        isStreaming,
      });
    } catch {
      // extension context may be reloading
    }
  }

  function scheduleSync(delay = 180) {
    clearTimeout(syncDebounceTimer);
    syncDebounceTimer = setTimeout(() => syncNow(false), delay);
  }

  // ---- Input Injection (React / Next.js Compatible) ----
  function findInputElement() {
    if (customSelectors.inputBox) {
      try {
        const el = document.querySelector(customSelectors.inputBox);
        if (el && isVisible(el)) return el;
      } catch {
        // ignore
      }
    }
    const candidates = [
      ...document.querySelectorAll('textarea'),
      ...document.querySelectorAll('[contenteditable="true"]'),
      ...document.querySelectorAll('input[type="text"]'),
    ].filter((el) => isVisible(el) && !el.disabled && !el.readOnly);

    if (candidates.length === 0) return null;
    // Pick the one closest to the bottom of the viewport (the chat composer)
    candidates.sort((a, b) => b.getBoundingClientRect().bottom - a.getBoundingClientRect().bottom);
    return candidates[0];
  }

  function findSendButton(inputEl) {
    if (customSelectors.sendButton) {
      try {
        const el = document.querySelector(customSelectors.sendButton);
        if (el && isVisible(el)) return el;
      } catch {
        // ignore
      }
    }
    const scope = inputEl.closest('form') || inputEl.parentElement?.parentElement || document;
    const buttons = Array.from(scope.querySelectorAll('button')).filter(isVisible);
    const submitBtn =
      buttons.find((b) => b.type === 'submit' && !b.disabled) ||
      buttons.find((b) => /send|submit|reply/i.test(`${b.getAttribute('aria-label') || ''} ${b.textContent || ''}`)) ||
      buttons[buttons.length - 1];
    return submitBtn || null;
  }

  function setNativeValue(element, value) {
    element.focus();
    if (element.tagName === 'TEXTAREA' || element.tagName === 'INPUT') {
      const proto =
        element.tagName === 'TEXTAREA'
          ? window.HTMLTextAreaElement.prototype
          : window.HTMLInputElement.prototype;
      const descriptor = Object.getOwnPropertyDescriptor(proto, 'value');
      if (descriptor && descriptor.set) {
        descriptor.set.call(element, value);
      } else {
        element.value = value;
      }
      element.dispatchEvent(new Event('input', { bubbles: true }));
      element.dispatchEvent(new Event('change', { bubbles: true }));
    } else if (element.isContentEditable) {
      element.textContent = value;
      element.dispatchEvent(new InputEvent('input', { bubbles: true, data: value, inputType: 'insertText' }));
    }
  }

  function injectAndSend(text, requestId) {
    const inputEl = findInputElement();
    if (!inputEl) {
      ext.runtime.sendMessage({
        type: 'send_result',
        requestId,
        chatId: getChatId(),
        ok: false,
        error: 'Could not find the chat input box on sakura.fm. Use Calibrator → Pick on Page.',
      });
      return;
    }

    setNativeValue(inputEl, text);

    setTimeout(() => {
      const sendBtn = findSendButton(inputEl);
      if (sendBtn && !sendBtn.disabled) {
        sendBtn.click();
      } else {
        inputEl.dispatchEvent(
          new KeyboardEvent('keydown', {
            key: 'Enter',
            code: 'Enter',
            keyCode: 13,
            which: 13,
            bubbles: true,
            cancelable: true,
          })
        );
      }

      ext.runtime.sendMessage({
        type: 'send_result',
        requestId,
        chatId: getChatId(),
        ok: true,
      });

      setTimeout(() => syncNow(true), 400);
    }, 80);
  }

  // ---- Interactive Element Picker ----
  function buildCssSelector(el) {
    if (!el || el.nodeType !== 1) return '';
    if (el.id) return `#${CSS.escape(el.id)}`;
    if (el.getAttribute('data-testid')) {
      return `[data-testid="${el.getAttribute('data-testid')}"]`;
    }
    if (el.getAttribute('data-message-id')) {
      return '[data-message-id]';
    }
    const tag = el.tagName.toLowerCase();
    const classes = Array.from(el.classList || [])
      .filter((c) => c.length > 1 && !/[:/[\]]/.test(c))
      .slice(0, 3)
      .map((c) => `.${CSS.escape(c)}`)
      .join('');
    return classes ? `${tag}${classes}` : tag;
  }

  function startElementPicker(field) {
    if (pickerActive) return;
    pickerActive = true;

    const banner = document.createElement('div');
    banner.style.cssText =
      'position:fixed;top:14px;left:50%;transform:translateX(-50%);z-index:2147483647;' +
      'background:rgba(24,14,36,0.95);color:#ffd6e7;border:1px solid #ff8fb8;' +
      'padding:10px 18px;border-radius:999px;font:600 13px/1.3 system-ui,sans-serif;' +
      'box-shadow:0 12px 32px rgba(0,0,0,0.45);pointer-events:none;';
    banner.textContent = `🌸 Sakura Bridge Picker: Click the "${field}" element (Esc to cancel)`;

    const highlight = document.createElement('div');
    highlight.style.cssText =
      'position:fixed;z-index:2147483646;pointer-events:none;border:2px solid #ff699f;' +
      'background:rgba(255,105,159,0.16);border-radius:8px;transition:all 60ms ease;';

    document.body.appendChild(banner);
    document.body.appendChild(highlight);

    function cleanup() {
      pickerActive = false;
      banner.remove();
      highlight.remove();
      document.removeEventListener('mousemove', onMove, true);
      document.removeEventListener('click', onClick, true);
      document.removeEventListener('keydown', onKey, true);
    }

    function onMove(e) {
      const target = document.elementFromPoint(e.clientX, e.clientY);
      if (!target || target === banner || target === highlight) return;
      const r = target.getBoundingClientRect();
      highlight.style.left = `${r.left}px`;
      highlight.style.top = `${r.top}px`;
      highlight.style.width = `${r.width}px`;
      highlight.style.height = `${r.height}px`;
    }

    function onClick(e) {
      e.preventDefault();
      e.stopPropagation();
      const selector = buildCssSelector(e.target);
      cleanup();
      if (selector) {
        customSelectors[field] = selector;
        ext.runtime.sendMessage({
          type: 'selector_picked',
          field,
          selector,
        });
        syncNow(true);
      }
    }

    function onKey(e) {
      if (e.key === 'Escape') {
        cleanup();
      }
    }

    document.addEventListener('mousemove', onMove, true);
    document.addEventListener('click', onClick, true);
    document.addEventListener('keydown', onKey, true);
  }

  // ---- Listeners & Observers ----
  ext.runtime.onMessage.addListener((msg, _sender, sendResponse) => {
    if (!msg || typeof msg !== 'object') return;

    if (msg.type === 'selectors_updated' && msg.selectors) {
      customSelectors = { ...customSelectors, ...msg.selectors };
      syncNow(true);
      sendResponse({ ok: true });
      return true;
    }

    if (msg.type === 'request_sync') {
      if (msg.selectors) {
        customSelectors = { ...customSelectors, ...msg.selectors };
      }
      syncNow(true);
      sendResponse({ ok: true });
      return true;
    }

    if (msg.type === 'inject_message') {
      if (msg.selectors) {
        customSelectors = { ...customSelectors, ...msg.selectors };
      }
      injectAndSend(msg.text || '', msg.requestId);
      sendResponse({ ok: true });
      return true;
    }

    if (msg.type === 'start_picker') {
      startElementPicker(msg.field || 'messageItem');
      sendResponse({ ok: true });
      return true;
    }
  });

  // Watch DOM changes on sakura.fm for new / streaming persona replies
  const observer = new MutationObserver(() => {
    scheduleSync(160);
  });

  observer.observe(document.documentElement, {
    childList: true,
    subtree: true,
    characterData: true,
  });

  // Also detect SPA route changes (switching personas inside sakura.fm)
  let lastHref = location.href;
  setInterval(() => {
    if (location.href !== lastHref) {
      lastHref = location.href;
      lastPersonaTextLen = 0;
      lastSignature = '';
      scheduleSync(300);
    }
  }, 800);

  // Initial sync
  setTimeout(() => syncNow(true), 600);
})();
