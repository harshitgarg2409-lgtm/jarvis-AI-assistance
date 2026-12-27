"""Local desktop server for Jarvis Voice AI Assistant.

Binds strictly to 127.0.0.1 for security, serves the modern Web UI, and exposes
local JSON API endpoints for voice/text command execution, confirmations, notes,
live Windows system metrics, and AI brain configuration.
"""

from __future__ import annotations

import argparse
import json
import mimetypes
import os
import shutil
import subprocess
import threading
import time
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlparse

import live_info
import memory_store
from actions import (
    delete_note,
    execute_tool,
    get_autostart_status,
    get_system_info,
    list_recent_files,
    open_path,
    read_notes,
    search_files,
    set_autostart,
)
from ai_brain import clear_history, process_command, test_ai_connection
from config_manager import get_public_config, load_config, save_config

BASE_DIR = Path(__file__).resolve().parent
STATIC_DIR = BASE_DIR / "static"
DEFAULT_PORT = 8765


def _safe_origin_ok(handler: BaseHTTPRequestHandler, port: int) -> bool:
    """Block cross-origin CSRF requests from random external websites."""
    origin = handler.headers.get("Origin")
    if not origin:
        return True
    allowed = {
        f"http://127.0.0.1:{port}",
        f"http://localhost:{port}",
    }
    return origin.rstrip("/") in allowed


