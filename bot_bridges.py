"""
Zero-dependency Discord & Telegram two-way bot bridges for Sakura Bridge.
Uses only Python stdlib (urllib + threading) so it runs identically on Linux & Windows.
"""

from __future__ import annotations

import json
import threading
import time
import urllib.error
import urllib.parse
import urllib.request
from typing import Callable

from PyQt6.QtCore import QObject, pyqtSignal

USER_AGENT = "SakuraBridge/1.0 (https://github.com/sakura-bridge)"


def _http_json(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    payload: dict | None = None,
    timeout: float = 15.0,
) -> tuple[int, dict | list | None, str]:
    req_headers = {"User-Agent": USER_AGENT}
    if headers:
        req_headers.update(headers)
    data = None
    if payload is not None:
        data = json.dumps(payload).encode("utf-8")
        req_headers.setdefault("Content-Type", "application/json")

    req = urllib.request.Request(url, data=data, headers=req_headers, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8", errors="replace")
            if not raw.strip():
                return resp.status, {}, ""
            return resp.status, json.loads(raw), ""
    except urllib.error.HTTPError as err:
        body = ""
        try:
            body = err.read().decode("utf-8", errors="replace")
        except Exception:
            pass
        return err.code, None, f"HTTP {err.code}: {body[:160]}"
    except Exception as err:
        return 0, None, str(err)


def _chunk_text(text: str, limit: int) -> list[str]:
    text = (text or "").strip()
    if not text:
        return []
    if len(text) <= limit:
        return [text]
    chunks = []
    while text:
        if len(text) <= limit:
            chunks.append(text)
            break
        split_at = text.rfind("\n", 0, limit)
        if split_at < limit // 2:
            split_at = text.rfind(" ", 0, limit)
        if split_at < limit // 3:
            split_at = limit
        chunks.append(text[:split_at].rstrip())
        text = text[split_at:].lstrip()
    return chunks


class BotBridgeManager(QObject):
    """Manages Telegram & Discord background threads and emits Qt signals on the UI thread."""

    incoming_message = pyqtSignal(str, str, str)  # platform, sender, text
    status_changed = pyqtSignal(str, bool, str)  # platform, connected, info
    telegram_chat_learned = pyqtSignal(str)  # auto-learned chat_id

    def __init__(self, config: dict | None = None, parent=None):
        super().__init__(parent)
        self.config = self._normalize_config(config or {})
        self._stop_event = threading.Event()
        self._tg_thread: threading.Thread | None = None
        self._dc_thread: threading.Thread | None = None
        self._dc_bot_id: str = ""
        self._tg_status = (False, "Disabled")
        self._dc_status = (False, "Disabled")

    @staticmethod
    def _normalize_config(cfg: dict) -> dict:
        tg = cfg.get("telegram") or {}
        dc = cfg.get("discord") or {}
        return {
            "telegram": {
                "enabled": bool(tg.get("enabled", False)),
                "token": str(tg.get("token", "")).strip(),
                "chatId": str(tg.get("chatId", "")).strip(),
            },
            "discord": {
                "enabled": bool(dc.get("enabled", False)),
                "token": str(dc.get("token", "")).strip(),
                "channelId": str(dc.get("channelId", "")).strip(),
                "webhookUrl": str(dc.get("webhookUrl", "")).strip(),
            },
        }

    def start(self):
        self.stop()
        self._stop_event = threading.Event()

        tg = self.config["telegram"]
        if tg["enabled"] and tg["token"]:
            self._tg_thread = threading.Thread(
                target=self._run_telegram_loop,
                args=(self._stop_event, dict(tg)),
                daemon=True,
            )
            self._tg_thread.start()
        else:
            self._set_status("telegram", False, "Disabled")

        dc = self.config["discord"]
        if dc["enabled"] and (dc["token"] or dc["webhookUrl"]):
            self._dc_thread = threading.Thread(
                target=self._run_discord_loop,
                args=(self._stop_event, dict(dc)),
                daemon=True,
            )
            self._dc_thread.start()
        else:
            self._set_status("discord", False, "Disabled")

    def reconfigure(self, config: dict):
        self.config = self._normalize_config(config)
        self.start()

    def stop(self):
        self._stop_event.set()
        self._tg_thread = None
        self._dc_thread = None

    def _set_status(self, platform: str, connected: bool, info: str):
        if platform == "telegram":
            self._tg_status = (connected, info)
        else:
            self._dc_status = (connected, info)
        self.status_changed.emit(platform, connected, info)

    def get_summary(self) -> tuple[bool, str]:
        parts = []
        if self._tg_status[0]:
            parts.append("Telegram")
        if self._dc_status[0]:
            parts.append("Discord")
        if parts:
            return True, " + ".join(parts) + " Connected"
        return False, "Bots Offline"

    # ---- Outgoing: Persona Reply -> Telegram & Discord ----
    def send_persona_reply(self, persona_name: str, text: str, avatar_url: str = ""):
        if not text or not text.strip():
            return
        tg = self.config["telegram"]
        if tg["enabled"] and tg["token"] and tg["chatId"]:
            threading.Thread(
                target=self._send_telegram_text,
                args=(tg["token"], tg["chatId"], f"🌸 {persona_name}:\n{text}"),
                daemon=True,
            ).start()

        dc = self.config["discord"]
        if dc["enabled"] and (dc["webhookUrl"] or (dc["token"] and dc["channelId"])):
            threading.Thread(
                target=self._send_discord_reply,
                args=(dict(dc), persona_name, text, avatar_url),
                daemon=True,
            ).start()

    def _send_telegram_text(self, token: str, chat_id: str, text: str):
        url = f"https://api.telegram.org/bot{token}/sendMessage"
        for chunk in _chunk_text(text, 3900):
            _http_json(url, method="POST", payload={"chat_id": chat_id, "text": chunk})

    def _send_discord_reply(self, dc: dict, persona_name: str, text: str, avatar_url: str):
        webhook = dc.get("webhookUrl", "")
        if webhook:
            for chunk in _chunk_text(text, 1950):
                body = {"content": chunk, "username": persona_name[:80] or "Sakura Persona"}
                if avatar_url and avatar_url.startswith("http"):
                    body["avatar_url"] = avatar_url
                _http_json(webhook, method="POST", payload=body)
            return

        token = dc.get("token", "")
        channel_id = dc.get("channelId", "")
        if token and channel_id:
            url = f"https://discord.com/api/v10/channels/{channel_id}/messages"
            headers = {"Authorization": f"Bot {token}"}
            for i, chunk in enumerate(_chunk_text(text, 1900)):
                prefix = f"**🌸 {persona_name}**\n" if i == 0 else ""
                _http_json(url, method="POST", headers=headers, payload={"content": prefix + chunk})

    # ---- Telegram Polling Loop ----
    def _run_telegram_loop(self, stop_ev: threading.Event, tg: dict):
        token = tg["token"]
        allowed_chat_id = tg["chatId"]
        base = f"https://api.telegram.org/bot{token}"

        code, me, err = _http_json(f"{base}/getMe", timeout=10)
        if code != 200 or not isinstance(me, dict) or not me.get("ok"):
            self._set_status("telegram", False, f"Auth failed: {err or 'Invalid token'}")
            return

        bot_user = me.get("result", {}).get("username", "bot")
        self._set_status(
            "telegram",
            True,
            f"@{bot_user}" + ("" if allowed_chat_id else " (send /start to bind chat)"),
        )

        # Skip old updates on startup
        offset = 0
        code, init_upd, _ = _http_json(f"{base}/getUpdates?timeout=0&limit=10", timeout=10)
        if code == 200 and isinstance(init_upd, dict):
            results = init_upd.get("result") or []
            if results:
                offset = results[-1]["update_id"] + 1

        while not stop_ev.is_set():
            code, upd, err = _http_json(
                f"{base}/getUpdates?timeout=15&offset={offset}", timeout=22
            )
            if stop_ev.is_set():
                break
            if code != 200 or not isinstance(upd, dict):
                time.sleep(2.5)
                continue

            for item in upd.get("result") or []:
                offset = max(offset, item.get("update_id", 0) + 1)
                msg = item.get("message") or item.get("edited_message")
                if not isinstance(msg, dict):
                    continue
                text = (msg.get("text") or "").strip()
                if not text:
                    continue
                cid = str(msg.get("chat", {}).get("id", ""))
                sender = msg.get("from", {}).get("first_name") or "Telegram"

                if not allowed_chat_id and cid:
                    allowed_chat_id = cid
                    self.config["telegram"]["chatId"] = cid
                    self.telegram_chat_learned.emit(cid)
                    self._set_status("telegram", True, f"@{bot_user} (chat {cid})")

                if allowed_chat_id and cid != allowed_chat_id:
                    continue

                if text.startswith("/start"):
                    self._send_telegram_text(
                        token,
                        cid,
                        "🌸 Connected to Sakura Bridge! Send any message here to chat with your active sakura.fm persona.",
                    )
                    continue

                self.incoming_message.emit("telegram", sender, text)

    # ---- Discord Polling Loop ----
    def _run_discord_loop(self, stop_ev: threading.Event, dc: dict):
        token = dc.get("token", "")
        channel_id = dc.get("channelId", "")
        webhook = dc.get("webhookUrl", "")

        # Webhook-only mode (1-way persona output forwarding)
        if not token:
            if webhook:
                self._set_status("discord", True, "Webhook Ready (output only)")
            else:
                self._set_status("discord", False, "Missing token or webhook")
            return

        headers = {"Authorization": f"Bot {token}"}
        code, me, err = _http_json(
            "https://discord.com/api/v10/users/@me", headers=headers, timeout=10
        )
        if code != 200 or not isinstance(me, dict):
            self._set_status("discord", False, f"Auth failed: {err or 'Invalid token'}")
            return

        bot_id = str(me.get("id", ""))
        bot_name = me.get("username", "DiscordBot")
        self._dc_bot_id = bot_id

        if not channel_id:
            self._set_status("discord", True, f"{bot_name} (add Channel ID for 2-way)")
            return

        self._set_status("discord", True, f"{bot_name} (#{channel_id[-4:]})")

        # Seed latest message ID so we don't replay history
        last_id = None
        code, init_msgs, _ = _http_json(
            f"https://discord.com/api/v10/channels/{channel_id}/messages?limit=1",
            headers=headers,
            timeout=10,
        )
        if code == 200 and isinstance(init_msgs, list) and init_msgs:
            last_id = init_msgs[0].get("id")

        while not stop_ev.is_set():
            stop_ev.wait(2.0)
            if stop_ev.is_set():
                break

            q = f"?after={last_id}&limit=10" if last_id else "?limit=5"
            code, msgs, err = _http_json(
                f"https://discord.com/api/v10/channels/{channel_id}/messages{q}",
                headers=headers,
                timeout=10,
            )
            if code != 200 or not isinstance(msgs, list):
                if code in (401, 403):
                    self._set_status("discord", False, f"Channel access error ({code})")
                    return
                continue

            # Discord returns newest first; process oldest -> newest
            for m in reversed(msgs):
                mid = m.get("id")
                if mid:
                    last_id = mid
                author = m.get("author") or {}
                if author.get("bot") or str(author.get("id", "")) == bot_id:
                    continue
                content = (m.get("content") or "").strip()
                if not content:
                    continue
                sender = author.get("global_name") or author.get("username") or "Discord"
                self.incoming_message.emit("discord", sender, content)
