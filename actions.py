"""Windows desktop controller for Jarvis Voice AI Assistant.

Uses pure Python stdlib + native Windows APIs / PowerShell so it runs cleanly
with zero fragile C-extension dependencies on any Python 3.x version.
"""

from __future__ import annotations

import ctypes
import datetime
import json
import os
import platform
import re
import shutil
import socket
import subprocess
import time
import urllib.parse
import urllib.request
import webbrowser
from pathlib import Path
from typing import Any

BASE_DIR = Path(__file__).resolve().parent
NOTES_DIR = BASE_DIR / "notes"
SCREENSHOTS_DIR = BASE_DIR / "screenshots"
NOTES_FILE = NOTES_DIR / "jarvis_notes.json"

CREATE_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)
IS_WINDOWS = platform.system().lower() == "windows"

# Virtual key codes for media & volume control
VK_VOLUME_MUTE = 0xAD
VK_VOLUME_DOWN = 0xAE
VK_VOLUME_UP = 0xAF
VK_MEDIA_NEXT_TRACK = 0xB0
VK_MEDIA_PREV_TRACK = 0xB1
VK_MEDIA_STOP = 0xB2
VK_MEDIA_PLAY_PAUSE = 0xB3
KEYEVENTF_KEYUP = 0x0002

# Friendly app aliases -> (launch target, process names to kill)
APP_ALIASES: dict[str, tuple[str, list[str]]] = {
    "chrome": ("chrome", ["chrome.exe"]),
    "google chrome": ("chrome", ["chrome.exe"]),
    "browser": ("chrome", ["chrome.exe", "msedge.exe"]),
    "edge": ("msedge", ["msedge.exe"]),
    "microsoft edge": ("msedge", ["msedge.exe"]),
    "brave": ("brave", ["brave.exe"]),
    "firefox": ("firefox", ["firefox.exe"]),
    "notepad": ("notepad", ["notepad.exe"]),
    "calculator": ("calc", ["CalculatorApp.exe", "calc.exe"]),
    "calc": ("calc", ["CalculatorApp.exe", "calc.exe"]),
    "paint": ("mspaint", ["mspaint.exe"]),
    "mspaint": ("mspaint", ["mspaint.exe"]),
    "explorer": ("explorer", ["explorer.exe"]),
    "file explorer": ("explorer", ["explorer.exe"]),
    "file manager": ("explorer", ["explorer.exe"]),
    "files": ("explorer", ["explorer.exe"]),
    "cmd": ("cmd", ["cmd.exe"]),
    "command prompt": ("cmd", ["cmd.exe"]),
    "terminal": ("wt", ["WindowsTerminal.exe", "cmd.exe"]),
    "powershell": ("powershell", ["powershell.exe"]),
    "vscode": ("code", ["Code.exe"]),
    "vs code": ("code", ["Code.exe"]),
    "visual studio code": ("code", ["Code.exe"]),
    "code": ("code", ["Code.exe"]),
    "task manager": ("taskmgr", ["Taskmgr.exe"]),
    "settings": ("ms-settings:", ["SystemSettings.exe"]),
    "windows settings": ("ms-settings:", ["SystemSettings.exe"]),
    "control panel": ("control", ["control.exe"]),
    "word": ("winword", ["WINWORD.EXE"]),
    "ms word": ("winword", ["WINWORD.EXE"]),
    "excel": ("excel", ["EXCEL.EXE"]),
    "ms excel": ("excel", ["EXCEL.EXE"]),
    "powerpoint": ("powerpnt", ["POWERPNT.EXE"]),
    "spotify": ("spotify:", ["Spotify.exe"]),
    "whatsapp": ("whatsapp:", ["WhatsApp.exe"]),
    "telegram": ("tg:", ["Telegram.exe"]),
    "discord": ("discord:", ["Discord.exe"]),
    "clock": ("ms-clock:", ["Time.exe"]),
    "camera": ("microsoft.windows.camera:", ["WindowsCamera.exe"]),
    "snipping tool": ("snippingtool", ["SnippingTool.exe"]),
    "vlc": ("vlc", ["vlc.exe"]),
    "store": ("ms-windows-store:", ["WinStore.App.exe"]),
    "microsoft store": ("ms-windows-store:", ["WinStore.App.exe"]),
    "youtube": ("https://www.youtube.com", []),
    "gmail": ("https://mail.google.com", []),
    "google": ("https://www.google.com", []),
    "chatgpt": ("https://chatgpt.com", []),
    "gemini": ("https://gemini.google.com", []),
    "github": ("https://github.com", []),
    "instagram": ("https://www.instagram.com", []),
    "whatsapp web": ("https://web.whatsapp.com", []),
}

SAFE_FOLDERS: dict[str, Path] = {
    "desktop": Path.home() / "Desktop",
    "downloads": Path.home() / "Downloads",
    "download": Path.home() / "Downloads",
    "documents": Path.home() / "Documents",
    "document": Path.home() / "Documents",
    "pictures": Path.home() / "Pictures",
    "photos": Path.home() / "Pictures",
    "music": Path.home() / "Music",
    "videos": Path.home() / "Videos",
    "home": Path.home(),
    "screenshots": SCREENSHOTS_DIR,
    "notes": NOTES_DIR,
}

# OneDrive Desktop fallback on Windows
if not (Path.home() / "Desktop").exists() and (Path.home() / "OneDrive" / "Desktop").exists():
    SAFE_FOLDERS["desktop"] = Path.home() / "OneDrive" / "Desktop"
if not (Path.home() / "Documents").exists() and (Path.home() / "OneDrive" / "Documents").exists():
    SAFE_FOLDERS["documents"] = Path.home() / "OneDrive" / "Documents"
    SAFE_FOLDERS["document"] = Path.home() / "OneDrive" / "Documents"
if not (Path.home() / "Pictures").exists() and (Path.home() / "OneDrive" / "Pictures").exists():
    SAFE_FOLDERS["pictures"] = Path.home() / "OneDrive" / "Pictures"
    SAFE_FOLDERS["photos"] = Path.home() / "OneDrive" / "Pictures"


