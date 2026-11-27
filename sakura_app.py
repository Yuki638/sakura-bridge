#!/usr/bin/env python3
"""
Sakura Bridge — Native PyQt6 Desktop Application
Aesthetic local persona studio that connects directly to the Sakura Bridge
browser extension over ws://127.0.0.1:4782.
"""

import html
import json
import math
import os
import random
import re
import sys
import threading
import time
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

from PyQt6.QtCore import (
    QEasingCurve,
    QPointF,
    QRectF,
    Qt,
    QTimer,
    QUrl,
    pyqtSignal,
)
from PyQt6.QtGui import (
    QBrush,
    QColor,
    QFont,
    QIcon,
    QKeyEvent,
    QLinearGradient,
    QPainter,
    QPainterPath,
    QPen,
    QPixmap,
    QRadialGradient,
)
from PyQt6.QtNetwork import QHostAddress, QNetworkAccessManager, QNetworkRequest
from PyQt6.QtWebSockets import QWebSocket, QWebSocketServer
from PyQt6.QtWidgets import (
    QApplication,
    QCheckBox,
    QDialog,
    QFileDialog,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMainWindow,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QStackedWidget,
    QTabWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from bot_bridges import BotBridgeManager

APP_DIR = Path(__file__).resolve().parent
DATA_DIR = APP_DIR / "data"
STATE_FILE = DATA_DIR / "state.json"
ICON_PATH = APP_DIR / "public" / "favicon.svg"
EXT_DIR = APP_DIR / "extension"
WS_PORT = int(os.environ.get("SAKURA_PORT", "4782"))
HTTP_PORT = int(os.environ.get("SAKURA_HTTP_PORT", str(WS_PORT + 1 if WS_PORT > 0 else 0)))

THEMES = {
    "midnight": {
        "name": "Midnight",
        "bg_top": "#0d0914",
        "bg_mid": "#170f24",
        "bg_bot": "#100a19",
        "orb_a": (255, 118, 174, 42),
        "orb_b": (162, 108, 255, 36),
        "petal_a": (255, 184, 214, 145),
        "petal_b": (255, 134, 180, 110),
        "glass": "rgba(24, 17, 37, 212)",
        "glass_elev": "rgba(38, 26, 56, 224)",
        "border": "rgba(255, 182, 213, 40)",
        "border_strong": "rgba(255, 168, 206, 86)",
        "text": "#fdf4f8",
        "text_sec": "#cbb8cb",
        "text_muted": "#927d9b",
        "accent": "#ff8fb8",
        "accent_strong": "#ff699f",
        "accent_soft": "rgba(255, 143, 184, 42)",
        "persona_bg": "rgba(42, 30, 62, 232)",
        "persona_border": "rgba(255, 176, 210, 52)",
        "user_bg": "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #ff7aa8, stop:1 #d45d9b)",
        "user_text": "#ffffff",
        "action_color": "#ffb7d5",
    },
    "hanami": {
        "name": "Hanami",
        "bg_top": "#fff8fa",
        "bg_mid": "#fdeef4",
        "bg_bot": "#f9e8f0",
        "orb_a": (255, 168, 204, 72),
        "orb_b": (255, 206, 222, 85),
        "petal_a": (244, 126, 172, 135),
        "petal_b": (255, 166, 202, 110),
        "glass": "rgba(255, 255, 255, 214)",
        "glass_elev": "rgba(255, 255, 255, 242)",
        "border": "rgba(226, 126, 165, 62)",
        "border_strong": "rgba(226, 102, 149, 115)",
        "text": "#2b1727",
        "text_sec": "#684960",
        "text_muted": "#9b7a93",
        "accent": "#e5588c",
        "accent_strong": "#d43f77",
        "accent_soft": "rgba(229, 88, 140, 32)",
        "persona_bg": "rgba(255, 255, 255, 242)",
        "persona_border": "rgba(232, 152, 184, 86)",
        "user_bg": "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #ee6697, stop:1 #d44d86)",
        "user_text": "#ffffff",
        "action_color": "#b64073",
    },
    "dusk": {
        "name": "Dusk",
        "bg_top": "#080a14",
        "bg_mid": "#111329",
        "bg_bot": "#0c0d1c",
        "orb_a": (168, 118, 255, 48),
        "orb_b": (255, 122, 178, 36),
        "petal_a": (214, 176, 255, 125),
        "petal_b": (255, 152, 202, 105),
        "glass": "rgba(18, 21, 42, 214)",
        "glass_elev": "rgba(29, 34, 64, 228)",
        "border": "rgba(190, 166, 255, 42)",
        "border_strong": "rgba(198, 158, 255, 92)",
        "text": "#f4f2ff",
        "text_sec": "#bbb6d6",
        "text_muted": "#827ea3",
        "accent": "#c89bff",
        "accent_strong": "#b278ff",
        "accent_soft": "rgba(200, 155, 255, 42)",
        "persona_bg": "rgba(31, 36, 68, 232)",
        "persona_border": "rgba(198, 164, 255, 52)",
        "user_bg": "qlineargradient(x1:0, y1:0, x2:1, y2:1, stop:0 #b87dff, stop:1 #e06ca8)",
        "user_text": "#ffffff",
        "action_color": "#d9b8ff",
    },
}


def load_state():
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    if STATE_FILE.exists():
        try:
            return json.loads(STATE_FILE.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {
        "theme": "midnight",
        "petals": True,
        "selectors": {
            "messageItem": "",
            "personaText": "",
            "inputBox": "",
            "sendButton": "",
        },
        "bots": {
            "telegram": {"enabled": False, "token": "", "chatId": ""},
            "discord": {"enabled": False, "token": "", "channelId": "", "webhookUrl": ""},
        },
    }


def save_state(state_obj):
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    try:
        STATE_FILE.write_text(json.dumps(state_obj, indent=2), encoding="utf-8")
    except Exception:
        pass


def format_rp_html(text: str, action_color: str, is_user: bool = False) -> str:
    escaped = html.escape(text or "")
    escaped = re.sub(r"\*\*([^*]+)\*\*", r"<b>\1</b>", escaped)
    act_col = "rgba(255,255,255,0.9)" if is_user else action_color
    escaped = re.sub(
        r"\*([^*\n]+)\*",
        rf'<i style="color:{act_col};">*\1*</i>',
        escaped,
    )
    return escaped.replace("\n", "<br>")


def make_circular_pixmap(source: QPixmap, size: int) -> QPixmap:
    """Scale and crop a QPixmap into a crisp anti-aliased circle."""
    scaled = source.scaled(
        size,
        size,
        Qt.AspectRatioMode.KeepAspectRatioByExpanding,
        Qt.TransformationMode.SmoothTransformation,
    )
    x = (scaled.width() - size) // 2
    y = (scaled.height() - size) // 2
    cropped = scaled.copy(x, y, size, size)

    out = QPixmap(size, size)
    out.fill(Qt.GlobalColor.transparent)
    p = QPainter(out)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    path = QPainterPath()
    path.addEllipse(0, 0, size, size)
    p.setClipPath(path)
    p.drawPixmap(0, 0, cropped)
    p.end()
    return out


class PersonaCard(QFrame):
    clicked = pyqtSignal(str)

    def __init__(self, chat_id: str, name: str, preview: str, avatar_pm: QPixmap | None, active: bool, theme: dict, parent=None):
        super().__init__(parent)
        self.chat_id = chat_id
        self.setObjectName("personaCard")
        self.setProperty("active", "true" if active else "false")
        self.setCursor(Qt.CursorShape.PointingHandCursor)

        row = QHBoxLayout(self)
        row.setContentsMargins(10, 9, 10, 9)
        row.setSpacing(11)

        av = QLabel()
        av.setFixedSize(42, 42)
        av.setAlignment(Qt.AlignmentFlag.AlignCenter)
        if avatar_pm is not None and not avatar_pm.isNull():
            av.setPixmap(make_circular_pixmap(avatar_pm, 42))
            av.setStyleSheet(f"border-radius: 21px; background: transparent; border: 1px solid {theme['border_strong']};")
        else:
            av.setText((name or "🌸")[:1].upper())
            av.setStyleSheet(
                f"border-radius: 21px; background: {theme['accent_soft']}; "
                f"border: 1px solid {theme['border_strong']}; font-size: 16px; font-weight: 700; color: {theme['accent']};"
            )

        info = QVBoxLayout()
        info.setContentsMargins(0, 0, 0, 0)
        info.setSpacing(2)

        name_lbl = QLabel(name)
        name_lbl.setStyleSheet(
            f"font-size: 14px; font-weight: 700; color: {theme['text']}; background: transparent;"
        )
        name_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

        prev_lbl = QLabel(preview)
        prev_lbl.setStyleSheet(
            f"font-size: 12px; color: {theme['text_muted']}; background: transparent;"
        )
        prev_lbl.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)

        info.addWidget(name_lbl)
        info.addWidget(prev_lbl)

        row.addWidget(av)
        row.addLayout(info, 1)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self.chat_id)
        super().mousePressEvent(event)


