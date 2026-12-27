"""Local configuration manager for Jarvis Voice AI Assistant.

Stores user preferences and API keys in config.json in the project root.
API keys are masked before being returned to the browser UI.
"""

from __future__ import annotations

import json
import threading
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
CONFIG_PATH = BASE_DIR / "config.json"

DEFAULT_CONFIG: dict[str, Any] = {
    "assistant_name": "Jarvis",
    "provider": "gemini",  # "gemini" | "groq" | "openai" | "ollama" | "local"
    "gemini_api_key": "",
    "gemini_model": "gemini-2.5-flash",
    "groq_api_key": "",
    "groq_model": "llama-3.3-70b-versatile",
    "openai_api_key": "",
    "openai_model": "gpt-4o-mini",
    "ollama_url": "http://localhost:11434",
    "ollama_model": "qwen2.5:1.5b",
    "language": "hinglish",  # "hinglish" | "hindi" | "english"
    "recognition_lang": "en-IN",  # "en-IN" | "hi-IN" | "en-US"
    "wake_words": [
        "hey jarvis",
        "jarvis",
        "hi jarvis",
        "ok jarvis",
        "suno jarvis",
        "hey assistant",
        "assistant",
        "जार्विस",
        "हे जार्विस",
        "सुनो जार्विस",
    ],
    "wake_word_enabled": True,
    "follow_up_seconds": 12,
    "tts_enabled": True,
    "tts_rate": 1.02,
    "tts_pitch": 1.0,
    "tts_voice": "",
    "sound_effects": True,
    "user_name": "",
    "default_city": "Delhi",
    "dictation_mode": False,
}

_lock = threading.Lock()


def mask_secret(value: str) -> str:
    """Return a masked preview of a secret key."""
    if not value:
        return ""
    value = value.strip()
    if len(value) <= 8:
        return "•" * len(value)
    return f"{value[:4]}{'•' * 8}{value[-4:]}"


def _is_masked(value: str) -> bool:
    return "•" in value


def looks_like_url(value: str) -> bool:
    """Detect when a user accidentally pastes a website URL instead of an API key."""
    s = (value or "").strip().lower()
    return (
        s.startswith(("http://", "https://", "www."))
        or ".com" in s
        or ".org" in s
        or ".dev" in s
        or "/" in s
    )


def load_config() -> dict[str, Any]:
    """Load configuration merged with defaults."""
    with _lock:
        data = dict(DEFAULT_CONFIG)
        if CONFIG_PATH.exists():
            try:
                saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                if isinstance(saved, dict):
                    for key, value in saved.items():
                        if key in DEFAULT_CONFIG:
                            data[key] = value
            except (json.JSONDecodeError, OSError):
                pass
        # Ensure wake_words is always a clean non-empty list
        if not isinstance(data.get("wake_words"), list) or not data["wake_words"]:
            data["wake_words"] = list(DEFAULT_CONFIG["wake_words"])
        return data


def save_config(updates: dict[str, Any]) -> dict[str, Any]:
    """Merge updates into config.json and return the updated full config."""
    with _lock:
        current = dict(DEFAULT_CONFIG)
        if CONFIG_PATH.exists():
            try:
                saved = json.loads(CONFIG_PATH.read_text(encoding="utf-8"))
                if isinstance(saved, dict):
                    current.update(saved)
            except (json.JSONDecodeError, OSError):
                pass

        for key, value in updates.items():
            if key not in DEFAULT_CONFIG:
                continue
            if key in ("gemini_api_key", "openai_api_key", "groq_api_key"):
                if isinstance(value, str):
                    cleaned = value.strip()
                    if cleaned == "" or not _is_masked(cleaned):
                        current[key] = cleaned
                continue
            if key == "wake_words":
                if isinstance(value, str):
                    words = [w.strip().lower() for w in value.split(",") if w.strip()]
                    if words:
                        current[key] = words
                elif isinstance(value, list):
                    words = [str(w).strip().lower() for w in value if str(w).strip()]
                    if words:
                        current[key] = words
                continue
            if key in ("follow_up_seconds",):
                try:
                    current[key] = max(0, min(60, int(value)))
                except (TypeError, ValueError):
                    pass
                continue
            if key in ("tts_rate", "tts_pitch"):
                try:
                    current[key] = max(0.5, min(2.0, float(value)))
                except (TypeError, ValueError):
                    pass
                continue
            current[key] = value

        CONFIG_PATH.write_text(
            json.dumps(current, indent=2, ensure_ascii=False),
            encoding="utf-8",
        )
        return current


def get_public_config() -> dict[str, Any]:
    """Return config safe for sending to the frontend (API keys masked)."""
    cfg = load_config()
    gemini_key = cfg.get("gemini_api_key", "")
    openai_key = cfg.get("openai_api_key", "")
    groq_key = cfg.get("groq_api_key", "")
    public = dict(cfg)
    public["gemini_api_key"] = mask_secret(gemini_key)
    public["openai_api_key"] = mask_secret(openai_key)
    public["groq_api_key"] = mask_secret(groq_key)
    public["has_gemini_key"] = bool(gemini_key) and not looks_like_url(gemini_key)
    public["has_openai_key"] = bool(openai_key) and not looks_like_url(openai_key)
    public["has_groq_key"] = bool(groq_key) and not looks_like_url(groq_key)
    return public