def _run_powershell(script: str, timeout: int = 12) -> tuple[bool, str]:
    """Run a PowerShell command silently and return (ok, output)."""
    if not IS_WINDOWS:
        return False, "PowerShell actions are only supported on Windows."
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", script],
            capture_output=True,
            text=True,
            timeout=timeout,
            creationflags=CREATE_NO_WINDOW,
        )
        output = (completed.stdout or "").strip()
        err = (completed.stderr or "").strip()
        if completed.returncode == 0:
            return True, output
        return False, err or output or "Command failed"
    except subprocess.TimeoutExpired:
        return False, "PowerShell command timed out."
    except OSError as exc:
        return False, str(exc)


def _tap_vk(vk_code: int, times: int = 1) -> None:
    """Press and release a Windows virtual key code."""
    if not IS_WINDOWS:
        return
    user32 = ctypes.windll.user32
    for _ in range(max(1, times)):
        user32.keybd_event(vk_code, 0, 0, 0)
        time.sleep(0.02)
        user32.keybd_event(vk_code, 0, KEYEVENTF_KEYUP, 0)
        time.sleep(0.02)


def _set_exact_volume(level: int) -> tuple[bool, str]:
    """Set Windows master volume (0-100) using Core Audio COM via PowerShell."""
    level = max(0, min(100, int(level)))
    scalar = level / 100.0
    ps_script = f"""
$ErrorActionPreference = 'Stop'
Add-Type -TypeDefinition @'
using System;
using System.Runtime.InteropServices;
[Guid("5CDF2C82-841E-4546-9722-0CF74078229A"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IAudioEndpointVolume {{
    int RegisterControlChangeNotify(IntPtr pNotify);
    int UnregisterControlChangeNotify(IntPtr pNotify);
    int GetChannelCount(out int pnChannelCount);
    int SetMasterVolumeLevel(float fLevelDB, Guid pguidEventContext);
    int SetMasterVolumeLevelScalar(float fLevel, Guid pguidEventContext);
    int GetMasterVolumeLevel(out float pfLevelDB);
    int GetMasterVolumeLevelScalar(out float pfLevel);
    int SetChannelVolumeLevel(uint nChannel, float fLevelDB, Guid pguidEventContext);
    int SetChannelVolumeLevelScalar(uint nChannel, float fLevel, Guid pguidEventContext);
    int GetChannelVolumeLevel(uint nChannel, out float pfLevelDB);
    int GetChannelVolumeLevelScalar(uint nChannel, out float pfLevel);
    int SetMute([MarshalAs(UnmanagedType.Bool)] bool bMute, Guid pguidEventContext);
    int GetMute(out bool pbMute);
}}
[Guid("D666063F-1587-4E43-81F1-B948E807363F"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IMMDevice {{
    int Activate(ref Guid id, int clsCtx, int activationParams, out IAudioEndpointVolume aev);
}}
[Guid("A95664D2-9614-4F35-A746-DE8DB63617E6"), InterfaceType(ComInterfaceType.InterfaceIsIUnknown)]
interface IMMDeviceEnumerator {{
    int EnumAudioEndpoints(int dataFlow, int stateMask, out IntPtr devices);
    int GetDefaultAudioEndpoint(int dataFlow, int role, out IMMDevice endpoint);
}}
[ComImport, Guid("BCDE0395-E52F-467C-8E3D-C4579291692E")]
class MMDeviceEnumeratorComObject {{ }}
public class AudioCtl {{
    public static void SetVolume(float level) {{
        var enumerator = new MMDeviceEnumeratorComObject() as IMMDeviceEnumerator;
        IMMDevice dev;
        enumerator.GetDefaultAudioEndpoint(0, 1, out dev);
        var iid = typeof(IAudioEndpointVolume).GUID;
        IAudioEndpointVolume epv;
        dev.Activate(ref iid, 23, 0, out epv);
        epv.SetMute(false, Guid.Empty);
        epv.SetMasterVolumeLevelScalar(level, Guid.Empty);
    }}
}}
'@
[AudioCtl]::SetVolume({scalar:.2f})
Write-Output "OK"
"""
    return _run_powershell(ps_script, timeout=15)


def open_app(app_name: str) -> dict[str, Any]:
    """Open a Windows application or website alias."""
    raw = (app_name or "").strip()
    key = raw.lower()
    if not key:
        return {"ok": False, "message": "App name missing."}

    # Direct URL shortcut
    if key in APP_ALIASES:
        target, _ = APP_ALIASES[key]
        if target.startswith("http://") or target.startswith("https://"):
            webbrowser.open(target)
            return {"ok": True, "message": f"Opened {raw} in browser.", "action": "open_app", "target": target}
        try:
            if IS_WINDOWS:
                resolved = shutil.which(target)
                if resolved and resolved.lower().endswith((".cmd", ".bat")):
                    subprocess.Popen(
                        ["cmd", "/c", resolved],
                        stdout=subprocess.DEVNULL,
                        stderr=subprocess.DEVNULL,
                        creationflags=CREATE_NO_WINDOW,
                    )
                else:
                    os.startfile(resolved or target)  # type: ignore[attr-defined]
            else:
                webbrowser.open(target)
            return {"ok": True, "message": f"Opened {raw}.", "action": "open_app", "target": raw}
        except OSError:
            # Fallback to PowerShell Start-Process
            ok, err = _run_powershell(f'Start-Process "{target}"')
            if ok:
                return {"ok": True, "message": f"Opened {raw}.", "action": "open_app", "target": raw}
            return {"ok": False, "message": f"Could not open {raw}: {err}"}

    # Fallback: try fuzzy match inside aliases
    for alias, (target, _) in APP_ALIASES.items():
        if alias in key or key in alias:
            if target.startswith("http://") or target.startswith("https://"):
                webbrowser.open(target)
                return {"ok": True, "message": f"Opened {alias} in browser.", "action": "open_app", "target": target}
            try:
                if IS_WINDOWS:
                    os.startfile(target)  # type: ignore[attr-defined]
                return {"ok": True, "message": f"Opened {alias}.", "action": "open_app", "target": alias}
            except OSError:
                pass

    # Final fallback: Start-Process safely escaped
    safe_name = raw.replace('"', "").replace("'", "")
    ok, _ = _run_powershell(f'Start-Process -FilePath "{safe_name}"')
    if ok:
        return {"ok": True, "message": f"Opened {safe_name}.", "action": "open_app", "target": safe_name}

    # Try Windows Start menu apps lookup
    ps_lookup = (
        f"$app = Get-StartApps | Where-Object {{ $_.Name -like '*{safe_name}*' }} | Select-Object -First 1; "
        f"if ($app) {{ Start-Process \"shell:AppsFolder\\$($app.AppID)\"; Write-Output $app.Name }} else {{ exit 1 }}"
    )
    ok2, out2 = _run_powershell(ps_lookup, timeout=10)
    if ok2 and out2:
        return {"ok": True, "message": f"Opened {out2}.", "action": "open_app", "target": out2}

    return {"ok": False, "message": f"Could not find or open '{safe_name}' on this PC."}


