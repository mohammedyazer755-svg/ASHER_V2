# Everyday request reliability audit and repairs

Date: 2026-11-22. Windows checkout: `D:\VOICE AI`.
Branch: `feature/p15-personal-operator`.
Baseline HEAD: `69493a2a79c79e977b1719acbd47779583dfcb8c`.
This reviews the current dirty working tree, including the earlier continuity and
mode-control improvements; HEAD alone does not contain this implementation.

## Scope and execution

The owner requested the same investigation/fix approach across everyday ASHER
requests. The audit examined actual deterministic intents, controller controls,
goal dialogue, memory-result rendering, system audio handlers, voice activation
and rejection, tool policy, and existing regression suites. The PRD remains the
contract. No UI redesign, new orchestration engine, training, voice authentication,
credential change, dependency upgrade or owner-memory migration was introduced.

Execution was bounded to reproduced failures and their negative paths:

1. Inspect Git state, PRD, existing interfaces and regression coverage.
2. Reproduce ordinary phrasing, compound planning, audio and follow-up failures.
3. Fix deterministic request interpretation through existing planner/controller.
4. Reuse `GoalDialogue` for recipient clarification, keeping exact send approval.
5. Fix result summaries to reflect authorized observations and terminal outcomes.
6. Fix passive speech rejection timing without changing speech engines or gates.
7. Run targeted, denied/cancelled, full Windows and read-only live OS checks.
8. Record remaining physical/external-service acceptance steps separately.

The starting tree was already dirty in controller/deterministic/goals/providers,
routing, memory/preferences, security policy, file/system tools, UI adapter,
voice runtime, requirements, runners/launcher and earlier UI/memory tests. It also
contained owner/other-agent `apps.json` and the independent continuity review.
Those files were preserved. This task's source edits are controller,
`brain/{deterministic,goals,plans,providers}.py`, `tools/system.py`, and
`voice/runtime.py`; tests add `test_operator_reliability_audit.py` and update the
flagship workflow's expected mute tool. This handoff is new. No commit, push,
reset, merge or broad cleanup was performed.

## Findings and disposition

| Finding | Actual failure / evidence | Implemented correction | Proof / limit |
|---|---|---|---|
| Direct invocation and politeness | `Please open Calculator`, `Asher, open Calculator`, and `Asher, please stop` bypassed deterministic tools/control | Shared prefix normalization in `brain/deterministic.py:normalize_command_prefix`, reused by controller; only direct leading invocation/politeness removed | Positive command tests, real clock/resource/audio-status reads; negative/quoted instructions and message payload punctuation preserved |
| Desired mute state | `unmute` used `system.toggle_mute`; repeating it could mute output | Added typed idempotent `system.set_mute` using existing Core Audio endpoint, same media policy, independent read-back; explicit `toggle mute` remains toggle | Both starting states and repeated mute/unmute; dry-run/guest denial open no endpoint; cancellation after pre-read prevents write; ignored writes fail rather than verify. Actual volume/mute changes NOT RUN |
| Exact volume request | Existing exact-volume API was unavailable through deterministic `set volume to 30 percent` | Parse exact percentages locally; reject above-100 input instead of silently clamping | Correct arguments and out-of-range no-action fixture; native adjustment remains owner-run |
| Unsupported compound app target | `close Notepad and pay my rent` became one `app.close` target; focus had the same greedy behavior | Common single-app guard prevents compound text being passed as one target; known complete compounds still plan all steps; deterministic compounds enforce the existing eight-step limit | Supported two-step and unsupported-part fixtures; no rent payment capability is claimed or implemented |
| Recipient ambiguity lost the message | `send ... to Sarra saying ...` asked Sara/Sarah, but bare `Sarah` could not continue the original send | Typed `ContactClarification` metadata from deterministic parsing, stored in existing session/project `GoalDialogue`; exact offered name or bounded ordinal creates the original typed plan with literal payload and fresh preview | Message/recipient preserved; no model needed for selection. Cancel, pause, new session/project and invalid ordinal paths covered. No actual messages sent |
| Private contact choices before policy | A no-step deterministic clarification could return owner contact candidates before tool authorization | Use the existing `whatsapp.prepare` policy before presenting/storing the clarification | Guest denied without candidate names or approval; actual prepare/send permissions and strong-auth requirements unchanged |
| Memory text hid failure / performed a fresh search | A successful memory search followed by a forbidden step still returned `Saved ... VALUE` as the whole reply; a denied search could also be overwritten | Only summarize a successful returned memory-search result when no terminal failure/wait/cancel/pause exists; display only its evidence record IDs, rechecked through existing scoped ACL/expiry APIs | Later failure and denied result retained; a record added after dispatch is not included; normal retrieval, correction/deletion, isolation and persistence suites remain green |
| Passive ASR rejection kept listening alive | Every rejected active transcript reset `active_until`, enabling indefinite rejection/retry chatter | Rejected turns no longer renew the active window; passive `NO_SPEECH` is a quiet status event rather than spoken/chat clarification | Controlled wake/capture/clock fixtures, no tool dispatch; low-confidence speech remains gated. Explicit PTT behavior retained. No claim of measured WER/false-wake improvement |
| Model-status fiction | Asking which model was in use reached the LLM instead of authoritative runtime facts | Answer common model/mode questions locally with configured policy/provider/model and actual last reasoning route | No LLM invocation; configured versus observed state distinguished, no fabricated connection/readiness |
| Paused or punctuated clarification | A paused pending choice could still be selected; a relative folder reply such as `Fixture Project.` failed name resolution | Pause clears unapproved contact/inspection continuation; relative spoken-style folder-name punctuation is normalized | Pause blocks selection; punctuation resolves only inside existing allowed roots and still needs exact approval |

