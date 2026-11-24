import { createOrbScene } from "./ultron_exact/orbScene.js";

export function createAsherOrbRenderer(container) {
  const scene = createOrbScene(container);

  let state = "standby";
  let audioLevel = 0;
  let reducedMotion = false;
  let animationIntensity = 1;
  let active = false;
  let disposed = false;
  let phase = "idle";
  let documentVisible = true;
  let expansion = 0;
  let gestureMode = "idle";
  let overlayTitle = "";
  let overlayMessage = "";

  // Stable framing: speech uses measured, smoothed scene audio, never a
  // second animation loop that pumps the camera in and out.
  const NORMAL_DISTANCE_FACTOR = 1.16;
  scene.zoomBy(NORMAL_DISTANCE_FACTOR);

  function setState(value) {
    state = String(value ?? "standby").trim().toLowerCase() || "standby";
    if (state === "speaking") {
      phase = "speaking";
    } else if (["wake_detected", "authenticated", "listening"].includes(state)) {
      phase = "listening";
    } else if (["error"].includes(state)) {
      phase = "error";
    } else if (["paused", "stopped", "cancelled", "waiting_owner", "awaiting_confirmation"].includes(state)) {
      phase = "paused";
    } else if (state === "locked") {
      phase = "locked";
    } else if (["executing", "acting", "observing", "working"].includes(state)) {
      phase = "working";
    } else if (
      [
        "authenticating",
        "transcribing",
        "thinking",
        "understanding",
        "executing",
        "acting",
        "observing",
        "working",
      ].includes(state)
    ) {
      phase = "thinking";
    } else {
      phase = "idle";
    }
    scene.setAssistantPhase(phase);
    if (typeof scene.setAssistantState === "function") {
      scene.setAssistantState(state);
    }
  }

  function syncAnimation() {
    scene.setMotion(reducedMotion ? 0 : animationIntensity);
    scene.setActive(!disposed && active && documentVisible);
  }

  function setAudioLevel(value) {
    const number = Number(value);
    audioLevel = Number.isFinite(number) ? Math.max(0, Math.min(1, number)) : 0;
    if (scene && typeof scene.setAudioLevel === "function") {
      scene.setAudioLevel(audioLevel);
    }
  }

  function setReducedMotion(value) {
    reducedMotion = Boolean(value);
    syncAnimation();
  }

  function setAnimationIntensity(value) {
    const number = Number(value);
    animationIntensity = Number.isFinite(number)
      ? Math.max(0, Math.min(1, number))
      : 1;
    syncAnimation();
  }

  function setOverlay(title, message = "") {
    overlayTitle = String(title ?? "").slice(0, 80);
    overlayMessage = String(message ?? "").slice(0, 240);
  }

  function setActive(value) {
    active = Boolean(value);
    container.style.visibility = active ? "visible" : "hidden";
    syncAnimation();
  }

  function setDocumentVisible(value) {
    documentVisible = Boolean(value);
    syncAnimation();
  }

  function applyGesture(rotationX, rotationY, expansionValue, modeValue = "idle") {
    const rx = Math.max(-0.22, Math.min(0.22, Number(rotationX) || 0));
    const ry = Math.max(-0.22, Math.min(0.22, Number(rotationY) || 0));
    const nextExpansion = Math.max(0, Math.min(1, Number(expansionValue) || 0));
    gestureMode = String(modeValue ?? "idle").toLowerCase();

    if (gestureMode === "spin" || gestureMode === "rotate" || gestureMode === "grab") {
      scene.rotateBy(ry, rx);
    }

    expansion = nextExpansion;
    // Expansion is an absolute, continuous particle-field value. Apply every
    // sample, including decreasing idle/spin samples emitted after release.
    scene.setExpansion(nextExpansion);
  }

  function resize() {
    // Exact renderer owns its own window resize handler.
  }

  function snapshot() {
    return Object.freeze({
      renderer: "exact-supplied-ultron-orb",
      rendering: scene.diagnostics(),
      exactReferenceRenderer: true,
      recolored: false,
      state,
      phase,
      audioLevel,
      reducedMotion,
      animationIntensity,
      active,
      documentVisible,
      gestureExpansion: expansion,
      renderedParticleExpansion: scene.getExpansion(),
      gestureMode,
      overlay: Object.freeze({ title: overlayTitle, message: overlayMessage }),
    });
  }

  function dispose() {
    if (disposed) return;
    disposed = true;
    scene.dispose();
  }

  return {
    setState,
    setAudioLevel,
    setReducedMotion,
    setAnimationIntensity,
    setOverlay,
    setActive,
    setDocumentVisible,
    applyGesture,
    resize,
    snapshot,
    dispose,
    rotateBy: scene.rotateBy,
    setExpansion: scene.setExpansion,
    getExpansion: scene.getExpansion,
    zoomBy: scene.zoomBy,
    zoomIn: scene.zoomIn,
    zoomOut: scene.zoomOut,
    resetView: scene.resetView,
  };
}