def close_app(app_name: str) -> dict[str, Any]:
    """Close a running Windows application."""
    raw = (app_name or "").strip()
    key = raw.lower()
    if not key:
        return {"ok": False, "message": "App name missing."}

    # Protect critical shell processes from accidental kill
    if key in ("explorer", "file explorer", "windows", "system", "csrss", "wininit"):
        return {"ok": False, "message": "Closing core Windows explorer/system processes is blocked for safety."}

    processes: list[str] = []
    if key in APP_ALIASES:
        processes = list(APP_ALIASES[key][1])
    else:
        clean = re.sub(r"[^a-zA-Z0-9._ -]", "", raw).strip()
        if clean:
            processes = [clean if clean.lower().endswith(".exe") else f"{clean}.exe"]

    closed_any = False
    for proc in processes:
        try:
            res = subprocess.run(
                ["taskkill", "/IM", proc, "/F"],
                capture_output=True,
                text=True,
                timeout=8,
                creationflags=CREATE_NO_WINDOW,
            )
            if res.returncode == 0:
                closed_any = True
        except (OSError, subprocess.TimeoutExpired):
            continue

    if closed_any:
        return {"ok": True, "message": f"Closed {raw}.", "action": "close_app", "target": raw}
    return {"ok": False, "message": f"{raw} was not running or could not be closed."}


def volume_control(mode: str, level: int | None = None, steps: int = 5) -> dict[str, Any]:
    """Adjust system volume: up, down, mute, unmute, set."""
    mode = (mode or "").lower().strip()
    if mode in ("up", "increase", "badhao", "louder"):
        tap_count = max(1, min(25, int(steps or 5)))
        _tap_vk(VK_VOLUME_UP, tap_count)
        return {"ok": True, "message": f"Increased volume by {tap_count * 2}%.", "action": "volume_control"}
    if mode in ("down", "decrease", "kam", "quieter", "lower"):
        tap_count = max(1, min(25, int(steps or 5)))
        _tap_vk(VK_VOLUME_DOWN, tap_count)
        return {"ok": True, "message": f"Decreased volume by {tap_count * 2}%.", "action": "volume_control"}
    if mode in ("mute", "toggle_mute", "silent", "quiet", "unmute"):
        _tap_vk(VK_VOLUME_MUTE, 1)
        return {"ok": True, "message": "Toggled audio mute.", "action": "volume_control"}
    if mode == "set" and level is not None:
        lvl = max(0, min(100, int(level)))
        ok, err = _set_exact_volume(lvl)
        if ok:
            return {"ok": True, "message": f"Set volume to {lvl}%.", "action": "volume_control"}
        return {"ok": False, "message": f"Could not set exact volume: {err}"}
    return {"ok": False, "message": f"Unknown volume mode: {mode}"}


def media_control(command: str) -> dict[str, Any]:
    """Control media playback: play_pause, next, previous, stop."""
    cmd = (command or "").lower().strip()
    mapping = {
        "play_pause": (VK_MEDIA_PLAY_PAUSE, "Toggled play/pause."),
        "play": (VK_MEDIA_PLAY_PAUSE, "Toggled play/pause."),
        "pause": (VK_MEDIA_PLAY_PAUSE, "Toggled play/pause."),
        "resume": (VK_MEDIA_PLAY_PAUSE, "Toggled play/pause."),
        "next": (VK_MEDIA_NEXT_TRACK, "Skipped to next track."),
        "previous": (VK_MEDIA_PREV_TRACK, "Went to previous track."),
        "prev": (VK_MEDIA_PREV_TRACK, "Went to previous track."),
        "stop": (VK_MEDIA_STOP, "Stopped media playback."),
    }
    if cmd not in mapping:
        return {"ok": False, "message": f"Unknown media command: {command}"}
    vk, msg = mapping[cmd]
    _tap_vk(vk, 1)
    return {"ok": True, "message": msg, "action": "media_control"}


def brightness_control(mode: str, level: int | None = None, step: int = 15) -> dict[str, Any]:
    """Adjust laptop screen brightness via WMI."""
    mode = (mode or "").lower().strip()
    ok, current_str = _run_powershell(
        "(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightness -ErrorAction Stop).CurrentBrightness"
    )
    if not ok or not current_str.strip().isdigit():
        return {"ok": False, "message": "Brightness control is not supported on this monitor."}
    current = int(current_str.strip())

    if mode == "set" and level is not None:
        target = max(5, min(100, int(level)))
    elif mode in ("up", "increase"):
        target = max(5, min(100, current + max(5, min(50, int(step or 15)))))
    elif mode in ("down", "decrease"):
        target = max(5, min(100, current - max(5, min(50, int(step or 15)))))
    else:
        return {"ok": True, "message": f"Current brightness is {current}%."}

    ok2, err = _run_powershell(
        f"(Get-CimInstance -Namespace root/WMI -ClassName WmiMonitorBrightnessMethods).WmiSetBrightness(1, {target})"
    )
    if ok2:
        return {"ok": True, "message": f"Brightness set to {target}%.", "action": "brightness_control"}
    return {"ok": False, "message": f"Failed to change brightness: {err}"}


