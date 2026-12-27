"""AI Brain for Jarvis Voice AI Assistant.

Supports:
1. Google Gemini REST API with native function calling (Hinglish/Hindi/English)
2. OpenAI Chat Completions REST API with native tool calling
3. Built-in Hinglish/Hindi/English local command parser (works immediately even
   before an API key is added, or if offline)

Uses pure Python stdlib urllib so zero heavy SDK wheels are needed.
"""

from __future__ import annotations

import ast
import datetime
import json
import operator
import random
import re
import threading
import urllib.error
import urllib.parse
import urllib.request
from typing import Any

from actions import execute_tool
from config_manager import load_config

MAX_HISTORY_TURNS = 10
_history_lock = threading.Lock()
_conversation_history: list[dict[str, str]] = []  # [{"role": "user"|"assistant", "text": "..."}]

# Canonical tool definitions (converted to Gemini & OpenAI formats below)
TOOL_SPECS: list[dict[str, Any]] = [
    {
        "name": "open_app",
        "description": "Open a desktop app on Windows such as Chrome, Edge, VS Code, Notepad, Calculator, Paint, Explorer, CMD, Terminal, PowerShell, Task Manager, Settings, Word, Excel, PowerPoint, Spotify, WhatsApp, Telegram, Discord, Camera, Clock, Snipping Tool, VLC.",
        "properties": {
            "app_name": {"type": "string", "description": "Application name to open, e.g. 'chrome', 'notepad', 'vscode', 'calculator'."}
        },
        "required": ["app_name"],
    },
    {
        "name": "close_app",
        "description": "Close a running Windows application by name (e.g., Chrome, Notepad, Spotify, VS Code, Calculator).",
        "properties": {
            "app_name": {"type": "string", "description": "Application name to close."}
        },
        "required": ["app_name"],
    },
    {
        "name": "volume_control",
        "description": "Control Windows system volume: increase (up), decrease (down), toggle mute/unmute, or set exact percentage (0-100).",
        "properties": {
            "mode": {"type": "string", "enum": ["up", "down", "mute", "unmute", "set"]},
            "level": {"type": "integer", "description": "Exact volume percentage (0-100) when mode is 'set'."},
            "steps": {"type": "integer", "description": "Number of volume key steps (each step ~2%). Default 5."},
        },
        "required": ["mode"],
    },
    {
        "name": "media_control",
        "description": "Control playing media/music/video: play_pause, next, previous, stop.",
        "properties": {
            "command": {"type": "string", "enum": ["play_pause", "next", "previous", "stop"]}
        },
        "required": ["command"],
    },
    {
        "name": "brightness_control",
        "description": "Get or adjust laptop screen brightness: up, down, set, or get.",
        "properties": {
            "mode": {"type": "string", "enum": ["up", "down", "set", "get"]},
            "level": {"type": "integer", "description": "Target brightness 5-100 when mode is 'set'."},
            "step": {"type": "integer", "description": "Step size for up/down. Default 15."},
        },
        "required": ["mode"],
    },
    {
        "name": "take_screenshot",
        "description": "Take a screenshot of the user's screen and save it to the screenshots folder.",
        "properties": {},
        "required": [],
    },
    {
        "name": "open_website",
        "description": "Open a website URL or common site name (youtube, google, gmail, github, chatgpt, gemini, instagram, facebook, linkedin, netflix, amazon, flipkart, wikipedia, maps, drive, whatsapp, spotify).",
        "properties": {
            "site": {"type": "string", "description": "Website name or URL."}
        },
        "required": ["site"],
    },
    {
        "name": "google_search",
        "description": "Open a Google search in the browser for a query.",
        "properties": {
            "query": {"type": "string", "description": "Search query."}
        },
        "required": ["query"],
    },
    {
        "name": "youtube_play",
        "description": "Search and play a song, video, tutorial, or topic on YouTube.",
        "properties": {
            "query": {"type": "string", "description": "Song or video name to play on YouTube."},
            "auto_play": {"type": "boolean", "description": "True to directly open top video result."},
        },
        "required": ["query"],
    },
    {
        "name": "type_text",
        "description": "Type text directly into the currently focused window/cursor on screen (supports English and Hindi).",
        "properties": {
            "text": {"type": "string", "description": "Exact text to type."}
        },
        "required": ["text"],
    },
    {
        "name": "press_hotkey",
        "description": "Press a keyboard shortcut like copy, paste, cut, undo, redo, save, new tab, close tab, switch window, show desktop, enter, escape, refresh, fullscreen, or ctrl+shift+s.",
        "properties": {
            "keys": {"type": "string", "description": "Shortcut name or combination."}
        },
        "required": ["keys"],
    },
    {
        "name": "open_folder",
        "description": "Open a user folder in File Explorer: desktop, downloads, documents, pictures, music, videos, home, screenshots, notes.",
        "properties": {
            "folder_name": {"type": "string", "description": "Folder name."}
        },
        "required": ["folder_name"],
    },
    {
        "name": "get_system_info",
        "description": "Get live PC stats including current time, date, CPU usage, RAM usage, battery percentage, charging status, and free C: disk space.",
        "properties": {},
        "required": [],
    },
    {
        "name": "create_note",
        "description": "Save a quick note or memo locally inside Jarvis notes.",
        "properties": {
            "title": {"type": "string", "description": "Short title for the note."},
            "content": {"type": "string", "description": "Full text content of the note."},
        },
        "required": ["title", "content"],
    },
    {
        "name": "clipboard_action",
        "description": "Read the current Windows clipboard text or copy new text to the clipboard.",
        "properties": {
            "mode": {"type": "string", "enum": ["read", "write"]},
            "text": {"type": "string", "description": "Text to copy when mode is 'write'."},
        },
        "required": ["mode"],
    },
    {
        "name": "system_power",
        "description": "Lock, sleep, shut down, or restart the Windows PC. Always requires user confirmation.",
        "properties": {
            "action": {"type": "string", "enum": ["lock", "sleep", "shutdown", "restart"]}
        },
        "required": ["action"],
    },
    {
        "name": "cancel_shutdown",
        "description": "Cancel a scheduled Windows shutdown or restart.",
        "properties": {},
        "required": [],
    },
    {
        "name": "set_timer",
        "description": "Set a countdown timer/alarm/reminder with a spoken alert when done.",
        "properties": {
            "seconds": {"type": "integer", "description": "Duration in seconds."},
            "label": {"type": "string", "description": "Short reminder label."},
        },
        "required": ["seconds"],
    },
    {
        "name": "run_routine",
        "description": "Execute a multi-step smart workflow/routine such as 'good morning', 'coding mode', 'study mode', 'movie mode', 'relax mode', or any custom saved routine.",
        "properties": {
            "name": {"type": "string", "description": "Routine name or trigger."}
        },
        "required": ["name"],
    },
    {
        "name": "get_weather",
        "description": "Get live current weather (temperature, condition, humidity, wind) for any city.",
        "properties": {
            "city": {"type": "string", "description": "City name e.g. Delhi, Mumbai, Jaipur."}
        },
        "required": [],
    },
    {
        "name": "get_news",
        "description": "Get latest live news headlines for India or any topic (tech, business, world, sports, etc.).",
        "properties": {
            "topic": {"type": "string", "description": "News topic or 'india'."},
            "limit": {"type": "integer", "description": "Number of headlines (1-8)."},
        },
        "required": [],
    },
    {
        "name": "get_cricket_updates",
        "description": "Get latest live cricket / IPL / India match scores and updates.",
        "properties": {
            "query": {"type": "string", "description": "Team or match query, e.g. 'India cricket score'."}
        },
        "required": [],
    },
    {
        "name": "search_files",
        "description": "Search for files on the user's PC inside Desktop, Downloads, Documents, Pictures, Music, or Videos.",
        "properties": {
            "query": {"type": "string", "description": "Filename keyword to search."},
            "folder": {"type": "string", "description": "Specific folder or 'all'."},
        },
        "required": ["query"],
    },
    {
        "name": "list_recent_files",
        "description": "List recently modified files in a user folder such as downloads, desktop, or documents.",
        "properties": {
            "folder": {"type": "string", "description": "Folder name (default 'downloads')."},
            "limit": {"type": "integer", "description": "How many files to return (1-15)."},
        },
        "required": [],
    },
    {
        "name": "create_folder",
        "description": "Create a new folder on Desktop, Documents, or Downloads.",
        "properties": {
            "folder_name": {"type": "string", "description": "New folder name."},
            "parent": {"type": "string", "description": "Parent folder: desktop, documents, or downloads."},
        },
        "required": ["folder_name"],
    },
    {
        "name": "whatsapp_draft",
        "description": "Open WhatsApp with a pre-filled voice message draft so the user can review and click Send.",
        "properties": {
            "message": {"type": "string", "description": "Message text to pre-fill."},
            "phone": {"type": "string", "description": "Optional phone number with or without country code."},
        },
        "required": ["message"],
    },
    {
        "name": "email_draft",
        "description": "Open Gmail compose with a pre-filled recipient, subject, and body draft.",
        "properties": {
            "to": {"type": "string", "description": "Recipient email address (optional)."},
            "subject": {"type": "string", "description": "Email subject."},
            "body": {"type": "string", "description": "Email body text."},
        },
        "required": ["subject", "body"],
    },
    {
        "name": "remember_fact",
        "description": "Save an important personal fact, preference, city, birthday, or daily habit to persistent long-term memory.",
        "properties": {
            "fact": {"type": "string", "description": "Fact to remember about the user."},
            "category": {"type": "string", "description": "Category like preference, personal, work, habit."},
        },
        "required": ["fact"],
    },
    {
        "name": "recall_memories",
        "description": "Recall all saved facts and preferences from persistent long-term memory.",
        "properties": {},
        "required": [],
    },
    {
        "name": "window_control",
        "description": "Control windows/tabs: show_desktop, minimize_all, switch_window, new_tab, close_tab, reopen_tab, refresh, fullscreen.",
        "properties": {
            "action": {"type": "string", "enum": ["show_desktop", "minimize_all", "switch_window", "new_tab", "close_tab", "reopen_tab", "refresh", "fullscreen"]}
        },
        "required": ["action"],
    },
]


