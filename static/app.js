/* Jarvis Voice AI Desktop Assistant — Frontend Engine
 * Features:
 * - Always-on Wake Word detection ("Hey Jarvis", "Jarvis", "Suno Jarvis", etc.)
 * - Continuous follow-up conversation window
 * - Web Audio API reactive orb visualizer + futuristic activation chimes
 * - Hinglish / Hindi / English Speech Recognition & TTS
 * - Gemini / OpenAI / Local Backend tool execution + confirmation flow
 * - Live PC telemetry, Notes drawer, and Countdown Timers with voice alarm
 */

const state = {
  config: null,
  voiceActive: false,         // User activated continuous listening
  mode: "idle",               // idle | standby | listening | thinking | executing | speaking | error
  followUpUntil: 0,           // Timestamp until which wake word isn't needed
  isProcessing: false,
  isSpeaking: false,
  pendingAction: null,
  timers: [],
  notes: [],
  voices: [],
  recognition: null,
  restartTimer: null,
  audioCtx: null,
  analyser: null,
  micStream: null,
  freqData: null,
  lastWakeAckAt: 0,
  lastInterim: "",
};

// DOM References
const el = {
  body: document.body,
  assistantTitle: document.getElementById("assistantTitle"),
  welcomeSender: document.getElementById("welcomeSender"),
  engineBadge: document.getElementById("engineBadge"),
  apiBanner: document.getElementById("apiBanner"),
  bannerSettingsBtn: document.getElementById("bannerSettingsBtn"),
  statTime: document.getElementById("statTime"),
  statCpu: document.getElementById("statCpu"),
  statRam: document.getElementById("statRam"),
  statBat: document.getElementById("statBat"),
  wakeToggleBtn: document.getElementById("wakeToggleBtn"),
  wakeToggleLabel: document.getElementById("wakeToggleLabel"),
  quickLangSelect: document.getElementById("quickLangSelect"),
  drawerBtn: document.getElementById("drawerBtn"),
  drawerBadge: document.getElementById("drawerBadge"),
  settingsBtn: document.getElementById("settingsBtn"),
  orbBtn: document.getElementById("orbBtn"),
  orbCanvas: document.getElementById("orbCanvas"),
  stateLabel: document.getElementById("stateLabel"),
  stateHint: document.getElementById("stateHint"),
  liveTranscript: document.getElementById("liveTranscript"),
  confirmCard: document.getElementById("confirmCard"),
  confirmText: document.getElementById("confirmText"),
  confirmYesBtn: document.getElementById("confirmYesBtn"),
  confirmNoBtn: document.getElementById("confirmNoBtn"),
  chatFeed: document.getElementById("chatFeed"),
  clearChatBtn: document.getElementById("clearChatBtn"),
  commandForm: document.getElementById("commandForm"),
  commandInput: document.getElementById("commandInput"),
  micDockBtn: document.getElementById("micDockBtn"),
  ttsToggleBtn: document.getElementById("ttsToggleBtn"),
  ttsOnIcon: document.getElementById("ttsOnIcon"),
  ttsOffIcon: document.getElementById("ttsOffIcon"),
  // Drawer
  drawerBackdrop: document.getElementById("drawerBackdrop"),
  notesDrawer: document.getElementById("notesDrawer"),
  closeDrawerBtn: document.getElementById("closeDrawerBtn"),
  timersList: document.getElementById("timersList"),
  notesList: document.getElementById("notesList"),
  addNoteForm: document.getElementById("addNoteForm"),
  noteTitleInput: document.getElementById("noteTitleInput"),
  noteContentInput: document.getElementById("noteContentInput"),
  // Settings Modal
  settingsModal: document.getElementById("settingsModal"),
  closeSettingsBtn: document.getElementById("closeSettingsBtn"),
  cancelSettingsBtn: document.getElementById("cancelSettingsBtn"),
  settingsForm: document.getElementById("settingsForm"),
  cfgAssistantName: document.getElementById("cfgAssistantName"),
  cfgUserName: document.getElementById("cfgUserName"),
  cfgDefaultCity: document.getElementById("cfgDefaultCity"),
  cfgAutoStart: document.getElementById("cfgAutoStart"),
  dictateToggleBtn: document.getElementById("dictateToggleBtn"),
  dictateToggleLabel: document.getElementById("dictateToggleLabel"),
  weatherWidget: document.getElementById("weatherWidget"),
  newsWidget: document.getElementById("newsWidget"),
  hudWeatherText: document.getElementById("hudWeatherText"),
  hudNewsText: document.getElementById("hudNewsText"),
  routineBar: document.getElementById("routineBar"),
  routinesList: document.getElementById("routinesList"),
  addRoutineForm: document.getElementById("addRoutineForm"),
  routineNameInput: document.getElementById("routineNameInput"),
  routineTriggerInput: document.getElementById("routineTriggerInput"),
  routineAppInput: document.getElementById("routineAppInput"),
  routineSiteInput: document.getElementById("routineSiteInput"),
  addMemoryForm: document.getElementById("addMemoryForm"),
  memoryInput: document.getElementById("memoryInput"),
  memoryList: document.getElementById("memoryList"),
  historySearchInput: document.getElementById("historySearchInput"),
  clearAllHistoryBtn: document.getElementById("clearAllHistoryBtn"),
  historyList: document.getElementById("historyList"),
  fileSearchForm: document.getElementById("fileSearchForm"),
  fileSearchInput: document.getElementById("fileSearchInput"),
  recentFolderSelect: document.getElementById("recentFolderSelect"),
  loadRecentBtn: document.getElementById("loadRecentBtn"),
  filesList: document.getElementById("filesList"),
  cfgProvider: document.getElementById("cfgProvider"),
  cfgLanguage: document.getElementById("cfgLanguage"),
  geminiFields: document.getElementById("geminiFields"),
  groqFields: document.getElementById("groqFields"),
  ollamaFields: document.getElementById("ollamaFields"),
  openaiFields: document.getElementById("openaiFields"),
  cfgGeminiKey: document.getElementById("cfgGeminiKey"),
  cfgGeminiModel: document.getElementById("cfgGeminiModel"),
  cfgGroqKey: document.getElementById("cfgGroqKey"),
  cfgGroqModel: document.getElementById("cfgGroqModel"),
  cfgOllamaUrl: document.getElementById("cfgOllamaUrl"),
  cfgOllamaModel: document.getElementById("cfgOllamaModel"),
  cfgOpenaiKey: document.getElementById("cfgOpenaiKey"),
  cfgOpenaiModel: document.getElementById("cfgOpenaiModel"),
  testGeminiBtn: document.getElementById("testGeminiBtn"),
  testGroqBtn: document.getElementById("testGroqBtn"),
  testOllamaBtn: document.getElementById("testOllamaBtn"),
  testOpenaiBtn: document.getElementById("testOpenaiBtn"),
  testStatus: document.getElementById("testStatus"),
  cfgWakeWords: document.getElementById("cfgWakeWords"),
  cfgRecLang: document.getElementById("cfgRecLang"),
  cfgFollowUp: document.getElementById("cfgFollowUp"),
  cfgVoice: document.getElementById("cfgVoice"),
  cfgRate: document.getElementById("cfgRate"),
  rateVal: document.getElementById("rateVal"),
  cfgWakeEnabled: document.getElementById("cfgWakeEnabled"),
  cfgSfxEnabled: document.getElementById("cfgSfxEnabled"),
  toast: document.getElementById("toast"),
};

