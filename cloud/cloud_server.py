"""Standalone JARVIS Cloud WSGI app. Never imports the desktop controller."""
from __future__ import annotations

import ast
import base64
import datetime as dt
import hmac
import json
import math
import operator
import os
import re
import secrets
import threading
import time
from collections import deque
from pathlib import Path
from urllib.parse import quote, urlencode
from urllib.request import Request, urlopen
from wsgiref.simple_server import make_server

import cloud_live

STATIC = Path(__file__).resolve().parent / "static"
FILES = {
    "/": ("index.html", "text/html; charset=utf-8"),
    "/index.html": ("index.html", "text/html; charset=utf-8"),
    "/app.js": ("app.js", "application/javascript; charset=utf-8"),
    "/styles.css": ("styles.css", "text/css; charset=utf-8"),
}
MAX_BODY = 4096
OPS = {ast.Add: operator.add, ast.Sub: operator.sub, ast.Mult: operator.mul,
       ast.Div: operator.truediv, ast.Mod: operator.mod}
SECURITY_HEADERS = [
    ("Cache-Control", "no-store"), ("X-Content-Type-Options", "nosniff"),
    ("X-Frame-Options", "DENY"), ("Referrer-Policy", "no-referrer"),
    ("Permissions-Policy", "microphone=(self), camera=(), geolocation=()"),
    ("Content-Security-Policy", "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; "
     "connect-src 'self'; img-src 'self' data:; object-src 'none'; frame-ancestors 'none'; "
     "base-uri 'none'; form-action 'self'"),
]


def calc(text):
    """Only small arithmetic expressions; no eval, powers, names or calls."""
    expr = re.sub(r"^(?:calculate|solve|what is|kitna hai)\s+", "", text.lower()).rstrip(" ?=")
    expr = re.sub(r"\b(plus|minus|times|divided by|multiply by|x)\b",
                  lambda m: {"plus":"+","minus":"-","times":"*","divided by":"/","multiply by":"*","x":"*"}[m.group()], expr)
    if len(expr) > 60 or not re.fullmatch(r"[0-9\s.+*/%()-]+", expr) or not re.search(r"[+*/%-]", expr):
        return None
    try:
        tree = ast.parse(expr.strip(), mode="eval")
        if len(list(ast.walk(tree))) > 50:
            return None
        def visit(node):
            if isinstance(node, ast.Constant) and type(node.value) in (int, float):
                value = float(node.value)
            elif isinstance(node, ast.UnaryOp) and type(node.op) in (ast.UAdd, ast.USub):
                value = visit(node.operand) * (-1 if isinstance(node.op, ast.USub) else 1)
            elif isinstance(node, ast.BinOp) and type(node.op) in OPS:
                value = OPS[type(node.op)](visit(node.left), visit(node.right))
            else:
                raise ValueError("Unsupported")
            if not math.isfinite(value) or abs(value) > 1e15:
                raise ValueError("Out of range")
            return value
        return f"{visit(tree.body):.10g}"
    except (ValueError, SyntaxError, ArithmeticError, TypeError):
        return None


def knowledge(topic, lang):
    """Short attributed encyclopedia lookup, not generative AI."""
    site = "hi.wikipedia.org" if lang == "hindi" else "en.wikipedia.org"
    query = urlencode({"action":"query", "generator":"search", "gsrsearch":topic, "gsrlimit":1,
                       "prop":"extracts|info", "exintro":1, "explaintext":1, "exsentences":1,
                       "inprop":"url", "format":"json", "formatversion":2})
    try:
        req = Request(f"https://{site}/w/api.php?{query}", headers={"User-Agent":"JarvisStudentCloud/1.0 (educational demo)"})
        with urlopen(req, timeout=6) as res:
            pages = json.loads(res.read(262145)).get("query", {}).get("pages", [])
        if pages and pages[0].get("extract"):
            item = pages[0]
            excerpt = item["extract"].strip()[:300]
            url = f"https://{site}/wiki/" + quote(item["title"].replace(" ", "_"), safe="")
            return f"{excerpt}\n— Wikipedia (CC BY-SA)", url
    except Exception:
        pass
    return None