def _build_system_prompt(cfg: dict[str, Any]) -> str:
    import memory_store

    name = cfg.get("assistant_name") or "Jarvis"
    lang = cfg.get("language") or "hinglish"
    user_name = (cfg.get("user_name") or "").strip()
    city = (cfg.get("default_city") or "Delhi").strip()
    now_str = datetime.datetime.now().strftime("%A, %d %B %Y, %I:%M %p")

    lang_rule = {
        "hinglish": (
            "Reply naturally in crisp, friendly Hinglish (Hindi words written in Roman script mixed with simple English, "
            "just like an Indian user talks). If the user speaks pure Devanagari Hindi, you may respond in simple Hindi or Hinglish. "
            "If the user speaks pure English, reply in crisp natural English."
        ),
        "hindi": "Always reply in clear, natural, friendly Hindi (Devanagari script) suitable for text-to-speech.",
        "english": "Always reply in clear, concise, friendly English suitable for text-to-speech.",
    }.get(lang, "Reply in natural Hinglish.")

    user_line = f" The user's name is {user_name}." if user_name else ""
    mem_block = memory_store.format_memories_for_prompt(15)
    mem_section = f"\nSAVED USER MEMORIES:\n{mem_block}\n" if mem_block else ""
    routine_names = ", ".join(r.get("name", "") for r in memory_store.list_routines()[:10] if r.get("name"))

    return (
        f"You are {name}, an advanced, loyal, voice-first Windows desktop AI assistant.{user_line} "
        f"Default city: {city}. Current local time: {now_str}.\n"
        f"{lang_rule}\n"
        f"{mem_section}"
        f"AVAILABLE ROUTINES: {routine_names}.\n"
        "IMPORTANT RULES:\n"
        "- Your response will be SPOKEN OUT LOUD using text-to-speech, so keep replies concise (1-3 short natural sentences), "
        "no markdown bullet dumps, no emojis, no raw URLs, and avoid long code blocks unless specifically asked.\n"
        "- ALWAYS call matching tool(s) for PC control, routines, weather, news, cricket updates, file search/create, "
        "WhatsApp/email drafts, persistent memory, timers, notes, screenshots, volume, brightness, apps, and web searches.\n"
        "- When the user tells you a personal preference or asks 'yaad rakho', call `remember_fact`.\n"
        "- For destructive power actions (shutdown, restart, sleep, lock), call `system_power` and let the system ask confirmation.\n"
        "- Never claim you performed an action unless you actually called the tool and saw it succeed."
    )


def _gemini_tools() -> list[dict[str, Any]]:
    decls = []
    for spec in TOOL_SPECS:
        props: dict[str, Any] = {}
        for pname, pinfo in spec["properties"].items():
            entry: dict[str, Any] = {
                "type": pinfo["type"].upper(),
                "description": pinfo.get("description", ""),
            }
            if "enum" in pinfo:
                entry["enum"] = pinfo["enum"]
            props[pname] = entry
        decl: dict[str, Any] = {
            "name": spec["name"],
            "description": spec["description"],
        }
        if props:
            decl["parameters"] = {
                "type": "OBJECT",
                "properties": props,
                "required": spec.get("required", []),
            }
        decls.append(decl)
    return [{"functionDeclarations": decls}]