// -------------------- Utilities --------------------
function showToast(message) {
  el.toast.textContent = message;
  el.toast.classList.remove("hidden");
  clearTimeout(showToast._t);
  showToast._t = setTimeout(() => el.toast.classList.add("hidden"), 3000);
}

function nowTimeStr() {
  return new Date().toLocaleTimeString([], { hour: "2-digit", minute: "2-digit" });
}

function setMode(mode, customHint) {
  state.mode = mode;
  el.body.dataset.state = mode;
  const wakeName = (state.config?.wake_words?.[0] || "hey jarvis").replace(/\b\w/g, (c) => c.toUpperCase());

  const labels = {
    idle: ["CLICK ORB TO START", `Phir "${wakeName}" bolkar koi bhi command dein`],
    standby: [`LISTENING FOR "${wakeName.toUpperCase()}"`, "Hands-free wake word active hai — bas naam pukariye"],
    listening: ["LISTENING...", "Boliye apni command — main sun raha hoon"],
    thinking: ["THINKING...", "AI brain aapki command samajh raha hai"],
    executing: ["EXECUTING ACTION...", "Aapke PC par command chal rahi hai"],
    speaking: ["SPEAKING...", "Interrupt karne ke liye orb click karein"],
    error: ["MIC / ERROR", "Click orb to retry ya neeche text me command likhein"],
  };
  const [title, hint] = labels[mode] || labels.idle;
  el.stateLabel.textContent = title;
  el.stateHint.textContent = customHint || hint;
}

// -------------------- Futuristic Web Audio Chimes --------------------
function ensureAudioCtx() {
  if (!state.audioCtx) {
    const AudioCtx = window.AudioContext || window.webkitAudioContext;
    if (AudioCtx) state.audioCtx = new AudioCtx();
  }
  if (state.audioCtx && state.audioCtx.state === "suspended") {
    state.audioCtx.resume().catch(() => {});
  }
  return state.audioCtx;
}

function playChime(type = "wake") {
  if (state.config && !state.config.sound_effects) return;
  const ctx = ensureAudioCtx();
  if (!ctx) return;

  const now = ctx.currentTime;
  const playTone = (freq, start, dur, gainPeak = 0.08, wave = "sine") => {
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.type = wave;
    osc.frequency.setValueAtTime(freq, start);
    gain.gain.setValueAtTime(0.0001, start);
    gain.gain.exponentialRampToValueAtTime(gainPeak, start + 0.02);
    gain.gain.exponentialRampToValueAtTime(0.0001, start + dur);
    osc.connect(gain);
    gain.connect(ctx.destination);
    osc.start(start);
    osc.stop(start + dur + 0.02);
  };

  if (type === "wake") {
    playTone(587.33, now, 0.14, 0.09);
    playTone(880, now + 0.09, 0.22, 0.09);
  } else if (type === "done") {
    playTone(660, now, 0.12, 0.06);
    playTone(990, now + 0.07, 0.16, 0.05);
  } else if (type === "alarm") {
    for (let i = 0; i < 3; i++) {
      playTone(880, now + i * 0.35, 0.16, 0.12, "triangle");
      playTone(1174.66, now + i * 0.35 + 0.14, 0.16, 0.12, "triangle");
    }
  } else if (type === "error") {
    playTone(260, now, 0.18, 0.08, "sawtooth");
    playTone(190, now + 0.14, 0.22, 0.06, "sawtooth");
  }
}

// -------------------- Reactive Orb Visualizer --------------------
async function setupMicAnalyser() {
  if (state.analyser) return;
  try {
    const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
    state.micStream = stream;
    const ctx = ensureAudioCtx();
    if (!ctx) return;
    const source = ctx.createMediaStreamSource(stream);
    const analyser = ctx.createAnalyser();
    analyser.fftSize = 128;
    analyser.smoothingTimeConstant = 0.8;
    source.connect(analyser);
    state.analyser = analyser;
    state.freqData = new Uint8Array(analyser.frequencyBinCount);
  } catch {
    // Recognition can still attempt to run; fail silently if analyser blocked
  }
}

function getOrbColor() {
  return getComputedStyle(document.body).getPropertyValue("--orb-color").trim() || "#38e0ff";
}

function drawOrbVisualizer(ts) {
  const canvas = el.orbCanvas;
  const ctx = canvas.getContext("2d");
  const w = canvas.width;
  const h = canvas.height;
  const cx = w / 2;
  const cy = h / 2;

  ctx.clearRect(0, 0, w, h);

  let energy = 0;
  if (state.analyser && state.freqData && state.voiceActive) {
    state.analyser.getByteFrequencyData(state.freqData);
    let sum = 0;
    for (let i = 0; i < state.freqData.length; i++) sum += state.freqData[i];
    energy = sum / state.freqData.length / 255;
  } else if (state.mode === "speaking") {
    energy = 0.25 + 0.18 * Math.sin(ts * 0.012);
  } else if (state.mode === "thinking" || state.mode === "executing") {
    energy = 0.18 + 0.08 * Math.sin(ts * 0.008);
  } else if (state.mode === "standby") {
    energy = 0.06 + 0.03 * Math.sin(ts * 0.004);
  }

  const color = getOrbColor();
  const bars = 56;
  const baseRadius = 112;

  ctx.save();
  ctx.translate(cx, cy);
  ctx.strokeStyle = color;
  ctx.lineCap = "round";

  // Iron Man style sweeping HUD arc
  ctx.save();
  ctx.globalAlpha = state.voiceActive ? 0.55 : 0.25;
  ctx.lineWidth = 1.6;
  ctx.beginPath();
  ctx.arc(0, 0, baseRadius - 10, ts * 0.0012, ts * 0.0012 + Math.PI * 0.65);
  ctx.stroke();
  ctx.beginPath();
  ctx.arc(0, 0, baseRadius + 44, -ts * 0.0008, -ts * 0.0008 + Math.PI * 0.4);
  ctx.stroke();
  ctx.restore();

  // Outer HUD tick ring
  for (let t = 0; t < 24; t++) {
    const a = (t / 24) * Math.PI * 2 - ts * 0.0002;
    ctx.globalAlpha = t % 6 === 0 ? 0.55 : 0.18;
    ctx.lineWidth = t % 6 === 0 ? 2 : 1;
    ctx.beginPath();
    ctx.moveTo(Math.cos(a) * (baseRadius + 38), Math.sin(a) * (baseRadius + 38));
    ctx.lineTo(Math.cos(a) * (baseRadius + (t % 6 === 0 ? 48 : 43)), Math.sin(a) * (baseRadius + (t % 6 === 0 ? 48 : 43)));
    ctx.stroke();
  }

  for (let i = 0; i < bars; i++) {
    const angle = (i / bars) * Math.PI * 2 + ts * 0.0004;
    let binVal = 0;
    if (state.freqData && state.voiceActive && !state.isSpeaking) {
      binVal = state.freqData[i % state.freqData.length] / 255;
    } else {
      binVal = energy * (0.5 + 0.5 * Math.sin(i * 0.7 + ts * 0.007));
    }
    const barLen = 4 + binVal * 32;
    const x1 = Math.cos(angle) * baseRadius;
    const y1 = Math.sin(angle) * baseRadius;
    const x2 = Math.cos(angle) * (baseRadius + barLen);
    const y2 = Math.sin(angle) * (baseRadius + barLen);
    ctx.globalAlpha = 0.22 + binVal * 0.72;
    ctx.lineWidth = 2.4;
    ctx.beginPath();
    ctx.moveTo(x1, y1);
    ctx.lineTo(x2, y2);
    ctx.stroke();
  }
  ctx.restore();

  requestAnimationFrame(drawOrbVisualizer);
}