`ContactClarification` is trusted local metadata, not an added model JSON field.
The external model schema still permits only `goal`, `response`, `steps`, and
rejects a supplied `clarification` field. Tool dispatch remains in the same
`AgentLoop`/registry/policy path. Choosing a recipient does not approve sending.
No confirmation is generated from a voice identity or a model's assertion.

## Commands, environments and results

Existing Windows Python 3.12.3 `.venv`; no environment reinstall. Unit shells use
`PYTHON_DOTENV_DISABLED=1`, `ASHER_SHARED_VOICE=0`, Qt `offscreen` where applicable.
Fake audio, provider and session fixtures are not live microphone/WhatsApp tests.
Evidence is ignored locally under `logs/operator-audit/`.

- Initial new regression module: **exit 1**, 11 test methods, 10 failed assertions
  (including subtests), 4 errors. Two errors were fixture mistakes (memory type
  and system-tool access) and are not credited as product defects. Corrected
  fixtures independently reproduced mute-state reversal and memory failure
  masking: **exit 1**, 2 tests, 2 failures (`before-confirmed.stderr.txt`).
- First implementation check: **exit 1**, 11 tests, one unsupported telemetry
  counter error. The unnecessary counter was removed; silence remains a status
  event, with no arbitrary new telemetry labels.
- First related-suite run: **exit 0**, 163 tests, 24.920 s (`focused.*`).
- Expanded related-suite run: **exit 0**, 200 tests, 29.271 s (`focused-final.*`).
- Full Windows runner before the final punctuation fixture: **exit 0**,
  **811 tests, 148.279 s, OK**; compile and offline voice smoke passed (`full.*`).
- Final audit-specific module including punctuation: **exit 0**, **19 tests,
  3.199 s, OK** (`audit-final.txt`).
- Final full Windows runner: **exit 0**, **812 tests, 196.442 s, OK**.
  Syntax/import compilation and the offline voice-normalization smoke passed;
  the runner printed `All requested checks completed.` and exited normally.
  Evidence: `logs/operator-audit/full-final.{stdout,stderr,exit}.txt`.
- `git diff --check`: exit 0; existing CRLF warnings only.

Exact focused commands:

```powershell
.\.venv\Scripts\python.exe -B -m unittest -q tests.test_operator_reliability_audit
.\.venv\Scripts\python.exe -B -m unittest -q tests.test_operator_reliability_audit tests.test_agent_integration tests.test_flagship_workflows tests.test_conversation_continuity tests.test_daily_operator tests.test_reasoning_mode_commands tests.test_action_outcomes tests.test_project_memory tests.test_voice_reliability tests.test_voice_wake_capture tests.test_tools_safety tests.test_personal_operator tests.test_reasoning_routing tests.test_security
powershell -NoProfile -ExecutionPolicy Bypass -File run_tests.ps1
```

