/* Browser-only voice and chat engine. No remote desktop calls. */
"use strict";
const $ = id => document.getElementById(id);
const state = { busy: false, listening: false, wake: false, voice: null, tts: true, speechId: 0 };
const language = () => $("quickLangSelect").value;
const voiceLanguage = () => language() === "hindi" ? "hi-IN" : "en-IN";
const mode = (name, label, hint) => {
  document.body.dataset.state = name;
  $("stateLabel").textContent = label;
  $("stateHint").textContent = hint;
};
const idle = () => mode("idle", "CLICK ORB TO START", "Mic permission dein ya chat mein type karein.");
const toast = text => {
  $("toast").textContent = text;
  $("toast").classList.remove("hidden");
  clearTimeout(toast.timer);
  toast.timer = setTimeout(() => $("toast").classList.add("hidden"), 3500);
};
function addMessage(role, value, source) {
  const msg = document.createElement("div"); msg.className = "msg " + role;
  const meta = document.createElement("div"); meta.className = "msg-meta";
  const name = document.createElement("span"); name.className = "msg-sender";
  name.textContent = role === "user" ? "You" : "Jarvis";
  const time = document.createElement("span"); time.className = "msg-time";
  time.textContent = new Date().toLocaleTimeString([], {hour:"2-digit", minute:"2-digit"});
  meta.append(name, time);
  const body = document.createElement("div"); body.className = "msg-body"; body.textContent = value;
  msg.append(meta, body);
  if (source) {
    try {
      const url = new URL(source);
      if (url.protocol === "https:" && ["en.wikipedia.org","hi.wikipedia.org","news.google.com","wttr.in","open-meteo.com"].includes(url.hostname)) {
        const link = document.createElement("a");
        link.style.color = "var(--accent)"; link.href = url.href; link.target = "_blank";
        link.rel = "noopener noreferrer"; link.textContent = "Source";
        msg.append(link);
      }
    } catch {}
  }
  $("chatFeed").append(msg); $("chatFeed").scrollTop = $("chatFeed").scrollHeight;
}
function stopMic() {
  state.listening = false;
  if (state.voice) { const r = state.voice; state.voice = null; try { r.abort(); } catch {} }
  $("orbBtn").setAttribute("aria-pressed", "false");
  $("micDockBtn").setAttribute("aria-pressed", "false");
}
function stopTts() {
  state.speechId++;
  if ("speechSynthesis" in window) speechSynthesis.cancel();
}
function speak(text) {
  if (!state.tts || !("speechSynthesis" in window)) { idle(); return; }
  stopTts();
  const generation = state.speechId;
  const utterance = new SpeechSynthesisUtterance(text.slice(0, 1000));
  utterance.lang = /[\u0900-\u097f]/.test(text) ? "hi-IN" : voiceLanguage();
  const available = speechSynthesis.getVoices();
  const voice = available.find(v => v.lang.toLowerCase() === utterance.lang.toLowerCase());
  if (voice) utterance.voice = voice;
  utterance.onend = utterance.onerror = () => { if (generation === state.speechId) idle(); };
  mode("speaking", "SPEAKING", "Click the orb to listen again.");
  speechSynthesis.speak(utterance);
  setTimeout(() => { if (generation === state.speechId && !speechSynthesis.speaking) idle(); }, 1500);
}
async function send(text) {
  text = String(text).trim();
  if (!text || state.busy) return;
  if (text.length > 300) { toast("Maximum 300 characters."); return; }
  stopMic(); stopTts();
  state.busy = true; $("liveTranscript").textContent = "";
  $("commandInput").value = "";
  addMessage("user", text);
  mode("thinking", "THINKING...", "Cloud assistant request process kar raha hai.");
  try {
    const response = await fetch("/api/command", {
      method:"POST", headers:{"Content-Type":"application/json"},
      body:JSON.stringify({text, language:language()}), signal:AbortSignal.timeout(25000)
    });
    if (response.status === 401) throw new Error("Session login required. Reload the page.");
    const data = await response.json();
    if (!response.ok || !data.ok) throw new Error(data.message || "Request failed.");
    addMessage("assistant", data.reply, data.source);
    speak(data.reply);
  } catch (error) {
    addMessage("assistant", error.name === "TimeoutError" ? "Request timed out. Please try again." : error.message || "Connection unavailable.");
    mode("error", "REQUEST FAILED", "Text command dobara try karein.");
  } finally { state.busy = false; }
}
function startMic() {
  if (state.busy) return;
  if (state.listening) { stopMic(); idle(); return; }
  const SpeechRecognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  if (!SpeechRecognition) {
    toast("Voice recognition is not supported in this browser. Try Chrome/Edge or type.");
    mode("error", "VOICE UNAVAILABLE", "Use text chat."); return;
  }
  stopTts();
  const recognition = new SpeechRecognition();
  recognition.lang = voiceLanguage(); recognition.continuous = state.wake; recognition.interimResults = true;
  recognition.onresult = e => {
    if (state.voice !== recognition) return;
    for (let i = e.resultIndex; i < e.results.length; i++) {
      const phrase = e.results[i][0].transcript.trim();
      $("liveTranscript").textContent = phrase;
      if (!e.results[i].isFinal) continue;
      if (!state.wake) { send(phrase); return; }
      const match = phrase.match(/^(?:hey\s+)?(?:jarvis|जार्विस)\b\s*[,.: -]*/i) || phrase.match(/^जार्विस\s*/u);
      if (!match) continue;
      const command = phrase.slice(match[0].length).trim();
      if (command) { send(command); return; }
      state.wake = false; updateWake();
      mode("listening", "LISTENING...", "Ab apna command boliye.");
    }
  };
  recognition.onerror = e => {
    if (state.voice !== recognition) return;
    stopMic(); mode("error", "VOICE UNAVAILABLE", e.error === "not-allowed" ? "Microphone permission blocked." : "Try again or type your message.");
  };
  recognition.onend = () => {
    if (state.voice !== recognition) return;
    stopMic();
    if (!state.busy) idle();
  };
  state.voice = recognition;
  try {
    recognition.start(); state.listening = true;
    $("orbBtn").setAttribute("aria-pressed", "true");
    $("micDockBtn").setAttribute("aria-pressed", "true");
    mode("listening", state.wake ? "SAY HEY JARVIS" : "LISTENING...", "Click again to stop the microphone.");
  } catch { stopMic(); mode("error", "MIC ERROR", "Type or try again."); }
}
function updateWake() {
  $("wakeToggleLabel").textContent = "Wake Word: " + (state.wake ? "ON" : "OFF");
  $("wakeToggleBtn").classList.toggle("active", state.wake);
  $("wakeToggleBtn").setAttribute("aria-pressed", String(state.wake));
}
$("orbBtn").addEventListener("click", startMic);
$("micDockBtn").addEventListener("click", startMic);
$("wakeToggleBtn").addEventListener("click", () => {
  stopMic(); state.wake = !state.wake; updateWake(); idle();
  toast(state.wake ? "Click the orb, then say Hey Jarvis." : "Direct voice mode enabled.");
});
$("quickLangSelect").addEventListener("change", () => {stopMic(); stopTts(); if (!state.busy) idle();});
$("ttsToggleBtn").addEventListener("click", () => {
  state.tts = !state.tts;
  $("ttsOnIcon").classList.toggle("hidden", !state.tts);
  $("ttsOffIcon").classList.toggle("hidden", state.tts);
  $("ttsToggleBtn").setAttribute("aria-pressed", String(state.tts));
  if (!state.tts) {stopTts(); if (!state.busy && !state.listening) idle();}
});
$("commandForm").addEventListener("submit", e => { e.preventDefault(); send($("commandInput").value); });
document.querySelectorAll("[data-cmd]").forEach(b => b.addEventListener("click", () => send(b.dataset.cmd)));
$("weatherWidget").addEventListener("click", () => send("Weather in Delhi"));
$("newsWidget").addEventListener("click", () => send("Latest India news"));
$("clearChatBtn").addEventListener("click", () => {
  if (state.busy) {toast("Please wait for the current reply.");return;}
  stopMic(); stopTts(); $("chatFeed").replaceChildren(); idle();
});
document.addEventListener("visibilitychange", () => {if (document.hidden) {stopMic(); stopTts(); if (!state.busy) idle();}});
function updateClock() { $("statTime").textContent = new Date().toLocaleTimeString([], {hour:"2-digit", minute:"2-digit"}); }
updateClock();setInterval(updateClock, 1000);
for (const [id, label] of [["hudWeatherText","Weather in Delhi"],["hudNewsText","India headlines"]]) $(id).textContent=label+" · Tap to fetch";
updateWake(); idle();