# =====================================================================
# Ambient Animated Sakura Petals Canvas Background
# =====================================================================
class SakuraBackdrop(QWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.theme_key = "midnight"
        self.petals_enabled = True
        self.petals = []
        self._bg_cache: QPixmap | None = None
        self._bg_cache_key = None
        self._init_petals()

        self._timer = QTimer(self)
        self._timer.timeout.connect(self._tick)
        self._timer.start(55)  # smooth & ultra-low CPU

    def _init_petals(self):
        self.petals = [self._make_petal(random_y=True) for _ in range(16)]

    def _make_petal(self, random_y=False):
        w = max(self.width(), 1100)
        h = max(self.height(), 720)
        return {
            "x": random.uniform(0, w),
            "y": random.uniform(0, h) if random_y else random.uniform(-40, -10),
            "size": random.uniform(5.5, 11.0),
            "vy": random.uniform(0.7, 1.5),
            "vx": random.uniform(-0.35, 0.45),
            "sway": random.uniform(0, math.tau),
            "sway_v": random.uniform(0.02, 0.04),
            "rot": random.uniform(0, 360),
            "rot_v": random.uniform(-1.5, 1.5),
            "alt": random.random() > 0.5,
        }

    def set_theme(self, theme_key: str):
        self.theme_key = theme_key
        self._bg_cache = None
        self.update()

    def set_petals_enabled(self, enabled: bool):
        self.petals_enabled = enabled
        self.update()

    def _ensure_bg_cache(self):
        key = (self.theme_key, self.width(), self.height())
        if self._bg_cache is not None and self._bg_cache_key == key:
            return
        w = max(self.width(), 1)
        h = max(self.height(), 1)
        t = THEMES[self.theme_key]
        pm = QPixmap(w, h)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)

        grad = QLinearGradient(0, 0, w, h)
        grad.setColorAt(0.0, QColor(t["bg_top"]))
        grad.setColorAt(0.52, QColor(t["bg_mid"]))
        grad.setColorAt(1.0, QColor(t["bg_bot"]))
        p.fillRect(0, 0, w, h, grad)

        orb1 = QRadialGradient(w * 0.14, h * 0.18, w * 0.42)
        orb1.setColorAt(0.0, QColor(*t["orb_a"]))
        orb1.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(0, 0, w, h, orb1)

        orb2 = QRadialGradient(w * 0.85, h * 0.82, w * 0.44)
        orb2.setColorAt(0.0, QColor(*t["orb_b"]))
        orb2.setColorAt(1.0, QColor(0, 0, 0, 0))
        p.fillRect(0, 0, w, h, orb2)
        p.end()

        self._bg_cache = pm
        self._bg_cache_key = key

    def _tick(self):
        if not self.petals_enabled:
            return
        w = max(self.width(), 1)
        h = max(self.height(), 1)
        for p in self.petals:
            p["y"] += p["vy"]
            p["sway"] += p["sway_v"]
            p["x"] += p["vx"] + math.sin(p["sway"]) * 0.55
            p["rot"] = (p["rot"] + p["rot_v"]) % 360
            if p["y"] > h + 24 or p["x"] < -30 or p["x"] > w + 30:
                p.update(self._make_petal(random_y=False))
        self.update()

    def paintEvent(self, event):
        self._ensure_bg_cache()
        painter = QPainter(self)
        if self._bg_cache is not None:
            painter.drawPixmap(0, 0, self._bg_cache)

        if self.petals_enabled:
            t = THEMES[self.theme_key]
            painter.setRenderHint(QPainter.RenderHint.Antialiasing)
            col_a = QColor(*t["petal_a"])
            col_b = QColor(*t["petal_b"])
            painter.setPen(Qt.PenStyle.NoPen)
            for p in self.petals:
                painter.save()
                painter.translate(p["x"], p["y"])
                painter.rotate(p["rot"])
                s = p["size"]
                path = QPainterPath()
                path.moveTo(0, -s)
                path.cubicTo(s * 0.85, -s * 0.4, s * 0.65, s * 0.7, 0, s)
                path.cubicTo(-s * 0.65, s * 0.7, -s * 0.85, -s * 0.4, 0, -s)
                painter.fillPath(path, col_a if p["alt"] else col_b)
                painter.restore()


# =====================================================================
# Built-In WebSocket Bridge Server (connects directly to browser ext)
# =====================================================================
class ExtensionBridgeServer(QWidget):
    extension_status_changed = pyqtSignal(bool, int)
    chat_updated = pyqtSignal(dict)
    chat_removed = pyqtSignal(str)
    send_result_received = pyqtSignal(dict)
    selector_picked = pyqtSignal(str, str)
    _http_message_arrived = pyqtSignal(str)
    _http_seen = pyqtSignal()

    def __init__(self, port: int, selectors: dict, parent=None):
        super().__init__(parent)
        self.port = port
        self.selectors = dict(selectors)
        self.clients: list[QWebSocket] = []
        self.active_chats: dict[str, dict] = {}
        self._http_queue: list[dict] = []
        self._http_lock = threading.Lock()
        self._http_last_seen = 0.0
        self._http_connected = False
        self._http_server = None

        self._http_message_arrived.connect(lambda raw: self._on_message(None, raw))
        self._http_seen.connect(self._mark_http_alive)

        self.server = QWebSocketServer(
            "SakuraBridge", QWebSocketServer.SslMode.NonSecureMode, self
        )
        self.listening = self.server.listen(QHostAddress.SpecialAddress.LocalHost, port)
        if self.listening:
            self.server.newConnection.connect(self._on_new_connection)

        self._start_http_bridge()

        # Expire HTTP extension presence if no poll for 5 seconds
        self._http_watch = QTimer(self)
        self._http_watch.timeout.connect(self._check_http_timeout)
        self._http_watch.start(2000)

    def _start_http_bridge(self):
        bridge = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, _fmt, *_args):
                pass

            def _cors(self):
                self.send_header("Access-Control-Allow-Origin", "*")
                self.send_header("Access-Control-Allow-Methods", "GET, POST, OPTIONS")
                self.send_header("Access-Control-Allow-Headers", "Content-Type")

            def do_OPTIONS(self):
                self.send_response(204)
                self._cors()
                self.end_headers()

            def do_GET(self):
                if self.path.startswith("/poll"):
                    bridge._http_seen.emit()
                    with bridge._http_lock:
                        cmds = list(bridge._http_queue)
                        bridge._http_queue.clear()
                    body = json.dumps({"ok": True, "commands": cmds}).encode("utf-8")
                    self.send_response(200)
                    self._cors()
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.send_response(404)
                self._cors()
                self.end_headers()

            def do_POST(self):
                if self.path.startswith("/event"):
                    length = int(self.headers.get("Content-Length", "0"))
                    raw = self.rfile.read(length).decode("utf-8", errors="replace")
                    bridge._http_seen.emit()
                    bridge._http_message_arrived.emit(raw)
                    with bridge._http_lock:
                        cmds = list(bridge._http_queue)
                        bridge._http_queue.clear()
                    body = json.dumps({"ok": True, "commands": cmds}).encode("utf-8")
                    self.send_response(200)
                    self._cors()
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(body)))
                    self.end_headers()
                    self.wfile.write(body)
                    return
                self.send_response(404)
                self._cors()
                self.end_headers()

        try:
            self._http_server = ThreadingHTTPServer(("127.0.0.1", HTTP_PORT), Handler)
            self._http_server.daemon_threads = True
            t = threading.Thread(target=self._http_server.serve_forever, daemon=True)
            t.start()
        except Exception:
            self._http_server = None

    def _mark_http_alive(self):
        self._http_last_seen = time.time()
        if not self._http_connected:
            self._http_connected = True
            self._emit_status()

    def _check_http_timeout(self):
        if self._http_connected and (time.time() - self._http_last_seen) > 5.0:
            self._http_connected = False
            self._emit_status()

    def _emit_status(self):
        count = len(self.clients) + (1 if self._http_connected else 0)
        self.extension_status_changed.emit(count > 0, count)

    def _on_new_connection(self):
        ws = self.server.nextPendingConnection()
        if not ws:
            return
        self.clients.append(ws)
        ws.textMessageReceived.connect(lambda raw, s=ws: self._on_message(s, raw))
        ws.disconnected.connect(lambda s=ws: self._on_disconnected(s))

        # Immediately send saved custom selectors
        self._send(ws, {"type": "selectors_updated", "selectors": self.selectors})
        self._emit_status()

    def _on_disconnected(self, ws: QWebSocket):
        if ws in self.clients:
            self.clients.remove(ws)
        ws.deleteLater()
        self._emit_status()

    def _send(self, ws: QWebSocket, payload: dict):
        try:
            ws.sendTextMessage(json.dumps(payload))
        except Exception:
            pass

    def broadcast(self, payload: dict):
        for ws in list(self.clients):
            self._send(ws, payload)
        if self._http_connected:
            with self._http_lock:
                self._http_queue.append(payload)

    def _on_message(self, _ws: QWebSocket | None, raw: str):
        try:
            msg = json.loads(raw)
        except Exception:
            return

        mtype = msg.get("type")
        if mtype == "chat_sync":
            key = str(msg.get("chatId") or msg.get("tabId") or "default")
            entry = {
                "tabId": msg.get("tabId"),
                "chatId": key,
                "url": msg.get("url") or "",
                "personaName": msg.get("personaName") or "Sakura Persona",
                "personaAvatar": msg.get("personaAvatar") or "",
                "messages": msg.get("messages") if isinstance(msg.get("messages"), list) else [],
                "isStreaming": bool(msg.get("isStreaming")),
                "lastUpdated": time.time(),
            }
            self.active_chats[key] = entry
            self.chat_updated.emit(entry)

        elif mtype == "tab_closed":
            tab_id = msg.get("tabId")
            chat_id = msg.get("chatId")
            for k in list(self.active_chats.keys()):
                c = self.active_chats[k]
                if c.get("tabId") == tab_id or k == chat_id:
                    del self.active_chats[k]
                    self.chat_removed.emit(k)

        elif mtype == "send_result":
            self.send_result_received.emit(msg)

        elif mtype == "selector_picked":
            field = msg.get("field")
            sel = msg.get("selector")
            if field and isinstance(sel, str):
                self.selectors[field] = sel
                self.broadcast({"type": "selectors_updated", "selectors": self.selectors})
                self.selector_picked.emit(field, sel)

    def inject_message(self, chat_id: str, text: str, request_id: str) -> bool:
        if not self.clients and not self._http_connected:
            return False
        chat = self.active_chats.get(str(chat_id))
        self.broadcast(
            {
                "type": "inject_message",
                "requestId": request_id,
                "chatId": chat_id,
                "tabId": chat.get("tabId") if chat else None,
                "text": text,
            }
        )
        return True

    def request_sync(self, chat_id: str | None = None):
        self.broadcast({"type": "request_sync", "chatId": chat_id})

    def update_selectors(self, selectors: dict):
        self.selectors = dict(selectors)
        self.broadcast({"type": "selectors_updated", "selectors": self.selectors})

    def start_picker(self, field: str, chat_id: str | None = None):
        chat = self.active_chats.get(str(chat_id)) if chat_id else None
        self.broadcast(
            {
                "type": "start_picker",
                "field": field,
                "tabId": chat.get("tabId") if chat else None,
            }
        )

    def close_server(self):
        self._http_watch.stop()
        if self._http_server:
            try:
                self._http_server.shutdown()
                self._http_server.server_close()
            except Exception:
                pass
        for ws in list(self.clients):
            ws.close()
        self.server.close()