def take_screenshot() -> dict[str, Any]:
    """Capture the primary screen to screenshots/ folder."""
    SCREENSHOTS_DIR.mkdir(parents=True, exist_ok=True)
    stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
    file_path = SCREENSHOTS_DIR / f"screenshot_{stamp}.png"
    escaped = str(file_path).replace("'", "''")
    ps_script = f"""
Add-Type -AssemblyName System.Windows.Forms
Add-Type -AssemblyName System.Drawing
$bounds = [System.Windows.Forms.Screen]::PrimaryScreen.Bounds
$bmp = New-Object System.Drawing.Bitmap $bounds.Width, $bounds.Height
$graphics = [System.Drawing.Graphics]::FromImage($bmp)
$graphics.CopyFromScreen($bounds.Location, [System.Drawing.Point]::Empty, $bounds.Size)
$bmp.Save('{escaped}', [System.Drawing.Imaging.ImageFormat]::Png)
$graphics.Dispose()
$bmp.Dispose()
Write-Output 'SAVED'
"""
    ok, out = _run_powershell(ps_script, timeout=15)
    if ok and "SAVED" in out and file_path.exists():
        return {
            "ok": True,
            "message": f"Screenshot saved to {file_path.name}.",
            "path": str(file_path),
            "action": "take_screenshot",
        }
    return {"ok": False, "message": f"Failed to take screenshot: {out}"}


def open_website(url_or_name: str) -> dict[str, Any]:
    """Open a URL or common website name in the default browser."""
    raw = (url_or_name or "").strip()
    if not raw:
        return {"ok": False, "message": "Website name or URL missing."}

    shortcuts = {
        "youtube": "https://www.youtube.com",
        "google": "https://www.google.com",
        "gmail": "https://mail.google.com",
        "github": "https://github.com",
        "chatgpt": "https://chatgpt.com",
        "gemini": "https://gemini.google.com",
        "instagram": "https://www.instagram.com",
        "facebook": "https://www.facebook.com",
        "twitter": "https://x.com",
        "x": "https://x.com",
        "linkedin": "https://www.linkedin.com",
        "whatsapp": "https://web.whatsapp.com",
        "netflix": "https://www.netflix.com",
        "amazon": "https://www.amazon.in",
        "flipkart": "https://www.flipkart.com",
        "wikipedia": "https://www.wikipedia.org",
        "reddit": "https://www.reddit.com",
        "stackoverflow": "https://stackoverflow.com",
        "maps": "https://maps.google.com",
        "google maps": "https://maps.google.com",
        "drive": "https://drive.google.com",
        "google drive": "https://drive.google.com",
        "spotify": "https://open.spotify.com",
    }
    lower = raw.lower()
    if lower in shortcuts:
        url = shortcuts[lower]
    elif raw.startswith("http://") or raw.startswith("https://"):
        url = raw
    elif "." in raw and " " not in raw:
        url = f"https://{raw}"
    else:
        url = f"https://www.google.com/search?q={urllib.parse.quote_plus(raw)}"

    webbrowser.open(url)
    return {"ok": True, "message": f"Opened {url}.", "action": "open_website", "url": url}


def google_search(query: str) -> dict[str, Any]:
    """Search Google in the browser."""
    q = (query or "").strip()
    if not q:
        return {"ok": False, "message": "Search query missing."}
    url = f"https://www.google.com/search?q={urllib.parse.quote_plus(q)}"
    webbrowser.open(url)
    return {"ok": True, "message": f"Searching Google for '{q}'.", "action": "google_search", "url": url}


def youtube_play(query: str, auto_play: bool = True) -> dict[str, Any]:
    """Search YouTube and optionally open the top matching video directly."""
    q = (query or "").strip()
    if not q:
        webbrowser.open("https://www.youtube.com")
        return {"ok": True, "message": "Opened YouTube.", "action": "youtube_play"}

    search_url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(q)}"
    video_url = search_url

    if auto_play:
        try:
            req = urllib.request.Request(
                search_url,
                headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"},
            )
            with urllib.request.urlopen(req, timeout=5) as resp:
                html = resp.read().decode("utf-8", errors="ignore")
            match = re.search(r'"videoId":"([a-zA-Z0-9_-]{11})"', html)
            if match:
                video_url = f"https://www.youtube.com/watch?v={match.group(1)}"
        except Exception:
            video_url = search_url

    webbrowser.open(video_url)
    mode_label = "Playing" if "watch?v=" in video_url else "Searching"
    return {"ok": True, "message": f"{mode_label} '{q}' on YouTube.", "action": "youtube_play", "url": video_url}


def type_text(text: str) -> dict[str, Any]:
    """Type text into the currently focused window via clipboard + Ctrl+V (supports Hindi/Unicode!)."""
    if not text:
        return {"ok": False, "message": "No text provided to type."}
    # Copy text safely via temp stdin to preserve Unicode/Hindi characters
    ps_set = """
$inputText = [Console]::In.ReadToEnd()
Set-Clipboard -Value $inputText
Add-Type -AssemblyName System.Windows.Forms
Start-Sleep -Milliseconds 120
[System.Windows.Forms.SendKeys]::SendWait('^v')
Write-Output 'TYPED'
"""
    try:
        completed = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", ps_set],
            input=text,
            capture_output=True,
            text=True,
            timeout=10,
            encoding="utf-8",
            creationflags=CREATE_NO_WINDOW,
        )
        if completed.returncode == 0 and "TYPED" in (completed.stdout or ""):
            return {"ok": True, "message": "Typed text into active window.", "action": "type_text"}
        return {"ok": False, "message": (completed.stderr or "Typing failed").strip()}
    except Exception as exc:
        return {"ok": False, "message": str(exc)}