def _openai_tools() -> list[dict[str, Any]]:
    tools = []
    for spec in TOOL_SPECS:
        tools.append(
            {
                "type": "function",
                "function": {
                    "name": spec["name"],
                    "description": spec["description"],
                    "parameters": {
                        "type": "object",
                        "properties": spec["properties"],
                        "required": spec.get("required", []),
                    },
                },
            }
        )
    return tools


def _post_json(url: str, payload: dict[str, Any], headers: dict[str, str], timeout: int = 30) -> dict[str, Any]:
    data = json.dumps(payload).encode("utf-8")
    req = urllib.request.Request(url, data=data, headers=headers, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as exc:
        body = exc.read().decode("utf-8", errors="ignore")
        try:
            err_json = json.loads(body)
            msg = err_json.get("error", {}).get("message") or body[:300]
        except Exception:
            msg = body[:300]
        raise RuntimeError(f"API HTTP {exc.code}: {msg}") from exc
    except urllib.error.URLError as exc:
        raise RuntimeError(f"Network error: {exc.reason}") from exc


def clear_history() -> None:
    with _history_lock:
        _conversation_history.clear()


def _append_history(user_text: str, assistant_text: str) -> None:
    with _history_lock:
        _conversation_history.append({"role": "user", "text": user_text})
        _conversation_history.append({"role": "assistant", "text": assistant_text})
        if len(_conversation_history) > MAX_HISTORY_TURNS * 2:
            del _conversation_history[:-MAX_HISTORY_TURNS * 2]


def _get_history_snapshot() -> list[dict[str, str]]:
    with _history_lock:
        return list(_conversation_history)


def _run_gemini(user_text: str, cfg: dict[str, Any]) -> dict[str, Any]:
    api_key = (cfg.get("gemini_api_key") or "").strip()
    model = (cfg.get("gemini_model") or "gemini-2.5-flash").strip()
    if not api_key:
        raise ValueError("Gemini API key is missing.")

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model}:generateContent?key={api_key}"
    headers = {"Content-Type": "application/json"}

    contents: list[dict[str, Any]] = []
    for item in _get_history_snapshot():
        role = "user" if item["role"] == "user" else "model"
        contents.append({"role": role, "parts": [{"text": item["text"]}]})
    contents.append({"role": "user", "parts": [{"text": user_text}]})

    actions_taken: list[dict[str, Any]] = []
    pending_action: dict[str, Any] | None = None
    timers_created: list[dict[str, Any]] = []
    final_reply = ""

    for _ in range(4):
        payload = {
            "systemInstruction": {"parts": [{"text": _build_system_prompt(cfg)}]},
            "contents": contents,
            "tools": _gemini_tools(),
            "generationConfig": {
                "temperature": 0.6,
                "maxOutputTokens": 450,
            },
        }
        resp = _post_json(url, payload, headers)
        candidates = resp.get("candidates") or []
        if not candidates:
            break
        model_content = candidates[0].get("content") or {}
        parts = model_content.get("parts") or []
        # Append exact returned content object (preserves thoughtSignature if present)
        contents.append(model_content)

        func_calls = [p["functionCall"] for p in parts if "functionCall" in p]
        text_parts = [p.get("text", "") for p in parts if "text" in p and p.get("text")]

        if not func_calls:
            final_reply = " ".join(text_parts).strip()
            break

        response_parts = []
        for fc in func_calls:
            fn_name = fc.get("name", "")
            fn_args = fc.get("args") or {}
            result = execute_tool(fn_name, fn_args)
            actions_taken.append({"tool": fn_name, "args": fn_args, "result": result})
            if result.get("needs_confirmation") and result.get("pending_action"):
                pending_action = result["pending_action"]
            if result.get("timer"):
                timers_created.append(result["timer"])
            response_parts.append(
                {
                    "functionResponse": {
                        "name": fn_name,
                        "response": {"result": result},
                    }
                }
            )
        contents.append({"role": "user", "parts": response_parts})

    if not final_reply:
        if pending_action:
            final_reply = f"Kya aap sure hain ki ye action perform karna hai? Confirm karne ke liye Haan boliye ya button dabaiye."
        elif actions_taken:
            final_reply = " ".join(a["result"].get("message", "Done.") for a in actions_taken if isinstance(a.get("result"), dict))
        else:
            final_reply = "Samajh gaya, par mujhe koi response nahi mila."

    return {
        "reply": final_reply,
        "actions": actions_taken,
        "pending_action": pending_action,
        "timers": timers_created,
        "engine": f"gemini:{model}",
    }


def _run_openai_compatible(
    user_text: str,
    cfg: dict[str, Any],
    *,
    engine_prefix: str,
    url: str,
    model: str,
    api_key: str = "",
) -> dict[str, Any]:
    headers: dict[str, str] = {"Content-Type": "application/json"}
    if api_key:
        headers["Authorization"] = f"Bearer {api_key}"

    messages: list[dict[str, Any]] = [{"role": "system", "content": _build_system_prompt(cfg)}]
    for item in _get_history_snapshot():
        messages.append({"role": item["role"], "content": item["text"]})
    messages.append({"role": "user", "content": user_text})

    actions_taken: list[dict[str, Any]] = []
    pending_action: dict[str, Any] | None = None
    timers_created: list[dict[str, Any]] = []
    final_reply = ""

    for _ in range(4):
        payload = {
            "model": model,
            "messages": messages,
            "tools": _openai_tools(),
            "tool_choice": "auto",
            "temperature": 0.6,
            "max_tokens": 400,
        }
        resp = _post_json(url, payload, headers)
        choices = resp.get("choices") or []
        if not choices:
            break
        msg = choices[0].get("message") or {}
        messages.append(msg)
        tool_calls = msg.get("tool_calls") or []

        if not tool_calls:
            final_reply = (msg.get("content") or "").strip()
            break

        for tc in tool_calls:
            fn = tc.get("function") or {}
            fn_name = fn.get("name", "")
            raw_args = fn.get("arguments") or "{}"
            try:
                fn_args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            except json.JSONDecodeError:
                fn_args = {}
            result = execute_tool(fn_name, fn_args)
            actions_taken.append({"tool": fn_name, "args": fn_args, "result": result})
            if result.get("needs_confirmation") and result.get("pending_action"):
                pending_action = result["pending_action"]
            if result.get("timer"):
                timers_created.append(result["timer"])
            messages.append(
                {
                    "role": "tool",
                    "tool_call_id": tc.get("id", ""),
                    "content": json.dumps(result, ensure_ascii=False),
                }
            )

    if not final_reply:
        if pending_action:
            final_reply = "Kya aap sure hain? Confirm karne ke liye Haan boliye."
        elif actions_taken:
            final_reply = " ".join(a["result"].get("message", "Done.") for a in actions_taken if isinstance(a.get("result"), dict))
        else:
            final_reply = "Done."

    return {
        "reply": final_reply,
        "actions": actions_taken,
        "pending_action": pending_action,
        "timers": timers_created,
        "engine": f"{engine_prefix}:{model}",
    }