# =====================================================================
# Custom Composer Input (Enter sends, Shift+Enter newline)
# =====================================================================
class ComposerTextEdit(QTextEdit):
    send_triggered = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self.setAcceptRichText(False)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setFixedHeight(44)
        self.textChanged.connect(self._adjust_height)

    def _adjust_height(self):
        doc_h = int(self.document().size().height()) + 14
        self.setFixedHeight(max(44, min(doc_h, 140)))

    def keyPressEvent(self, event: QKeyEvent):
        if event.key() in (Qt.Key.Key_Return, Qt.Key.Key_Enter) and not (
            event.modifiers() & Qt.KeyboardModifier.ShiftModifier
        ):
            event.accept()
            self.send_triggered.emit()
            return
        super().keyPressEvent(event)


# =====================================================================
# Setup & DOM Calibrator Dialog
# =====================================================================
class SetupDialog(QDialog):
    selectors_saved = pyqtSignal(dict)
    bots_saved = pyqtSignal(dict)
    pick_requested = pyqtSignal(str)

    def __init__(
        self,
        selectors: dict,
        bots_cfg: dict,
        bot_statuses: dict,
        theme_key: str,
        start_tab: int = 0,
        parent=None,
    ):
        super().__init__(parent)
        self.setWindowTitle("Sakura Bridge — Settings, Bots & Calibrator")
        self.resize(580, 540)
        self.inputs = {}

        t = THEMES[theme_key]
        self.setStyleSheet(
            f"""
            QDialog {{
                background: {t['bg_mid']};
                color: {t['text']};
                font-family: 'Plus Jakarta Sans', 'Inter', 'Noto Sans', 'Segoe UI', sans-serif;
            }}
            QTabWidget::pane {{
                border: 1px solid {t['border']};
                border-radius: 14px;
                background: {t['glass']};
                padding: 12px;
            }}
            QTabBar::tab {{
                background: transparent;
                color: {t['text_muted']};
                padding: 8px 14px;
                border-radius: 10px;
                font-weight: 600;
                margin-right: 6px;
            }}
            QTabBar::tab:selected {{
                background: {t['accent_soft']};
                color: {t['text']};
                border: 1px solid {t['border_strong']};
            }}
            QLabel {{ color: {t['text_sec']}; }}
            QCheckBox {{
                color: {t['text']};
                font-weight: 700;
                spacing: 8px;
            }}
            QLineEdit {{
                background: {t['glass_elev']};
                color: {t['text']};
                border: 1px solid {t['border']};
                border-radius: 10px;
                padding: 8px 10px;
                font-family: monospace;
                font-size: 12px;
            }}
            QLineEdit:focus {{ border-color: {t['accent']}; }}
            QPushButton {{
                background: {t['accent_soft']};
                color: {t['text']};
                border: 1px solid {t['border_strong']};
                border-radius: 10px;
                padding: 8px 14px;
                font-weight: 600;
            }}
            QPushButton:hover {{
                background: {t['accent']};
                color: #ffffff;
            }}
            """
        )

        root = QVBoxLayout(self)
        root.setContentsMargins(18, 18, 18, 18)
        root.setSpacing(12)

        tabs = QTabWidget()
        root.addWidget(tabs)

        # Tab 0: Extension Setup
        tab_setup = QWidget()
        sl = QVBoxLayout(tab_setup)
        sl.setSpacing(12)

        path_lbl = QLabel("<b>Extension Folder Path</b>")
        sl.addWidget(path_lbl)

        path_row = QHBoxLayout()
        path_edit = QLineEdit(str(EXT_DIR))
        path_edit.setReadOnly(True)
        copy_btn = QPushButton("Copy Path")
        copy_btn.clicked.connect(lambda: QApplication.clipboard().setText(str(EXT_DIR)))
        path_row.addWidget(path_edit)
        path_row.addWidget(copy_btn)
        sl.addLayout(path_row)

        guide = QLabel(
            f"<div style='line-height:1.6;'>"
            f"<p><b style='color:{t['text']};'>🦊 Firefox</b><br>"
            f"1. Open <code style='color:{t['accent']};'>about:debugging#/runtime/this-firefox</code><br>"
            f"2. Click <b>Load Temporary Add-on…</b><br>"
            f"3. Select <code style='color:{t['accent']};'>manifest.json</code> inside the extension folder above.<br>"
            f"4. Open or refresh your persona chat on <b>sakura.fm</b>.</p>"
            f"<p><b style='color:{t['text']};'>🌐 Chrome / Brave / Edge</b><br>"
            f"1. Open <code style='color:{t['accent']};'>chrome://extensions</code> and enable <b>Developer mode</b>.<br>"
            f"2. Click <b>Load unpacked</b> and pick the extension folder above.<br>"
            f"3. Open or refresh your persona chat on <b>sakura.fm</b>.</p>"
            f"</div>"
        )
        guide.setWordWrap(True)
        guide.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        sl.addWidget(guide)
        sl.addStretch()
        tabs.addTab(tab_setup, "Extension Setup")

        # Tab 1: DOM Calibrator
        tab_cal = QWidget()
        cl = QVBoxLayout(tab_cal)
        cl.setSpacing(10)

        intro = QLabel(
            "Sakura Bridge auto-detects chat bubbles and the input box automatically. "
            "If sakura.fm changes its layout, click <b>Pick on Page</b> and click the element on your Sakura tab."
        )
        intro.setWordWrap(True)
        cl.addWidget(intro)

        fields = [
            ("messageItem", "Message Bubble Selector", "Auto-detect (e.g. [data-message-id])"),
            ("personaText", "Message Text Selector (optional)", "Auto-detect (e.g. .prose)"),
            ("inputBox", "Chat Input Box Selector", "Auto-detect (e.g. textarea)"),
            ("sendButton", "Send Button Selector", "Auto-detect (e.g. button[type=submit])"),
        ]
        for key, label, placeholder in fields:
            lbl = QLabel(f"<b>{label}</b>")
            cl.addWidget(lbl)
            row = QHBoxLayout()
            inp = QLineEdit(selectors.get(key, ""))
            inp.setPlaceholderText(placeholder)
            pick_btn = QPushButton("Pick on Page")
            pick_btn.clicked.connect(lambda _c=False, k=key: self.pick_requested.emit(k))
            row.addWidget(inp)
            row.addWidget(pick_btn)
            cl.addLayout(row)
            self.inputs[key] = inp

        cl.addStretch()
        btn_row = QHBoxLayout()
        reset_btn = QPushButton("Reset to Auto")
        reset_btn.clicked.connect(self._reset)
        save_btn = QPushButton("Save Selectors")
        save_btn.clicked.connect(self._save)
        btn_row.addStretch()
        btn_row.addWidget(reset_btn)
        btn_row.addWidget(save_btn)
        cl.addLayout(btn_row)
        tabs.addTab(tab_cal, "DOM Calibrator")

        # Tab 2: Discord & Telegram Bots
        tab_bots = QWidget()
        bl = QVBoxLayout(tab_bots)
        bl.setSpacing(10)

        tg_cfg = (bots_cfg or {}).get("telegram") or {}
        dc_cfg = (bots_cfg or {}).get("discord") or {}

        # Telegram Section
        self.tg_enabled = QCheckBox("✈  Enable Telegram Bot (2-Way)")
        self.tg_enabled.setChecked(bool(tg_cfg.get("enabled", False)))
        tg_st = bot_statuses.get("telegram", "Disabled")
        tg_status_lbl = QLabel(f"Status: <b style='color:{t['accent']};'>{html.escape(str(tg_st))}</b>")
        tg_head = QHBoxLayout()
        tg_head.addWidget(self.tg_enabled)
        tg_head.addStretch()
        tg_head.addWidget(tg_status_lbl)
        bl.addLayout(tg_head)

        self.tg_token = QLineEdit(tg_cfg.get("token", ""))
        self.tg_token.setEchoMode(QLineEdit.EchoMode.Password)
        self.tg_token.setPlaceholderText("Telegram Bot Token (from @BotFather)")
        bl.addWidget(self.tg_token)

        self.tg_chat_id = QLineEdit(tg_cfg.get("chatId", ""))
        self.tg_chat_id.setPlaceholderText("Telegram Chat ID (leave blank — auto-binds on /start)")
        bl.addWidget(self.tg_chat_id)

        # Divider
        div = QFrame()
        div.setFrameShape(QFrame.Shape.HLine)
        div.setStyleSheet(f"color: {t['border']};")
        bl.addWidget(div)

        # Discord Section
        self.dc_enabled = QCheckBox("🎮  Enable Discord Bot / Webhook (2-Way)")
        self.dc_enabled.setChecked(bool(dc_cfg.get("enabled", False)))
        dc_st = bot_statuses.get("discord", "Disabled")
        dc_status_lbl = QLabel(f"Status: <b style='color:{t['accent']};'>{html.escape(str(dc_st))}</b>")
        dc_head = QHBoxLayout()
        dc_head.addWidget(self.dc_enabled)
        dc_head.addStretch()
        dc_head.addWidget(dc_status_lbl)
        bl.addLayout(dc_head)

        self.dc_token = QLineEdit(dc_cfg.get("token", ""))
        self.dc_token.setEchoMode(QLineEdit.EchoMode.Password)
        self.dc_token.setPlaceholderText("Discord Bot Token (enable Message Content Intent in Dev Portal)")
        bl.addWidget(self.dc_token)

        self.dc_channel = QLineEdit(dc_cfg.get("channelId", ""))
        self.dc_channel.setPlaceholderText("Discord Channel ID (for 2-way chat)")
        bl.addWidget(self.dc_channel)

        self.dc_webhook = QLineEdit(dc_cfg.get("webhookUrl", ""))
        self.dc_webhook.setPlaceholderText("Discord Webhook URL (optional — replies use persona name & PFP!)")
        bl.addWidget(self.dc_webhook)

        bot_hint = QLabel(
            "Persona replies are forwarded automatically once finished. Any message you send to "
            "the bot in Telegram or your Discord channel is pasted straight into your active sakura.fm chat!"
        )
        bot_hint.setWordWrap(True)
        bot_hint.setStyleSheet(f"font-size: 11px; color: {t['text_muted']};")
        bl.addWidget(bot_hint)

        bl.addStretch()
        bot_btn_row = QHBoxLayout()
        bot_btn_row.addStretch()
        save_bots_btn = QPushButton("Save & Connect Bots")
        save_bots_btn.clicked.connect(self._save_bots)
        bot_btn_row.addWidget(save_bots_btn)
        bl.addLayout(bot_btn_row)

        tabs.addTab(tab_bots, "Discord & Telegram")
        tabs.setCurrentIndex(start_tab)

    def update_field(self, field: str, selector: str):
        if field in self.inputs:
            self.inputs[field].setText(selector)

    def _reset(self):
        for inp in self.inputs.values():
            inp.setText("")
        self._save()

    def _save(self):
        result = {k: inp.text().strip() for k, inp in self.inputs.items()}
        self.selectors_saved.emit(result)
        self.accept()

    def _save_bots(self):
        cfg = {
            "telegram": {
                "enabled": self.tg_enabled.isChecked(),
                "token": self.tg_token.text().strip(),
                "chatId": self.tg_chat_id.text().strip(),
            },
            "discord": {
                "enabled": self.dc_enabled.isChecked(),
                "token": self.dc_token.text().strip(),
                "channelId": self.dc_channel.text().strip(),
                "webhookUrl": self.dc_webhook.text().strip(),
            },
        }
        self.bots_saved.emit(cfg)
        self.accept()