def press_hotkey(keys: str) -> dict[str, Any]:
    """Press a keyboard shortcut in SendKeys format (friendly names accepted)."""
    raw = (keys or "").lower().strip()
    aliases = {
        "copy": "^c",
        "paste": "^v",
        "cut": "^x",
        "undo": "^z",
        "redo": "^y",
        "select all": "^a",
        "save": "^s",
        "find": "^f",
        "new tab": "^t",
        "close tab": "^w",
        "reopen tab": "^+t",
        "switch window": "%{TAB}",
        "alt tab": "%{TAB}",
        "minimize all": "^{ESC}",
        "show desktop": "#d",
        "enter": "{ENTER}",
        "escape": "{ESC}",
        "esc": "{ESC}",
        "backspace": "{BACKSPACE}",
        "tab": "{TAB}",
        "space": " ",
        "refresh": "{F5}",
        "f5": "{F5}",
        "fullscreen": "{F11}",
        "f11": "{F11}",
    }
    if raw in aliases:
        send_key = aliases[raw]
    else:
        # Convert e.g. "ctrl+shift+s" -> "^+s"
        parts = [p.strip() for p in raw.split("+") if p.strip()]
        mods = ""
        key_part = ""
        for p in parts:
            if p in ("ctrl", "control"):
                mods += "^"
            elif p == "shift":
                mods += "+"
            elif p == "alt":
                mods += "%"
            elif p in ("enter", "return"):
                key_part = "{ENTER}"
            elif p in ("esc", "escape"):
                key_part = "{ESC}"
            elif p == "tab":
                key_part = "{TAB}"
            elif p == "delete":
                key_part = "{DELETE}"
            elif p.startswith("f") and p[1:].isdigit():
                key_part = f"{{{p.upper()}}}"
            elif len(p) == 1:
                key_part = p
        if not key_part:
            return {"ok": False, "message": f"Unsupported hotkey: {keys}"}
        send_key = mods + key_part

    if send_key == "#d":
        ok, err = _run_powershell("(New-Object -ComObject Shell.Application).MinimizeAll()")
        return {"ok": ok, "message": "Minimized all windows." if ok else err, "action": "press_hotkey"}

    safe_key = send_key.replace("'", "''")
    ps_script = f"Add-Type -AssemblyName System.Windows.Forms; [System.Windows.Forms.SendKeys]::SendWait('{safe_key}'); Write-Output 'OK'"
    ok, out = _run_powershell(ps_script)
    return {"ok": ok, "message": f"Pressed shortcut {keys}." if ok else out, "action": "press_hotkey"}


def open_folder(folder_name: str) -> dict[str, Any]:
    """Open a common user folder in Windows Explorer."""
    key = (folder_name or "").lower().strip()
    path = SAFE_FOLDERS.get(key)
    if not path:
        return {
            "ok": False,
            "message": f"Unknown folder '{folder_name}'. Available: {', '.join(sorted(set(SAFE_FOLDERS.keys())))}.",
        }
    path.mkdir(parents=True, exist_ok=True)
    if IS_WINDOWS:
        os.startfile(str(path))  # type: ignore[attr-defined]
    return {"ok": True, "message": f"Opened {key} folder.", "action": "open_folder", "path": str(path)}


def get_system_info() -> dict[str, Any]:
    """Fetch CPU, RAM, Battery, Disk, IP, Date, and Time."""
    now = datetime.datetime.now()
    info: dict[str, Any] = {
        "ok": True,
        "time": now.strftime("%I:%M %p"),
        "date": now.strftime("%A, %d %B %Y"),
        "hostname": socket.gethostname(),
        "os": f"{platform.system()} {platform.release()}",
        "cpu_percent": None,
        "ram_used_gb": None,
        "ram_total_gb": None,
        "ram_percent": None,
        "battery_percent": None,
        "battery_charging": None,
        "disk_free_gb": None,
        "disk_total_gb": None,
    }

    ps_script = """
$cpu = (Get-CimInstance Win32_Processor -ErrorAction SilentlyContinue | Measure-Object -Property LoadPercentage -Average).Average
$os = Get-CimInstance Win32_OperatingSystem -ErrorAction SilentlyContinue
if ($os -and $os.TotalVisibleMemorySize -gt 0) {
    $ramTotal = [math]::Round($os.TotalVisibleMemorySize / 1MB, 1)
    $ramFree = [math]::Round($os.FreePhysicalMemory / 1MB, 1)
    $ramUsed = [math]::Round($ramTotal - $ramFree, 1)
    $ramPct = [math]::Round(($ramUsed / $ramTotal) * 100)
} else {
    $ramTotal = $null
    $ramUsed = $null
    $ramPct = $null
}
$bat = Get-CimInstance Win32_Battery -ErrorAction SilentlyContinue | Select-Object -First 1
$batPct = if ($bat) { $bat.EstimatedChargeRemaining } else { $null }
$batChg = if ($bat) { ($bat.BatteryStatus -eq 2) } else { $null }
$disk = Get-CimInstance Win32_LogicalDisk -Filter "DeviceID='C:'" -ErrorAction SilentlyContinue
$diskTotal = if ($disk) { [math]::Round($disk.Size / 1GB, 1) } else { $null }
$diskFree = if ($disk) { [math]::Round($disk.FreeSpace / 1GB, 1) } else { $null }
@{
    cpu_percent = $cpu
    ram_used_gb = $ramUsed
    ram_total_gb = $ramTotal
    ram_percent = $ramPct
    battery_percent = $batPct
    battery_charging = $batChg
    disk_free_gb = $diskFree
    disk_total_gb = $diskTotal
} | ConvertTo-Json -Compress
"""
    ok, out = _run_powershell(ps_script, timeout=10)
    if ok and out:
        try:
            stats = json.loads(out)
            info.update(stats)
        except json.JSONDecodeError:
            pass

    parts = [f"Time {info['time']}", f"Date {info['date']}"]
    if info["cpu_percent"] is not None:
        parts.append(f"CPU {info['cpu_percent']}%")
    if info["ram_percent"] is not None:
        parts.append(f"RAM {info['ram_percent']}% ({info['ram_used_gb']}/{info['ram_total_gb']} GB)")
    if info["battery_percent"] is not None:
        state = "charging" if info["battery_charging"] else "on battery"
        parts.append(f"Battery {info['battery_percent']}% ({state})")
    if info["disk_free_gb"] is not None:
        parts.append(f"C: free {info['disk_free_gb']} GB")

    info["message"] = " | ".join(parts)
    return info


def read_notes() -> list[dict[str, Any]]:
    """Return all saved quick notes."""
    if not NOTES_FILE.exists():
        return []
    try:
        data = json.loads(NOTES_FILE.read_text(encoding="utf-8"))
        return data if isinstance(data, list) else []
    except (json.JSONDecodeError, OSError):
        return []


def create_note(title: str, content: str) -> dict[str, Any]:
    """Save a quick note locally and return it."""
    NOTES_DIR.mkdir(parents=True, exist_ok=True)
    notes = read_notes()
    note = {
        "id": str(int(time.time() * 1000)),
        "title": (title or "Quick Note").strip()[:80],
        "content": (content or "").strip(),
        "created_at": datetime.datetime.now().strftime("%d %b %Y, %I:%M %p"),
    }
    notes.insert(0, note)
    NOTES_FILE.write_text(json.dumps(notes[:100], indent=2, ensure_ascii=False), encoding="utf-8")
    return {"ok": True, "message": f"Saved note: {note['title']}.", "note": note, "action": "create_note"}


