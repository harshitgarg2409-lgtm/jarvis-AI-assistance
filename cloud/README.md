# JARVIS Cloud — separate keyless preview

This folder is an independent cloud version derived from your original JARVIS interface.
It does not change the desktop server, its configuration, or the main Git branch.

## 1. Local preview on Windows

Extract this ZIP into your existing AI project folder so the new folder is `AI\cloud`.
In Antigravity, open Terminal in the AI project and run:

```cmd
cd cloud
python cloud_server.py
```

Open http://127.0.0.1:8766 in your browser. When the sign-in box opens,
use username `jarvis` and the random password printed in the terminal.
Do not share that password or screenshot it. The preview is bound to localhost.
Press Ctrl+C to stop. No external Python packages are needed for the local preview.

Try `Calculate 25 * 4`, `What is Python?`, or `Weather in Delhi`.
The microphone and voice reply depend on your browser and permissions.
Wake word recognition is off initially; turn it on and click the orb to start listening.
Browser speech recognition may use the browser's speech service.
Click the orb again or switch away from the page to stop listening.

## 2. Cloud deployment settings (after local testing)

Push only the new cloud folder on your cloud-deployment branch.
Use Render's Python web service with the following settings:

- Branch: cloud-deployment
- Root directory: cloud
- Build: pip install -r requirements.txt
- Start: gunicorn --bind 0.0.0.0:$PORT --workers 1 --threads 4 cloud_server:app
- Health check path: /api/health
- Environment variable: JARVIS_ACCESS_PASSWORD (a private unique password, at least 16 characters)

Set the password through the hosting dashboard's environment settings, never in Git.
The deployment refuses requests if the password is missing. Use the hosting service's HTTPS URL only.
For a non-Render host, set JARVIS_ORIGIN to the exact HTTPS origin when behind a reverse proxy.
Official deployment guide: https://render.com/docs/deploy-flask

## Features and limitations

- Original dark orb interface, text chat, browser voice input and speech output.
- Keyless rule-based commands, bounded arithmetic, simple study answers, and attributed encyclopedia lookup.
- Weather and news use your existing public-data feed code; internet access and upstream availability matter.
- No full generative model or conversational memory is connected.
- No cloud desktop execution, file access, screenshots, API-key configuration, autostart or personal data persistence.
- Single-owner password-protected demo, not a production multi-user service. In-memory limits reset on service restart.
- The local server is for development only. Gunicorn is used on the cloud host.
- Backend unit tests: `python -m unittest -v test_cloud` (live calls are mocked).
- Actual browser microphone, upstream data and cloud hosting need testing on the target devices/platform.