# =====================================================================
# Main Native Desktop Window
# =====================================================================
class SakuraBridgeWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.persisted = load_state()
        self.theme_key = self.persisted.get("theme", "midnight")
        if self.theme_key not in THEMES:
            self.theme_key = "midnight"
        self.petals_enabled = bool(self.persisted.get("petals", True))
        self.selectors = self.persisted.get("selectors", {})
        self.bots_cfg = self.persisted.get("bots", {})
        self.bot_statuses = {"telegram": "Disabled", "discord": "Disabled"}
        self._forwarded_persona_sig: dict[str, str] = {}

        self.extension_connected = False
        self.demo_mode = False
        self.filter_mode = "all"  # "all" | "persona"
        self.chats: dict[str, dict] = {}
        self.active_chat_id: str | None = None
        self.avatar_cache: dict[str, QPixmap] = {}
        self._setup_dialog: SetupDialog | None = None

        self.net = QNetworkAccessManager(self)

        self.setWindowTitle("Sakura Bridge — Persona Studio")
        self.resize(1180, 760)
        self.setMinimumSize(860, 580)
        if ICON_PATH.exists():
            self.setWindowIcon(QIcon(str(ICON_PATH)))

        # Build UI over animated SakuraBackdrop
        self.backdrop = SakuraBackdrop(self)
        self.backdrop.set_theme(self.theme_key)
        self.backdrop.set_petals_enabled(self.petals_enabled)
        self.setCentralWidget(self.backdrop)

        self._build_layout()
        self._apply_theme()

        # Start built-in WebSocket bridge server for browser extension
        self.bridge = ExtensionBridgeServer(WS_PORT, self.selectors, self)
        self.bridge.extension_status_changed.connect(self._on_extension_status)
        self.bridge.chat_updated.connect(self._on_chat_updated)
        self.bridge.chat_removed.connect(self._on_chat_removed)
        self.bridge.send_result_received.connect(self._on_send_result)
        self.bridge.selector_picked.connect(self._on_selector_picked)

        if not self.bridge.listening:
            self.delivery_label.setText(
                f"Port {WS_PORT} is already in use — close any other Sakura Bridge instance"
            )

        # Start Discord & Telegram bot bridges (if configured & enabled)
        self.bots = BotBridgeManager(self.bots_cfg, self)
        self.bots.incoming_message.connect(self._on_bot_incoming_message)
        self.bots.status_changed.connect(self._on_bot_status_changed)
        self.bots.telegram_chat_learned.connect(self._on_telegram_chat_learned)
        self.bots.start()

        self._render_all()

    def _build_layout(self):
        root = QHBoxLayout(self.backdrop)
        root.setContentsMargins(16, 16, 16, 16)
        root.setSpacing(14)

        # ---- Left Glass Sidebar ----
        self.sidebar = QFrame()
        self.sidebar.setObjectName("glassPanel")
        self.sidebar.setFixedWidth(280)
        sb = QVBoxLayout(self.sidebar)
        sb.setContentsMargins(16, 18, 16, 16)
        sb.setSpacing(14)

        # Brand Header
        brand_row = QHBoxLayout()
        brand_row.setSpacing(10)
        self.brand_badge = QLabel("🌸")
        self.brand_badge.setObjectName("brandBadge")
        self.brand_badge.setFixedSize(40, 40)
        self.brand_badge.setAlignment(Qt.AlignmentFlag.AlignCenter)
        brand_txt = QVBoxLayout()
        brand_txt.setSpacing(1)
        title_lbl = QLabel("Sakura Bridge")
        title_lbl.setObjectName("brandTitle")
        sub_lbl = QLabel("PERSONA STUDIO")
        sub_lbl.setObjectName("brandSub")
        brand_txt.addWidget(title_lbl)
        brand_txt.addWidget(sub_lbl)
        brand_row.addWidget(self.brand_badge)
        brand_row.addLayout(brand_txt)
        brand_row.addStretch()
        sb.addLayout(brand_row)

        # Status Card
        self.status_card = QFrame()
        self.status_card.setObjectName("elevatedCard")
        sc = QVBoxLayout(self.status_card)
        sc.setContentsMargins(12, 10, 12, 10)
        sc.setSpacing(4)
        srow = QHBoxLayout()
        srow.setSpacing(8)
        self.status_dot = QLabel("●")
        self.status_dot.setObjectName("statusDot")
        self.status_title = QLabel("Waiting for extension…")
        self.status_title.setObjectName("statusTitle")
        srow.addWidget(self.status_dot)
        srow.addWidget(self.status_title)
        srow.addStretch()
        self.status_hint = QLabel("Open sakura.fm with the extension loaded")
        self.status_hint.setObjectName("statusHint")
        self.status_hint.setWordWrap(True)
        sc.addLayout(srow)
        sc.addWidget(self.status_hint)
        sb.addWidget(self.status_card)

        # Active Personas Header
        sec_row = QHBoxLayout()
        sec_lbl = QLabel("ACTIVE PERSONAS")
        sec_lbl.setObjectName("sectionLabel")
        self.persona_count_pill = QLabel("0")
        self.persona_count_pill.setObjectName("countPill")
        sec_row.addWidget(sec_lbl)
        sec_row.addStretch()
        sec_row.addWidget(self.persona_count_pill)
        sb.addLayout(sec_row)

        # Personas Scroll List
        self.persona_scroll = QScrollArea()
        self.persona_scroll.setWidgetResizable(True)
        self.persona_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.persona_scroll.setObjectName("transparentScroll")
        self.persona_list_widget = QWidget()
        self.persona_list_widget.setObjectName("transparentWidget")
        self.persona_list_layout = QVBoxLayout(self.persona_list_widget)
        self.persona_list_layout.setContentsMargins(0, 0, 2, 0)
        self.persona_list_layout.setSpacing(6)
        self.persona_list_layout.addStretch()
        self.persona_scroll.setWidget(self.persona_list_widget)
        sb.addWidget(self.persona_scroll, 1)

        # Theme Switcher
        theme_row = QHBoxLayout()
        theme_row.setSpacing(6)
        self.theme_btns = {}
        for key in ("midnight", "hanami", "dusk"):
            btn = QPushButton(THEMES[key]["name"])
            btn.setObjectName("smallToggleBtn")
            btn.setCheckable(True)
            btn.clicked.connect(lambda _c=False, k=key: self._set_theme(k))
            theme_row.addWidget(btn)
            self.theme_btns[key] = btn
        sb.addLayout(theme_row)

        # Petals & Preview toggles
        util_row = QHBoxLayout()
        util_row.setSpacing(6)
        self.petals_btn = QPushButton("🌸 Petals: On" if self.petals_enabled else "🌸 Petals: Off")
        self.petals_btn.setObjectName("smallToggleBtn")
        self.petals_btn.clicked.connect(self._toggle_petals)

        self.demo_btn = QPushButton("✨ Preview")
        self.demo_btn.setObjectName("smallToggleBtn")
        self.demo_btn.setCheckable(True)
        self.demo_btn.clicked.connect(self._toggle_demo)
        util_row.addWidget(self.petals_btn)
        util_row.addWidget(self.demo_btn)
        sb.addLayout(util_row)

        # Discord & Telegram Bots Button
        self.bots_btn = QPushButton("🤖  Discord & Telegram")
        self.bots_btn.setObjectName("smallToggleBtn")
        self.bots_btn.clicked.connect(lambda: self._open_setup_dialog(2))
        sb.addWidget(self.bots_btn)

        # Setup & Calibrator Button
        self.setup_btn = QPushButton("⚙  Setup & Calibrator")
        self.setup_btn.setObjectName("accentSoftBtn")
        self.setup_btn.clicked.connect(lambda: self._open_setup_dialog(0))
        sb.addWidget(self.setup_btn)

        root.addWidget(self.sidebar)

        # ---- Main Chat Stage ----
        self.stage = QFrame()
        self.stage.setObjectName("glassPanel")
        st = QVBoxLayout(self.stage)
        st.setContentsMargins(0, 0, 0, 0)
        st.setSpacing(0)

        # Chat Header
        self.header = QFrame()
        self.header.setObjectName("chatHeader")
        hl = QHBoxLayout(self.header)
        hl.setContentsMargins(20, 14, 20, 14)
        hl.setSpacing(12)

        self.header_avatar = QLabel("🌸")
        self.header_avatar.setObjectName("avatarRing")
        self.header_avatar.setFixedSize(44, 44)
        self.header_avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)

        htxt = QVBoxLayout()
        htxt.setSpacing(2)
        self.header_name = QLabel("Welcome to Sakura Bridge")
        self.header_name.setObjectName("personaName")
        sub_row = QHBoxLayout()
        sub_row.setSpacing(8)
        self.header_badge = QLabel("Standby")
        self.header_badge.setObjectName("liveBadge")
        self.header_url = QLabel("Connect a sakura.fm tab to begin")
        self.header_url.setObjectName("personaUrl")
        sub_row.addWidget(self.header_badge)
        sub_row.addWidget(self.header_url)
        sub_row.addStretch()
        htxt.addWidget(self.header_name)
        htxt.addLayout(sub_row)

        hl.addWidget(self.header_avatar)
        hl.addLayout(htxt, 1)

        # Filter: All / Persona Only
        self.filter_all_btn = QPushButton("All")
        self.filter_all_btn.setObjectName("segBtn")
        self.filter_all_btn.setCheckable(True)
        self.filter_all_btn.setChecked(True)
        self.filter_all_btn.clicked.connect(lambda: self._set_filter("all"))

        self.filter_persona_btn = QPushButton("Persona Only")
        self.filter_persona_btn.setObjectName("segBtn")
        self.filter_persona_btn.setCheckable(True)
        self.filter_persona_btn.clicked.connect(lambda: self._set_filter("persona"))

        sync_btn = QPushButton("↻")
        sync_btn.setObjectName("iconBtn")
        sync_btn.setToolTip("Sync messages from sakura.fm")
        sync_btn.clicked.connect(self._request_sync)

        export_btn = QPushButton("↓")
        export_btn.setObjectName("iconBtn")
        export_btn.setToolTip("Export chat as Markdown")
        export_btn.clicked.connect(self._export_chat)

        cal_btn = QPushButton("⌖")
        cal_btn.setObjectName("iconBtn")
        cal_btn.setToolTip("Calibrate sakura.fm page selectors")
        cal_btn.clicked.connect(lambda: self._open_setup_dialog(1))

        hl.addWidget(self.filter_all_btn)
        hl.addWidget(self.filter_persona_btn)
        hl.addWidget(sync_btn)
        hl.addWidget(export_btn)
        hl.addWidget(cal_btn)
        st.addWidget(self.header)

        # Center Stack: Welcome View vs Messages View
        self.center_stack = QStackedWidget()

        # Page 0: Welcome Screen
        welcome = QWidget()
        welcome.setObjectName("transparentWidget")
        wl = QVBoxLayout(welcome)
        wl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        wl.setSpacing(14)
        wl.setContentsMargins(40, 40, 40, 40)

        w_icon = QLabel("🌸")
        w_icon.setObjectName("welcomeBlossom")
        w_icon.setFixedSize(72, 72)
        w_icon.setAlignment(Qt.AlignmentFlag.AlignCenter)

        w_title = QLabel("Your Sakura.fm Persona, Reimagined")
        w_title.setObjectName("welcomeTitle")
        w_title.setAlignment(Qt.AlignmentFlag.AlignCenter)

        w_desc = QLabel(
            "Read incoming persona replies in a calm native desktop sanctuary and send\n"
            "your inputs straight back into your open sakura.fm browser tab."
        )
        w_desc.setObjectName("welcomeDesc")
        w_desc.setAlignment(Qt.AlignmentFlag.AlignCenter)
        w_desc.setWordWrap(True)

        w_btns = QHBoxLayout()
        w_btns.setSpacing(12)
        w_setup = QPushButton("Connect Browser Extension")
        w_setup.setObjectName("primaryBtn")
        w_setup.clicked.connect(lambda: self._open_setup_dialog(0))
        w_demo = QPushButton("Try Interactive Preview")
        w_demo.setObjectName("secondaryBtn")
        w_demo.clicked.connect(self._enable_demo)
        w_btns.addStretch()
        w_btns.addWidget(w_setup)
        w_btns.addWidget(w_demo)
        w_btns.addStretch()

        wl.addWidget(w_icon, 0, Qt.AlignmentFlag.AlignCenter)
        wl.addWidget(w_title)
        wl.addWidget(w_desc)
        wl.addSpacing(6)
        wl.addLayout(w_btns)
        self.center_stack.addWidget(welcome)

        # Page 1: Messages Scroll Area
        self.messages_scroll = QScrollArea()
        self.messages_scroll.setWidgetResizable(True)
        self.messages_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self.messages_scroll.setObjectName("transparentScroll")

        self.messages_container = QWidget()
        self.messages_container.setObjectName("transparentWidget")
        self.messages_layout = QVBoxLayout(self.messages_container)
        self.messages_layout.setContentsMargins(28, 22, 28, 22)
        self.messages_layout.setSpacing(16)
        self.messages_layout.addStretch()
        self.messages_scroll.setWidget(self.messages_container)
        self.center_stack.addWidget(self.messages_scroll)

        st.addWidget(self.center_stack, 1)

        # Typing Indicator Bar
        self.typing_label = QLabel("")
        self.typing_label.setObjectName("typingLabel")
        self.typing_label.setContentsMargins(28, 4, 28, 4)
        self.typing_label.hide()
        st.addWidget(self.typing_label)

        # Floating Composer Bar
        self.composer_wrap = QFrame()
        self.composer_wrap.setObjectName("composerWrap")
        cw = QVBoxLayout(self.composer_wrap)
        cw.setContentsMargins(20, 12, 20, 14)
        cw.setSpacing(6)

        self.composer_box = QFrame()
        self.composer_box.setObjectName("composerBox")
        cb = QHBoxLayout(self.composer_box)
        cb.setContentsMargins(10, 8, 10, 8)
        cb.setSpacing(10)

        self.act_btn = QPushButton("*act*")
        self.act_btn.setObjectName("composerTool")
        self.act_btn.setToolTip("Wrap selection in *action* asterisks")
        self.act_btn.clicked.connect(self._wrap_action)

        self.input_edit = ComposerTextEdit()
        self.input_edit.setObjectName("composerInput")
        self.input_edit.setPlaceholderText(
            "Write your reply to paste into sakura.fm… (Enter to send, Shift+Enter for new line)"
        )
        self.input_edit.setEnabled(False)
        self.input_edit.send_triggered.connect(self._send_current_message)
        self.input_edit.textChanged.connect(self._on_input_changed)

        self.send_btn = QPushButton("➤")
        self.send_btn.setObjectName("sendBtn")
        self.send_btn.setFixedSize(40, 40)
        self.send_btn.setEnabled(False)
        self.send_btn.clicked.connect(self._send_current_message)

        cb.addWidget(self.act_btn, 0, Qt.AlignmentFlag.AlignBottom)
        cb.addWidget(self.input_edit, 1)
        cb.addWidget(self.send_btn, 0, Qt.AlignmentFlag.AlignBottom)
        cw.addWidget(self.composer_box)

        meta_row = QHBoxLayout()
        self.delivery_label = QLabel("Connect a persona or enable Preview Mode to chat")
        self.delivery_label.setObjectName("composerMeta")
        self.char_label = QLabel("0 chars")
        self.char_label.setObjectName("composerMeta")
        meta_row.addWidget(self.delivery_label)
        meta_row.addStretch()
        meta_row.addWidget(self.char_label)
        cw.addLayout(meta_row)

        st.addWidget(self.composer_wrap)
        root.addWidget(self.stage, 1)

    # ---- Styling & Themes ----
    def _apply_theme(self):
        t = THEMES[self.theme_key]
        self.backdrop.set_theme(self.theme_key)
        for k, btn in self.theme_btns.items():
            btn.setChecked(k == self.theme_key)

        self.setStyleSheet(
            f"""
            QWidget {{
                color: {t['text']};
                font-family: 'Plus Jakarta Sans', 'Inter', 'Noto Sans', 'Segoe UI', sans-serif;
            }}
            QWidget#transparentWidget, QScrollArea#transparentScroll {{
                background: transparent;
            }}
            QFrame#glassPanel {{
                background: {t['glass']};
                border: 1px solid {t['border']};
                border-radius: 22px;
            }}
            QFrame#elevatedCard {{
                background: {t['glass_elev']};
                border: 1px solid {t['border']};
                border-radius: 14px;
            }}
            QLabel#brandBadge {{
                background: {t['accent_soft']};
                border: 1px solid {t['border_strong']};
                border-radius: 13px;
                font-size: 18px;
            }}
            QLabel#brandTitle {{
                font-family: 'Cormorant Garamond', 'Georgia', serif;
                font-size: 21px;
                font-weight: 700;
            }}
            QLabel#brandSub {{
                font-size: 10px;
                font-weight: 700;
                letter-spacing: 1.8px;
                color: {t['accent']};
            }}
            QLabel#statusTitle {{
                font-size: 13px;
                font-weight: 600;
            }}
            QLabel#statusHint {{
                font-size: 11px;
                color: {t['text_muted']};
            }}
            QLabel#sectionLabel {{
                font-size: 11px;
                font-weight: 700;
                letter-spacing: 1.2px;
                color: {t['text_muted']};
            }}
            QLabel#countPill {{
                background: {t['accent_soft']};
                color: {t['accent']};
                border-radius: 9px;
                padding: 2px 8px;
                font-size: 11px;
                font-weight: 700;
            }}
            QPushButton#smallToggleBtn {{
                background: transparent;
                border: 1px solid {t['border']};
                border-radius: 10px;
                padding: 7px 8px;
                font-size: 12px;
                font-weight: 600;
                color: {t['text_sec']};
            }}
            QPushButton#smallToggleBtn:hover, QPushButton#smallToggleBtn:checked {{
                background: {t['accent_soft']};
                border-color: {t['border_strong']};
                color: {t['text']};
            }}
            QPushButton#accentSoftBtn {{
                background: {t['accent_soft']};
                border: 1px solid {t['border_strong']};
                border-radius: 13px;
                padding: 10px 14px;
                font-size: 13px;
                font-weight: 600;
                color: {t['text']};
            }}
            QPushButton#accentSoftBtn:hover {{
                background: {t['accent']};
                color: #ffffff;
            }}
            QFrame#chatHeader {{
                border-bottom: 1px solid {t['border']};
                background: transparent;
            }}
            QLabel#avatarRing {{
                background: {t['accent_soft']};
                border: 2px solid {t['accent']};
                border-radius: 22px;
                font-size: 18px;
                font-weight: 700;
            }}
            QLabel#personaName {{
                font-family: 'Cormorant Garamond', 'Georgia', serif;
                font-size: 22px;
                font-weight: 700;
            }}
            QLabel#liveBadge {{
                background: {t['accent_soft']};
                color: {t['accent']};
                border-radius: 9px;
                padding: 2px 9px;
                font-size: 11px;
                font-weight: 700;
            }}
            QLabel#personaUrl {{
                font-size: 12px;
                color: {t['text_muted']};
            }}
            QPushButton#segBtn {{
                background: {t['glass_elev']};
                border: 1px solid {t['border']};
                border-radius: 9px;
                padding: 6px 12px;
                font-size: 12px;
                font-weight: 600;
                color: {t['text_muted']};
            }}
            QPushButton#segBtn:checked {{
                background: {t['accent']};
                border-color: {t['accent']};
                color: #ffffff;
            }}
            QPushButton#iconBtn {{
                background: {t['glass_elev']};
                border: 1px solid {t['border']};
                border-radius: 10px;
                min-width: 34px;
                min-height: 34px;
                font-size: 15px;
                color: {t['text_sec']};
            }}
            QPushButton#iconBtn:hover {{
                border-color: {t['border_strong']};
                color: {t['accent']};
            }}
            QLabel#welcomeBlossom {{
                background: {t['accent_soft']};
                border: 1px solid {t['border_strong']};
                border-radius: 24px;
                font-size: 32px;
            }}
            QLabel#welcomeTitle {{
                font-family: 'Cormorant Garamond', 'Georgia', serif;
                font-size: 30px;
                font-weight: 700;
            }}
            QLabel#welcomeDesc {{
                font-size: 14px;
                color: {t['text_sec']};
                line-height: 1.6;
            }}
            QPushButton#primaryBtn {{
                background: {t['user_bg']};
                border: none;
                border-radius: 14px;
                padding: 11px 22px;
                font-size: 13px;
                font-weight: 700;
                color: #ffffff;
            }}
            QPushButton#secondaryBtn {{
                background: {t['glass_elev']};
                border: 1px solid {t['border_strong']};
                border-radius: 14px;
                padding: 11px 22px;
                font-size: 13px;
                font-weight: 600;
                color: {t['text']};
            }}
            QPushButton#secondaryBtn:hover {{
                background: {t['accent_soft']};
            }}
            QFrame#composerWrap {{
                border-top: 1px solid {t['border']};
                background: transparent;
            }}
            QFrame#composerBox {{
                background: {t['glass_elev']};
                border: 1px solid {t['border']};
                border-radius: 16px;
            }}
            QTextEdit#composerInput {{
                background: transparent;
                border: none;
                color: {t['text']};
                font-size: 14px;
                padding: 4px 2px;
            }}
            QPushButton#composerTool {{
                background: transparent;
                border: 1px solid {t['border']};
                border-radius: 9px;
                padding: 7px 10px;
                font-size: 12px;
                font-weight: 700;
                color: {t['text_muted']};
            }}
            QPushButton#composerTool:hover {{
                color: {t['accent']};
                border-color: {t['border_strong']};
                background: {t['accent_soft']};
            }}
            QPushButton#sendBtn {{
                background: {t['user_bg']};
                border: none;
                border-radius: 13px;
                color: #ffffff;
                font-size: 16px;
                font-weight: 700;
            }}
            QPushButton#sendBtn:disabled {{
                background: {t['accent_soft']};
                color: {t['text_muted']};
            }}
            QLabel#composerMeta {{
                font-size: 11px;
                color: {t['text_muted']};
            }}
            QLabel#typingLabel {{
                font-size: 12px;
                font-style: italic;
                color: {t['accent']};
            }}
            QFrame#personaCard {{
                background: transparent;
                border: 1px solid transparent;
                border-radius: 14px;
            }}
            QFrame#personaCard:hover {{
                background: {t['accent_soft']};
            }}
            QFrame#personaCard[active="true"] {{
                background: {t['glass_elev']};
                border: 1px solid {t['border_strong']};
            }}
            QFrame#personaBubble {{
                background: {t['persona_bg']};
                border: 1px solid {t['persona_border']};
                border-radius: 18px;
                border-top-left-radius: 5px;
            }}
            QFrame#userBubble {{
                background: {t['user_bg']};
                border: none;
                border-radius: 18px;
                border-top-right-radius: 5px;
            }}
            QPushButton#copyMiniBtn {{
                background: transparent;
                border: 1px solid {t['border']};
                border-radius: 7px;
                padding: 2px 8px;
                font-size: 10px;
                color: {t['text_muted']};
            }}
            QPushButton#copyMiniBtn:hover {{
                color: {t['accent']};
                border-color: {t['border_strong']};
            }}
            QScrollBar:vertical {{
                background: transparent;
                width: 6px;
                margin: 4px 0;
            }}
            QScrollBar::handle:vertical {{
                background: {t['border_strong']};
                border-radius: 3px;
                min-height: 24px;
            }}
            QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{
                height: 0;
            }}
            """
        )

    def _set_theme(self, key: str):
        self.theme_key = key
        self.persisted["theme"] = key
        save_state(self.persisted)
        self._apply_theme()
        self._render_messages()

    def _toggle_petals(self):
        self.petals_enabled = not self.petals_enabled
        self.persisted["petals"] = self.petals_enabled
        save_state(self.persisted)
        self.backdrop.set_petals_enabled(self.petals_enabled)
        self.petals_btn.setText("🌸 Petals: On" if self.petals_enabled else "🌸 Petals: Off")

    def _set_filter(self, mode: str):
        self.filter_mode = mode
        self.filter_all_btn.setChecked(mode == "all")
        self.filter_persona_btn.setChecked(mode == "persona")
        self._render_messages()

    # ---- Bridge Signal Handlers ----
    def _on_extension_status(self, connected: bool, _count: int):
        self.extension_connected = connected
        self._render_status()

    def _on_chat_updated(self, chat: dict):
        was_empty = len(self.chats) == 0 or self.demo_mode
        if self.demo_mode and not chat.get("isDemo"):
            self.demo_mode = False
            self.chats.pop("demo-kaede", None)
            self.demo_btn.setChecked(False)

        cid = chat["chatId"]
        self.chats[cid] = chat
        if was_empty or not self.active_chat_id or self.active_chat_id not in self.chats:
            self.active_chat_id = cid

        avatar_url = chat.get("personaAvatar")
        if avatar_url and avatar_url not in self.avatar_cache:
            self._fetch_avatar(avatar_url)

        # Forward new completed persona replies to connected Discord / Telegram bots
        persona_msgs = [m for m in chat.get("messages", []) if m.get("role") != "user"]
        if persona_msgs:
            last_p = persona_msgs[-1]
            sig = f"{len(persona_msgs)}:{last_p.get('text', '')}"
            if cid not in self._forwarded_persona_sig:
                # Seed baseline on first sync so we don't spam old chat history
                self._forwarded_persona_sig[cid] = sig
            elif not chat.get("isStreaming") and sig != self._forwarded_persona_sig[cid]:
                self._forwarded_persona_sig[cid] = sig
                self.bots.send_persona_reply(
                    chat.get("personaName") or "Sakura Persona",
                    last_p.get("text", ""),
                    avatar_url or "",
                )

        self._render_all()

    def _on_chat_removed(self, chat_id: str):
        self.chats.pop(chat_id, None)
        if self.active_chat_id == chat_id:
            self.active_chat_id = next(iter(self.chats.keys()), None)
        self._render_all()

    def _on_send_result(self, msg: dict):
        if msg.get("ok"):
            self.delivery_label.setText("Sent to sakura.fm ✓")
        else:
            self.delivery_label.setText(msg.get("error") or "Failed to paste into sakura.fm")

    def _on_selector_picked(self, field: str, selector: str):
        self.selectors[field] = selector
        self.persisted["selectors"] = self.selectors
        save_state(self.persisted)
        self.delivery_label.setText(f'Calibrated "{field}" → {selector}')
        if self._setup_dialog and self._setup_dialog.isVisible():
            self._setup_dialog.update_field(field, selector)

    def _fetch_avatar(self, url: str):
        req = QNetworkRequest(QUrl(url))
        req.setRawHeader(
            b"User-Agent",
            b"Mozilla/5.0 (X11; Linux x86_64; rv:130.0) Gecko/20100101 Firefox/130.0",
        )
        reply = self.net.get(req)

        def on_done():
            data = reply.readAll()
            pm = QPixmap()
            if pm.loadFromData(bytes(data)):
                self.avatar_cache[url] = pm
                self._render_sidebar()
                self._render_header()
            reply.deleteLater()

        reply.finished.connect(on_done)

    # ---- Rendering ----
    def _render_all(self):
        self._render_status()
        self._render_sidebar()
        self._render_header()
        self._render_messages()

    def _render_status(self):
        if self.extension_connected:
            self.status_dot.setStyleSheet("color: #6ee7b7; font-size: 12px;")
            self.status_title.setText("Extension Connected")
            n = len(self.chats)
            self.status_hint.setText(
                f"Live bridge active ({n} chat{'s' if n != 1 else ''})"
                if n > 0
                else "Open a chat on sakura.fm to stream"
            )
        elif self.demo_mode:
            self.status_dot.setStyleSheet(f"color: {THEMES[self.theme_key]['accent']}; font-size: 12px;")
            self.status_title.setText("Preview Mode Active")
            self.status_hint.setText("Simulated persona — load extension for live sakura.fm")
        else:
            self.status_dot.setStyleSheet("color: #f5b971; font-size: 12px;")
            self.status_title.setText("Waiting for extension…")
            self.status_hint.setText("Open sakura.fm with the extension loaded")

    def _render_sidebar(self):
        while self.persona_list_layout.count() > 1:
            item = self.persona_list_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        self.persona_count_pill.setText(str(len(self.chats)))
        if not self.chats:
            empty = QLabel("No live sakura.fm tabs\ndetected yet.")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty.setObjectName("statusHint")
            empty.setContentsMargins(8, 18, 8, 18)
            self.persona_list_layout.insertWidget(0, empty)
            return

        t = THEMES[self.theme_key]
        for idx, (cid, chat) in enumerate(self.chats.items()):
            msgs = chat.get("messages", [])
            raw_prev = msgs[-1]["text"].replace("\n", " ").strip() if msgs else "Listening…"
            preview = (raw_prev[:32] + "…") if len(raw_prev) > 32 else raw_prev
            name = chat.get("personaName") or "Sakura Persona"
            av_url = chat.get("personaAvatar") or ""
            av_pm = self.avatar_cache.get(av_url)
            card = PersonaCard(
                chat_id=cid,
                name=name,
                preview=preview,
                avatar_pm=av_pm,
                active=(cid == self.active_chat_id),
                theme=t,
            )
            card.clicked.connect(self._select_chat)
            self.persona_list_layout.insertWidget(idx, card)

    def _select_chat(self, chat_id: str):
        self.active_chat_id = chat_id
        self._render_all()

    def _render_header(self):
        chat = self.chats.get(self.active_chat_id) if self.active_chat_id else None
        if not chat:
            self.header_name.setText("Welcome to Sakura Bridge")
            self.header_badge.setText("Standby")
            self.header_url.setText("Connect a sakura.fm tab to begin")
            self.header_avatar.setPixmap(QPixmap())
            self.header_avatar.setText("🌸")
            return

        self.header_name.setText(chat.get("personaName") or "Sakura Persona")
        if chat.get("isDemo"):
            self.header_badge.setText("Preview Mode")
        elif chat.get("isStreaming"):
            self.header_badge.setText("Writing…")
        else:
            self.header_badge.setText("Synced Live")
        self.header_url.setText(chat.get("url") or "sakura.fm")

        av_url = chat.get("personaAvatar")
        if av_url and av_url in self.avatar_cache:
            pm = make_circular_pixmap(self.avatar_cache[av_url], 40)
            self.header_avatar.setText("")
            self.header_avatar.setPixmap(pm)
        else:
            self.header_avatar.setPixmap(QPixmap())
            self.header_avatar.setText((chat.get("personaName") or "🌸")[:1].upper())

    def _render_messages(self):
        chat = self.chats.get(self.active_chat_id) if self.active_chat_id else None
        if not chat:
            self.center_stack.setCurrentIndex(0)
            self.input_edit.setEnabled(False)
            self.send_btn.setEnabled(False)
            self.typing_label.hide()
            return

        self.center_stack.setCurrentIndex(1)
        self.input_edit.setEnabled(True)
        self.send_btn.setEnabled(bool(self.input_edit.toPlainText().strip()))

        sb = self.messages_scroll.verticalScrollBar()
        was_near_bottom = (sb.maximum() - sb.value()) < 120

        # Clear existing message bubbles
        while self.messages_layout.count() > 1:
            item = self.messages_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

        t = THEMES[self.theme_key]
        msgs = chat.get("messages", [])
        if self.filter_mode == "persona":
            msgs = [m for m in msgs if m.get("role") != "user"]

        if not msgs:
            empty = QLabel("Waiting for messages from this sakura.fm chat…")
            empty.setObjectName("statusHint")
            empty.setAlignment(Qt.AlignmentFlag.AlignCenter)
            self.messages_layout.insertWidget(0, empty)
        else:
            for idx, m in enumerate(msgs):
                is_user = m.get("role") == "user"
                text = m.get("text", "")
                row_w = QWidget()
                row_w.setObjectName("transparentWidget")
                rl = QHBoxLayout(row_w)
                rl.setContentsMargins(0, 0, 0, 0)

                col = QVBoxLayout()
                col.setSpacing(4)

                # Sender header + Copy button
                top_row = QHBoxLayout()
                sender = QLabel("You" if is_user else chat.get("personaName", "Persona"))
                sender.setStyleSheet(
                    f"font-size: 11px; font-weight: 700; color: {t['text_muted']}; padding: 0 4px;"
                )
                copy_btn = QPushButton("Copy")
                copy_btn.setObjectName("copyMiniBtn")
                copy_btn.clicked.connect(
                    lambda _c=False, txt=text: self._copy_message(txt)
                )
                if is_user:
                    top_row.addStretch()
                    top_row.addWidget(copy_btn)
                    top_row.addWidget(sender)
                else:
                    top_row.addWidget(sender)
                    top_row.addWidget(copy_btn)
                    top_row.addStretch()
                col.addLayout(top_row)

                bubble = QFrame()
                bubble.setObjectName("userBubble" if is_user else "personaBubble")
                bubble.setMaximumWidth(640)
                bl = QVBoxLayout(bubble)
                bl.setContentsMargins(16, 12, 16, 12)

                body = QLabel(format_rp_html(text, t["action_color"], is_user))
                body.setWordWrap(True)
                body.setTextFormat(Qt.TextFormat.RichText)
                body.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
                body.setStyleSheet(
                    f"font-size: 14px; line-height: 1.55; color: {t['user_text'] if is_user else t['text']}; background: transparent;"
                )
                bl.addWidget(body)
                col.addWidget(bubble)

                if is_user:
                    rl.addStretch(1)
                    rl.addLayout(col)
                else:
                    rl.addLayout(col)
                    rl.addStretch(1)

                self.messages_layout.insertWidget(idx, row_w)

        if chat.get("isStreaming"):
            self.typing_label.setText(f"🌸  {chat.get('personaName', 'Persona')} is writing…")
            self.typing_label.show()
        else:
            self.typing_label.hide()

        if was_near_bottom:
            QTimer.singleShot(20, lambda: sb.setValue(sb.maximum()))

    def _copy_message(self, text: str):
        QApplication.clipboard().setText(text)
        self.delivery_label.setText("Copied message to clipboard ✓")

    # ---- Sending Messages ----
    def _on_input_changed(self):
        txt = self.input_edit.toPlainText()
        n = len(txt)
        self.char_label.setText(f"{n} char{'s' if n != 1 else ''}")
        self.send_btn.setEnabled(bool(txt.strip()) and self.active_chat_id is not None)

    def _wrap_action(self):
        if not self.input_edit.isEnabled():
            return
        cursor = self.input_edit.textCursor()
        selected = cursor.selectedText() or "action"
        cursor.insertText(f"*{selected}*")
        self.input_edit.setFocus()

    def _send_current_message(self):
        text = self.input_edit.toPlainText().strip()
        if not text or not self.active_chat_id:
            return
        chat = self.chats.get(self.active_chat_id)
        if not chat:
            return

        self.input_edit.clear()
        self.char_label.setText("0 chars")
        self.send_btn.setEnabled(False)

        if chat.get("isDemo"):
            self._run_demo_reply(chat, text)
            return

        req_id = f"req-{int(time.time() * 1000)}"
        chat["messages"].append({"id": req_id, "role": "user", "text": text})
        self.delivery_label.setText("Pasting into sakura.fm…")
        self._render_messages()

        ok = self.bridge.inject_message(chat["chatId"], text, req_id)
        if not ok:
            self.delivery_label.setText(
                "No browser extension connected — load the extension on sakura.fm"
            )

    # ---- Interactive Preview Mode ----
    def _toggle_demo(self):
        if self.demo_mode:
            self.demo_mode = False
            self.chats.pop("demo-kaede", None)
            self.active_chat_id = next(iter(self.chats.keys()), None)
            self.demo_btn.setChecked(False)
            self._render_all()
        else:
            self._enable_demo()

    def _enable_demo(self):
        self.demo_mode = True
        self.demo_btn.setChecked(True)
        self.chats["demo-kaede"] = {
            "chatId": "demo-kaede",
            "isDemo": True,
            "url": "sakura.fm/chat/preview",
            "personaName": "Kaede — Midnight Tea House",
            "personaAvatar": "",
            "isStreaming": False,
            "messages": [
                {
                    "id": "d1",
                    "role": "persona",
                    "text": (
                        '*Lantern light flickers softly against the shoji screen as cherry blossoms drift past the veranda.* '
                        '"Oh, you made it just before the rain started. Sit by the warm hearth—I brewed roasted hojicha for us."'
                    ),
                },
                {
                    "id": "d2",
                    "role": "user",
                    "text": '*I step inside and shake the rain from my coat.* "Smells amazing in here, Kaede."',
                },
                {
                    "id": "d3",
                    "role": "persona",
                    "text": (
                        '*She smiles warmly, sliding a ceramic cup across the cedar table.* '
                        '"Type anything below to test the native app—and try switching themes or toggling Persona Only mode up top!"'
                    ),
                },
            ],
        }
        self.active_chat_id = "demo-kaede"
        self.delivery_label.setText("Preview Mode ready — try sending a message")
        self._render_all()

    def _run_demo_reply(self, chat: dict, user_text: str):
        chat["messages"].append({"id": f"u-{time.time()}", "role": "user", "text": user_text})
        chat["isStreaming"] = True
        self.delivery_label.setText("Sent to preview persona ✓")
        self._render_all()

        full = (
            f'*Kaede tilts her head, listening intently.* "You said: \'{user_text[:80]}\' — '
            f'once your browser extension is loaded on sakura.fm, replies will stream live straight into this native window!"'
        )
        reply_msg = {"id": f"p-{time.time()}", "role": "persona", "text": ""}

        def start_stream():
            chat["messages"].append(reply_msg)
            state = {"idx": 0}
            timer = QTimer(self)

            def step():
                state["idx"] += 5
                reply_msg["text"] = full[: state["idx"]]
                if state["idx"] >= len(full):
                    timer.stop()
                    chat["isStreaming"] = False
                    self._render_header()
                self._render_messages()

            timer.timeout.connect(step)
            timer.start(30)

        QTimer.singleShot(380, start_stream)

    # ---- Actions & Dialogs ----
    def _request_sync(self):
        self.bridge.request_sync(self.active_chat_id)
        self.delivery_label.setText("Requested fresh sync from sakura.fm ↻")

    def _export_chat(self):
        chat = self.chats.get(self.active_chat_id) if self.active_chat_id else None
        if not chat:
            return
        safe_name = re.sub(r"[^a-zA-Z0-9_-]+", "_", chat.get("personaName") or "sakura-chat")
        out_path, _ = QFileDialog.getSaveFileName(
            self, "Export Chat as Markdown", str(Path.home() / f"{safe_name}.md"), "Markdown (*.md)"
        )
        if not out_path:
            return
        lines = [f"# {chat.get('personaName', 'Sakura Persona')}", ""]
        for m in chat.get("messages", []):
            who = "You" if m.get("role") == "user" else chat.get("personaName", "Persona")
            lines.append(f"**{who}:**\n{m.get('text', '')}\n")
        Path(out_path).write_text("\n".join(lines), encoding="utf-8")
        self.delivery_label.setText(f"Exported chat to {Path(out_path).name} ✓")

    def _open_setup_dialog(self, tab_idx: int = 0):
        dlg = SetupDialog(
            self.selectors,
            self.bots_cfg,
            self.bot_statuses,
            self.theme_key,
            start_tab=tab_idx,
            parent=self,
        )
        dlg.selectors_saved.connect(self._on_selectors_saved)
        dlg.bots_saved.connect(self._on_bots_saved)
        dlg.pick_requested.connect(self._on_pick_requested)
        self._setup_dialog = dlg
        dlg.exec()

    def _on_bots_saved(self, bots_cfg: dict):
        self.bots_cfg = bots_cfg
        self.persisted["bots"] = bots_cfg
        save_state(self.persisted)
        self.bots.reconfigure(bots_cfg)
        self.delivery_label.setText("Saved Discord & Telegram bot settings ✓")

    def _on_bot_status_changed(self, platform: str, _connected: bool, info: str):
        self.bot_statuses[platform] = info
        any_on, summary = self.bots.get_summary()
        self.bots_btn.setText(f"🤖  {summary}" if any_on else "🤖  Discord & Telegram")

    def _on_telegram_chat_learned(self, chat_id: str):
        self.bots_cfg.setdefault("telegram", {})["chatId"] = chat_id
        self.persisted["bots"] = self.bots_cfg
        save_state(self.persisted)
        self.delivery_label.setText(f"Telegram auto-bound to chat {chat_id} ✓")

    def _on_bot_incoming_message(self, platform: str, sender: str, text: str):
        if not text:
            return
        chat = self.chats.get(self.active_chat_id) if self.active_chat_id else None
        if not chat:
            self.delivery_label.setText(
                f"Message from {platform.title()} ({sender}) ignored — no active persona chat"
            )
            return

        if chat.get("isDemo"):
            self._run_demo_reply(chat, text)
            self.delivery_label.setText(f"Forwarded from {platform.title()} ({sender}) → Preview ✓")
            return

        req_id = f"bot-{int(time.time() * 1000)}"
        chat["messages"].append({"id": req_id, "role": "user", "text": text})
        self._render_messages()
        ok = self.bridge.inject_message(chat["chatId"], text, req_id)
        if ok:
            self.delivery_label.setText(f"Forwarded from {platform.title()} ({sender}) → sakura.fm ✓")
        else:
            self.delivery_label.setText(
                f"Got {platform.title()} message, but no browser extension is connected"
            )

    def _on_selectors_saved(self, selectors: dict):
        self.selectors = selectors
        self.persisted["selectors"] = selectors
        save_state(self.persisted)
        self.bridge.update_selectors(selectors)
        self.delivery_label.setText("Saved selector configuration ✓")

    def _on_pick_requested(self, field: str):
        if not self.extension_connected:
            self.delivery_label.setText("Connect the browser extension on sakura.fm first!")
            return
        self.bridge.start_picker(field, self.active_chat_id)
        self.delivery_label.setText(
            f'Switch to your sakura.fm tab and click the "{field}" element!'
        )

    def closeEvent(self, event):
        self.bots.stop()
        self.bridge.close_server()
        super().closeEvent(event)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("Sakura Bridge")
    app.setDesktopFileName("sakura-bridge")
    win = SakuraBridgeWindow()
    win.show()
    sys.exit(app.exec())


if __name__ == "__main__":
    main()