def _run_openai(user_text: str, cfg: dict[str, Any]) -> dict[str, Any]:
    api_key = (cfg.get("openai_api_key") or "").strip()
    model = (cfg.get("openai_model") or "gpt-4o-mini").strip()
    if not api_key:
        raise ValueError("OpenAI API key is missing.")
    return _run_openai_compatible(
        user_text,
        cfg,
        engine_prefix="openai",
        url="https://api.openai.com/v1/chat/completions",
        model=model,
        api_key=api_key,
    )


def _run_groq(user_text: str, cfg: dict[str, Any]) -> dict[str, Any]:
    api_key = (cfg.get("groq_api_key") or "").strip()
    model = (cfg.get("groq_model") or "llama-3.3-70b-versatile").strip()
    if not api_key:
        raise ValueError("Groq API key is missing.")
    return _run_openai_compatible(
        user_text,
        cfg,
        engine_prefix="groq",
        url="https://api.groq.com/openai/v1/chat/completions",
        model=model,
        api_key=api_key,
    )


def _run_ollama(user_text: str, cfg: dict[str, Any]) -> dict[str, Any]:
    base_url = (cfg.get("ollama_url") or "http://localhost:11434").strip().rstrip("/")
    model = (cfg.get("ollama_model") or "qwen2.5:1.5b").strip()
    return _run_openai_compatible(
        user_text,
        cfg,
        engine_prefix="ollama",
        url=f"{base_url}/v1/chat/completions",
        model=model,
        api_key="ollama",
    )


def _parse_duration_seconds(text: str) -> int | None:
    """Extract duration in seconds from Hinglish/English phrases."""
    t = text.lower()
    word_nums = {
        "ek": "1", "one": "1", "do": "2", "two": "2", "teen": "3", "three": "3",
        "char": "4", "four": "4", "paanch": "5", "panch": "5", "five": "5",
        "das": "10", "ten": "10", "pandrah": "15", "fifteen": "15", "tees": "30", "thirty": "30",
    }
    for word, digit in word_nums.items():
        t = re.sub(rf"\b{word}\b", digit, t)
    total = 0
    for val, unit in re.findall(r"(\d+)\s*(ghanta|ghante|hour|hours|hr|hrs|minute|minutes|min|mins|second|seconds|sec|secs|मिनट|सेकंड|घंटे|घंटा)", t):
        n = int(val)
        if unit in ("ghanta", "ghante", "hour", "hours", "hr", "hrs", "घंटे", "घंटा"):
            total += n * 3600
        elif unit in ("minute", "minutes", "min", "mins", "मिनट"):
            total += n * 60
        else:
            total += n
    return total if total > 0 else None


_SAFE_OPS = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.Pow: operator.pow,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
    ast.Mod: operator.mod,
}

_HINGLISH_JOKES = [
    "Teacher ne pucha: Battery kyun discharge hoti hai? Student bola: Ma'am, roz padh-padh kar thak jati hogi!",
    "Wife boli: Tum meri baat bilkul nahi sunte! Husband bola: Kya? Aawaz nahi aayi, volume badhao!",
    "Doctor bola: Aapko aaram ki zaroorat hai. Patient bola: Doctor sahab, laptop ko bhi sleep mode me daal doon kya?",
    "Ek programmer ki biwi boli: Market se ek litre doodh le aao, aur agar ande milein to 6 le aana. Woh 6 litre doodh le aaya!",
    "Friend: Yaar meri memory bahut weak hai. Dusra friend: Koi baat nahi, Ctrl+S daba diya kar!",
]

_QUOTES = [
    "Chhoti shuruat se hi bade kaam hote hain. Bas rukna mat!",
    "Mehnat itni khamoshi se karo ki kamyabi shor macha de.",
    "Har din 1 percent behtar bano — ek saal me aap 37 guna aage honge!",
    "Galtiyan seekhne ka sabse fast shortcut hoti hain. Keep building!",
]


def _try_safe_math(text: str) -> str | None:
    """Safely evaluate simple spoken math expressions using AST (no eval)."""
    t = text.lower().strip()
    pct = re.search(r"(\d+(?:\.\d+)?)\s*(?:percent|%)\s*(?:of|ka)\s*(\d+(?:\.\d+)?)", t)
    if pct:
        val = (float(pct.group(1)) / 100.0) * float(pct.group(2))
        nice = int(val) if val.is_integer() else round(val, 4)
        return f"{pct.group(1)} percent of {pct.group(2)} hota hai {nice}."

    expr = t
    replacements = [
        (r"\b(plus|aur|jod|add)\b", "+"),
        (r"\b(minus|ghata|subtract)\b", "-"),
        (r"\b(into|multiply by|multiplied by|times|guna|x)\b", "*"),
        (r"\b(divided by|divide by|bhag|bata)\b", "/"),
    ]
    for pat, rep in replacements:
        expr = re.sub(pat, f" {rep} ", expr)
    expr = re.sub(r"[^0-9+\-*/().%\s]", " ", expr)
    expr = re.sub(r"\s+", " ", expr).strip()
    if not expr or not re.search(r"\d\s*[+\-*/%]\s*\d", expr):
        return None
    if len(expr) > 60:
        return None

    def _eval_node(node: ast.AST) -> float:
        if isinstance(node, ast.Expression):
            return _eval_node(node.body)
        if isinstance(node, ast.Constant) and isinstance(node.value, (int, float)):
            return float(node.value)
        if isinstance(node, ast.BinOp) and type(node.op) in _SAFE_OPS:
            right = _eval_node(node.right)
            if isinstance(node.op, ast.Pow) and abs(right) > 12:
                raise ValueError("Exponent too large")
            if isinstance(node.op, (ast.Div, ast.Mod)) and right == 0:
                raise ValueError("Division by zero")
            return _SAFE_OPS[type(node.op)](_eval_node(node.left), right)
        if isinstance(node, ast.UnaryOp) and type(node.op) in _SAFE_OPS:
            return _SAFE_OPS[type(node.op)](_eval_node(node.operand))
        raise ValueError("Unsupported expression")

    try:
        val = _eval_node(ast.parse(expr, mode="eval"))
        nice = int(val) if float(val).is_integer() else round(float(val), 4)
        return f"Jawab hai {nice}."
    except Exception:
        return None


