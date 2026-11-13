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

let clockTimer = null;

function safeText(value, maximum = 240) {
  return String(value || "")
    .replace(/[\u0000-\u001f]/g, " ")
    .replace(/[<>]/g, "")
    .trim()
    .slice(0, maximum);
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

  // CPU Gauge
  const cpuFill = document.getElementById("gauge-cpu-fill");
  const cpuText = document.getElementById("gauge-cpu-val");
  if (typeof data.cpu === "number" && data.cpu >= 0) {
    const cpuVal = Math.max(0, Math.min(100, Math.round(data.cpu)));
    if (cpuFill) cpuFill.style.strokeDashoffset = String(CIRCLE_CIRCUMFERENCE * (1 - cpuVal / 100));
    if (cpuText) cpuText.textContent = `${cpuVal}%`;
  } else {
    if (cpuFill) cpuFill.style.strokeDashoffset = String(CIRCLE_CIRCUMFERENCE);
    if (cpuText) cpuText.textContent = "--%";
  }

  // RAM Gauge
  const ramFill = document.getElementById("gauge-ram-fill");
  const ramText = document.getElementById("gauge-ram-val");
  if (typeof data.ram === "number" && data.ram >= 0) {
    const ramVal = Math.max(0, Math.min(100, Math.round(data.ram)));
    if (ramFill) ramFill.style.strokeDashoffset = String(CIRCLE_CIRCUMFERENCE * (1 - ramVal / 100));
    if (ramText) ramText.textContent = `${ramVal}%`;
  } else {
    if (ramFill) ramFill.style.strokeDashoffset = String(CIRCLE_CIRCUMFERENCE);
    if (ramText) ramText.textContent = "--%";
  }

  // GPU Gauge
  const gpuFill = document.getElementById("gauge-gpu-fill");
  const gpuText = document.getElementById("gauge-gpu-val");
  if (typeof data.gpu === "number" && data.gpu >= 0) {
    const gpuVal = Math.max(0, Math.min(100, Math.round(data.gpu)));
    if (gpuFill) gpuFill.style.strokeDashoffset = String(CIRCLE_CIRCUMFERENCE * (1 - gpuVal / 100));
    if (gpuText) gpuText.textContent = `${gpuVal}%`;
  } else {
    if (gpuFill) gpuFill.style.strokeDashoffset = String(CIRCLE_CIRCUMFERENCE);
    if (gpuText) gpuText.textContent = "N/A";
  }

  // Histogram
  const containerBars = document.getElementById("hud-histogram");
  if (containerBars && Array.isArray(data.waveform)) {
    const bars = containerBars.querySelectorAll(".hist-bar");
    bars.forEach((bar, idx) => {
      if (data.waveform.length > 0 && data.waveform[idx] !== undefined) {
        bar.style.height = `${Math.max(10, Math.min(100, data.waveform[idx]))}%`;
        bar.style.opacity = "1";
      } else {
        bar.style.height = "10%";
        bar.style.opacity = "0.3";
      }
    });
  }
}

function updateSystemCoreUI(data) {
  if (!data) return;
  const setBadge = (id, text, variant) => {
    const el = document.getElementById(id);
    if (!el) return;
    el.textContent = text;
    el.className = `status-badge badge-${variant}`;
  };

  if (data.local_engine) {
    const v = data.local_engine === "Online" ? "online" : (data.local_engine === "Stopped" ? "stopped" : "offline");
    setBadge("hud-core-local-status", data.local_engine, v);
  }
  if (data.cloud_engine) {
    const v = data.cloud_engine.includes("Connected") || data.cloud_engine.includes("Active") ? "online" : "offline";
    setBadge("hud-core-cloud-status", data.cloud_engine, v);
  }
  if (data.voice) {
    const v = data.voice === "Active" ? "active" : "ready";
    setBadge("hud-core-voice-status", data.voice, v);
  }
  if (data.windows) {
    setBadge("hud-core-windows-status", data.windows, "ready");
  }
  if (data.supervisor) {
    const v = data.supervisor === "Active" ? "active" : "ready";
    setBadge("hud-core-supervisor-status", data.supervisor, v);
  }
}

function updatePrivacyUI(label) {
  const el = document.getElementById("hud-canopy-privacy");
  if (el) {
    el.textContent = label || "LOCAL ONLY";
  }
}

