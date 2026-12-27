# Jarvis — Voice AI Desktop Assistant

Aapka personal **Voice AI Desktop Assistant** jo Hinglish, Hindi aur English me baat karta hai, **"Hey Jarvis"** wake word sun kar jagta hai, aur aapke Windows PC ki real commands follow karta hai!

## Features
- **Hands-Free Wake Word**: `"Hey Jarvis"`, `"Jarvis"`, `"Suno Jarvis"`, `"Hey Assistant"` ya apna custom wake word.
- **Full AI Brain (Function Calling)**:
  - **Google Gemini API** (`gemini-2.5-flash` default)
  - **OpenAI API** (`gpt-4o-mini` default)
  - **Offline Basic Mode** (bina API key ke bhi basic PC commands chalti hain)
- **Languages**: Hinglish, Hindi (हिंदी), aur English — samjhe bhi aur bole bhi!
- **Desktop Controls**:
  - Apps kholna aur band karna (`Chrome`, `VS Code`, `Notepad`, `Calculator`, `Spotify`, `WhatsApp`, etc.)
  - YouTube song/video auto-play & Google Search
  - Volume up/down/mute/exact `%` & Media Play/Pause/Next/Prev
  - Laptop Brightness control
  - Screenshot capture (`screenshots/` folder me save hota hai)
  - Text typing (Hindi + English Unicode) & Hotkeys (`copy`, `paste`, `new tab`, `show desktop`, etc.)
  - Timers/Reminders (live countdown + voice alarm) & Quick Notes (`notes/` folder)
  - Live CPU, RAM, Battery, Date/Time status
  - Safe confirmation gate for `shutdown`, `restart`, `sleep`, `lock`
- **Desktop App Window + Modern Web UI**: Edge/Chrome `--app` mode me native app jaisa look + live reactive voice orb!

## Kaise Chalayein (Quick Start)
1. **`start.bat`** par double-click karein (ya terminal me `python server.py` chalayein).
2. Ek sleek desktop window khulegi (`http://localhost:8765`).
3. Center wale **Glowing Orb** par ek baar click karke Microphone permission **Allow** kar dein.
4. **Settings (Gear Icon)** khol kar apna free AI brain choose karein:
   - **Google Gemini** (free key: https://aistudio.google.com/api-keys — note plural `api-keys`!)
   - **Groq** (free & ultra fast: https://console.groq.com/keys)
   - **Ollama** (100% free offline local AI, no API key: https://ollama.com/download → `ollama pull llama3.2`)
   - **OpenAI** (https://platform.openai.com/api-keys)
   Phir **Test Key** dabayein aur **Save Settings** karein.
5. Ab bas boliye: **"Hey Jarvis!"**

## Example Voice Commands
- *"Hey Jarvis, YouTube pe Kesariya chala do"*
- *"Jarvis, VS Code khol do"*
- *"Jarvis, volume 40 percent kar do"*
- *"Jarvis, screenshot le lo"*
- *"Jarvis, battery kitni bachi hai?"*
- *"Jarvis, 5 minute ka timer lagao"*
- *"Jarvis, note likho kal subah 9 baje gym jana hai"*
- *"Jarvis, ek mast joke sunao"*
- *"Jarvis, PC lock kar do"* (confirm poochega: *Haan / Nahi*)
- *"Jarvis, Chrome band kar do"*

## Privacy & Security
- Local server sirf `127.0.0.1` par chalta hai (bahar se koi access nahi kar sakta).
- Aapki API keys sirf aapke PC par `config.json` me save hoti hain (aur `.gitignore` me hain).
- Destructive power actions (`shutdown`, `restart`, `sleep`, `lock`) bina aapki confirmation ke nahi chalte.