def _wiki_lookup(query: str) -> str | None:
    """Fetch a crisp 1-2 sentence summary from free Wikipedia REST API (no key needed)."""
    q = re.sub(
        r"\b(who is|what is|what are|tell me about|explain|define|kaun hai|kaun tha|kaun thi|kya hai|kya hota hai|kya hoti hai|ke bare me batao|ke baare me batao|ke bare mein batao|ke baare mein batao|batao|about|jarvis|hey|please)\b",
        " ",
        query.lower(),
    )
    q = re.sub(r"[?!.,]", " ", q)
    q = re.sub(r"\s+", " ", q).strip()
    if len(q) < 2 or len(q) > 80:
        return None

    headers = {"User-Agent": "JarvisDesktopAssistant/1.0"}
    # Try direct summary first, then opensearch for closest title
    def _fetch_summary(title: str) -> str | None:
        slug = urllib.parse.quote(title.replace(" ", "_"), safe="")
        url = f"https://en.wikipedia.org/api/rest_v1/page/summary/{slug}"
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=5) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        extract = (data.get("extract") or "").strip()
        if not extract or data.get("type") == "disambiguation":
            return None
        sentences = re.split(r"(?<=[.!?])\s+", extract)
        return " ".join(sentences[:2]).strip()

    try:
        ans = _fetch_summary(q.title())
        if ans:
            return ans
    except Exception:
        pass

    try:
        search_url = (
            "https://en.wikipedia.org/w/api.php?action=opensearch&limit=1&format=json&search="
            + urllib.parse.quote_plus(q)
        )
        req = urllib.request.Request(search_url, headers=headers)
        with urllib.request.urlopen(req, timeout=5) as resp:
            arr = json.loads(resp.read().decode("utf-8"))
        if isinstance(arr, list) and len(arr) >= 2 and arr[1]:
            return _fetch_summary(arr[1][0])
    except Exception:
        pass
    return None


