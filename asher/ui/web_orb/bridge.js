import { createAsherOrbRenderer } from "./orb.js";
import { LocalHandTracker } from "./hand_tracker.js";

const container = document.getElementById("orb-root");
const stateNode = document.getElementById("state");
const messageNode = document.getElementById("message");
const errorNode = document.getElementById("renderer-error");
const video = document.getElementById("camera-source");

let renderer = null;
let tracker = null;
let channel = null;
let bridge = null;
let hudBridge = null;
let active = true;
let gestureRequested = false;
let lastTrackerStatus = "";

function safeText(value, maximum = 240) {
  return String(value || "").replace(/[\u0000-\u001f]/g, " ").slice(0, maximum);
}

function showError(message) {
  const text = safeText(message, 500);
  if (errorNode) {
    errorNode.textContent = text;
    errorNode.style.display = text ? "block" : "none";
  }
}

function reportRendererError(error) {
  const message = safeText(error?.message || error || "WebGL renderer failed", 500);
  showError(message);
  if (bridge) bridge.rendererError(message);
}

function reportTrackerStatus(status) {
  const payload = JSON.stringify({
    hands: Math.max(0, Math.min(2, Number(status.hands) || 0)),
    mode: ["idle", "spin", "unfold"].includes(status.mode) ? status.mode : "idle",
    state: safeText(status.state, 24),
    error: safeText(status.error, 240),
  });
  if (payload !== lastTrackerStatus && bridge) {
    lastTrackerStatus = payload;
    bridge.trackerStatus(payload);
  }
}

function ensureTracker() {
  if (!tracker) {
    tracker = new LocalHandTracker(
      video,
      (frame) => {
        if (bridge && active && gestureRequested) {
          bridge.submitHandFrame(JSON.stringify(frame));
        }
      },
      reportTrackerStatus,
    );
  }
  return tracker;
}

async function syncTracker() {
  if (!active || !gestureRequested) {
    tracker?.stop();
    return;
  }
  try {
    await ensureTracker().start();
  } catch (_error) {
    gestureRequested = false;
  }
}

function updateTelemetryUI(data) {
  if (!data) return;
  const CIRCLE_CIRCUMFERENCE = 163.36;

  // CPU
  if (typeof data.cpu === "number") {
    const cpuVal = Math.max(0, Math.min(100, Math.round(data.cpu)));
    const cpuFill = document.getElementById("gauge-cpu-fill");
    const cpuText = document.getElementById("gauge-cpu-val");
    if (cpuFill) {
      cpuFill.style.strokeDashoffset = String(CIRCLE_CIRCUMFERENCE * (1 - cpuVal / 100));
    }
    if (cpuText) cpuText.textContent = `${cpuVal}%`;
  }

  // RAM
  if (typeof data.ram === "number") {
    const ramVal = Math.max(0, Math.min(100, Math.round(data.ram)));
    const ramFill = document.getElementById("gauge-ram-fill");
    const ramText = document.getElementById("gauge-ram-val");
    if (ramFill) {
      ramFill.style.strokeDashoffset = String(CIRCLE_CIRCUMFERENCE * (1 - ramVal / 100));
    }
    if (ramText) ramText.textContent = `${ramVal}%`;
  }

  // GPU
  if (typeof data.gpu === "number") {
    const gpuVal = Math.max(0, Math.min(100, Math.round(data.gpu)));
    const gpuFill = document.getElementById("gauge-gpu-fill");
    const gpuText = document.getElementById("gauge-gpu-val");
    if (gpuFill) {
      gpuFill.style.strokeDashoffset = String(CIRCLE_CIRCUMFERENCE * (1 - gpuVal / 100));
    }
    if (gpuText) gpuText.textContent = `${gpuVal}%`;
  }

  // Histogram
  if (Array.isArray(data.waveform)) {
    const containerBars = document.getElementById("hud-histogram");
    if (containerBars) {
      const bars = containerBars.querySelectorAll(".hist-bar");
      bars.forEach((bar, idx) => {
        if (data.waveform[idx] !== undefined) {
          bar.style.height = `${Math.max(10, Math.min(100, data.waveform[idx]))}%`;
        }
      });
    }
  }
}

function updateTaskUI(task) {
  if (!task) return;
  const titleEl = document.getElementById("hud-task-title");
  const timerEl = document.getElementById("hud-task-timer");
  const progFill = document.getElementById("hud-task-progress-fill");
  const progPct = document.getElementById("hud-task-progress-pct");

  if (titleEl && task.title) titleEl.textContent = task.title;
  if (timerEl && task.timer) timerEl.textContent = task.timer;
  if (progFill && typeof task.progress === "number") {
    progFill.style.width = `${Math.max(0, Math.min(100, task.progress))}%`;
  }
  if (progPct && typeof task.progress === "number") {
    progPct.textContent = `${Math.max(0, Math.min(100, task.progress))}%`;
  }
}

