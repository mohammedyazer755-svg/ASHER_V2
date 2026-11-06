# Roadmap change log

## P09 — 2026-11-06

- Defaulted reasoning to offline-only; both OpenAI and remote Ollama require
  explicit cloud consent and follow the selected local/cloud failover order.
- Bounded/redacted context and provider output, closed tool argument schemas,
  rejected unauthorized plans, and blocked Ollama redirects/environment proxies.
- Added per-turn provider/model/timing/usage and truthful mode/diagnostic labels.
- Measured both installed Qwen models and overlapping CUDA PCM ASR on Windows
  after the approved missing-weight download. A separate PyAV file-decoding
  incompatibility remains. See [P09 handoff](handoffs/P09.md) for proof/gates.

## P08 — 2026-11-06

- Added a version-gated Codex structured-proposal adapter and explicit Antigravity
  unsupported/manual-handoff adapter, preserving sensitive-action approval.
- Persisted provider sessions/submission keys and quota/uncertain-restart evidence
  in SQLite schema 5; no automatic replay of external submissions.
- Added bounded proposal validation, independent Git/tests, negative fixtures,
  process-crash checks and an opt-in Windows Hello live fixture script.
- See [P08 handoff](handoffs/P08.md) for actual verification and unsupported
  continuation/reconciliation boundaries.