// -------------------- Speech Synthesis (TTS) --------------------
function loadVoices() {
  state.voices = window.speechSynthesis ? window.speechSynthesis.getVoices() : [];
  if (!el.cfgVoice) return;
  const currentVal = state.config?.tts_voice || "";
  el.cfgVoice.innerHTML = `<option value="">Auto (Best Hindi / Indian English)</option>`;
  state.voices.forEach((v) => {
    const opt = document.createElement("option");
    opt.value = v.name;
    opt.textContent = `${v.name} (${v.lang})`;
    if (v.name === currentVal) opt.selected = true;
    el.cfgVoice.appendChild(opt);
  });
}

function pickBestVoice(text) {
  if (!state.voices.length) return null;
  const preferredName = state.config?.tts_voice;
  if (preferredName) {
    const exact = state.voices.find((v) => v.name === preferredName);
    if (exact) return exact;
  }
  const hasDevanagari = /[\u0900-\u097F]/.test(text);
  const langSetting = state.config?.language || "hinglish";

  if (hasDevanagari || langSetting === "hindi") {
    return (
      state.voices.find((v) => v.lang.toLowerCase().startsWith("hi")) ||
      state.voices.find((v) => v.lang.toLowerCase() === "en-in") ||
      state.voices[0]
    );
  }
  if (langSetting === "hinglish") {
    return (
      state.voices.find((v) => v.lang.toLowerCase() === "en-in" && /natural|online|heera|neerja|prabhat|ravi/i.test(v.name)) ||
      state.voices.find((v) => v.lang.toLowerCase() === "en-in") ||
      state.voices.find((v) => v.lang.toLowerCase().startsWith("hi")) ||
      state.voices.find((v) => v.lang.toLowerCase().startsWith("en")) ||
      state.voices[0]
    );
  }
  return (
    state.voices.find((v) => v.lang.toLowerCase() === "en-in") ||
    state.voices.find((v) => v.lang.toLowerCase() === "en-us") ||
    state.voices[0]
  );
}

function stopSpeaking() {
  if (window.speechSynthesis) {
    window.speechSynthesis.cancel();
  }
  state.isSpeaking = false;
}