def _run_local_fallback(user_text: str, cfg: dict[str, Any], note_reason: str = "") -> dict[str, Any]:
    """Smart offline Hinglish/Hindi/English rule-based command handler."""
    raw = user_text.strip()
    t = raw.lower()
    actions_taken: list[dict[str, Any]] = []
    pending_action: dict[str, Any] | None = None
    timers_created: list[dict[str, Any]] = []
    reply = ""

    def do(tool: str, args: dict[str, Any]) -> dict[str, Any]:
        nonlocal pending_action
        res = execute_tool(tool, args)
        actions_taken.append({"tool": tool, "args": args, "result": res})
        if res.get("needs_confirmation") and res.get("pending_action"):
            pending_action = res["pending_action"]
        if res.get("timer"):
            timers_created.append(res["timer"])
        return res

    # Cancel shutdown
    if any(p in t for p in ("cancel shutdown", "shutdown cancel", "abort shutdown", "shutdown rok")):
        res = do("cancel_shutdown", {})
        reply = res["message"]

    # Smart Multi-Step Routines (check user custom & built-in routines!)
    elif any(p in t for p in ("coding mode", "study mode", "movie mode", "relax mode", "good morning", "routine ")):
        import memory_store
        matched = memory_store.find_routine(re.sub(r"\b(run|start|activate|chalu karo|routine)\b", " ", t).strip())
        if matched:
            res = do("run_routine", {"name": matched["id"]})
            reply = res["message"]
        else:
            reply = "Wo routine nahi mila. Drawer ke Routines tab me jakar dekh ya naya bana sakte hain."

    # Persistent Long-Term Memory
    elif any(p in t for p in ("yaad rakho", "remember that", "remember ", "save memory", "याद रखो")):
        fact = re.sub(r"^(yaad rakho ki|yaad rakho|remember that|remember|save memory|jarvis|please|याद रखो)\s*[:,-]?\s*", "", raw, flags=re.IGNORECASE).strip()
        if fact:
            res = do("remember_fact", {"fact": fact, "category": "personal"})
            reply = res["message"]
        else:
            reply = "Kya yaad rakhna hai, kripya boliye."
    elif any(p in t for p in ("meri memory", "kya yaad hai", "recall memory", "show memories", "my memories")):
        res = do("recall_memories", {})
        reply = res["message"]

    # Live Weather
    elif any(p in t for p in ("weather", "mausam", "temperature", "barish", "garmi", "sardi", "मौसम", "तापमान")):
        city_match = re.search(r"\b(?:in|at|of|for)\s+([a-zA-Z\s]{2,25})$", raw.strip(), flags=re.IGNORECASE)
        city_match_hi = re.search(r"([a-zA-Z]{2,25})\s+(?:ka|ki|me|mein)\s+(?:weather|mausam|temperature)", t)
        city = ""
        if city_match:
            city = city_match.group(1).strip()
        elif city_match_hi:
            city = city_match_hi.group(1).strip()
        if city.lower() in ("aaj", "abhi", "today", "now", "bahar"):
            city = ""
        res = do("get_weather", {"city": city})
        reply = res["message"]

    # Live Cricket / Sports Updates
    elif any(p in t for p in ("cricket", "ipl", "match score", "live score", "क्रिकेट", "स्कोर")):
        res = do("get_cricket_updates", {"query": raw})
        reply = res["message"]

    # Live News Headlines
    elif any(p in t for p in ("news", "khabar", "headlines", "taza khabar", "न्यूज़", "खबर", "समाचार")):
        topic = "india"
        for tp in ("tech", "technology", "ai", "business", "stock", "world", "sports", "bollywood", "gaming", "science"):
            if tp in t:
                topic = tp
                break
        res = do("get_news", {"topic": topic, "limit": 4})
        reply = res["message"]

    # WhatsApp Quick Draft
    elif "whatsapp" in t and any(k in t for k in ("message", "msg", "bhejo", "send", "likho", "text")):
        phone_match = re.search(r"(\+?\d[\d\s-]{8,14}\d)", raw)
        phone = phone_match.group(1) if phone_match else ""
        msg_body = re.sub(
            r"^(whatsapp pe|whatsapp par|whatsapp me|send whatsapp|whatsapp message|whatsapp msg|whatsapp)\s*(message|msg|bhejo|send|likho|text|ki|:|-)*\s*",
            "",
            raw,
            flags=re.IGNORECASE,
        ).strip()
        if phone:
            msg_body = msg_body.replace(phone, "").strip(" :-,")
        res = do("whatsapp_draft", {"message": msg_body, "phone": phone})
        reply = res["message"]

    # Email Quick Draft
    elif any(p in t for p in ("email draft", "mail draft", "compose email", "send email", "email bhejo", "mail likho")):
        to_match = re.search(r"[\w.+-]+@[\w-]+\.[\w.-]+", raw)
        to_addr = to_match.group(0) if to_match else ""
        body = re.sub(r"^(email draft|mail draft|compose email|send email|email bhejo|mail likho)\s*[:,-]?\s*", "", raw, flags=re.IGNORECASE).strip()
        res = do("email_draft", {"to": to_addr, "subject": body[:50] or "Quick Message", "body": body})
        reply = res["message"]

    # File Manager: create folder, recent files, search files
    elif "folder bana" in t or "create folder" in t or "new folder" in t:
        parent = "desktop"
        for pf in ("documents", "downloads", "pictures"):
            if pf in t:
                parent = pf
                break
        fname = re.sub(r"\b(desktop par|desktop pe|documents me|downloads me|par|pe|me|mein|create folder|new folder|folder bana do|folder banao|folder bana|naam ka|name|folder|please|jarvis)\b", " ", raw, flags=re.IGNORECASE)
        fname = re.sub(r"\s+", " ", fname).strip() or "NewJarvisFolder"
        res = do("create_folder", {"folder_name": fname, "parent": parent})
        reply = res["message"]
    elif "recent files" in t or "latest files" in t or "haaliya files" in t:
        folder = "downloads"
        for pf in ("desktop", "documents", "pictures", "screenshots"):
            if pf in t:
                folder = pf
                break
        res = do("list_recent_files", {"folder": folder})
        reply = res["message"]
    elif any(p in t for p in ("file dhundo", "find file", "search file", "locate file")):
        q = re.sub(r"\b(file dhundo|find file|search file|locate file|naam ki|file|dhundo|on pc|please|jarvis)\b", " ", raw, flags=re.IGNORECASE)
        q = re.sub(r"\s+", " ", q).strip()
        res = do("search_files", {"query": q})
        reply = res["message"]

    # Power actions (with confirmation)
    elif any(p in t for p in ("shutdown", "shut down", "pc band", "laptop band", "computer band", "शटडाउन")):
        do("system_power", {"action": "shutdown"})
        reply = "Kya aap sure hain ki PC shut down karna hai? Confirm karne ke liye Haan boliye ya button dabaiye."
    elif any(p in t for p in ("restart", "reboot", "रीस्टार्ट")):
        do("system_power", {"action": "restart"})
        reply = "Kya aap sure hain ki PC restart karna hai? Confirm karne ke liye Haan boliye."
    elif any(p in t for p in ("sleep pc", "pc sleep", "laptop sleep", "sleep mode", "go to sleep")):
        do("system_power", {"action": "sleep"})
        reply = "Kya aap PC ko sleep mode me dalna chahte hain? Haan ya Nahi boliye."
    elif any(p in t for p in ("lock pc", "lock screen", "lock laptop", "screen lock", "lock computer", "pc lock")):
        do("system_power", {"action": "lock"})
        reply = "Kya main screen lock kar doon? Confirm karne ke liye Haan boliye."

    # Screenshot
    elif any(p in t for p in ("screenshot", "screen shot", "स्क्रीनशॉट")):
        res = do("take_screenshot", {})
        reply = "Screenshot le liya hai aur screenshots folder me save kar diya hai!" if res["ok"] else res["message"]

    # Volume controls
    elif any(p in t for p in ("volume", "awaaz", "awaz", "sound", "आवाज", "आवाज़", "वॉल्यूम")) or "mute" in t or "unmute" in t:
        num_match = re.search(r"(\d{1,3})", t)
        if "unmute" in t or "mute" in t or "silent" in t or "band kar" in t:
            do("volume_control", {"mode": "mute"})
            reply = "Audio mute toggle kar diya hai."
        elif num_match and any(k in t for k in ("set", "par", "pe", "percent", "%", "kar")):
            lvl = int(num_match.group(1))
            res = do("volume_control", {"mode": "set", "level": lvl})
            reply = f"Volume {min(100, lvl)} percent kar diya hai." if res["ok"] else res["message"]
        elif any(k in t for k in ("down", "kam", "low", "ghata", "dheere", "less", "decrease", "कम")):
            do("volume_control", {"mode": "down", "steps": 6})
            reply = "Volume kam kar diya hai."
        else:
            do("volume_control", {"mode": "up", "steps": 6})
            reply = "Volume badha diya hai."

    # Brightness controls
    elif any(p in t for p in ("brightness", "roshni", "ब्राइटनेस")):
        num_match = re.search(r"(\d{1,3})", t)
        if num_match:
            lvl = int(num_match.group(1))
            res = do("brightness_control", {"mode": "set", "level": lvl})
            reply = res["message"]
        elif any(k in t for k in ("down", "kam", "low", "decrease", "dim", "कम")):
            res = do("brightness_control", {"mode": "down", "step": 15})
            reply = res["message"]
        elif any(k in t for k in ("up", "badha", "high", "increase", "jyada", "ज्यादा")):
            res = do("brightness_control", {"mode": "up", "step": 15})
            reply = res["message"]
        else:
            res = do("brightness_control", {"mode": "get"})
            reply = res["message"]

    # Media controls
    elif any(p in t for p in ("next song", "next track", "agla gana", "agla gaana", "skip song")):
        do("media_control", {"command": "next"})
        reply = "Next track chala diya hai."
    elif any(p in t for p in ("previous song", "prev song", "pichla gana", "pichla gaana")):
        do("media_control", {"command": "previous"})
        reply = "Previous track chala diya hai."
    elif any(p in t for p in ("pause", "resume", "gaana roko", "song pause", "stop music")):
        do("media_control", {"command": "play_pause"})
        reply = "Media play pause toggle kar diya hai."

    # Timer
    elif any(p in t for p in ("timer", "alarm", "countdown", "टाइमर", "अलार्म")):
        secs = _parse_duration_seconds(t) or 60
        label = "Reminder"
        do("set_timer", {"seconds": secs, "label": label})
        if secs >= 60 and secs % 60 == 0:
            reply = f"{secs // 60} minute ka timer set kar diya hai."
        else:
            reply = f"{secs} seconds ka timer set kar diya hai."

    # YouTube play
    elif any(k in t for k in ("youtube", "यूट्यूब", "play ", "chala do", "chalao", "gaana chala", "gana chala", "song chala", "music chala", "bajao", "गाना चला", "गाना बजा")):
        q = re.sub(
            r"\b(on youtube|youtube pe|youtube par|youtube me|youtube mein|youtube|play|chala do|chala sakte ho|chalao|chala|bajao|gaana|gana|song|songs|music|video|kya|tum|mera|mere|please|jarvis|hey|ek)\b",
            " ",
            t,
        )
        q = re.sub(r"\s+", " ", q).strip()
        if not q and any(k in t for k in ("gaana", "gana", "song", "music", "गाना")):
            q = "trending hindi songs"
        res = do("youtube_play", {"query": q, "auto_play": True})
        reply = f"YouTube par {q} chala raha hoon!" if q else "YouTube khol diya hai!"

    # Google search
    elif any(p in t for p in ("google search", "search for", "search on google", "dhundo", "search karo", "search ")):
        q = re.sub(r"\b(google search|search for|search on google|search karo|dhundo|search|google pe|google par|google|please|jarvis)\b", " ", t)
        q = re.sub(r"\s+", " ", q).strip()
        if q:
            do("google_search", {"query": q})
            reply = f"Google par '{q}' search kar diya hai."
        else:
            do("open_website", {"site": "google"})
            reply = "Google khol diya hai."

    # Create note
    elif any(p in t for p in ("note ", "note bana", "note likh", "save note", "memo", "reminder likh")):
        content = re.sub(r"^(take a note|create note|save note|make a note|note banao|note likho|note down|note|memo)\s*[:,-]?\s*", "", raw, flags=re.IGNORECASE).strip()
        if content:
            do("create_note", {"title": content[:40], "content": content})
            reply = "Note save kar liya hai!"
        else:
            reply = "Note me kya likhna hai, kripya boliye."

    # Time / Date / Battery / System info
    elif any(p in t for p in ("time", "samay", "kitne baje", "date", "tarikh", "aaj kya", "battery", "cpu", "ram", "disk", "storage", "system info", "system status", "समय", "बैटरी")):
        info = do("get_system_info", {})
        parts: list[str] = []
        wants_time = any(p in t for p in ("time", "samay", "kitne baje", "समय"))
        wants_date = any(p in t for p in ("date", "tarikh", "aaj kya"))
        wants_bat = any(p in t for p in ("battery", "बैटरी"))
        if wants_time:
            parts.append(f"Abhi {info['time']} baj rahe hain.")
        if wants_date:
            parts.append(f"Aaj {info['date']} hai.")
        if wants_bat:
            if info.get("battery_percent") is not None:
                status = "charge ho rahi hai" if info.get("battery_charging") else "battery par hai"
                parts.append(f"Battery {info['battery_percent']} percent hai aur laptop {status}.")
            else:
                parts.append("Battery status is device par available nahi hai.")
        reply = " ".join(parts) if parts else info["message"]

    # Type text
    elif t.startswith("type ") or t.startswith("likho "):
        text_to_type = re.sub(r"^(type|likho)\s+", "", raw, flags=re.IGNORECASE).strip()
        res = do("type_text", {"text": text_to_type})
        reply = "Text type kar diya hai." if res["ok"] else res["message"]

    # Open folder
    elif any(f in t for f in ("downloads folder", "desktop folder", "documents folder", "pictures folder", "screenshots folder", "notes folder")):
        for fname in ("downloads", "desktop", "documents", "pictures", "screenshots", "notes"):
            if fname in t:
                res = do("open_folder", {"folder_name": fname})
                reply = f"{fname.title()} folder khol diya hai." if res["ok"] else res["message"]
                break

    # Close app
    elif any(p in t for p in ("close ", "band kar", "band karo", "band kardo", "exit ", "quit ")):
        target = re.sub(r"\b(close|band kar do|band kardo|band karo|band kar|exit|quit|app|please|jarvis|ko)\b", " ", t)
        target = re.sub(r"\s+", " ", target).strip()
        if target:
            res = do("close_app", {"app_name": target})
            reply = f"{target.title()} band kar diya hai." if res["ok"] else res["message"]
        else:
            reply = "Kaunsa app band karna hai?"

    # Open app / website
    elif any(p in t for p in ("open ", "kholo", "khol do", "kholdo", "launch ", "start ", "chalu karo", "खोलो", "खोल दो")):
        target = re.sub(r"\b(open|khol do|kholdo|kholo|launch|start|chalu karo|chalu kar|app|website|please|jarvis|ko|खोलो|खोल दो)\b", " ", t)
        target = re.sub(r"\s+", " ", target).strip()
        if target in ("downloads", "desktop", "documents", "pictures", "screenshots", "notes", "music", "videos"):
            res = do("open_folder", {"folder_name": target})
            reply = f"{target.title()} folder khol diya hai." if res["ok"] else res["message"]
        elif target:
            res = do("open_app", {"app_name": target})
            reply = f"{target.title()} khol raha hoon!" if res["ok"] else res["message"]
        else:
            reply = "Kya kholna hai, naam boliye."

    # Hotkeys
    elif any(p in t for p in ("show desktop", "minimize all", "new tab", "close tab", "refresh page", "copy that", "paste that")):
        for hk in ("show desktop", "minimize all", "new tab", "close tab", "refresh", "copy", "paste"):
            if hk in t:
                do("press_hotkey", {"keys": hk})
                reply = f"{hk.title()} shortcut press kar diya hai."
                break

    # Clipboard
    elif "clipboard" in t:
        res = do("clipboard_action", {"mode": "read"})
        reply = f"Clipboard me ye hai: {res['message']}" if res["ok"] else res["message"]

    # Jokes / Quotes / Help
    elif any(p in t for p in ("joke", "chutkula", "funny", "hansao", "जोक", "चुटकुला")):
        reply = random.choice(_HINGLISH_JOKES)
    elif any(p in t for p in ("quote", "motivate", "motivation", "shayari", "vichar", "मोटिवेशन")):
        reply = random.choice(_QUOTES)
    elif any(p in t for p in ("what can you do", "help", "kya kar sakte", "features", "commands")):
        reply = (
            "Main apps khol aur band kar sakta hoon, YouTube pe gaane chala sakta hoon, volume aur brightness control, "
            "screenshot, timer, notes, calculations, time aur battery status, jokes, aur Wikipedia se sawalon ke jawab de sakta hoon!"
        )

    # Greetings / Casual
    elif any(p in t for p in ("hello", "hi", "hey", "namaste", "kaise ho", "kya haal", "good morning", "good evening", "good night")):
        name = cfg.get("assistant_name") or "Jarvis"
        uname = (cfg.get("user_name") or "").strip().split(" ")[0]
        who = f" {uname}" if uname else ""
        reply = f"Hello{who}! Main {name} hoon, Smart Mode me bilkul ready. Bataiye kya command hai?"
    elif any(p in t for p in ("who are you", "kaun ho", "tumhara naam", "your name")):
        name = cfg.get("assistant_name") or "Jarvis"
        reply = f"Main {name} hoon, aapka personal voice AI assistant! Abhi main bina kisi API key ke Smart Local Mode me chal raha hoon."
    else:
        # 1) Try safe math calculation
        math_ans = _try_safe_math(raw)
        if math_ans:
            reply = math_ans
        else:
            # 2) Try free Wikipedia summary lookup for general knowledge questions
            is_question = any(
                k in t
                for k in (
                    "who is", "what is", "what are", "tell me about", "explain", "define",
                    "kaun hai", "kaun tha", "kya hai", "kya hota", "kya hoti", "bare me", "baare me", "?",
                )
            )
            wiki_ans = _wiki_lookup(raw) if is_question or len(raw.split()) <= 4 else None
            if wiki_ans:
                reply = wiki_ans
            else:
                suffix = f" ({note_reason})" if note_reason else ""
                reply = (
                    f"Is sawal ka exact jawab Smart Local Mode me nahi mila{suffix}. "
                    "Aap 'Google search ...' bol sakte hain, ya kabhi bhi Settings me free Groq key add karke full AI chat chalu kar sakte hain!"
                )

    return {
        "reply": reply,
        "actions": actions_taken,
        "pending_action": pending_action,
        "timers": timers_created,
        "engine": "local",
    }


