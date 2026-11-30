// Presentation only: bounded envelopes cannot grant actions or report progress.
export function createPresentationEnvelope() {
  let level = 0;
  let bloom = 0.46;
  return {
    advance(phase, input, seconds, intensity = 1) {
      const dt = Math.min(0.05, Math.max(0, Number(seconds) || 0));
      const motion = Math.min(1, Math.max(0, Number(intensity) || 0));
      const measured = Number(input);
      const target = ['listening', 'speaking'].includes(phase) && Number.isFinite(measured)
        ? Math.min(1, Math.max(0, measured)) * motion : 0;
      // Fast enough to follow speech, slow enough to suppress 0/1 frame jumps.
      level += (target - level) * (1 - Math.exp(-dt / 0.22));
      const desiredBloom = ({idle: .46, listening: .50, thinking: .50,
        speaking: .50, working: .52, error: .46, paused: .44, locked: .42})[phase] ?? .46;
      bloom += (desiredBloom - bloom) * (1 - Math.exp(-dt / 0.45));
      // Audio changes geometry subtly, never whole-scene exposure/bloom.
      return Object.freeze({level, bloom, coreScale: 1 + level * .06,
        coreOpacity: .18 + level * .025, glowOpacity: .12 + level * .015});
    },
  };
}