### Actual Windows read-only smoke

```powershell
.\.venv\Scripts\python.exe -B logs/operator-audit/read_only_windows_smoke.py
```

**Exit 0**, disposable profile, cloud/local models disabled for the probe, four
requests. Actual system clock, resource counters and Core Audio output state
returned **VERIFIED** after independent read-back. Model-status query returned
`local-policy` without contacting a provider. No app was opened/closed, no volume
was changed and no private files or messages were read. Data in
`windows-readonly.{stdout,stderr,exit}.txt` and `windows-readonly.json` is a single
observation, not a performance benchmark.

### Actual device readiness, no recording

```powershell
.\.venv\Scripts\python.exe -B voice_diagnostics.py --json --runtime-dir logs/operator-audit/readiness-profile
```

**Exit 0**. Current configured input is listed as **Headset (CMF PRO)**, default
44,100 Hz, with PCM16 mono 16,000 Hz reported supported. Output is listed as
Headphones (CMF PRO), explicitly not playback-tested. Windows default input was
unmuted at 60%; this is the default endpoint observation, not a claim that every
configured input endpoint has that level. Faster-Whisper dependency is present;
current configured model is `small.en`, **weights NOT CHECKED**. Existing owner
configuration was read, not changed. Evidence: `voice-readiness.json`.

## Existing coverage reused, remaining limits

The full suite also exercises typed plans, public/local versus cloud routing,
provider errors, UI adapters, path/junction/hardlink boundaries, browser fixture
workflows, approvals, cancellation, durable jobs/restart reconciliation and
coding-agent scope/quotas. Those green tests establish their specified fixtures;
they do not establish every real app/service workflow on the owner's PC.

- Real microphone/wake/ASR, Bluetooth reconnect, TTS playback/barge-in: **NOT RUN**.
  A coordination question was sent; no availability answer was used as approval
  to open a microphone. No audio was recorded.
- Actual WhatsApp recipient UI and send: **NOT RUN**. A specific recipient,
  literal message, exact preview and owner-controlled approval remain necessary.
  Existing native postcondition checks still determine sent versus unverified.
- Actual destructive files, unsaved windows, accounts/login/CAPTCHA/MFA,
  purchases/publishing and arbitrary-shell goals were not exercised. Unsupported
  operations remain blocked or require a safe handoff; this is not authorization
  to invent tools or bypass those boundaries.
- Model quality on arbitrary goals, real ongoing cloud conversations and hardware
  latency are not certified by these repairs. The owner's local-only history and
  saved-memory rule remains in force, including in online mode.
- Existing Qt/WebEngine profile-release diagnostics remain visible. No leak-free
  soak or pixel-fidelity acceptance is claimed.

## Owner checks after restart

Close the old instance normally, then run `.\start_asher_live.ps1 -Online` or
`-Local` from `D:\VOICE AI`. The existing process cannot hot-reload these Python
changes. Reuse the same normal profile to retain approved saved memory.

1. In text: `Hey Asher, could you tell me the time?`, `Which model are you
   using?`, and `Please volume status`. Expect observed results and honest routes.
2. If you choose to change output audio, try `set volume to 30 percent`, then
   `unmute` twice and `mute` twice. Repeated desired-state requests should stay
   in that state, not alternate. Restore your preferred output state afterward.
3. Say `Hey Asher, what time is it?`, then wake again and ask `what were you
   saying?`. Compare final transcript and spoken reply; no context should be
   gained from rejected/partial audio. Let the room go quiet and verify active
   listening expires rather than repeating empty-command prompts indefinitely.
4. Use the real Stop button / Ctrl+Shift+Space during speech. If playback sticks,
   record the outcome and use text fallback; native SAPI stop is not certified
   by fake-provider tests.
5. For an authorized ambiguous contact request, select one of the offered names.
   Inspect the exact recipient/message preview and cancel it to test without
   sending. Repeating a name after cancellation/pause or in another project must
   not revive the previous message. Do not approve a send merely for testing.

The completed scope is the reproduced cross-path reliability defects above.
Further app-specific failures should be added as reproducible scenarios with
observed postconditions, rather than promising that every possible task works.