def process_command(user_text: str) -> dict[str, Any]:
    """Process a voice or text command using the configured AI brain (with safe fallback)."""
    text = (user_text or "").strip()
    if not text:
        return {"ok": False, "reply": "Kuch bola nahi gaya.", "actions": [], "engine": "none"}

    cfg = load_config()
    provider = (cfg.get("provider") or "gemini").lower()
    result: dict[str, Any] | None = None
    fallback_note = ""

    if provider == "gemini" and cfg.get("gemini_api_key"):
        try:
            result = _run_gemini(text, cfg)
        except Exception as exc:
            fallback_note = f"Gemini error: {exc}"
    elif provider == "groq" and cfg.get("groq_api_key"):
        try:
            result = _run_groq(text, cfg)
        except Exception as exc:
            fallback_note = f"Groq error: {exc}"
    elif provider == "openai" and cfg.get("openai_api_key"):
        try:
            result = _run_openai(text, cfg)
        except Exception as exc:
            fallback_note = f"OpenAI error: {exc}"
    elif provider == "ollama":
        try:
            result = _run_ollama(text, cfg)
        except Exception as exc:
            fallback_note = f"Ollama error: {exc}"
    elif provider in ("gemini", "openai", "groq"):
        fallback_note = f"{provider.title()} API key not set"

    if result is None:
        result = _run_local_fallback(text, cfg, note_reason=fallback_note)
        if fallback_note and not result.get("actions"):
            result["warning"] = fallback_note

    _append_history(text, result["reply"])
    try:
        import memory_store
        action_names = [a.get("tool", "") for a in result.get("actions", []) if isinstance(a, dict)]
        memory_store.add_command_history(text, result["reply"], result.get("engine", "local"), action_names)
    except Exception:
        pass
    result["ok"] = True
    return result