function speak(text, onDone) {
  if (!text || !window.speechSynthesis || (state.config && !state.config.tts_enabled)) {
    if (onDone) onDone();
    return;
  }
  stopSpeaking();
  pauseRecognitionTemporarily();

  // Strip stray markdown chars so TTS sounds natural
  const cleanText = text.replace(/[*_`#]+/g, "").replace(/https?:\/\/\S+/g, "").trim();
  if (!cleanText) {
    resumeRecognitionAfterSpeech();
    if (onDone) onDone();
    return;
  }

  const utter = new SpeechSynthesisUtterance(cleanText);
  const voice = pickBestVoice(cleanText);
  if (voice) {
    utter.voice = voice;
    utter.lang = voice.lang;
  } else {
    utter.lang = state.config?.recognition_lang || "en-IN";
  }
  utter.rate = Number(state.config?.tts_rate || 1.02);
  utter.pitch = Number(state.config?.tts_pitch || 1.0);

  state.isSpeaking = true;
  setMode("speaking");

  const finish = () => {
    state.isSpeaking = false;
    resumeRecognitionAfterSpeech();
    if (onDone) onDone();
  };
  utter.onend = finish;
  utter.onerror = finish;
  window.speechSynthesis.speak(utter);
}

// -------------------- Wake Word Matching --------------------
function normalizeText(s) {
  return (s || "")
    .toLowerCase()
    .replace(/[.,!?;:"'()\[\]]/g, " ")
    .replace(/\s+/g, " ")
    .trim();
}

function extractWakeWordCommand(rawTranscript) {
  const norm = normalizeText(rawTranscript);
  const configured = state.config?.wake_words || ["hey jarvis", "jarvis", "hey assistant"];
  const hasJarvis = configured.some((w) => String(w).toLowerCase().includes("jarvis"));
  const fuzzyExtras = hasJarvis ? ["jarvish", "jarves", "hey service", "jar vis"] : [];
  // Sort longest first so "hey jarvis" matches before "jarvis"
  const wakeList = [...configured, ...fuzzyExtras]
    .map((w) => normalizeText(w))
    .filter(Boolean)
    .sort((a, b) => b.length - a.length);

  for (const w of wakeList) {
    const idx = norm.indexOf(w);
    if (idx !== -1) {
      const after = norm.slice(idx + w.length).trim();
      return { matched: true, command: after };
    }
  }
  return { matched: false, command: "" };
}

function isAffirmative(text) {
  const t = normalizeText(text);
  return /^(haan|ha|han|yes|yeah|yep|confirm|kar do|kardo|ok|okay|sure|proceed|bilkul|जी|हां|हाँ)\b/.test(t);
}

function isNegative(text) {
  const t = normalizeText(text);
  return /^(nahi|na|nope|no|cancel|mat karo|ruk jao|stop|abort|नहीं|मत)\b/.test(t);
}

// -------------------- Speech Recognition Engine --------------------
function getRecognitionClass() {
  return window.SpeechRecognition || window.webkitSpeechRecognition || null;
}

function pauseRecognitionTemporarily() {
  clearTimeout(state.restartTimer);
  if (state.recognition) {
    try { state.recognition.abort(); } catch {}
  }
}

function resumeRecognitionAfterSpeech() {
  if (!state.voiceActive) {
    setMode("idle");
    return;
  }
  const followUpActive = Date.now() < state.followUpUntil || !state.config?.wake_word_enabled || state.pendingAction;
  setMode(followUpActive ? "listening" : "standby");
  scheduleRecognitionStart(260);
}

function scheduleRecognitionStart(delayMs = 250) {
  clearTimeout(state.restartTimer);
  if (!state.voiceActive || state.isSpeaking) return;
  state.restartTimer = setTimeout(() => {
    if (!state.voiceActive || state.isSpeaking) return;
    startRecognitionInstance();
  }, delayMs);
}

function startRecognitionInstance() {
  const SpeechRec = getRecognitionClass();
  if (!SpeechRec) {
    setMode("error", "Is browser me Web Speech API nahi hai. Edge ya Chrome use karein.");
    showToast("Please open in Chrome or Microsoft Edge for voice support.");
    state.voiceActive = false;
    return;
  }

  if (state.recognition) {
    try { state.recognition.onend = null; state.recognition.abort(); } catch {}
  }

  const rec = new SpeechRec();
  rec.lang = state.config?.recognition_lang || "en-IN";
  rec.continuous = true;
  rec.interimResults = true;
  rec.maxAlternatives = 1;

  rec.onresult = (event) => {
    let interim = "";
    let finalChunk = "";

    for (let i = event.resultIndex; i < event.results.length; i++) {
      const res = event.results[i];
      const transcript = res[0]?.transcript || "";
      if (res.isFinal) {
        finalChunk += transcript + " ";
      } else {
        interim += transcript;
      }
    }

    if (interim) {
      state.lastInterim = interim.trim();
      el.liveTranscript.textContent = interim.trim();
    }

    if (finalChunk.trim()) {
      const spoken = finalChunk.trim();
      el.liveTranscript.textContent = spoken;
      handleSpokenPhrase(spoken);
    }
  };

  rec.onerror = (event) => {
    const err = event.error;
    if (err === "not-allowed" || err === "service-not-allowed") {
      state.voiceActive = false;
      setMode("error", "Microphone permission denied. Browser address bar se mic Allow karein.");
      showToast("Microphone permission blocked.");
      return;
    }
    if (err === "no-speech" || err === "aborted") {
      return; // Normal during silence
    }
    console.warn("SpeechRecognition error:", err);
  };

  rec.onend = () => {
    if (state.voiceActive && !state.isSpeaking) {
      scheduleRecognitionStart(300);
    }
  };

  state.recognition = rec;
  try {
    rec.start();
  } catch {
    scheduleRecognitionStart(600);
  }
}

async function activateVoice() {
  ensureAudioCtx();
  await setupMicAnalyser();
  state.voiceActive = true;
  if (state.config?.wake_word_enabled) {
    setMode("standby");
  } else {
    setMode("listening");
  }
  playChime("wake");
  scheduleRecognitionStart(100);
}

function deactivateVoice() {
  state.voiceActive = false;
  state.followUpUntil = 0;
  clearTimeout(state.restartTimer);
  el.liveTranscript.textContent = "";
  stopSpeaking();
  if (state.recognition) {
    try { state.recognition.onend = null; state.recognition.abort(); } catch {}
  }
  setMode("idle");
}

function handleSpokenPhrase(phrase) {
  if (state.isProcessing || state.isSpeaking) return;

  // 0) Dictation Mode — types every spoken sentence straight into the focused window!
  if (state.dictationMode) {
    if (/^(stop dictation|dictation band|band karo dictation|exit dictation)/i.test(phrase)) {
      toggleDictationMode(false);
      speak("Dictation mode band kar diya hai.");
      return;
    }
    sendCommand(`type ${phrase} `, true);
    return;
  }

  // 1) If waiting for confirmation of a dangerous power action
  if (state.pendingAction) {
    if (isAffirmative(phrase)) {
      resolveConfirmation(true);
      return;
    }
    if (isNegative(phrase)) {
      resolveConfirmation(false);
      return;
    }
  }

  const wakeEnabled = Boolean(state.config?.wake_word_enabled);
  const inFollowUp = Date.now() < state.followUpUntil;

  // 2) Direct mode OR active follow-up window
  if (!wakeEnabled || inFollowUp) {
    // Strip wake word if user still said it
    const check = extractWakeWordCommand(phrase);
    const cmd = check.matched ? check.command : phrase;
    if (!cmd) {
      playChime("wake");
      extendFollowUp();
      return;
    }
    sendCommand(cmd, true);
    return;
  }

  // 3) Wake word mode: check for "Hey Jarvis" / "Jarvis"
  const wakeCheck = extractWakeWordCommand(phrase);
  if (!wakeCheck.matched) {
    return; // Ignore ambient speech
  }

  if (wakeCheck.command && wakeCheck.command.length >= 2) {
    // User said wake word + command in one breath!
    playChime("wake");
    sendCommand(wakeCheck.command, true);
  } else if (Date.now() - state.lastWakeAckAt > 2000) {
    // User only said "Hey Jarvis" — acknowledge & listen!
    state.lastWakeAckAt = Date.now();
    playChime("wake");
    extendFollowUp();
    const ack = state.config?.language === "english"
      ? "Yes, I am listening."
      : state.config?.language === "hindi"
        ? "जी बोलिए, मैं सुन रहा हूँ।"
        : "Ji boliye, main sun raha hoon.";
    setMode("listening", "Boliye apni command...");
    speak(ack);
  }
}

function extendFollowUp() {
  const secs = Number(state.config?.follow_up_seconds ?? 12);
  if (secs > 0) {
    state.followUpUntil = Date.now() + secs * 1000;
  }
}

// -------------------- Chat & Backend Commands --------------------
function appendMessage(role, text, meta = {}) {
  const wrap = document.createElement("div");
  wrap.className = `msg ${role}`;

  const senderName = role === "user" ? (state.config?.user_name || "You") : (state.config?.assistant_name || "Jarvis");
  const head = document.createElement("div");
  head.className = "msg-meta";
  head.innerHTML = `<span class="msg-sender"></span><span class="msg-time">${meta.time || nowTimeStr()}</span>`;
  head.querySelector(".msg-sender").textContent = senderName;

  const body = document.createElement("div");
  body.className = "msg-body";
  body.textContent = text;

  wrap.appendChild(head);
  wrap.appendChild(body);

  if (Array.isArray(meta.actions) && meta.actions.length) {
    const badges = document.createElement("div");
    badges.className = "action-badges";
    meta.actions.forEach((act) => {
      const b = document.createElement("span");
      const ok = act?.result?.ok !== false;
      b.className = `action-badge ${ok ? "" : "fail"}`;
      b.textContent = `${ok ? "✓" : "✕"} ${act.tool}`;
      badges.appendChild(b);
    });
    wrap.appendChild(badges);
  }

  el.chatFeed.appendChild(wrap);
  el.chatFeed.scrollTop = el.chatFeed.scrollHeight;
}

async function sendCommand(text, fromVoice = false) {
  const clean = (text || "").trim();
  if (!clean || state.isProcessing) return;

  state.isProcessing = true;
  el.liveTranscript.textContent = "";
  appendMessage("user", clean);
  setMode("thinking");

  try {
    const res = await fetch("/api/command", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ text: clean, from_voice: fromVoice }),
    });
    const data = await res.json();

    if (!data.ok) {
      playChime("error");
      appendMessage("assistant", data.reply || data.message || "Kuch error aa gaya.");
      setMode("error");
      return;
    }

    appendMessage("assistant", data.reply, { actions: data.actions || [] });

    // Start timers if any were created
    if (Array.isArray(data.timers) && data.timers.length) {
      data.timers.forEach(addTimer);
      playChime("done");
    } else if (Array.isArray(data.actions) && data.actions.length) {
      playChime("done");
    }

    // Refresh notes if a note was created
    if ((data.actions || []).some((a) => a.tool === "create_note")) {
      fetchNotes();
    }

    // Handle confirmation gate for power actions
    if (data.pending_action) {
      state.pendingAction = data.pending_action;
      el.confirmText.textContent = data.reply;
      el.confirmCard.classList.remove("hidden");
    }

    // Extend follow-up window for natural multi-turn conversation
    extendFollowUp();

    // Update engine badge dynamically
    if (data.engine) {
      updateEngineBadge(data.engine);
    }

    speak(data.reply);
  } catch (err) {
    playChime("error");
    appendMessage("assistant", "Backend server se connection nahi ho paya. Server chal raha hai kya?");
    setMode("error");
    console.error(err);
  } finally {
    state.isProcessing = false;
    if (!state.isSpeaking) {
      resumeRecognitionAfterSpeech();
    }
  }
}

async function resolveConfirmation(approved) {
  const pending = state.pendingAction;
  state.pendingAction = null;
  el.confirmCard.classList.add("hidden");
  if (!pending) return;

  try {
    const res = await fetch("/api/confirm", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ pending_action: pending, approved }),
    });
    const data = await res.json();
    appendMessage("assistant", data.reply || (approved ? "Done." : "Cancelled."));
    speak(data.reply || "");
  } catch {
    showToast("Confirmation failed.");
  }
}

// -------------------- Timers & Notes --------------------
function formatSeconds(sec) {
  const s = Math.max(0, Math.floor(sec));
  const hrs = Math.floor(s / 3600);
  const mins = Math.floor((s % 3600) / 60);
  const rem = s % 60;
  if (hrs > 0) return `${hrs}:${String(mins).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
  return `${String(mins).padStart(2, "0")}:${String(rem).padStart(2, "0")}`;
}

function addTimer(timer) {
  state.timers.push({
    id: timer.id || String(Date.now()),
    label: timer.label || "Timer",
    endsAt: Date.now() + Number(timer.seconds || 60) * 1000,
  });
  renderTimers();
  updateDrawerBadge();
  showToast(`Timer set: ${formatSeconds(timer.seconds)}`);
}

function renderTimers() {
  if (!state.timers.length) {
    el.timersList.innerHTML = `<p class="empty-hint">Koi active timer nahi hai. Boliye "2 minute ka timer lagao".</p>`;
    return;
  }
  el.timersList.innerHTML = "";
  state.timers.forEach((t) => {
    const rem = Math.max(0, Math.ceil((t.endsAt - Date.now()) / 1000));
    const card = document.createElement("div");
    card.className = "timer-card";
    card.innerHTML = `
      <div>
        <div class="note-title"></div>
        <div class="timer-time">${formatSeconds(rem)}</div>
      </div>
      <button class="btn-ghost btn-sm" data-cancel="${t.id}">Cancel</button>
    `;
    card.querySelector(".note-title").textContent = t.label;
    card.querySelector("button").onclick = () => {
      state.timers = state.timers.filter((x) => x.id !== t.id);
      renderTimers();
      updateDrawerBadge();
    };
    el.timersList.appendChild(card);
  });
}

setInterval(() => {
  const now = Date.now();
  // Smoothly return orb from active follow-up listening back to wake-word standby
  if (
    state.voiceActive &&
    state.config?.wake_word_enabled &&
    !state.isSpeaking &&
    !state.isProcessing &&
    !state.pendingAction &&
    state.mode === "listening" &&
    state.followUpUntil > 0 &&
    now >= state.followUpUntil
  ) {
    state.followUpUntil = 0;
    setMode("standby");
  }

  if (!state.timers.length) return;
  const expired = state.timers.filter((t) => t.endsAt <= now);
  if (expired.length) {
    state.timers = state.timers.filter((t) => t.endsAt > now);
    expired.forEach((t) => {
      playChime("alarm");
      const msg = `Timer poora ho gaya! ${t.label}.`;
      appendMessage("assistant", msg);
      showToast(msg);
      speak(msg);
    });
    updateDrawerBadge();
  }
  renderTimers();
}, 1000);

function updateDrawerBadge() {
  const total = state.timers.length + state.notes.length;
  el.drawerBadge.textContent = String(total);
  el.drawerBadge.classList.toggle("hidden", total === 0);
}

async function fetchNotes() {
  try {
    const res = await fetch("/api/notes");
    const data = await res.json();
    state.notes = data.notes || [];
    renderNotes();
    updateDrawerBadge();
  } catch {}
}

function renderNotes() {
  if (!state.notes.length) {
    el.notesList.innerHTML = `<p class="empty-hint">Abhi koi saved note nahi hai.</p>`;
    return;
  }
  el.notesList.innerHTML = "";
  state.notes.forEach((n) => {
    const card = document.createElement("div");
    card.className = "note-card";
    card.innerHTML = `
      <div class="note-card-head">
        <div class="note-title"></div>
        <button class="text-btn" data-del="${n.id}" title="Delete note">&times;</button>
      </div>
      <div class="note-body"></div>
      <div class="note-date">${n.created_at || ""}</div>
    `;
    card.querySelector(".note-title").textContent = n.title || "Note";
    card.querySelector(".note-body").textContent = n.content || "";
    card.querySelector("button").onclick = async () => {
      await fetch("/api/notes/delete", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ id: n.id }),
      });
      fetchNotes();
    };
    el.notesList.appendChild(card);
  });
}

