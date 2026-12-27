"""Persistent long-term memory, custom multi-step routines, and searchable command history.

Stored locally under data/ (gitignored) with thread-safe atomic writes.
"""

from __future__ import annotations

import datetime
import json
import threading
import time
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
DATA_DIR = BASE_DIR / "data"
MEMORY_FILE = DATA_DIR / "memory.json"
ROUTINES_FILE = DATA_DIR / "routines.json"
HISTORY_FILE = DATA_DIR / "command_history.json"

_lock = threading.Lock()

DEFAULT_ROUTINES: list[dict[str, Any]] = [
    {
        "id": "good_morning",
        "name": "Good Morning",
        "trigger": "good morning",
        "description": "Weather, top India news, time, date aur battery briefing.",
        "steps": [
            {"tool": "get_system_info", "args": {}},
            {"tool": "get_weather", "args": {}},
            {"tool": "get_news", "args": {"topic": "india", "limit": 3}},
        ],
    },
    {
        "id": "coding_mode",
        "name": "Coding Mode",
        "trigger": "coding mode",
        "description": "VS Code, GitHub aur Terminal kholta hai aur volume moderate karta hai.",
        "steps": [
            {"tool": "open_app", "args": {"app_name": "vscode"}},
            {"tool": "open_website", "args": {"site": "github"}},
            {"tool": "open_app", "args": {"app_name": "terminal"}},
            {"tool": "volume_control", "args": {"mode": "set", "level": 35}},
        ],
    },
    {
        "id": "study_mode",
        "name": "Study Mode",
        "trigger": "study mode",
        "description": "Notepad aur Calculator kholta hai aur calm focus music lagata hai.",
        "steps": [
            {"tool": "open_app", "args": {"app_name": "notepad"}},
            {"tool": "open_app", "args": {"app_name": "calculator"}},
            {"tool": "youtube_play", "args": {"query": "lofi study music", "auto_play": True}},
        ],
    },
    {
        "id": "movie_mode",
        "name": "Movie Mode",
        "trigger": "movie mode",
        "description": "YouTube kholta hai, volume badhata hai aur brightness thodi kam karta hai.",
        "steps": [
            {"tool": "open_website", "args": {"site": "youtube"}},
            {"tool": "volume_control", "args": {"mode": "set", "level": 75}},
            {"tool": "brightness_control", "args": {"mode": "set", "level": 55}},
        ],
    },
    {
        "id": "relax_mode",
        "name": "Relax Mode",
        "trigger": "relax mode",
        "description": "Peaceful Hindi lofi music play karta hai aur volume soft karta hai.",
        "steps": [
            {"tool": "youtube_play", "args": {"query": "calm hindi lofi songs", "auto_play": True}},
            {"tool": "volume_control", "args": {"mode": "set", "level": 40}},
        ],
    },
]


def _read_json(path: Path, default: Any) -> Any:
    if not path.exists():
        return default
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (json.JSONDecodeError, OSError):
        return default


def _write_json(path: Path, data: Any) -> None:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(data, indent=2, ensure_ascii=False), encoding="utf-8")
    tmp.replace(path)


# -------------------- Long-Term Memory --------------------
def list_memories() -> list[dict[str, Any]]:
    with _lock:
        data = _read_json(MEMORY_FILE, [])
        return data if isinstance(data, list) else []


def remember_fact(fact: str, category: str = "general") -> dict[str, Any]:
    cleaned = (fact or "").strip()
    if not cleaned:
        return {"ok": False, "message": "Fact text empty hai."}
    with _lock:
        items = _read_json(MEMORY_FILE, [])
        if not isinstance(items, list):
            items = []
        # Deduplicate case-insensitively
        low = cleaned.lower()
        for existing in items:
            if str(existing.get("text", "")).strip().lower() == low:
                return {"ok": True, "message": f"Ye pehle se yaad hai: {cleaned}", "memory": existing}
        entry = {
            "id": str(int(time.time() * 1000)),
            "text": cleaned[:240],
            "category": (category or "general").strip()[:30],
            "created_at": datetime.datetime.now().strftime("%d %b %Y, %I:%M %p"),
        }
        items.insert(0, entry)
        _write_json(MEMORY_FILE, items[:200])
    return {"ok": True, "message": f"Yaad rakh liya: {entry['text']}", "memory": entry, "action": "remember_fact"}


def delete_memory(memory_id: str) -> list[dict[str, Any]]:
    with _lock:
        items = _read_json(MEMORY_FILE, [])
        if not isinstance(items, list):
            items = []
        updated = [m for m in items if str(m.get("id")) != str(memory_id)]
        _write_json(MEMORY_FILE, updated)
        return updated