class JarvisHandler(BaseHTTPRequestHandler):
    server_port: int = DEFAULT_PORT

    def log_message(self, format: str, *args: Any) -> None:
        # Clean concise logging
        print(f"[Jarvis] {self.address_string()} - {format % args}")

    def _send_json(self, status: int, data: dict[str, Any]) -> None:
        body = json.dumps(data, ensure_ascii=False).encode("utf-8")
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _read_json(self) -> dict[str, Any]:
        length = int(self.headers.get("Content-Length", "0") or "0")
        if length <= 0:
            return {}
        if length > 2 * 1024 * 1024:
            raise ValueError("Request body too large.")
        raw = self.rfile.read(length).decode("utf-8")
        data = json.loads(raw)
        if not isinstance(data, dict):
            raise ValueError("Expected JSON object.")
        return data

    def _serve_static(self, rel_path: str) -> None:
        if rel_path in ("", "/"):
            rel_path = "index.html"
        else:
            rel_path = rel_path.lstrip("/")

        target = (STATIC_DIR / rel_path).resolve()
        if not str(target).startswith(str(STATIC_DIR.resolve())) or not target.is_file():
            self.send_error(HTTPStatus.NOT_FOUND, "File not found")
            return

        content_type, _ = mimetypes.guess_type(str(target))
        if not content_type:
            content_type = "application/octet-stream"
        if content_type.startswith("text/") or content_type in ("application/javascript", "application/json"):
            content_type += "; charset=utf-8"

        body = target.read_bytes()
        self.send_response(HTTPStatus.OK)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-cache")
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        parsed = urlparse(self.path)
        path = parsed.path

        if path == "/favicon.ico":
            self.send_response(HTTPStatus.NO_CONTENT)
            self.end_headers()
            return

        if path == "/api/health":
            self._send_json(HTTPStatus.OK, {"ok": True, "service": "jarvis-assistant"})
            return

        if path == "/api/config":
            self._send_json(HTTPStatus.OK, {"ok": True, "config": get_public_config()})
            return

        if path == "/api/system":
            self._send_json(HTTPStatus.OK, get_system_info())
            return

        if path == "/api/notes":
            self._send_json(HTTPStatus.OK, {"ok": True, "notes": read_notes()})
            return

        if path == "/api/dashboard":
            cfg = load_config()
            city = str(cfg.get("default_city") or "Delhi")
            weather = live_info.get_weather(city)
            news = live_info.get_news("india", limit=4)
            self._send_json(
                HTTPStatus.OK,
                {
                    "ok": True,
                    "weather": weather,
                    "news": news,
                    "routines": memory_store.list_routines(),
                    "memory_count": len(memory_store.list_memories()),
                    "notes_count": len(read_notes()),
                    "autostart": get_autostart_status().get("enabled", False),
                },
            )
            return

        if path == "/api/weather":
            qs = parse_qs(parsed.query)
            city = (qs.get("city", [""])[0] or load_config().get("default_city") or "Delhi")
            self._send_json(HTTPStatus.OK, live_info.get_weather(city))
            return

        if path == "/api/news":
            qs = parse_qs(parsed.query)
            topic = qs.get("topic", ["india"])[0]
            try:
                limit = int(qs.get("limit", ["5"])[0])
            except ValueError:
                limit = 5
            self._send_json(HTTPStatus.OK, live_info.get_news(topic, limit=limit))
            return

        if path == "/api/routines":
            self._send_json(HTTPStatus.OK, {"ok": True, "routines": memory_store.list_routines()})
            return

        if path == "/api/memory":
            self._send_json(HTTPStatus.OK, {"ok": True, "memories": memory_store.list_memories()})
            return

        if path == "/api/history":
            qs = parse_qs(parsed.query)
            q = qs.get("q", [""])[0]
            self._send_json(HTTPStatus.OK, {"ok": True, "history": memory_store.search_command_history(q)})
            return

        if path == "/api/files/recent":
            qs = parse_qs(parsed.query)
            folder = qs.get("folder", ["downloads"])[0]
            self._send_json(HTTPStatus.OK, list_recent_files(folder))
            return

        if path == "/api/autostart":
            self._send_json(HTTPStatus.OK, get_autostart_status())
            return

        self._serve_static(path)

    def do_POST(self) -> None:
        if not _safe_origin_ok(self, self.server_port):
            self._send_json(HTTPStatus.FORBIDDEN, {"ok": False, "message": "Forbidden origin."})
            return

        parsed = urlparse(self.path)
        path = parsed.path

        try:
            body = self._read_json()
        except Exception as exc:
            self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "message": str(exc)})
            return

        if path == "/api/command":
            text = str(body.get("text", "")).strip()
            if not text:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "message": "Command text is required."})
                return
            result = process_command(text)
            self._send_json(HTTPStatus.OK, result)
            return

        if path == "/api/confirm":
            pending = body.get("pending_action") or {}
            approved = bool(body.get("approved", False))
            if not approved:
                self._send_json(HTTPStatus.OK, {"ok": True, "reply": "Theek hai, action cancel kar diya hai.", "cancelled": True})
                return
            tool = str(pending.get("tool", ""))
            args = pending.get("args") or {}
            if not tool:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "message": "Missing pending action."})
                return
            res = execute_tool(tool, args, confirmed=True)
            reply = res.get("message", "Done.")
            self._send_json(HTTPStatus.OK, {"ok": res.get("ok", True), "reply": reply, "result": res})
            return

        if path == "/api/config":
            save_config(body)
            self._send_json(HTTPStatus.OK, {"ok": True, "config": get_public_config(), "message": "Settings saved."})
            return

        if path == "/api/test-ai":
            res = test_ai_connection(
                str(body.get("provider", "gemini")),
                str(body.get("api_key", "")),
                str(body.get("model", "")),
                str(body.get("base_url", "")),
            )
            self._send_json(HTTPStatus.OK, res)
            return

        if path == "/api/notes":
            title = str(body.get("title", "Quick Note")).strip()
            content = str(body.get("content", "")).strip()
            if not content:
                self._send_json(HTTPStatus.BAD_REQUEST, {"ok": False, "message": "Note content cannot be empty."})
                return
            res = execute_tool("create_note", {"title": title, "content": content})
            res["notes"] = read_notes()
            self._send_json(HTTPStatus.OK, res)
            return

        if path == "/api/notes/delete":
            note_id = str(body.get("id", "")).strip()
            res = delete_note(note_id)
            self._send_json(HTTPStatus.OK, res)
            return

        if path == "/api/routines":
            res = memory_store.save_routine(
                str(body.get("name", "")),
                str(body.get("trigger", "")),
                body.get("steps") or [],
                str(body.get("description", "")),
            )
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            return

        if path == "/api/routines/run":
            name = str(body.get("name") or body.get("id") or "").strip()
            res = execute_tool("run_routine", {"name": name})
            if res.get("ok"):
                memory_store.add_command_history(f"Routine: {name}", res.get("message", ""), "routine", ["run_routine"])
            self._send_json(HTTPStatus.OK, res)
            return

        if path == "/api/routines/delete":
            rid = str(body.get("id", "")).strip()
            routines = memory_store.delete_routine(rid)
            self._send_json(HTTPStatus.OK, {"ok": True, "routines": routines})
            return

        if path == "/api/memory":
            fact = str(body.get("fact") or body.get("text") or "").strip()
            cat = str(body.get("category", "personal")).strip()
            res = memory_store.remember_fact(fact, cat)
            res["memories"] = memory_store.list_memories()
            self._send_json(HTTPStatus.OK if res.get("ok") else HTTPStatus.BAD_REQUEST, res)
            return

        if path == "/api/memory/delete":
            mid = str(body.get("id", "")).strip()
            mems = memory_store.delete_memory(mid)
            self._send_json(HTTPStatus.OK, {"ok": True, "memories": mems})
            return

        if path == "/api/files/search":
            q = str(body.get("query", "")).strip()
            folder = str(body.get("folder", "all")).strip()
            self._send_json(HTTPStatus.OK, search_files(q, folder))
            return

        if path == "/api/files/open":
            target_p = str(body.get("path", "")).strip()
            self._send_json(HTTPStatus.OK, open_path(target_p))
            return

        if path == "/api/autostart":
            enabled = bool(body.get("enabled", False))
            self._send_json(HTTPStatus.OK, set_autostart(enabled))
            return

        if path == "/api/history/clear":
            clear_history()
            if body.get("clear_all"):
                memory_store.clear_command_history()
            self._send_json(HTTPStatus.OK, {"ok": True, "message": "Conversation memory cleared."})
            return

        self._send_json(HTTPStatus.NOT_FOUND, {"ok": False, "message": "Endpoint not found."})