function connectHud(exposedHud) {
  hudBridge = exposedHud;
  if (!hudBridge) return;

  if (hudBridge.telemetryUpdated) {
    hudBridge.telemetryUpdated.connect((jsonStr) => {
      try {
        updateTelemetryUI(JSON.parse(jsonStr));
      } catch (_e) {}
    });
  }

  if (hudBridge.activeTaskUpdated) {
    hudBridge.activeTaskUpdated.connect((jsonStr) => {
      try {
        updateTaskUI(JSON.parse(jsonStr));
      } catch (_e) {}
    });
  }

  if (hudBridge.speechUpdated) {
    hudBridge.speechUpdated.connect((header, text) => {
      const speechEl = document.getElementById("hud-speech-text");
      if (speechEl && text) speechEl.textContent = text;
    });
  }

  try {
    hudBridge.clientReady("1.0.0");
  } catch (_e) {}
}

function wireHudControls() {
  const trigger = (action, payload = "") => {
    if (hudBridge && typeof hudBridge.hudAction === "function") {
      hudBridge.hudAction(action, payload);
    }
  };

  document.getElementById("btn-master-mic")?.addEventListener("click", () => trigger("toggle_mic"));
  document.getElementById("btn-keyboard-toggle")?.addEventListener("click", () => trigger("toggle_workspace"));
  document.getElementById("btn-close")?.addEventListener("click", () => trigger("exit_command_center"));
  document.getElementById("btn-minimize")?.addEventListener("click", () => trigger("minimize"));
  document.getElementById("btn-fullscreen")?.addEventListener("click", () => trigger("toggle_fullscreen"));
  document.getElementById("btn-settings")?.addEventListener("click", () => trigger("settings"));
  document.getElementById("btn-pause-task")?.addEventListener("click", () => trigger("pause_task"));
  document.getElementById("btn-stop-task")?.addEventListener("click", () => trigger("emergency_stop"));

  document.querySelectorAll(".nav-item").forEach((item) => {
    item.addEventListener("click", () => {
      document.querySelectorAll(".nav-item").forEach((n) => n.classList.remove("active"));
      item.classList.add("active");
      trigger("navigate", item.getAttribute("data-nav") || "home");
    });
  });
}

function updateClock() {
  const now = new Date();
  let hours = now.getHours();
  const ampm = hours >= 12 ? "PM" : "AM";
  hours = hours % 12;
  hours = hours ? hours : 12;
  const minutes = String(now.getMinutes()).padStart(2, "0");
  const timeStr = `${String(hours).padStart(2, "0")}:${minutes}`;

  const timeEl = document.getElementById("hud-clock-time");
  const ampmEl = document.getElementById("hud-clock-ampm");
  if (timeEl) timeEl.textContent = timeStr;
  if (ampmEl) ampmEl.textContent = ampm;

  const days = ["Sun", "Mon", "Tue", "Wed", "Thu", "Fri", "Sat"];
  const months = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];
  const dateStr = `${days[now.getDay()]}, ${now.getDate()} ${months[now.getMonth()]} ${now.getFullYear()}`;
  const dateEl = document.getElementById("hud-clock-date");
  if (dateEl) dateEl.textContent = dateStr;
}

function connectBridge(exposedBridge) {
  bridge = exposedBridge;
  bridge.stateChanged.connect((value) => renderer.setState(value));
  bridge.audioLevelChanged.connect((value) => renderer.setAudioLevel(value));
  bridge.reducedMotionChanged.connect((value) => renderer.setReducedMotion(value));
  bridge.animationIntensityChanged.connect((value) =>
    renderer.setAnimationIntensity(value),
  );
  bridge.overlayChanged.connect((title, message) => {
    const safeTitle = safeText(title, 80) || "STANDBY";
    const safeMessage = safeText(message, 240);
    if (stateNode) stateNode.textContent = safeTitle;
    if (messageNode) messageNode.textContent = safeMessage;
    const speechEl = document.getElementById("hud-speech-text");
    if (speechEl && safeMessage) speechEl.textContent = safeMessage;
    renderer.setOverlay?.(safeTitle, safeMessage);
  });
  bridge.gestureChanged.connect((rotationX, rotationY, expansion, mode) => {
    renderer.applyGesture(rotationX, rotationY, expansion, mode);
  });
  bridge.activeChanged.connect((value) => {
    active = Boolean(value);
    renderer.setActive(active);
    void syncTracker();
  });
  bridge.gestureEnabledChanged.connect((value) => {
    gestureRequested = Boolean(value);
    void syncTracker();
  });
  bridge.rendererReady();
}

function shutdown() {
  gestureRequested = false;
  active = false;
  tracker?.dispose();
  tracker = null;
  renderer?.dispose();
  renderer = null;
  channel = null;
  bridge = null;
  hudBridge = null;
}

try {
  renderer = createAsherOrbRenderer(container);
  window.asherOrbDebug = () => renderer?.snapshot?.() || { disposed: true };
  window.asherOrbShutdown = shutdown;
  window.addEventListener("beforeunload", shutdown, { once: true });
  document.addEventListener("visibilitychange", () => {
    renderer?.setDocumentVisible(!document.hidden);
    if (document.hidden) tracker?.stop();
    else void syncTracker();
  });

  wireHudControls();
  updateClock();
  setInterval(updateClock, 1000);

  if (window.qt?.webChannelTransport && window.QWebChannel) {
    channel = new QWebChannel(window.qt.webChannelTransport, (connected) => {
      connectBridge(connected.objects.asherBridge);
      if (connected.objects.asherHud) {
        connectHud(connected.objects.asherHud);
      }
    });
  }
} catch (error) {
  reportRendererError(error);
}