// -------------------- System Telemetry --------------------
async function refreshTelemetry() {
  try {
    const res = await fetch("/api/system");
    const d = await res.json();
    el.statTime.textContent = d.time || "--:--";
    el.statCpu.textContent = d.cpu_percent !== null && d.cpu_percent !== undefined ? `${d.cpu_percent}%` : "--%";
    el.statRam.textContent = d.ram_percent !== null && d.ram_percent !== undefined ? `${d.ram_percent}%` : "--%";
    if (d.battery_percent !== null && d.battery_percent !== undefined) {
      el.statBat.textContent = `${d.battery_percent}%${d.battery_charging ? "⚡" : ""}`;
    } else {
      el.statBat.textContent = "AC";
    }
  } catch {}
}

// -------------------- Config & Settings --------------------
function updateEngineBadge(engineOverride) {
  const cfg = state.config || {};
  const prov = cfg.provider || "gemini";
  let label = "Offline Basic Mode";
  let showBanner = true;

  if (prov === "gemini" && cfg.has_gemini_key) {
    label = `Gemini (${cfg.gemini_model || "gemini-2.5-flash"})`;
    showBanner = false;
  } else if (prov === "groq" && cfg.has_groq_key) {
    label = `Groq (${cfg.groq_model || "llama-3.3-70b-versatile"})`;
    showBanner = false;
  } else if (prov === "ollama") {
    label = `Ollama (${cfg.ollama_model || "qwen2.5:1.5b"})`;
    showBanner = false;
  } else if (prov === "openai" && cfg.has_openai_key) {
    label = `OpenAI (${cfg.openai_model || "gpt-4o-mini"})`;
    showBanner = false;
  } else if (prov === "local") {
    label = "Smart Local Mode (No Key)";
    showBanner = false;
  }

  if (engineOverride && engineOverride !== "local") {
    label = engineOverride.replace(":", " · ");
    showBanner = false;
  }

  el.engineBadge.textContent = label;
  el.apiBanner.classList.toggle("hidden", !showBanner);
}