def delete_note(note_id: str) -> dict[str, Any]:
    """Delete a saved note by ID."""
    notes = read_notes()
    updated = [n for n in notes if str(n.get("id")) != str(note_id)]
    NOTES_DIR.mkdir(parents=True, exist_ok=True)
    NOTES_FILE.write_text(json.dumps(updated, indent=2, ensure_ascii=False), encoding="utf-8")
    return {"ok": True, "message": "Note deleted.", "notes": updated}


def clipboard_action(mode: str, text: str = "") -> dict[str, Any]:
    """Read or write Windows clipboard."""
    mode = (mode or "").lower().strip()
    if mode in ("read", "get", "paste_preview"):
        ok, out = _run_powershell("Get-Clipboard")
        if ok:
            snippet = out[:400] if out else "(Clipboard is empty)"
            return {"ok": True, "message": snippet, "text": out, "action": "clipboard_action"}
        return {"ok": False, "message": f"Could not read clipboard: {out}"}
    if mode in ("write", "set", "copy"):
        try:
            subprocess.run(
                ["powershell", "-NoProfile", "-NonInteractive", "-Command", "Set-Clipboard -Value ([Console]::In.ReadToEnd())"],
                input=text,
                capture_output=True,
                text=True,
                timeout=8,
                encoding="utf-8",
                creationflags=CREATE_NO_WINDOW,
            )
            return {"ok": True, "message": "Copied text to clipboard.", "action": "clipboard_action"}
        except Exception as exc:
            return {"ok": False, "message": str(exc)}
    return {"ok": False, "message": f"Unknown clipboard mode: {mode}"}


def system_power(action: str, confirmed: bool = False) -> dict[str, Any]:
    """Power operations with safety confirmation gate."""
    act = (action or "").lower().strip()
    if act not in ("lock", "sleep", "shutdown", "restart"):
        return {"ok": False, "message": f"Unsupported power action: {action}"}

    # Always ask confirmation for destructive/disruptive actions unless explicitly confirmed
    if not confirmed:
        labels = {
            "lock": "lock the PC",
            "sleep": "put the PC to sleep",
            "shutdown": "shut down the PC",
            "restart": "restart the PC",
        }
        return {
            "ok": True,
            "needs_confirmation": True,
            "pending_action": {"tool": "system_power", "args": {"action": act}},
            "message": f"Confirmation needed to {labels[act]}.",
        }

    if act == "lock":
        ok, err = _run_powershell("rundll32.exe user32.dll,LockWorkStation")
        return {"ok": ok, "message": "PC locked." if ok else err, "action": "system_power"}
    if act == "sleep":
        ok, err = _run_powershell("rundll32.exe powrprof.dll,SetSuspendState 0,1,0")
        return {"ok": ok, "message": "Putting PC to sleep." if ok else err, "action": "system_power"}
    if act == "shutdown":
        ok, err = _run_powershell("shutdown /s /t 10")
        return {"ok": ok, "message": "Shutting down in 10 seconds. Run 'shutdown /a' to cancel." if ok else err, "action": "system_power"}
    if act == "restart":
        ok, err = _run_powershell("shutdown /r /t 10")
        return {"ok": ok, "message": "Restarting in 10 seconds. Run 'shutdown /a' to cancel." if ok else err, "action": "system_power"}
    return {"ok": False, "message": "Action cancelled."}


def cancel_shutdown() -> dict[str, Any]:
    """Abort a pending Windows shutdown or restart."""
    ok, err = _run_powershell("shutdown /a")
    return {"ok": ok, "message": "Pending shutdown/restart cancelled." if ok else f"No pending shutdown to cancel ({err})."}


def set_timer_action(seconds: int, label: str = "Timer") -> dict[str, Any]:
    """Return a timer directive so the Web UI runs an active countdown with voice alarm."""
    secs = max(1, min(86400, int(seconds or 60)))
    return {
        "ok": True,
        "action": "set_timer",
        "timer": {
            "id": str(int(time.time() * 1000)),
            "seconds": secs,
            "label": (label or "Timer").strip()[:60],
        },
        "message": f"Timer set for {secs} seconds ({label}).",
    }


# -------------------- v2.0 Advanced File Manager --------------------
_SKIP_DIRS = {".venv", "node_modules", ".git", "__pycache__", "AppData", "$Recycle.Bin"}


def _is_within_user_dirs(path: Path) -> bool:
    try:
        resolved = path.resolve()
        home = Path.home().resolve()
        return str(resolved).lower().startswith(str(home).lower()) or str(resolved).lower().startswith(
            str(BASE_DIR.resolve()).lower()
        )
    except OSError:
        return False


def search_files(query: str, folder: str = "all", limit: int = 8) -> dict[str, Any]:
    """Search files by name inside common user folders (Desktop, Downloads, Documents, etc.)."""
    q = (query or "").strip().lower()
    if not q:
        return {"ok": False, "message": "Search karne ke liye file ka naam boliye."}

    f_key = (folder or "all").strip().lower()
    if f_key in SAFE_FOLDERS:
        roots = [SAFE_FOLDERS[f_key]]
    else:
        roots = list({SAFE_FOLDERS["desktop"], SAFE_FOLDERS["downloads"], SAFE_FOLDERS["documents"], SAFE_FOLDERS["pictures"], SAFE_FOLDERS["music"], SAFE_FOLDERS["videos"]})

    matches: list[dict[str, Any]] = []
    scanned = 0
    max_scan = 4000
    for root in roots:
        if not root.exists():
            continue
        for dirpath, dirnames, filenames in os.walk(root):
            dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
            for fn in filenames:
                scanned += 1
                if scanned > max_scan:
                    break
                if q in fn.lower():
                    full = Path(dirpath) / fn
                    try:
                        stat = full.stat()
                        size_kb = round(stat.st_size / 1024, 1)
                    except OSError:
                        size_kb = 0.0
                    matches.append({"name": fn, "path": str(full), "size_kb": size_kb})
                    if len(matches) >= max(1, min(15, int(limit or 8))):
                        break
            if len(matches) >= max(1, min(15, int(limit or 8))) or scanned > max_scan:
                break
        if len(matches) >= max(1, min(15, int(limit or 8))):
            break

    if not matches:
        return {"ok": True, "action": "search_files", "files": [], "message": f"'{query}' naam ki koi file nahi mili."}
    names = ", ".join(m["name"] for m in matches[:4])
    return {
        "ok": True,
        "action": "search_files",
        "files": matches,
        "message": f"{len(matches)} file(s) mili: {names}",
    }