def answer(text, lang):
    t = text.strip().lower()
    english = lang == "english"
    def say(en, hi):
        return en if english else hi

    # Cloud contains no system command executor or file/clipboard APIs, by design.
    if re.search(r"\b(screenshot|clipboard|shutdown|restart|powershell|hotkey|autostart|password|api key)\b", t) or re.search(r"\b(?:open|close|launch)\s+(?:app|chrome|notepad|terminal|settings|file|folder)\b", t):
        return say("Device control and private settings are desktop-only.", "PC control aur private settings sirf desktop version mein available hain."), None
    value = calc(t)
    if value is not None:
        return f"Answer: {value}", None
    if t in ("hello", "hi", "hey", "namaste", "नमस्ते", "jarvis"):
        return say("Hello! Try a calculation, weather, news or a study question.", "Namaste! Calculation, weather, news ya study question try karein."), None
    if re.search(r"\b(time|samay|kitne baje|date|tarikh)\b", t) or "समय" in t:
        now = dt.datetime.now(dt.timezone(dt.timedelta(hours=5, minutes=30)))
        return now.strftime("%d %b %Y, %I:%M %p IST"), None
    if re.search(r"\b(weather|mausam|temperature)\b", t) or "मौसम" in t:
        city = "Delhi"
        match = re.search(r"(?:weather|mausam|temperature)\s+(?:in|of|at|for)\s+([\w -]{2,50})$", text.strip(), re.I)
        if match:
            candidate = match.group(1).strip()
            if all(c.isalpha() or c in " -" for c in candidate):
                city = candidate
        data = cloud_live.get_weather(city)
        return (str(data["message"])[:500], "https://wttr.in/" + quote(city, safe="")) if data.get("ok") else (say("Weather is temporarily unavailable.", "Weather abhi available nahi hai. Baad mein try karein."), None)
    if re.search(r"\b(cricket|ipl|score)\b", t) or "क्रिकेट" in t:
        result = cloud_live.get_cricket_updates("India cricket score", 3)
        return (str(result["message"])[:800], "https://news.google.com/") if result.get("ok") else (say("Cricket headlines are temporarily unavailable.", "Cricket headlines abhi available nahi hain."), None)
    if re.search(r"\b(news|khabar|headlines)\b", t) or "समाचार" in t:
        data = cloud_live.get_news("india", 3)
        return (str(data["message"])[:800], "https://news.google.com/") if data.get("ok") else (say("News is temporarily unavailable.", "News abhi available nahi hai."), None)
    if re.search(r"\b(joke|chutkula)\b", t) or "जोक" in t:
        return say("Why did the developer go broke? Because they used up all their cache.", "Programmer ka favourite snack? Cookies!"), None
    study = {
        "python": ("Python is a high-level programming language used for automation, web development and data science.", "Python ek high-level programming language hai jo automation, web development aur data science mein use hoti hai."),
        "dbms": ("A database management system organizes, stores and retrieves data using controlled access.", "DBMS ek software hai jo data ko store, organize, retrieve aur manage karta hai."),
        "html": ("HTML describes the structure of a web page using elements such as headings, links and forms.", "HTML web page ka structure define karta hai, jaise headings, links aur forms."),
        "css": ("CSS controls the appearance and layout of web pages.", "CSS web page ki styling aur layout control karta hai."),
        "machine learning": ("Machine learning uses data to learn patterns for predictions or decisions.", "Machine learning mein data se patterns seekhkar prediction ki jaati hai."),
        "iot": ("The Internet of Things connects physical devices and sensors to exchange information.", "IoT physical devices aur sensors ko network ke through connect karta hai.")
    }
    topic = re.sub(r"^(?:what is|what are|who is|define|explain|tell me about)\s+", "", t).rstrip(" ?.")
    topic = re.sub(r"\s+(?:kya hai|kaun hai|kya hota hai)$", "", topic).strip()
    if topic in study:
        return say(*study[topic]), None
    if topic != t.rstrip(" ?.") and 2 <= len(topic) <= 65 and all(c.isalnum() or c in " -" for c in topic):
        result = knowledge(topic, lang)
        if result:
            return result
        return say("I couldn't find an encyclopedia result for that question.", "Is question ka encyclopedia result abhi nahi mila."), None
    return say("Smart Cloud Mode supports calculations, time, weather, news and encyclopedia questions. Full conversational AI is not connected.", "Smart Cloud Mode mein calculation, time, weather, news aur study questions available hain. Full conversational AI abhi connect nahi hai."), None


class Limiter:
    def __init__(self, maximum, period):
        self.maximum = maximum
        self.period = period
        self.events = deque()
        self.lock = threading.Lock()
    def allow(self):
        now = time.monotonic()
        with self.lock:
            while self.events and now - self.events[0] >= self.period:
                self.events.popleft()
            if len(self.events) >= self.maximum:
                return False
            self.events.append(now)
            return True