function applyConfigToUI() {
  const cfg = state.config;
  if (!cfg) return;

  const name = cfg.assistant_name || "Jarvis";
  el.assistantTitle.textContent = name.toUpperCase();
  el.welcomeSender.textContent = name;
  document.title = `${name} — Voice AI Desktop Assistant`;

  el.quickLangSelect.value = cfg.language || "hinglish";
  el.wakeToggleBtn.classList.toggle("active", Boolean(cfg.wake_word_enabled));
  el.wakeToggleLabel.textContent = cfg.wake_word_enabled ? "Wake Word: ON" : "Direct Mode";

  const ttsOn = cfg.tts_enabled !== false;
  el.ttsOnIcon.classList.toggle("hidden", !ttsOn);
  el.ttsOffIcon.classList.toggle("hidden", ttsOn);

  updateEngineBadge();
}

async function loadConfig() {
  const res = await fetch("/api/config");
  const data = await res.json();
  state.config = data.config;
  applyConfigToUI();
  loadVoices();
}

async function saveConfigUpdates(updates) {
  const res = await fetch("/api/config", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(updates),
  });
  const data = await res.json();
  state.config = data.config;
  applyConfigToUI();
  return data;
}

function openSettingsModal() {
  const cfg = state.config || {};
  el.cfgAssistantName.value = cfg.assistant_name || "Jarvis";
  el.cfgUserName.value = cfg.user_name || "";
  el.cfgDefaultCity.value = cfg.default_city || "Delhi";
  el.cfgProvider.value = cfg.provider || "gemini";
  fetch("/api/autostart").then((r) => r.json()).then((d) => { el.cfgAutoStart.checked = Boolean(d.enabled); }).catch(() => {});
  el.cfgLanguage.value = cfg.language || "hinglish";
  el.cfgGeminiKey.value = cfg.gemini_api_key || "";
  el.cfgGeminiModel.value = cfg.gemini_model || "gemini-2.5-flash";
  el.cfgGroqKey.value = cfg.groq_api_key || "";
  el.cfgGroqModel.value = cfg.groq_model || "llama-3.3-70b-versatile";
  el.cfgOllamaUrl.value = cfg.ollama_url || "http://localhost:11434";
  el.cfgOllamaModel.value = cfg.ollama_model || "qwen2.5:1.5b";
  el.cfgOpenaiKey.value = cfg.openai_api_key || "";
  el.cfgOpenaiModel.value = cfg.openai_model || "gpt-4o-mini";
  el.cfgWakeWords.value = (cfg.wake_words || []).join(", ");
  el.cfgRecLang.value = cfg.recognition_lang || "en-IN";
  el.cfgFollowUp.value = cfg.follow_up_seconds ?? 12;
  el.cfgRate.value = cfg.tts_rate ?? 1.02;
  el.rateVal.textContent = Number(el.cfgRate.value).toFixed(2);
  el.cfgWakeEnabled.checked = Boolean(cfg.wake_word_enabled);
  el.cfgSfxEnabled.checked = cfg.sound_effects !== false;
  el.testStatus.classList.add("hidden");
  loadVoices();
  syncProviderFields();
  el.settingsModal.classList.remove("hidden");
}

function closeSettingsModal() {
  el.settingsModal.classList.add("hidden");
}

function syncProviderFields() {
  const p = el.cfgProvider.value;
  el.geminiFields.classList.toggle("hidden", p !== "gemini");
  el.groqFields.classList.toggle("hidden", p !== "groq");
  el.ollamaFields.classList.toggle("hidden", p !== "ollama");
  el.openaiFields.classList.toggle("hidden", p !== "openai");
}

async function testKey(provider) {
  el.testStatus.className = "test-status";
  el.testStatus.textContent = "Testing connection...";
  el.testStatus.classList.remove("hidden");

  let api_key = "";
  let model = "";
  let base_url = "";
  if (provider === "gemini") {
    api_key = el.cfgGeminiKey.value;
    model = el.cfgGeminiModel.value;
  } else if (provider === "groq") {
    api_key = el.cfgGroqKey.value;
    model = el.cfgGroqModel.value;
  } else if (provider === "ollama") {
    base_url = el.cfgOllamaUrl.value;
    model = el.cfgOllamaModel.value;
  } else {
    api_key = el.cfgOpenaiKey.value;
    model = el.cfgOpenaiModel.value;
  }

  try {
    const res = await fetch("/api/test-ai", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ provider, api_key, model, base_url }),
    });
    const data = await res.json();
    el.testStatus.classList.add(data.ok ? "ok" : "err");
    el.testStatus.textContent = data.message;
  } catch (err) {
    el.testStatus.classList.add("err");
    el.testStatus.textContent = `Test failed: ${err}`;
  }
}

// -------------------- Event Listeners --------------------
el.orbBtn.addEventListener("click", () => {
  if (state.isSpeaking) {
    stopSpeaking();
    extendFollowUp();
    resumeRecognitionAfterSpeech();
    return;
  }
  if (!state.voiceActive) {
    activateVoice();
  } else {
    deactivateVoice();
  }
});

el.micDockBtn.addEventListener("click", () => {
  if (!state.voiceActive) {
    activateVoice().then(() => extendFollowUp());
  } else {
    playChime("wake");
    extendFollowUp();
    setMode("listening", "Boliye apni command...");
  }
});

el.commandForm.addEventListener("submit", (e) => {
  e.preventDefault();
  const txt = el.commandInput.value.trim();
  if (!txt) return;
  el.commandInput.value = "";
  sendCommand(txt, false);
});

document.querySelectorAll(".chip").forEach((chip) => {
  chip.addEventListener("click", () => {
    sendCommand(chip.dataset.cmd, false);
  });
});

el.wakeToggleBtn.addEventListener("click", async () => {
  const next = !state.config?.wake_word_enabled;
  await saveConfigUpdates({ wake_word_enabled: next });
  if (state.voiceActive && !state.isSpeaking) {
    setMode(next ? "standby" : "listening");
  }
  showToast(next ? "Wake Word Mode ON" : "Direct Listening Mode ON");
});

el.quickLangSelect.addEventListener("change", async () => {
  const lang = el.quickLangSelect.value;
  const recMap = { hinglish: "en-IN", hindi: "hi-IN", english: "en-IN" };
  await saveConfigUpdates({ language: lang, recognition_lang: recMap[lang] || "en-IN" });
  if (state.voiceActive) scheduleRecognitionStart(150);
  showToast(`Language set: ${lang}`);
});

el.ttsToggleBtn.addEventListener("click", async () => {
  const next = !(state.config?.tts_enabled !== false);
  if (!next) stopSpeaking();
  await saveConfigUpdates({ tts_enabled: next });
  showToast(next ? "Voice reply ON" : "Voice reply muted");
});