def _open_as_desktop_app(url: str) -> None:
    """Open UI in Edge/Chrome --app window for a native desktop assistant feel."""
    time.sleep(0.7)
    browser_candidates = [
        shutil.which("msedge"),
        r"C:\Program Files (x86)\Microsoft\Edge\Application\msedge.exe",
        r"C:\Program Files\Microsoft\Edge\Application\msedge.exe",
        shutil.which("chrome"),
        r"C:\Program Files\Google\Chrome\Application\chrome.exe",
        r"C:\Program Files (x86)\Google\Chrome\Application\chrome.exe",
    ]
    for path in browser_candidates:
        if path and os.path.exists(path):
            try:
                subprocess.Popen(
                    [path, f"--app={url}", "--window-size=1220,800"],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                )
                return
            except OSError:
                continue
    webbrowser.open(url)


def main() -> None:
    parser = argparse.ArgumentParser(description="Jarvis Voice AI Assistant Desktop Server")
    parser.add_argument("--port", type=int, default=DEFAULT_PORT, help="Port to bind on 127.0.0.1")
    parser.add_argument("--no-browser", action="store_true", help="Do not auto-open the desktop UI window")
    args = parser.parse_args()

    JarvisHandler.server_port = args.port
    server_address = ("127.0.0.1", args.port)
    httpd = ThreadingHTTPServer(server_address, JarvisHandler)
    url = f"http://localhost:{args.port}"

    print("=" * 56)
    print("  JARVIS - Voice AI Desktop Assistant")
    print(f"  Running locally at: {url}")
    print("  Press Ctrl+C to stop.")
    print("=" * 56)

    if not args.no_browser:
        threading.Thread(target=_open_as_desktop_app, args=(url,), daemon=True).start()

    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nShutting down Jarvis server...")
    finally:
        httpd.server_close()


if __name__ == "__main__":
    main()