def make_app(password, origin=None):
    configured = isinstance(password, str) and len(password) >= 16
    auth_limit = Limiter(30, 60)
    minute_limit = Limiter(20, 60)
    day_limit = Limiter(250, 86400)
    in_flight = threading.BoundedSemaphore(2)
    expected = ("jarvis:" + (password or "")).encode("utf-8")
    def app(environ, start_response):
        def response(status, payload, content_type="application/json; charset=utf-8", extra=()):
            if isinstance(payload, dict):
                payload = json.dumps(payload, ensure_ascii=False).encode("utf-8")
            start_response(status, [("Content-Type", content_type), ("Content-Length", str(len(payload)))] + SECURITY_HEADERS + list(extra))
            return [payload]
        def err(status, message, extra=()):
            return response(status, {"ok":False,"message":message}, extra=extra)
        path = environ.get("PATH_INFO", "")
        method = environ.get("REQUEST_METHOD", "GET")
        if not configured:
            return err("503 Service Unavailable", "Cloud access password is not configured.")
        if path == "/api/health" and method == "GET":
            return response("200 OK", {"ok":True,"service":"jarvis-cloud"})
        supplied = environ.get("HTTP_AUTHORIZATION", "")
        token = b""
        if supplied.startswith("Basic ") and len(supplied) <= 8192:
            try:
                token = base64.b64decode(supplied[6:], validate=True)
            except (ValueError, TypeError):
                pass
        if not hmac.compare_digest(token, expected):
            if not auth_limit.allow():
                return err("429 Too Many Requests", "Too many sign-in attempts.", [("Retry-After","60")])
            return err("401 Unauthorized", "Sign in to JARVIS.", [("WWW-Authenticate",'Basic realm="JARVIS Cloud", charset="UTF-8"')])
        if method == "GET" and path in FILES:
            name, content_type = FILES[path]
            return response("200 OK", (STATIC / name).read_bytes(), content_type)
        if method == "GET" and path == "/favicon.ico":
            return response("204 No Content", b"", "image/x-icon")
        if method != "POST" or path != "/api/command":
            return err("404 Not Found", "Endpoint unavailable in cloud mode.")
        # Restrict browser writes to same-origin JSON. No CORS access is added.
        expected_origin = (origin or (environ.get("wsgi.url_scheme", "http") + "://" + environ.get("HTTP_HOST", ""))).rstrip("/")
        posted_origin = environ.get("HTTP_ORIGIN", "")
        if environ.get("HTTP_SEC_FETCH_SITE") == "cross-site" or (posted_origin and posted_origin.rstrip("/") != expected_origin):
            return err("403 Forbidden", "Cross-origin request blocked.")
        if environ.get("CONTENT_TYPE", "").split(";")[0].strip().lower() != "application/json":
            return err("415 Unsupported Media Type", "JSON required.")
        try:
            length = int(environ.get("CONTENT_LENGTH") or "0")
        except ValueError:
            return err("400 Bad Request", "Invalid length.")
        if not 0 < length <= MAX_BODY:
            return err("413 Payload Too Large", "Invalid request size.")
        try:
            data = json.loads(environ["wsgi.input"].read(length).decode("utf-8"))
            text = data.get("text") if isinstance(data, dict) else None
            lang = data.get("language", "hinglish") if isinstance(data, dict) else None
            if not isinstance(text, str) or not 0 < len(text.strip()) <= 300 or lang not in ("hinglish", "hindi", "english"):
                raise ValueError("Invalid text or language")
        except (UnicodeError, ValueError, TypeError):
            return err("400 Bad Request", "Enter a message of 1–300 characters.")
        if not minute_limit.allow() or not day_limit.allow():
            return err("429 Too Many Requests", "Demo request limit reached.")
        if not in_flight.acquire(blocking=False):
            return err("429 Too Many Requests", "Assistant is busy; try again soon.")
        try:
            reply, source = answer(text, lang)
            return response("200 OK", {"ok":True,"reply":reply,"source":source,"engine":"cloud-basic"})
        except Exception:
            return err("502 Bad Gateway", "Live information is temporarily unavailable.")
        finally:
            in_flight.release()
    return app


# WSGI production app: refuse requests if the private access password is missing.
app = make_app(os.environ.get("JARVIS_ACCESS_PASSWORD"), os.environ.get("RENDER_EXTERNAL_URL") or os.environ.get("JARVIS_ORIGIN"))

if __name__ == "__main__":
    # Development only: local network binding is never enabled here.
    local_password = secrets.token_urlsafe(18)
    print("JARVIS Cloud — local preview (do not share this password)")
    print("URL: http://127.0.0.1:8766")
    print("Username: jarvis")
    print("Password:", local_password, flush=True)
    with make_server("127.0.0.1", 8766, make_app(local_password, "http://127.0.0.1:8766")) as server:
        try:
            server.serve_forever()
        except KeyboardInterrupt:
            print("\nPreview stopped.")