function updateTaskUI(task) {
  if (!task) return;
  const titleEl = document.getElementById("hud-task-title");
  const timerEl = document.getElementById("hud-task-timer");
  const progFill = document.getElementById("hud-task-progress-fill");
  const progPct = document.getElementById("hud-task-progress-pct");
  const stepsContainer = document.getElementById("hud-task-steps");

  if (titleEl) titleEl.textContent = task.title || "No Active Task";
  if (timerEl) timerEl.textContent = task.timer || "--:--";
  if (progFill) {
    const pct = typeof task.progress === "number" ? Math.max(0, Math.min(100, task.progress)) : 0;
    progFill.style.width = `${pct}%`;
  }
  if (progPct) {
    progPct.textContent = typeof task.progress === "number" && task.progress > 0 ? `${task.progress}%` : "--%";
  }

  if (stepsContainer) {
    if (Array.isArray(task.steps) && task.steps.length > 0) {
      stepsContainer.innerHTML = "";
      task.steps.forEach((step) => {
        const status = String(step.status || "pending").toLowerCase();
        const isDone = status === "done" || status === "verified";
        const isRunning = status === "running" || status === "executing" || status === "dispatched_unverified";
        const isFailed = status === "failed" || status === "cancelled";
        const isWaiting = status === "waiting_owner" || status === "paused";

        const row = document.createElement("div");
        row.className = `task-step ${isDone ? "done" : (isRunning ? "active" : (isFailed ? "failed" : (isWaiting ? "waiting" : "")))}`;
        const iconSpan = document.createElement("span");
        iconSpan.className = `step-icon ${isDone ? "done" : (isRunning ? "active" : (isFailed ? "failed" : (isWaiting ? "waiting" : "")))}`;
        if (isDone) {
          iconSpan.innerHTML = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3"><polyline points="20 6 9 17 4 12"></polyline></svg>';
        } else if (isRunning) {
          iconSpan.innerHTML = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><circle cx="12" cy="12" r="9"></circle><circle cx="12" cy="12" r="3" fill="currentColor"></circle></svg>';
        } else if (isFailed) {
          iconSpan.innerHTML = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.5"><line x1="18" y1="6" x2="6" y2="18"></line><line x1="6" y1="6" x2="18" y2="18"></line></svg>';
        } else if (isWaiting) {
          iconSpan.innerHTML = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"></circle><polyline points="12 6 12 12 16 14"></polyline></svg>';
        } else {
          iconSpan.innerHTML = '<svg width="12" height="12" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="9"></circle></svg>';
        }
        const textSpan = document.createElement("span");
        textSpan.textContent = safeText(step.title || step.detail || "Step", 120);
        row.appendChild(iconSpan);
        row.appendChild(textSpan);
        stepsContainer.appendChild(row);
      });
    } else {
      stepsContainer.innerHTML = '<div class="empty-task-placeholder">System idle — awaiting task</div>';
    }
  }
}

function updateOrchestrationUI(agents) {
  const container = document.getElementById("hud-agent-list");
  if (!container) return;
  if (Array.isArray(agents) && agents.length > 0) {
    container.innerHTML = "";
    agents.forEach((ag) => {
      const row = document.createElement("div");
      row.className = "agent-row";

      const meta = document.createElement("div");
      meta.className = "agent-meta";

      const avatar = document.createElement("div");
      const nameClean = safeText(ag.name, 32);
      const isCodex = nameClean.toLowerCase().includes("codex");
      avatar.className = `agent-avatar ${isCodex ? "codex" : "antigravity"}`;
      avatar.innerHTML = '<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><circle cx="12" cy="12" r="10"></circle><path d="M12 2a14.5 14.5 0 0 0 0 20 14.5 14.5 0 0 0 0-20"></path><path d="M2 12h20"></path></svg>';

      const textDiv = document.createElement("div");
      textDiv.className = "agent-text";
      const nameSpan = document.createElement("span");
      nameSpan.className = "agent-name";
      nameSpan.textContent = nameClean;
      const subSpan = document.createElement("span");
      subSpan.className = "agent-sub";
      subSpan.textContent = safeText(ag.role || ag.status, 48);
      textDiv.appendChild(nameSpan);
      textDiv.appendChild(subSpan);

      meta.appendChild(avatar);
      meta.appendChild(textDiv);

      const badge = document.createElement("span");
      const statusText = safeText(ag.status, 20);
      const badgeVariant = statusText.toLowerCase() === "running" ? "running" : "queued";
      badge.className = `status-badge badge-${badgeVariant}`;
      badge.textContent = statusText;

      row.appendChild(meta);
      row.appendChild(badge);
      container.appendChild(row);
    });
  } else {
    container.innerHTML = '<div class="empty-task-placeholder">No external agents currently active</div>';
  }
}