def test_ai_connection(provider: str, api_key: str, model: str, base_url: str = "") -> dict[str, Any]:
    """Verify that Gemini, Groq, OpenAI, or Ollama connects properly."""
    prov = (provider or "gemini").lower().strip()
    cfg = load_config()

    if prov == "ollama":
        url_root = (base_url or cfg.get("ollama_url") or "http://localhost:11434").strip().rstrip("/")
        mdl = (model or cfg.get("ollama_model") or "qwen2.5:1.5b").strip()
        try:
            resp = _post_json(
                f"{url_root}/v1/chat/completions",
                {"model": mdl, "messages": [{"role": "user", "content": "Reply only: OK"}], "max_tokens": 10},
                {"Content-Type": "application/json", "Authorization": "Bearer ollama"},
                timeout=15,
            )
            text = resp.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
            return {"ok": True, "message": f"Ollama connected ({mdl}): {text or 'OK'}"}
        except Exception as exc:
            return {"ok": False, "message": f"Ollama connect nahi hua ({url_root}): {exc}. Ollama app chalu karke 'ollama pull {mdl}' chalayein."}

    key = (api_key or "").strip()
    if not key or "•" in key:
        key = cfg.get(f"{prov}_api_key", "")
    if not key:
        return {"ok": False, "message": f"Please enter a valid {prov.title()} API key first."}
    low = key.lower()
    if low.startswith(("http://", "https://", "www.")) or ".com" in low or "/" in low:
        hint_map = {
            "gemini": "https://aistudio.google.com/api-keys khol kar 'Create API key' click karein, aur jo AIza... wali key mile use paste karein.",
            "groq": "https://console.groq.com/keys khol kar 'Create API Key' click karein, aur jo gsk_... wali key mile use paste karein.",
            "openai": "https://platform.openai.com/api-keys khol kar 'Create new secret key' click karein, aur jo sk-... wali key mile use paste karein.",
        }
        return {
            "ok": False,
            "message": f"Aapne API Key ki jagah website URL paste kar diya hai! {hint_map.get(prov, '')}",
        }

    try:
        if prov == "gemini":
            mdl = (model or cfg.get("gemini_model") or "gemini-2.5-flash").strip()
            url = f"https://generativelanguage.googleapis.com/v1beta/models/{mdl}:generateContent?key={key}"
            resp = _post_json(
                url,
                {"contents": [{"role": "user", "parts": [{"text": "Reply only: OK"}]}]},
                {"Content-Type": "application/json"},
                timeout=15,
            )
            text = (
                resp.get("candidates", [{}])[0]
                .get("content", {})
                .get("parts", [{}])[0]
                .get("text", "")
                .strip()
            )
            return {"ok": True, "message": f"Gemini connected ({mdl}): {text or 'OK'}"}
        elif prov == "groq":
            mdl = (model or cfg.get("groq_model") or "llama-3.3-70b-versatile").strip()
            resp = _post_json(
                "https://api.groq.com/openai/v1/chat/completions",
                {"model": mdl, "messages": [{"role": "user", "content": "Reply only: OK"}], "max_tokens": 10},
                {"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
                timeout=15,
            )
            text = resp.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
            return {"ok": True, "message": f"Groq connected ({mdl}): {text or 'OK'}"}
        elif prov == "openai":
            mdl = (model or cfg.get("openai_model") or "gpt-4o-mini").strip()
            resp = _post_json(
                "https://api.openai.com/v1/chat/completions",
                {"model": mdl, "messages": [{"role": "user", "content": "Reply only: OK"}], "max_tokens": 10},
                {"Content-Type": "application/json", "Authorization": f"Bearer {key}"},
                timeout=15,
            )
            text = resp.get("choices", [{}])[0].get("message", {}).get("content", "").strip()
            return {"ok": True, "message": f"OpenAI connected ({mdl}): {text or 'OK'}"}
        return {"ok": False, "message": f"Unknown provider: {provider}"}
    except Exception as exc:
        return {"ok": False, "message": str(exc)}