el.clearChatBtn.addEventListener("click", async () => {
  await fetch("/api/history/clear", { method: "POST" });
  el.chatFeed.innerHTML = "";
  appendMessage("assistant", "Chat aur memory clear kar di gayi hai. Nayi command boliye!");
});

el.confirmYesBtn.addEventListener("click", () => resolveConfirmation(true));
el.confirmNoBtn.addEventListener("click", () => resolveConfirmation(false));

// -------------------- v2.0 Dictation, Dashboard & Command Center --------------------
function toggleDictationMode(forceVal) {
  state.dictationMode = typeof forceVal === "boolean" ? forceVal : !state.dictationMode;
  el.dictateToggleBtn.classList.toggle("dictating", state.dictationMode);
  el.dictateToggleLabel.textContent = state.dictationMode ? "Dictate: ON" : "Dictate: OFF";
  if (state.dictationMode && !state.voiceActive) {
    activateVoice().then(() => extendFollowUp());
  }
  showToast(state.dictationMode ? "Dictation ON — active window me bolkar type karein!" : "Dictation OFF");
}

async function refreshDashboard() {
  try {
    const res = await fetch("/api/dashboard");
    const d = await res.json();
    if (d.weather?.ok) {
      el.hudWeatherText.textContent = `${d.weather.city}: ${d.weather.temp_c}°C · ${d.weather.condition}`;
      el.hudWeatherText.title = d.weather.message;
    } else {
      el.hudWeatherText.textContent = d.weather?.message || "Unavailable";
    }
    if (d.news?.ok && d.news.items?.length) {
      el.hudNewsText.textContent = d.news.items[0].title;
      el.hudNewsText.title = d.news.message;
    } else {
      el.hudNewsText.textContent = "Tap to check latest news";
    }
    if (Array.isArray(d.routines)) {
      renderRoutineBar(d.routines);
    }
    if (el.cfgAutoStart) {
      el.cfgAutoStart.checked = Boolean(d.autostart);
    }
  } catch {}
}

function renderRoutineBar(routines) {
  el.routineBar.innerHTML = "";
  routines.slice(0, 6).forEach((r) => {
    const btn = document.createElement("button");
    btn.className = "routine-pill";
    btn.textContent = r.name;
    btn.title = r.description || r.trigger;
    btn.onclick = () => runRoutineById(r.id, r.name);
    el.routineBar.appendChild(btn);
  });
}

async function runRoutineById(id, label) {
  appendMessage("user", `Routine: ${label || id}`);
  setMode("executing");
  try {
    const res = await fetch("/api/routines/run", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ id }),
    });
    const data = await res.json();
    appendMessage("assistant", data.message || "Routine complete!", {
      actions: (data.steps || []).map((s) => ({ tool: s.tool, result: s.result })),
    });
    playChime("done");
    speak(data.message || "Routine complete!");
  } catch {
    showToast("Routine failed.");
  } finally {
    if (!state.isSpeaking) resumeRecognitionAfterSpeech();
  }
}

async function fetchRoutinesDrawer() {
  try {
    const res = await fetch("/api/routines");
    const d = await res.json();
    const list = d.routines || [];
    renderRoutineBar(list);
    el.routinesList.innerHTML = "";
    list.forEach((r) => {
      const card = document.createElement("div");
      card.className = "note-card";
      card.innerHTML = `
        <div class="note-card-head">
          <div class="note-title"></div>
          <div style="display:flex;gap:6px;">
            <button class="btn-primary btn-sm run-btn">Run</button>
            <button class="text-btn del-btn" title="Delete">&times;</button>
          </div>
        </div>
        <div class="note-body"></div>
        <div class="note-date">Trigger: "${r.trigger}" · ${(r.steps || []).length} step(s)</div>
      `;
      card.querySelector(".note-title").textContent = r.name;
      card.querySelector(".note-body").textContent = r.description || "";
      card.querySelector(".run-btn").onclick = () => { toggleDrawer(false); runRoutineById(r.id, r.name); };
      card.querySelector(".del-btn").onclick = async () => {
        await fetch("/api/routines/delete", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ id: r.id }),
        });
        fetchRoutinesDrawer();
      };
      el.routinesList.appendChild(card);
    });
  } catch {}
}

async function fetchMemoryDrawer() {
  try {
    const res = await fetch("/api/memory");
    const d = await res.json();
    const items = d.memories || [];
    el.memoryList.innerHTML = items.length ? "" : `<p class="empty-hint">Abhi koi saved memory nahi hai.</p>`;
    items.forEach((m) => {
      const card = document.createElement("div");
      card.className = "note-card";
      card.innerHTML = `
        <div class="note-card-head">
          <div class="note-body" style="color:var(--text-main);"></div>
          <button class="text-btn" title="Forget">&times;</button>
        </div>
        <div class="note-date">${m.created_at || ""}</div>
      `;
      card.querySelector(".note-body").textContent = m.text;
      card.querySelector("button").onclick = async () => {
        await fetch("/api/memory/delete", {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ id: m.id }),
        });
        fetchMemoryDrawer();
      };
      el.memoryList.appendChild(card);
    });
  } catch {}
}

async function fetchHistoryDrawer(q = "") {
  try {
    const res = await fetch(`/api/history?q=${encodeURIComponent(q)}`);
    const d = await res.json();
    const items = d.history || [];
    el.historyList.innerHTML = items.length ? "" : `<p class="empty-hint">Koi matching command nahi mili.</p>`;
    items.forEach((h) => {
      const card = document.createElement("div");
      card.className = "note-card clickable-item";
      card.title = "Click to run again";
      card.innerHTML = `
        <div class="note-title"></div>
        <div class="note-body"></div>
        <div class="note-date">${h.timestamp || ""} · ${h.engine || ""}</div>
      `;
      card.querySelector(".note-title").textContent = h.command;
      card.querySelector(".note-body").textContent = h.reply;
      card.onclick = () => { toggleDrawer(false); sendCommand(h.command, false); };
      el.historyList.appendChild(card);
    });
  } catch {}
}

function renderFilesList(files) {
  el.filesList.innerHTML = files.length ? "" : `<p class="empty-hint">Koi file nahi mili.</p>`;
  files.forEach((f) => {
    const card = document.createElement("div");
    card.className = "note-card clickable-item";
    card.title = "Click to open file";
    card.innerHTML = `
      <div class="note-title"></div>
      <div class="note-date">${f.size_kb ?? 0} KB${f.modified ? " · " + f.modified : ""}</div>
    `;
    card.querySelector(".note-title").textContent = f.name;
    card.onclick = async () => {
      const r = await fetch("/api/files/open", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ path: f.path }),
      });
      const d = await r.json();
      showToast(d.message || "Opened!");
    };
    el.filesList.appendChild(card);
  });
}

async function fetchRecentFiles() {
  const folder = el.recentFolderSelect.value || "downloads";
  const res = await fetch(`/api/files/recent?folder=${encodeURIComponent(folder)}`);
  const d = await res.json();
  renderFilesList(d.files || []);
}

