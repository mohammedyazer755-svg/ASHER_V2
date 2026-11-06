# Roadmap change log

## P08 — 2026-11-06

- Added a version-gated Codex structured-proposal adapter and explicit Antigravity
  unsupported/manual-handoff adapter, preserving sensitive-action approval.
- Persisted provider sessions/submission keys and quota/uncertain-restart evidence
  in SQLite schema 5; no automatic replay of external submissions.
- Added bounded proposal validation, independent Git/tests, negative fixtures,
  process-crash checks and an opt-in Windows Hello live fixture script.
- See [P08 handoff](handoffs/P08.md) for actual verification and unsupported
  continuation/reconciliation boundaries.
