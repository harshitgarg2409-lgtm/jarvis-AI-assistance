"""Free live real-time data feeds (NO API keys required).

- Weather: wttr.in JSON API with Open-Meteo fallback
- India & topic News: Google News RSS parsed with stdlib ElementTree
- Cricket / Sports: Google News Cricket/Sports RSS
"""

from __future__ import annotations

import json
import re
import time
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ET
from typing import Any

USER_AGENT = "JarvisDesktopAssistant/2.0"

# Tiny in-memory cache so HUD widget polling stays instant & respectful
_cache: dict[str, tuple[float, Any]] = {}


def _cache_get(key: str, ttl: int) -> Any | None:
    entry = _cache.get(key)
    if entry and (time.time() - entry[0]) < ttl:
        return entry[1]
    return None


def _cache_set(key: str, value: Any) -> Any:
    if len(_cache) >= 64:
        _cache.pop(next(iter(_cache)), None)
    _cache[key] = (time.time(), value)
    return value


def _fetch_text(url: str, timeout: int = 7) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        return resp.read(524289).decode("utf-8", errors="ignore")


def get_weather(city: str = "") -> dict[str, Any]:
    """Fetch current weather for a city (default Delhi if blank)."""
    target_city = (city or "").strip() or "Delhi"
    cache_key = f"weather:{target_city.lower()}"
    cached = _cache_get(cache_key, ttl=300)
    if cached:
        return cached

    # Primary: wttr.in JSON
    try:
        url = f"https://wttr.in/{urllib.parse.quote(target_city)}?format=j1"
        data = json.loads(_fetch_text(url, timeout=6))
        cur = (data.get("current_condition") or [{}])[0]
        area = (data.get("nearest_area") or [{}])[0]
        area_name = ((area.get("areaName") or [{}])[0]).get("value") or target_city
        temp_c = cur.get("temp_C")
        feels_c = cur.get("FeelsLikeC")
        desc = ((cur.get("weatherDesc") or [{}])[0]).get("value") or "Clear"
        humidity = cur.get("humidity")
        wind_kph = cur.get("windspeedKmph")
        result = {
            "ok": True,
            "action": "get_weather",
            "city": area_name,
            "temp_c": temp_c,
            "feels_c": feels_c,
            "condition": desc,
            "humidity": humidity,
            "wind_kph": wind_kph,
            "message": (
                f"{area_name} me abhi {temp_c}°C hai ({desc}), feels like {feels_c}°C, "
                f"humidity {humidity}% aur hawa {wind_kph} km/h."
            ),
        }
        return _cache_set(cache_key, result)
    except Exception:
        pass

    # Fallback: Open-Meteo geocoding + current weather
    try:
        geo_url = f"https://geocoding-api.open-meteo.com/v1/search?name={urllib.parse.quote_plus(target_city)}&count=1"
        geo = json.loads(_fetch_text(geo_url, timeout=6))
        places = geo.get("results") or []
        if places:
            p = places[0]
            lat, lon, pname = p["latitude"], p["longitude"], p.get("name", target_city)
            wx_url = (
                f"https://api.open-meteo.com/v1/forecast?latitude={lat}&longitude={lon}"
                "&current=temperature_2m,relative_humidity_2m,wind_speed_10m"
            )
            wx = json.loads(_fetch_text(wx_url, timeout=6)).get("current", {})
            temp_c = wx.get("temperature_2m")
            hum = wx.get("relative_humidity_2m")
            wind = wx.get("wind_speed_10m")
            result = {
                "ok": True,
                "action": "get_weather",
                "city": pname,
                "temp_c": temp_c,
                "condition": "Live",
                "humidity": hum,
                "wind_kph": wind,
                "message": f"{pname} me abhi {temp_c}°C hai, humidity {hum}% aur hawa {wind} km/h.",
            }
            return _cache_set(cache_key, result)
    except Exception as exc:
        return {"ok": False, "action": "get_weather", "message": f"Weather fetch nahi hua: {exc}"}

    return {"ok": False, "action": "get_weather", "message": f"{target_city} ka weather data nahi mila."}


def _parse_google_news_rss(url: str, limit: int = 5) -> list[dict[str, str]]:
    xml_text = _fetch_text(url, timeout=7)
    root = ET.fromstring(xml_text)
    items: list[dict[str, str]] = []
    for node in root.findall(".//item")[: max(1, min(10, int(limit or 5)))]:
        title = (node.findtext("title") or "").strip()
        # Strip trailing " - Source" nicely while keeping source field
        source = (node.findtext("source") or "").strip()
        if source and title.endswith(f" - {source}"):
            title = title[: -(len(source) + 3)].strip()
        link = (node.findtext("link") or "").strip()
        pub = (node.findtext("pubDate") or "").strip()
        if title:
            items.append({"title": title, "source": source, "link": link, "published": pub})
    return items


def get_news(topic: str = "india", limit: int = 5) -> dict[str, Any]:
    """Fetch latest India / topic news headlines from Google News RSS."""
    tp = (topic or "india").strip().lower()
    lim = max(1, min(8, int(limit or 5)))
    cache_key = f"news:{tp}:{lim}"
    cached = _cache_get(cache_key, ttl=300)
    if cached:
        return cached

    if tp in ("india", "top", "latest", "general", "aaj", "breaking"):
        url = "https://news.google.com/rss?hl=en-IN&gl=IN&ceid=IN:en"
        label = "Top India News"
    else:
        url = f"https://news.google.com/rss/search?q={urllib.parse.quote_plus(tp)}&hl=en-IN&gl=IN&ceid=IN:en"
        label = f"{tp.title()} News"

    try:
        items = _parse_google_news_rss(url, limit=lim)
        if not items:
            return {"ok": False, "action": "get_news", "items": [], "message": f"{label} abhi nahi mili."}
        spoken_lines = [f"{i + 1}. {it['title']}" for i, it in enumerate(items[:3])]
        result = {
            "ok": True,
            "action": "get_news",
            "topic": label,
            "items": items,
            "message": f"{label}: " + " | ".join(spoken_lines),
        }
        return _cache_set(cache_key, result)
    except Exception as exc:
        return {"ok": False, "action": "get_news", "items": [], "message": f"News fetch nahi hui: {exc}"}


def get_cricket_updates(query: str = "India cricket score", limit: int = 4) -> dict[str, Any]:
    """Fetch latest live cricket / sports match updates via RSS."""
    q = (query or "India cricket score").strip()
    if "cricket" not in q.lower() and "ipl" not in q.lower():
        q = f"{q} cricket"
    clean_q = re.sub(r"\s+", " ", q).strip()
    res = get_news(topic=clean_q, limit=limit)
    if res.get("ok"):
        res["action"] = "get_cricket_updates"
        res["topic"] = "Cricket Updates"
        res["message"] = "Cricket updates: " + " | ".join(f"{i + 1}. {it['title']}" for i, it in enumerate(res["items"][:3]))
    return res
