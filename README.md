# 🌸 Sakura Bridge — Persona Studio

A sleek native desktop app (Linux & Windows) + Firefox/Chrome browser extension that reads your live **sakura.fm** persona chats, lets you reply from a calm custom UI, and connects two-way **Discord & Telegram bots** directly to your active persona.

## Features
- **Native Desktop App (PyQt6):** Works on **Windows** and **Linux** with custom-painted animated falling sakura petals, 3 themes (*Midnight*, *Hanami*, *Dusk*), and circular character PFP cards.
- **Live Persona Streaming & Two-Way Input:** Mirrors incoming replies in real time via a local WebSocket + HTTP fallback bridge (`127.0.0.1:4782` / `4783`), and pastes your inputs directly back into `sakura.fm`.
- **Discord & Telegram Bot Integration (2-Way, Zero Extra Packages):**
  - **Telegram:** Paste your `@BotFather` token, enable, and send `/start` to auto-bind your chat ID. Persona replies forward to Telegram and your Telegram messages paste straight into `sakura.fm`.
  - **Discord:** Paste a Discord Bot Token + Channel ID (with *Message Content Intent* enabled) for 2-way chat, and optionally add a Discord Webhook URL so the persona replies with their real name & PFP!
- **Persona-Only Filter, Roleplay Formatting & DOM Calibrator:** One-click *Persona Only* filter, `*action*` italics, Markdown export, Interactive Preview Mode, and a point-and-click element picker.

## Quick Start

### Windows
1. Install Python 3.10+ (with `Add Python to PATH`).
2. Double-click `start.bat` (auto-installs `PyQt6` if needed and launches Sakura Bridge).

### Linux
```bash
pip install -r requirements.txt
./start.sh
```

### Browser Extension (Firefox / Chrome / Brave / Edge)
- **Firefox:** Open `about:debugging#/runtime/this-firefox` → **Load Temporary Add-on…** → select `extension/manifest.json`.
- **Chrome / Brave / Edge:** Open `chrome://extensions` → enable **Developer mode** → **Load unpacked** → select the `extension` folder.
- Open or refresh your persona chat on **sakura.fm**.

## Security Note
Your bot tokens and custom selectors are stored locally in `data/state.json`, which is listed in `.gitignore` and never committed to git.