def format_memories_for_prompt(limit: int = 15) -> str:
    items = list_memories()[:limit]
    if not items:
        return ""
    lines = [f"- {m.get('text', '')}" for m in items if m.get("text")]
    return "\n".join(lines)


# -------------------- Multi-Step Routines --------------------
def list_routines() -> list[dict[str, Any]]:
    with _lock:
        saved = _read_json(ROUTINES_FILE, None)
        if not isinstance(saved, list) or not saved:
            _write_json(ROUTINES_FILE, DEFAULT_ROUTINES)
            return list(DEFAULT_ROUTINES)
        return saved


def save_routine(name: str, trigger: str, steps: list[dict[str, Any]], description: str = "") -> dict[str, Any]:
    clean_name = (name or "").strip()[:60]
    clean_trigger = (trigger or clean_name).strip().lower()[:60]
    if not clean_name or not isinstance(steps, list) or not steps:
        return {"ok": False, "message": "Routine name aur kam se kam 1 step zaroori hai."}

    sanitized_steps: list[dict[str, Any]] = []
    for st in steps[:12]:
        if isinstance(st, dict) and st.get("tool"):
            sanitized_steps.append({"tool": str(st["tool"]).strip(), "args": st.get("args") or {}})
    if not sanitized_steps:
        return {"ok": False, "message": "Valid routine steps nahi mile."}

    with _lock:
        routines = _read_json(ROUTINES_FILE, None)
        if not isinstance(routines, list) or not routines:
            routines = list(DEFAULT_ROUTINES)
        rid = clean_trigger.replace(" ", "_") + "_" + str(int(time.time()) % 10000)
        new_item = {
            "id": rid,
            "name": clean_name,
            "trigger": clean_trigger,
            "description": (description or f"Custom workflow ({len(sanitized_steps)} steps)").strip()[:160],
            "steps": sanitized_steps,
        }
        routines.append(new_item)
        _write_json(ROUTINES_FILE, routines)
    return {"ok": True, "routine": new_item, "routines": routines, "message": f"Routine '{clean_name}' save ho gaya!"}


def delete_routine(routine_id: str) -> list[dict[str, Any]]:
    with _lock:
        routines = _read_json(ROUTINES_FILE, list(DEFAULT_ROUTINES))
        if not isinstance(routines, list):
            routines = list(DEFAULT_ROUTINES)
        updated = [r for r in routines if str(r.get("id")) != str(routine_id)]
        _write_json(ROUTINES_FILE, updated)
        return updated


def find_routine(query: str) -> dict[str, Any] | None:
    q = (query or "").strip().lower()
    if not q:
        return None
    for r in list_routines():
        rid = str(r.get("id", "")).lower()
        name = str(r.get("name", "")).lower()
        trig = str(r.get("trigger", "")).lower()
        if q == rid or q == name or q == trig:
            return r
    for r in list_routines():
        name = str(r.get("name", "")).lower()
        trig = str(r.get("trigger", "")).lower()
        if (trig and trig in q) or (name and name in q):
            return r
    return None


# -------------------- Searchable Command History --------------------
def add_command_history(command: str, reply: str, engine: str = "local", actions: list[str] | None = None) -> None:
    cmd = (command or "").strip()
    if not cmd:
        return
    with _lock:
        hist = _read_json(HISTORY_FILE, [])
        if not isinstance(hist, list):
            hist = []
        hist.insert(
            0,
            {
                "id": str(int(time.time() * 1000)),
                "command": cmd[:300],
                "reply": (reply or "")[:360],
                "engine": engine or "local",
                "actions": actions or [],
                "timestamp": datetime.datetime.now().strftime("%d %b, %I:%M %p"),
            },
        )
        _write_json(HISTORY_FILE, hist[:250])


def search_command_history(query: str = "", limit: int = 50) -> list[dict[str, Any]]:
    q = (query or "").strip().lower()
    with _lock:
        hist = _read_json(HISTORY_FILE, [])
        if not isinstance(hist, list):
            return []
        if not q:
            return hist[:limit]
        matched = [
            item
            for item in hist
            if q in str(item.get("command", "")).lower()
            or q in str(item.get("reply", "")).lower()
            or any(q in str(a).lower() for a in item.get("actions", []))
        ]
        return matched[:limit]


def clear_command_history() -> None:
    with _lock:
        _write_json(HISTORY_FILE, [])