def list_recent_files(folder: str = "downloads", limit: int = 8) -> dict[str, Any]:
    """List recently modified files in a user folder."""
    f_key = (folder or "downloads").strip().lower()
    target_dir = SAFE_FOLDERS.get(f_key, SAFE_FOLDERS["downloads"])
    if not target_dir.exists():
        return {"ok": False, "message": f"{f_key.title()} folder nahi mila."}

    entries: list[tuple[float, dict[str, Any]]] = []
    try:
        for item in target_dir.iterdir():
            if item.is_file():
                try:
                    st = item.stat()
                    entries.append(
                        (
                            st.st_mtime,
                            {
                                "name": item.name,
                                "path": str(item),
                                "size_kb": round(st.st_size / 1024, 1),
                                "modified": datetime.datetime.fromtimestamp(st.st_mtime).strftime("%d %b, %I:%M %p"),
                            },
                        )
                    )
                except OSError:
                    continue
    except OSError as exc:
        return {"ok": False, "message": str(exc)}

    entries.sort(key=lambda x: x[0], reverse=True)
    top = [x[1] for x in entries[: max(1, min(15, int(limit or 8)))]]
    if not top:
        return {"ok": True, "action": "list_recent_files", "files": [], "message": f"{f_key.title()} me koi recent file nahi hai."}
    summary = ", ".join(f["name"] for f in top[:3])
    return {
        "ok": True,
        "action": "list_recent_files",
        "folder": f_key,
        "files": top,
        "message": f"{f_key.title()} ki recent files: {summary}.",
    }


def create_folder(folder_name: str, parent: str = "desktop") -> dict[str, Any]:
    """Create a new folder inside a safe user directory (default Desktop)."""
    clean = re.sub(r'[<>:"/\\|?*]', "", (folder_name or "")).strip()
    if not clean or clean in (".", ".."):
        return {"ok": False, "message": "Valid folder name dijiye."}
    parent_key = (parent or "desktop").strip().lower()
    base = SAFE_FOLDERS.get(parent_key, SAFE_FOLDERS["desktop"])
    dest = base / clean
    if not _is_within_user_dirs(dest):
        return {"ok": False, "message": "Safety: sirf user folders me hi folder bana sakte hain."}
    dest.mkdir(parents=True, exist_ok=True)
    return {
        "ok": True,
        "action": "create_folder",
        "path": str(dest),
        "message": f"{parent_key.title()} par '{clean}' folder bana diya hai!",
    }


def open_path(target_path: str) -> dict[str, Any]:
    """Safely open a file or folder inside the user's home directory."""
    raw = (target_path or "").strip()
    if not raw:
        return {"ok": False, "message": "Path missing."}
    p = Path(raw)
    if not _is_within_user_dirs(p) or not p.exists():
        return {"ok": False, "message": "File ya folder nahi mila ya allowed path ke bahar hai."}
    if IS_WINDOWS:
        os.startfile(str(p))  # type: ignore[attr-defined]
    return {"ok": True, "action": "open_path", "message": f"Opened {p.name}.", "path": str(p)}


# -------------------- v2.0 WhatsApp & Email Quick Drafts --------------------
def whatsapp_draft(message: str, phone: str = "") -> dict[str, Any]:
    """Open WhatsApp Web/App with a pre-filled voice message draft (user hits Send)."""
    msg = (message or "").strip()
    digits = re.sub(r"[^\d]", "", str(phone or ""))
    if digits and len(digits) == 10:
        digits = "91" + digits  # Default India country code for 10-digit mobile
    encoded = urllib.parse.quote(msg)
    if digits:
        url = f"https://wa.me/{digits}?text={encoded}" if msg else f"https://wa.me/{digits}"
    else:
        url = f"https://api.whatsapp.com/send?text={encoded}" if msg else "https://web.whatsapp.com"
    webbrowser.open(url)
    return {
        "ok": True,
        "action": "whatsapp_draft",
        "url": url,
        "message": "WhatsApp message draft ready karke khol diya hai — bas Send click kar dein!" if msg else "WhatsApp khol diya hai!",
    }


def email_draft(to: str = "", subject: str = "", body: str = "") -> dict[str, Any]:
    """Open Gmail compose with pre-filled recipient, subject, and body."""
    params: dict[str, str] = {"view": "cm", "fs": "1"}
    if to.strip():
        params["to"] = to.strip()
    if subject.strip():
        params["su"] = subject.strip()
    if body.strip():
        params["body"] = body.strip()
    url = "https://mail.google.com/mail/?" + urllib.parse.urlencode(params)
    webbrowser.open(url)
    return {
        "ok": True,
        "action": "email_draft",
        "url": url,
        "message": "Email draft Gmail me ready karke khol diya hai!",
    }


# -------------------- v2.0 Windows Auto-Start Toggle --------------------
def _startup_shortcut_path() -> Path:
    appdata = os.environ.get("APPDATA") or str(Path.home() / "AppData" / "Roaming")
    return Path(appdata) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "Startup" / "Jarvis AI Assistant.lnk"


def get_autostart_status() -> dict[str, Any]:
    lnk = _startup_shortcut_path()
    return {"ok": True, "enabled": lnk.exists(), "path": str(lnk)}


