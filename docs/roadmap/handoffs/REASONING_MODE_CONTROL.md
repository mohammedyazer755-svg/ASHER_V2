# Explicit reasoning-mode commands

2026-11-22, `D:\VOICE AI`, branch `feature/p15-personal-operator`, baseline HEAD
`69493a2a79c79e977b1719acbd47779583dfcb8c`. Existing dirty/untracked work,
including the continuity review and `apps.json`, was preserved. No commit/push,
secret edit, model change, training, or cinematic styling change was performed.

## Cause and correction

Requests such as “Please switch to online mode” previously went to a language
model, which could only describe an inability to change its own runtime. The
desktop settings could change reasoning policy, but chat had no matching local
control. The controller now recognizes explicit, complete mode-change requests
before planning, including the owner's “I want you to work on cloud model” and
the supplied two-sentence local/cloud request.

`CompanionController.configure_reasoning` is shared by chat and the existing
desktop settings. It requires a valid owner workspace/device-credential session,
an explicitly configured cloud provider for online mode, and no competing active
reasoning request. It preserves the existing policy/context budgets and records
a bounded audit event. Shared voice, voice-only identity and inferred input
cannot enable cloud access; they receive owner-workspace instructions.

The command selects cloud-first for online and offline-only for local, for this
process only. The existing settings UI retains its local-first online behavior.
Desktop status/settings read back the canonical policy, so a chat-mode change
does not leave stale local-only settings behind. Unrelated UI preferences do
not reset routing or attempt to enable a missing credential.

Mode controls themselves do not call a model, discard the ongoing conversation,
grant tools new permissions, or change the local-only history/memory rule.
The reply describes configured routing, not an invented successful connection.
Contextual turns still route locally. `new conversation` explicitly clears
transient context in the selected project before an unrelated public question;
relevant saved facts/style preferences still require local processing.

Changed paths for this correction: `asher/agent/controller.py`,
`asher/ui/companion_adapter.py`, new `tests/test_reasoning_mode_commands.py`, and
this handoff. The controller already contained earlier continuity changes.

## Verification

Tests use fixture cloud/local providers and fake speech; no owner keys or
personal conversation are used in unit tests. Shell environment:
`PYTHON_DOTENV_DISABLED=1`, `ASHER_SHARED_VOICE=0`, `QT_QPA_PLATFORM=offscreen`.

```powershell
.\.venv\Scripts\python.exe -B -m unittest -q tests.test_reasoning_mode_commands tests.test_reasoning_routing tests.test_ui_adapter tests.test_conversation_continuity tests.test_phase4_privacy
```

Initial focused run: exit 1, 79 tests, one existing routing regression: an
unrelated minimal-mode setting tried to revalidate the synthetic existing cloud
policy's absent key. Credential validation was restricted to explicit reasoning
changes; enabling cloud still validates credentials in the canonical method.
Final focused run: **exit 0, 79 tests, 14.116 s, OK**. Seven new tests cover
recognized phrases, missing provider, expired session, guest/shared/voice/inferred
denial, negation/quoted text, local private follow-ups versus fresh public cloud
requests, canonical desktop read-back, and competing-request rejection.

Evidence: ignored `logs/mode-control/focused*`.
Full `powershell -NoProfile -ExecutionPolicy Bypass -File run_tests.ps1`:
**exit 0, 793 tests, 197.543 s, OK**. Syntax/import checks and the offline voice
normalization smoke passed; the runner printed `All requested checks completed.`
and exited. Evidence: `logs/mode-control/full.{stdout,stderr,exit}.txt`.
The existing WebEngine profile-release diagnostic remains; no clean hardware or
resource-soak claim is made. `git diff --check` also returned exit 0 with only
line-ending warnings.

### Live configured provider

```powershell
.\.venv\Scripts\python.exe -B logs/mode-control/live_cloud_mode.py
```

**Exit 0**. The disposable profile started offline-only. The actual control
changed it to `cloud_first`, then a fresh public request (“Explain what DNS does
in one sentence. Do not use tools.”) returned an actual **Gemini** answer.
Observed provider attempt: `gemini`, `used`, **14840.047 ms**; `local=false`, zero
tool updates. No private profile, history or saved memories were used. A single
successful public request is not a benchmark or a guarantee of future quota or
service availability. Evidence: `logs/mode-control/live-cloud.{stdout,stderr,exit}.txt`.

## Try it

Close the old ASHER window normally and run:

```powershell
cd 'D:\VOICE AI'
.\start_asher_live.ps1 -Online
```

In owner text chat, `switch to local mode` and `Please switch to online mode`
should change the configured mode without a model-generated refusal. Existing
private dialogue remains local. For an unrelated public Gemini question, type
`new conversation`, then ask the question. Check the recorded per-turn route,
not only the configured-mode badge. A shared microphone request to change cloud
access will instruct you to use the owner workspace; it cannot silently grant
itself permission to transmit data.

Real microphone/wake, incomplete-utterance messages, spoken playback and owner
live UI interaction were **NOT RUN** for this correction. This fix does not
claim to repair microphone/VAD accuracy or make unsupported tasks executable.