function switchDrawerTab(tabName) {
  document.querySelectorAll(".tab-btn").forEach((b) => b.classList.toggle("active", b.dataset.tab === tabName));
  document.querySelectorAll(".tab-panel").forEach((p) => p.classList.toggle("hidden", p.id !== `tab-${tabName}`));
  if (tabName === "routines") fetchRoutinesDrawer();
  if (tabName === "memory") fetchMemoryDrawer();
  if (tabName === "history") fetchHistoryDrawer(el.historySearchInput.value || "");
  if (tabName === "notes") { fetchNotes(); renderTimers(); }
  if (tabName === "files") fetchRecentFiles();
}

// Drawer
function toggleDrawer(show) {
  el.drawerBackdrop.classList.toggle("hidden", !show);
  el.notesDrawer.classList.toggle("hidden", !show);
  if (show) {
    const activeTab = document.querySelector(".tab-btn.active")?.dataset.tab || "routines";
    switchDrawerTab(activeTab);
  }
}
el.drawerBtn.addEventListener("click", () => toggleDrawer(true));
el.closeDrawerBtn.addEventListener("click", () => toggleDrawer(false));
el.drawerBackdrop.addEventListener("click", () => toggleDrawer(false));
document.querySelectorAll(".tab-btn").forEach((btn) => {
  btn.addEventListener("click", () => switchDrawerTab(btn.dataset.tab));
});

el.dictateToggleBtn.addEventListener("click", () => toggleDictationMode());
el.weatherWidget.addEventListener("click", () => sendCommand("Aaj ka mausam kaisa hai", false));
el.newsWidget.addEventListener("click", () => sendCommand("Aaj ki taza khabar sunao", false));

el.addRoutineForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const steps = [];
  const app = el.routineAppInput.value.trim();
  const site = el.routineSiteInput.value.trim();
  if (app) app.split(",").forEach((a) => { if (a.trim()) steps.push({ tool: "open_app", args: { app_name: a.trim() } }); });
  if (site) steps.push({ tool: "open_website", args: { site } });
  if (!steps.length) {
    showToast("Kam se kam 1 app ya website daalein.");
    return;
  }
  await fetch("/api/routines", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({
      name: el.routineNameInput.value.trim(),
      trigger: el.routineTriggerInput.value.trim(),
      steps,
    }),
  });
  el.addRoutineForm.reset();
  fetchRoutinesDrawer();
  showToast("Custom routine saved!");
});

el.addMemoryForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const fact = el.memoryInput.value.trim();
  if (!fact) return;
  await fetch("/api/memory", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ fact }),
  });
  el.memoryInput.value = "";
  fetchMemoryDrawer();
  showToast("Memory saved!");
});

el.historySearchInput.addEventListener("input", () => {
  fetchHistoryDrawer(el.historySearchInput.value.trim());
});

el.clearAllHistoryBtn.addEventListener("click", async () => {
  await fetch("/api/history/clear", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ clear_all: true }),
  });
  fetchHistoryDrawer("");
  showToast("History cleared!");
});

el.fileSearchForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const q = el.fileSearchInput.value.trim();
  if (!q) return fetchRecentFiles();
  const res = await fetch("/api/files/search", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ query: q }),
  });
  const d = await res.json();
  renderFilesList(d.files || []);
});
el.loadRecentBtn.addEventListener("click", fetchRecentFiles);
el.recentFolderSelect.addEventListener("change", fetchRecentFiles);

el.addNoteForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  const title = el.noteTitleInput.value.trim() || "Quick Note";
  const content = el.noteContentInput.value.trim();
  if (!content) return;
  await fetch("/api/notes", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ title, content }),
  });
  el.noteTitleInput.value = "";
  el.noteContentInput.value = "";
  fetchNotes();
  showToast("Note saved!");
});

// Settings Modal
el.settingsBtn.addEventListener("click", openSettingsModal);
el.bannerSettingsBtn.addEventListener("click", openSettingsModal);
el.closeSettingsBtn.addEventListener("click", closeSettingsModal);
el.cancelSettingsBtn.addEventListener("click", closeSettingsModal);
el.cfgProvider.addEventListener("change", syncProviderFields);
el.cfgRate.addEventListener("input", () => {
  el.rateVal.textContent = Number(el.cfgRate.value).toFixed(2);
});
el.testGeminiBtn.addEventListener("click", () => testKey("gemini"));
el.testGroqBtn.addEventListener("click", () => testKey("groq"));
el.testOllamaBtn.addEventListener("click", () => testKey("ollama"));
el.testOpenaiBtn.addEventListener("click", () => testKey("openai"));

el.settingsForm.addEventListener("submit", async (e) => {
  e.preventDefault();
  await saveConfigUpdates({
    assistant_name: el.cfgAssistantName.value.trim() || "Jarvis",
    user_name: el.cfgUserName.value.trim(),
    default_city: el.cfgDefaultCity.value.trim() || "Delhi",
    provider: el.cfgProvider.value,
    language: el.cfgLanguage.value,
    gemini_api_key: el.cfgGeminiKey.value.trim(),
    gemini_model: el.cfgGeminiModel.value.trim() || "gemini-2.5-flash",
    groq_api_key: el.cfgGroqKey.value.trim(),
    groq_model: el.cfgGroqModel.value.trim() || "llama-3.3-70b-versatile",
    ollama_url: el.cfgOllamaUrl.value.trim() || "http://localhost:11434",
    ollama_model: el.cfgOllamaModel.value.trim() || "qwen2.5:1.5b",
    openai_api_key: el.cfgOpenaiKey.value.trim(),
    openai_model: el.cfgOpenaiModel.value.trim() || "gpt-4o-mini",
    wake_words: el.cfgWakeWords.value,
    recognition_lang: el.cfgRecLang.value,
    follow_up_seconds: Number(el.cfgFollowUp.value || 12),
    tts_voice: el.cfgVoice.value,
    tts_rate: Number(el.cfgRate.value || 1.02),
    wake_word_enabled: el.cfgWakeEnabled.checked,
    sound_effects: el.cfgSfxEnabled.checked,
  });
  await fetch("/api/autostart", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify({ enabled: el.cfgAutoStart.checked }),
  }).catch(() => {});
  refreshDashboard();
  closeSettingsModal();
  if (state.voiceActive && !state.isSpeaking) {
    setMode(state.config.wake_word_enabled ? "standby" : "listening");
    scheduleRecognitionStart(200);
  }
  showToast("Settings saved!");
});

// Spacebar shortcut (when not typing) to interrupt/activate listening
document.addEventListener("keydown", (e) => {
  if (e.code === "Space" && !["INPUT", "TEXTAREA", "SELECT"].includes(document.activeElement?.tagName)) {
    e.preventDefault();
    el.orbBtn.click();
  }
});

// -------------------- Boot --------------------
if (window.speechSynthesis) {
  window.speechSynthesis.onvoiceschanged = loadVoices;
}

(async function init() {
  requestAnimationFrame(drawOrbVisualizer);
  await loadConfig();
  await fetchNotes();
  await refreshTelemetry();
  await refreshDashboard();
  setInterval(refreshTelemetry, 12000);
  setInterval(refreshDashboard, 180000);
  setMode("idle");
})();