function updateActivityUI(items) {
  const container = document.getElementById("hud-activity-list");
  if (!container) return;
  if (Array.isArray(items) && items.length > 0) {
    container.innerHTML = "";
    items.forEach((item) => {
      const row = document.createElement("div");
      row.className = "activity-row";

      const main = document.createElement("div");
      main.className = "activity-main";

      const icon = document.createElement("span");
      icon.className = "step-icon done";
      icon.innerHTML = '<svg width="11" height="11" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="3"><polyline points="20 6 9 17 4 12"></polyline></svg>';

      const titleSpan = document.createElement("span");
      titleSpan.textContent = safeText(item.title || item.action, 64);

      main.appendChild(icon);
      main.appendChild(titleSpan);

      const timeSpan = document.createElement("span");
      timeSpan.className = "activity-time";
      timeSpan.textContent = safeText(item.time || "Recent", 20);

      row.appendChild(main);
      row.appendChild(timeSpan);
      container.appendChild(row);
    });
  } else {
    container.innerHTML = '<div class="empty-task-placeholder">No recent activity recorded</div>';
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

  if (hudBridge.systemCoreUpdated) {
    hudBridge.systemCoreUpdated.connect((jsonStr) => {
      try {
        updateSystemCoreUI(JSON.parse(jsonStr));
      } catch (_e) {}
    });
  }

  if (hudBridge.privacyUpdated) {
    hudBridge.privacyUpdated.connect((label) => {
      updatePrivacyUI(label);
    });
  }

  if (hudBridge.activeTaskUpdated) {
    hudBridge.activeTaskUpdated.connect((jsonStr) => {
      try {
        updateTaskUI(JSON.parse(jsonStr));
      } catch (_e) {}
    });
  }

  if (hudBridge.agentOrchestrationUpdated) {
    hudBridge.agentOrchestrationUpdated.connect((jsonStr) => {
      try {
        updateOrchestrationUI(JSON.parse(jsonStr));
      } catch (_e) {}
    });
  }

  if (hudBridge.recentActivityUpdated) {
    hudBridge.recentActivityUpdated.connect((jsonStr) => {
      try {
        updateActivityUI(JSON.parse(jsonStr));
      } catch (_e) {}
    });
  }

  if (hudBridge.speechUpdated) {
    hudBridge.speechUpdated.connect((header, text) => {
      const speechEl = document.getElementById("hud-speech-text");
      if (speechEl) {
        speechEl.textContent = text ? text : "Ready — awaiting voice or text input.";
      }
    });
  }

  try {
    hudBridge.clientReady("1.0.0");
  } catch (_e) {}
}

function updateAssistantStateUI(stateStr) {
  const normState = String(stateStr || "standby").toLowerCase().trim();
  const annAudio = document.getElementById("hud-ann-audio");
  const annAudioText = document.getElementById("hud-ann-audio-text");
  const speakingIndicator = document.getElementById("hud-speaking-indicator");

  const stateMap = {
    listening: "Listening...",
    wake_detected: "Listening...",
    authenticated: "Listening...",
    speaking: "Speaking...",
    thinking: "Thinking...",
    understanding: "Thinking...",
    transcribing: "Thinking...",
    working: "Working...",
    executing: "Executing...",
    acting: "Acting...",
    observing: "Observing...",
    error: "System Error",
    locked: "System Locked",
    paused: "Task Paused",
    waiting_owner: "Waiting Approval",
    stopped: "System Stopped",
  };

  if (stateMap[normState]) {
    if (annAudio) {
      annAudio.style.display = "flex";
      annAudio.className = `hud-ann-top-right state-${normState}`;
    }
    if (annAudioText) annAudioText.textContent = stateMap[normState];
    if (speakingIndicator) speakingIndicator.style.opacity = normState === "speaking" ? "1" : "0";
  } else {
    if (annAudio) annAudio.style.display = "none";
    if (speakingIndicator) speakingIndicator.style.opacity = "0";
  }
}

function wireHudControls() {
  const trigger = (action, payload = "") => {
    if (hudBridge && typeof hudBridge.hudAction === "function") {
      hudBridge.hudAction(action, payload);
    }
  };

  document.getElementById("btn-master-mic")?.addEventListener("click", () => trigger("toggle_mic"));
  document.getElementById("btn-keyboard-toggle")?.addEventListener("click", () => trigger("focus_text_chat"));
  document.getElementById("btn-screen-toggle")?.addEventListener("click", () => trigger("toggle_display_mode"));
  document.getElementById("btn-close")?.addEventListener("click", () => trigger("exit_command_center"));
  document.getElementById("btn-minimize")?.addEventListener("click", () => trigger("minimize"));
  document.getElementById("btn-fullscreen")?.addEventListener("click", () => trigger("toggle_fullscreen"));
  document.getElementById("btn-settings")?.addEventListener("click", () => trigger("open_settings"));
  document.getElementById("btn-pause-task")?.addEventListener("click", () => trigger("pause_task"));
  document.getElementById("btn-stop-task")?.addEventListener("click", () => trigger("emergency_stop"));
  document.getElementById("btn-notifications")?.addEventListener("click", () => trigger("open_notifications"));
  document.getElementById("btn-audio-wave")?.addEventListener("click", () => trigger("toggle_audio_wave"));
  document.getElementById("btn-sparkle")?.addEventListener("click", () => trigger("open_capabilities"));
  const input = document.getElementById("hud-command-input");
  const submit = () => {
    const text = String(input?.value || "").trim();
    if (!text || !hudBridge) return;
    trigger("submit_text", text);
    input.value = "";
  };
  document.getElementById("hud-command-send")?.addEventListener("click", submit);
  input?.addEventListener("keydown", (event) => {
    if (event.key === "Enter" && !event.isComposing) {
      event.preventDefault();
      submit();
    }
  });

  document.querySelectorAll(".nav-item").forEach((item) => {
    item.addEventListener("click", () => {
      document.querySelectorAll(".nav-item").forEach((n) => n.classList.remove("active"));
      item.classList.add("active");
      trigger("navigate", item.getAttribute("data-nav") || "home");
    });
  });

  // Keyboard accessibility for interactive HUD elements (Enter or Space)
  document.querySelectorAll('[role="button"], .nav-item, .hud-btn, .hud-win-btn').forEach((btn) => {
    btn.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") {
        e.preventDefault();
        btn.click();
      }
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
  bridge.stateChanged.connect((value) => {
    renderer.setState(value);
    updateAssistantStateUI(value);
  });
  bridge.audioLevelChanged.connect((value) => {
    renderer.setAudioLevel(value);
    // Dynamically scale speech wave visualizer
    const waveBars = document.querySelectorAll(".speech-wave span");
    waveBars.forEach((bar, idx) => {
      const scale = 0.3 + (value || 0) * (0.4 + 0.6 * Math.sin(idx * 0.8));
      bar.style.transform = `scaleY(${Math.max(0.2, Math.min(2.0, scale))})`;
    });
  });
  bridge.reducedMotionChanged.connect((value) => {
    renderer.setReducedMotion(value);
    document.body.classList.toggle("reduced-motion", Boolean(value));
  });
  bridge.animationIntensityChanged.connect((value) =>
    renderer.setAnimationIntensity(value),
  );
  bridge.overlayChanged.connect((title, message) => {
    const safeTitle = safeText(title, 80) || "STANDBY";
    const safeMessage = safeText(message, 240);
    if (stateNode) stateNode.textContent = safeTitle;
    if (messageNode) messageNode.textContent = safeMessage;
    const speechEl = document.getElementById("hud-speech-text");
    if (speechEl) speechEl.textContent = safeMessage || "Ready — awaiting voice or text input.";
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
  if (clockTimer) {
    clearInterval(clockTimer);
    clockTimer = null;
  }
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

  // Initialize Clock
  updateClock();
  clockTimer = setInterval(updateClock, 1000);

  // Wire HUD user controls
  wireHudControls();

  if (typeof QWebChannel !== "undefined") {
    channel = new QWebChannel(qt.webChannelTransport, (ch) => {
      const bridgeObj = ch.objects.asherBridge || ch.objects.bridge;
      if (bridgeObj) {
        window._bridge = bridgeObj;
        connectBridge(bridgeObj);
      } else {
        reportRendererError("asherBridge not found on QWebChannel");
      }
      const hudObj = ch.objects.asherHud || ch.objects.hud;
      if (hudObj) {
        window._asherHud = hudObj;
        connectHud(hudObj);
      }
    });
  } else {
    reportRendererError("QWebChannel unavailable in local environment");
  }
} catch (error) {
  reportRendererError(error);
}

window.addEventListener("beforeunload", shutdown);
document.addEventListener("visibilitychange", () => {
  if (document.hidden) {
    renderer?.setActive(false);
  } else if (active) {
    renderer?.setActive(true);
  }
});