def set_autostart(enabled: bool) -> dict[str, Any]:
    """Enable or disable launching Jarvis automatically when Windows starts."""
    lnk = _startup_shortcut_path()
    if not enabled:
        try:
            if lnk.exists():
                lnk.unlink()
            return {"ok": True, "enabled": False, "message": "Windows Auto-Start band kar diya hai."}
        except OSError as exc:
            return {"ok": False, "message": str(exc)}

    target = str(BASE_DIR / "start.bat").replace("'", "''")
    workdir = str(BASE_DIR).replace("'", "''")
    lnk_str = str(lnk).replace("'", "''")
    ps_script = (
        f"$ws = New-Object -ComObject WScript.Shell; "
        f"$sc = $ws.CreateShortcut('{lnk_str}'); "
        f"$sc.TargetPath = '{target}'; "
        f"$sc.WorkingDirectory = '{workdir}'; "
        f"$sc.WindowStyle = 7; "
        f"$sc.Description = 'Jarvis Voice AI Desktop Assistant'; "
        f"$sc.Save(); Write-Output 'OK'"
    )
    ok, out = _run_powershell(ps_script)
    if ok and "OK" in out:
        return {"ok": True, "enabled": True, "message": "Windows Auto-Start ON kar diya hai!"}
    return {"ok": False, "enabled": lnk.exists(), "message": f"Auto-Start set nahi hua: {out}"}


# -------------------- v2.0 Window Control & Multi-Step Routines --------------------
def window_control(action: str) -> dict[str, Any]:
    act = (action or "").lower().strip()
    mapping = {
        "show_desktop": "show desktop",
        "minimize_all": "minimize all",
        "switch_window": "switch window",
        "new_tab": "new tab",
        "close_tab": "close tab",
        "reopen_tab": "reopen tab",
        "refresh": "refresh",
        "fullscreen": "fullscreen",
    }
    if act in mapping:
        return press_hotkey(mapping[act])
    return press_hotkey(act)


def run_routine(name_or_id: str) -> dict[str, Any]:
    """Execute a multi-step Jarvis workflow/routine by name, trigger, or ID."""
    import memory_store

    routine = memory_store.find_routine(name_or_id)
    if not routine:
        return {"ok": False, "action": "run_routine", "message": f"'{name_or_id}' naam ka koi routine nahi mila."}

    step_results: list[dict[str, Any]] = []
    messages: list[str] = []
    for st in routine.get("steps", []):
        tool = str(st.get("tool", ""))
        args = st.get("args") or {}
        if tool == "run_routine":
            continue  # prevent recursive loops
        res = execute_tool(tool, args)
        step_results.append({"tool": tool, "args": args, "result": res})
        if res.get("message"):
            messages.append(str(res["message"]))

    return {
        "ok": True,
        "action": "run_routine",
        "routine": routine["name"],
        "steps": step_results,
        "message": f"{routine['name']} activate kar diya! " + " ".join(messages[:3]),
    }


def execute_tool(name: str, args: dict[str, Any], confirmed: bool = False) -> dict[str, Any]:
    """Dispatch a tool call by name from either AI brain, routines, or local parser."""
    args = args or {}
    if name == "open_app":
        return open_app(str(args.get("app_name", "")))
    if name == "close_app":
        return close_app(str(args.get("app_name", "")))
    if name == "volume_control":
        return volume_control(
            str(args.get("mode", "up")),
            args.get("level"),
            int(args.get("steps", 5) or 5),
        )
    if name == "media_control":
        return media_control(str(args.get("command", "play_pause")))
    if name == "brightness_control":
        return brightness_control(
            str(args.get("mode", "get")),
            args.get("level"),
            int(args.get("step", 15) or 15),
        )
    if name == "take_screenshot":
        return take_screenshot()
    if name == "open_website":
        return open_website(str(args.get("site", "")))
    if name == "google_search":
        return google_search(str(args.get("query", "")))
    if name == "youtube_play":
        return youtube_play(str(args.get("query", "")), bool(args.get("auto_play", True)))
    if name == "type_text":
        return type_text(str(args.get("text", "")))
    if name == "press_hotkey":
        return press_hotkey(str(args.get("keys", "")))
    if name == "window_control":
        return window_control(str(args.get("action", "show_desktop")))
    if name == "open_folder":
        return open_folder(str(args.get("folder_name", "downloads")))
    if name == "search_files":
        return search_files(str(args.get("query", "")), str(args.get("folder", "all")))
    if name == "list_recent_files":
        return list_recent_files(str(args.get("folder", "downloads")), int(args.get("limit", 8) or 8))
    if name == "create_folder":
        return create_folder(str(args.get("folder_name", "")), str(args.get("parent", "desktop")))
    if name == "open_path":
        return open_path(str(args.get("path", "")))
    if name == "whatsapp_draft":
        return whatsapp_draft(str(args.get("message", "")), str(args.get("phone", "")))
    if name == "email_draft":
        return email_draft(str(args.get("to", "")), str(args.get("subject", "")), str(args.get("body", "")))
    if name == "get_weather":
        import live_info
        from config_manager import load_config
        city = str(args.get("city") or load_config().get("default_city") or "Delhi")
        return live_info.get_weather(city)
    if name == "get_news":
        import live_info
        return live_info.get_news(str(args.get("topic", "india")), int(args.get("limit", 5) or 5))
    if name == "get_cricket_updates":
        import live_info
        return live_info.get_cricket_updates(str(args.get("query", "India cricket score")))
    if name == "remember_fact":
        import memory_store
        return memory_store.remember_fact(str(args.get("fact", "")), str(args.get("category", "general")))
    if name == "recall_memories":
        import memory_store
        items = memory_store.list_memories()
        if not items:
            return {"ok": True, "action": "recall_memories", "memories": [], "message": "Abhi mujhe aapke bare me koi saved memory nahi hai."}
        summary = "; ".join(m.get("text", "") for m in items[:6])
        return {"ok": True, "action": "recall_memories", "memories": items, "message": f"Mujhe ye yaad hai: {summary}"}
    if name == "run_routine":
        return run_routine(str(args.get("name", "")))
    if name == "get_system_info":
        return get_system_info()
    if name == "create_note":
        return create_note(str(args.get("title", "Quick Note")), str(args.get("content", "")))
    if name == "clipboard_action":
        return clipboard_action(str(args.get("mode", "read")), str(args.get("text", "")))
    if name == "system_power":
        return system_power(str(args.get("action", "lock")), confirmed=confirmed)
    if name == "cancel_shutdown":
        return cancel_shutdown()
    if name == "set_timer":
        return set_timer_action(int(args.get("seconds", 60) or 60), str(args.get("label", "Timer")))
    return {"ok": False, "message": f"Unknown tool: {name}"}
