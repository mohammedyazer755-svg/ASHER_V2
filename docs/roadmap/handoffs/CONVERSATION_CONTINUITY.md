# Conversation continuity and local memory — Step 1

Date: 2026-11-22. Workspace: `D:\VOICE AI`. Branch: `feature/p15-personal-operator`.
Baseline: `69493a2a79c79e977b1719acbd47779583dfcb8c`.

## Diagnosis and implementation

Existing `WorkingMemory` already retained bounded session/project dialogue, while
`MemoryStore` and `PreferenceStore` already provided local SQLite persistence.
The controller supplied saved facts only in offline-only mode; cloud prompts
correctly excluded private dialogue, but there was no local routing requirement
for contextual turns. Shared microphone activation also created a new restricted
session on every wake. `GoalDialogue` had no pending folder-inspection intent.

This change reuses those stores, `GoalDialogue`, `HybridPlanner`, `AgentLoop`, the
tool registry, and their existing authorization path:

- A folder-inspection clarification retains the original goal. `Voice AI`,
  `The project folder name is Voice AI`, explicit paths, and target corrections
  resolve to a typed `files.inspect_project` request. Relative names resolve only
  under existing allowed roots. Ambiguous/missing names require an exact path.
- The tool returns a bounded immediate directory inventory and optional README
  excerpt. A separate read-back checks the snapshot. It does not claim a full
  codebase analysis. Protected paths, hardlinks, symlink/reparse boundaries,
  guest restrictions and sensitive-action authentication remain enforced.
- Correcting a pending inspection revokes its original confirmation through the
  existing rejection path and requests fresh approval for the corrected target.
- Contextual reasoning, relevant saved facts and learned style hints require an
  on-device provider even in cloud-first mode. Local failure does not fall back
  to cloud. Fresh standalone online requests still follow configured cloud
  consent. No history summaries or remembered preferences are exported instead.
- Bounded local context prioritizes relevant facts and the newest dialogue;
  `What were you saying?` repeats the last scoped reply directly, including an
  approved tool result. `new conversation` clears transient dialogue in the
  current project, retaining approved saved facts.
- Shared wake activations reuse their existing restricted guest session until
  expiry/revocation/runtime stop. Stop invalidates that session and clears its
  working dialogue. This does not establish speaker identity or grant access to
  owner memory; shared microphone dialogue is shared within that session.
- Approved memories/preferences reuse existing SQLite persistence. Newer explicit
  style feedback supersedes contradictory older hints. Preference learning still
  requires opt-in and cannot change permissions or authentication.
- A regression discovered by the full suite was corrected: an earlier successful
  tool result no longer hides a later denied/failed/paused outcome.

The initial implementation added no model training, new memory database,
cinematic UI changes, credential changes, dependency installation, or allowed-root
expansion. The verification follow-up below documents the Ollama restoration.
Raw working dialogue remains transient; only explicitly saved facts/preferences
persist across restarts. Arbitrary natural-language follow-ups require a working
local model. The deterministic inspection/recall paths do not.

## Changed paths and preserved work

This step changes `asher/agent/controller.py`, `asher/brain/goals.py`,
`asher/brain/providers.py`, `asher/brain/routing.py`, `asher/memory/working.py`,
`asher/preferences/store.py`, `asher/tools/files.py`, `asher/voice/runtime.py`,
`tests/test_project_memory.py`, and adds `tests/test_conversation_continuity.py`
and this handoff. The existing project-memory test now checks direct scoped
recall rather than requiring a model call.

The tree was already dirty in controller/goals/providers, deterministic planning,
security policy, system tools, requirements-optional/release.lock, run_tests.ps1,
start_asher_live.ps1, and untracked tests/test_daily_operator.py. Those changes
were preserved. The resulting combined diff is not solely this step's work.
No reset, stash, merge, commit or push was performed for this step.

## Verification

Environment: Windows 11 AMD64, existing Python 3.12.3 `.venv`. Unit providers and
device authentication are explicit fixtures; folder reads and SQLite reopen are
real temporary local I/O. They do not prove microphone or Windows Hello behavior.
Ignored evidence is under `logs/continuity/`; no owner audio was recorded.

- `python -B -m compileall -q asher`: exit 0.
- `git diff --check`: exit 0; line-ending warnings only.
- Initial existing focused run: 103 tests, exit 1. Inspection matching was
  narrowed to preserve `review my project`; a scoped recall assertion was updated.
- Initial new focused run: 96 tests, exit 1. Explicit absolute-path clarification
  after an unresolved name was fixed.
- Confirmed focused run: 131 tests, exit 0, 21.877 s.
- Expanded focused run: 149 tests, exit 0, 49.797 s. This includes the stale
  confirmation, bounded context and later-denied-step regressions.
- First `powershell -NoProfile -ExecutionPolicy Bypass -File run_tests.ps1`:
  exit 1, 782 tests, one failure in
  `test_clock_does_not_hide_a_later_denied_step`; reporting fix described above.
  Qt profile-release warnings and native `0x80010012` teardown diagnostics also
  appeared. They are not attributed to memory code or treated as a clean exit.
- Final full runner: **exit 1**, 785 tests, 287.023 s, three UI assertion
  failures: `test_companion_window_toggle_restores_fullscreen_workspace`,
  `test_fullscreen_is_scoped_to_companion_mode`, and
  `test_reauthentication_control_and_expired_status_are_workspace_only`.
  The earlier clock regression and all 18 continuity tests passed. The UI tests
  passed in the first full run; production UI source was not changed. Cause of
  these differing UI results is unresolved, not assumed harmless.
  Qt profile-release warnings remain. Evidence:
  `logs/continuity/full-final.{stdout,stderr,exit}.txt`.
- `python -B test_voice_accuracy.py`: exit 0, deterministic offline normalization
  smoke passed. This is not a microphone/ASR accuracy measurement.
- Affected-plus-UI subset: exit 1, 176 tests, 57.552 s; two UI failures:
  `test_companion_window_toggle_restores_fullscreen_workspace` and
  `test_conversation_home_preserves_turns_across_companion_switch` (initial chat
  panel visibility). The fullscreen assertion repeats; the precise collection of
  visibility failures varies. No UI production/test changes were made to hide
  them. Evidence: `logs/continuity/focused-with-ui.{stdout,stderr,exit}.txt`.
  The same focused command above plus `tests.test_companion_mode tests.test_ui`
  was used with `QT_QPA_PLATFORM=offscreen`.
- Final affected-only subset (including all 18 new tests): **exit 0**, 150 tests,
  49.043 s, OK. Exact focused command above. Evidence:
  `logs/continuity/affected-final.{stdout,stderr,exit}.txt`. Qt font/GPU diagnostic
  warnings appeared; no test failed. The full runner remains failed as reported.

Focused command (with `PYTHON_DOTENV_DISABLED=1` and `ASHER_SHARED_VOICE=0` in the
test shell, isolating private launch settings):

```powershell
.\.venv\Scripts\python.exe -B -m unittest -q tests.test_conversation_continuity tests.test_personal_operator tests.test_project_memory tests.test_preferences tests.test_shared_release tests.test_reasoning_routing tests.test_voice_reliability tests.test_voice_wake_capture tests.test_tools_safety tests.test_live_recovery
```

Coverage includes the original multi-turn clarification, real bounded README
inspection after fixture authentication, corrections and stale approvals,
outside-root/hardlink denials, guest denial, secret-like README omission,
dry-run behavior, cloud-blocking/local failure, session/project isolation,
memory correction/deletion/reopen, preference reopen, wake-session reuse,
session expiry/stop, and emergency-stop clearing the pending goal.

## Initial live blockers and owner check

A real public synthetic local conversation probe could not generate model
responses: the configured `qwen2.5:3b` Ollama service was unreachable, the executable
was absent from PATH and usual Windows installation locations, and the usual
user model directory was missing. This is **BLOCKED**, not a successful local
model conversation. Requests returned an explicit local-unavailable response;
private context was not sent to cloud. No new model was downloaded.

The actual repository is also outside the current configured allowed roots.
That policy was preserved. To explicitly authorize this repository for your
manual check, use the following process-local configuration, then launch a fresh
instance (close the old instance normally first):

```powershell
cd 'D:\VOICE AI'
$env:ASHER_ALLOWED_ROOTS='D:\VOICE AI'
.\start_asher_live.ps1 -Local
```

That setting deliberately authorizes this root for the new process. Preserve or
add any other roots you intend to permit using the existing configuration format.
It does not bypass the exact-target approval or Windows Hello prompt.

1. In the owner text session, say `ASHER, inspect your own project`.
2. Reply `Voice AI`. Expect an approval for the exact repository path, not a
   window enumeration. Complete the existing approval yourself.
3. Expect a verified bounded folder inventory and README excerpt with the path.
4. Say `What were you saying?`; expect the previous result without a model call.
5. Test a correction before approval: ask to inspect another permitted disposable
   folder; the original confirmation must no longer approve the previous target.
6. Restore/start the configured local Ollama model before testing free-form
   private follow-ups. In online mode a contextual follow-up still stays local.
7. Save a non-sensitive fact with `remember that ...` and approve it. Relaunch
   using the same runtime/profile and query it. Opt in with `preference learning
   on`, then give explicit response feedback to test saved style preferences.
8. Use successive wake activations to test spoken continuity; owner facts remain
   unavailable to a restricted shared microphone session.

Real microphone/wake/barge-in, TTS playback, Windows Hello, owner UI interaction,
and successful live model reasoning: **NOT RUN / UNVERIFIED** for this step.
Next action: restore local model availability and run the owner checks above;
do not relax cloud privacy to hide that dependency. Investigate the unresolved
offscreen UI mode/visibility failures separately before claiming full regression
acceptance; this step's targeted backend proof does not clear that gate.

## Verification follow-up — 2026-11-22

Same branch/HEAD as above; all pre-existing dirty paths were preserved. This
follow-up changes only `tests/test_companion_mode.py`, `tests/test_ui.py`,
`tests/test_ui_adapter.py` and this handoff. No production cinematic Python,
JS, CSS, assets, policy or memory schema
was changed. No commit, push or merge was performed.

### UI failure investigation

An isolated detached worktree at the baseline commit was created under ignored
`logs/continuity/blockers/baseline`, using the existing main `.venv` interpreter.
The unchanged `tests.test_companion_mode tests.test_ui` passed **26 tests, exit 0**
in both baseline (3.104 s) and current (3.109 s) trees before the fixture fixes.

A real offscreen Qt probe entered automatic companion mode, waited 650 ms, then
entered via the actual manual fullscreen toggle and waited another 650 ms.
Both trees returned exactly:

```json
{"automatic_initially_companion":true,"automatic_after_idle_tick":false,"manual_after_idle_tick":true}
```

This confirms a pre-existing mismatch in the fullscreen tests: they called
`_set_companion_mode(True)` (automatic mode), but expected manual persistence
after the 500 ms idle refresh. Continuity did not introduce that behavior. The
fixtures now use `manual=True`, as the real command-center controls already do.
An additional negative/positive test explicitly refreshes idle status and checks
that automatic mode exits while manual mode remains. No timer or assertion was
removed from those fullscreen tests.

The reauthentication visibility failure did not reproduce in either isolated
tree or the baseline's full discovery. It is not established as a continuity
production regression. That test now explicitly selects workspace mode and holds
its controlled expired-session snapshot by stopping its periodic status timer.
Its expired-label, visible button, absence from companion, and dispatch assertions
remain. The two Qt fixture classes isolate startup flags and close their test
windows even on failure, preventing leftover timers/windows from contaminating
later tests. The exact original intermittent visibility trigger remains unproven;
green reruns must not be presented as a root-cause proof for that single assertion.

Baseline full discovery: **exit 1**, 756 tests, 135.050 s, two PowerShell install
check failures and one skip; no UI failures. Both install-check failures reported
`Cannot bind parameter 'ErrorAction' ... Object reference not set` in the isolated
worktree. This is a comparison run, not a green baseline release certification.
The baseline worktree has no copied `.env`, owner data, or independent `.venv`.

Exact comparison commands, with `PYTHON_DOTENV_DISABLED=1`,
`ASHER_SHARED_VOICE=0`, `QT_QPA_PLATFORM=offscreen`:

```powershell
# Run from each checkout, using D:\VOICE AI\.venv\Scripts\python.exe:
python -B -m unittest -v tests.test_companion_mode tests.test_ui
python -B logs/continuity/blockers/ui_timing_probe.py
# Baseline full comparison, working directory = detached baseline:
python -B -m unittest discover -s tests -p 'test_*.py' -v
```

The probe's absolute script path in the comparison was
`D:\VOICE AI\logs\continuity\blockers\ui_timing_probe.py`; it imports the selected
working-directory checkout. Logs are `baseline-ui.*`, `current-ui.*`,
`baseline-full.*` under `logs/continuity/blockers/`.

After fixture correction, the original 150 focused checks plus both UI modules
passed **177 tests, exit 0, 25.498 s**. Command: the focused command above plus
`tests.test_companion_mode tests.test_ui`. Evidence: `blockers/targeted.*`.
The temporary baseline worktree was removed normally after the comparison; the
original checkout and all other pre-existing worktrees were left alone.

### Full-run shutdown blocker and final reruns

The first follow-up full run completed **786 assertions in 312.810 s, OK**, but
the interpreter did not exit. It is **not** counted as a successful runner.
A stack-only `py-spy dump --pid 15612` of this agent's own test child showed:

- main thread waiting in `concurrent.futures.thread._python_exit` / thread join;
- `asher-tts_0` stuck in `pyttsx3.drivers.sapi5.SAPI5Driver.startLoop`, reached
  through `SapiSpeechProvider.speak` / `TTSManager._run`;
- `asher-ui-tts-state` waiting for that speech handle.

`tests/test_ui_adapter.py`'s `_adapter` fixture used the real default TTS provider
while submitting unit-test commands, and several callers did not close it.
This hardware dependency predates continuity. That fixture now uses the existing
`tests.test_tts.RecordingProvider` with the real `TTSManager`, and registers
adapter/manager cleanup. Production SAPI and its provider tests were not bypassed
or rewritten. The hung unittest child alone was stopped after diagnosis; its
wrapper returned **exit 1**. No ASHER owner instance or Ollama service was stopped.

The profiler was fetched as a standalone diagnostic executable into ignored
`logs/continuity/blockers/` (py-spy 0.4.4, PyPI wheel SHA256 verified), not installed
into ASHER's environment or requirements. No `--locals` dump was taken. Stack
evidence: `blockers/hung-runner-stack.txt`.
[Diagnostic tool reference](https://github.com/benfred/py-spy#dump).

After the TTS-fixture correction:

- `python -B -m unittest -v tests.test_ui_adapter`: **exit 0**, 18 tests,
  1.855 s. Evidence: `blockers/adapter.*`.
- `powershell -NoProfile -ExecutionPolicy Bypass -File run_tests.ps1`:
  **exit 0**, **786 tests, 273.782 s, OK**, syntax/import checks passed and the
  deterministic offline voice-normalization smoke passed. The runner printed
  `All requested checks completed.` and exited. Evidence:
  `blockers/full-recheck.{stdout,stderr,exit}.txt`.
- The exact 150-test focused command above was rerun after restoration:
  **exit 0**, **150 tests, 24.408 s, OK**. Evidence: `blockers/focused-150.*`.

The suite still emits Qt font/GPU/profile-release diagnostics. They are recorded
as remaining diagnostic debt, not measured visual/hardware failures, and were
not hidden to obtain exit 0. A real SAPI playback/stop trial remains required;
mocking this unit fixture does not prove native speech reliability.

### Ollama investigation and restoration

The configured endpoint is `http://127.0.0.1:11434`, model `qwen2.5:3b`, marked
local. No Ollama process, listening service, PATH executable, normal installation
directory or uninstall entry was found. The existing `.ollama` directory held
cache/identity files but no model store. Those files were preserved. The existing
ASHER provider already discovers model locality and can start an installed
standard-path executable; no integration rewrite was indicated by this diagnosis.

Because the executable and weights were actually absent, this repair required
installing the missing application, rather than restarting an existing install.
The official installer was downloaded from `https://ollama.com/download/OllamaSetup.exe`
(1,857,946,272 bytes), and Windows Authenticode verification returned **Valid**,
organization **Ollama Inc.** before execution. It is run per user with
`/VERYSILENT /NORESTART /SUPPRESSMSGBOXES`; no UAC/Hello automation or credentials
are involved. Setup log is ignored at `blockers/ollama-setup.log`.

Source documentation: [Ollama Windows](https://docs.ollama.com/windows),
[configured Qwen model](https://ollama.com/library/qwen2.5:3b).
No ASHER API key, personal memory, or conversation is needed to download these
public binaries/weights. No model training or model selection change was performed.

Setup completed with **exit 0**; installed version **0.40.17**. The API listens on
**127.0.0.1:11434**. The first configured-model pull returned a download error
after the large weight blob completed: the server reported an upstream connection
aborted by host software while fetching remaining metadata. One bounded retry
reused the cached weights, verified SHA256, wrote the manifest and completed with
**exit 0**. There was no quota/account workaround or change to network security.

`ollama list` now shows `qwen2.5:3b`, ID `357c53fb659c`, 1.9 GB. ASHER's actual
provider discovery reports `reachable=true`, `model_installed=true`,
`local_weights=true`, `status=ready`. The configured model and `.env` keys were
not changed. The ordinary per-user model store and existing identity/cache files
were retained. Evidence: `blockers/ollama-setup.exit.txt`, `model-pull.*`,
`model-pull-recheck.*`, and `live-local-results.json`.

### Actual local text conversation

Command: `python -B logs/continuity/blockers/live_local_continuity.py` using the
existing `.venv` interpreter. It uses a disposable profile, public synthetic
ideas and the real local Qwen provider. A cloud trap is configured in cloud-first
mode to fail if called; all contextual turns must route locally. No microphone,
real owner memory, external tool action or real device authentication is used.

The first request during the broader test activity failed after 102.890 s with
an explicit private-context local-unavailable fallback; **exit 1**. No cloud
fallback occurred. Its precise transient startup/timeout cause is not established.
A direct warm model request subsequently returned `READY` in 0.235 s.

The bounded warm recheck completed with **exit 0**:

| Turn | Observed result | Single observed wall time |
|---|---|---|
| Discuss a plant-watering reminder idea | Real local discussion | 1.265 s |
| Ask which idea was chosen | Recalled plant-watering reminder | 0.688 s |
| Correct it to a book tracker | Acknowledged book tracker | 0.781 s |
| Ask the current idea | Recalled book tracker | 0.672 s |
| Ask what ASHER was saying | Repeated the last scoped answer locally | <0.001 s |

All four model turns were `ollama`, offline, with zero tool updates; the repeat
was `local-context`. **Cloud trap calls: 0.** These are individual text-smoke
observations, not microphone latency, a statistical benchmark, or a promise of
response quality for arbitrary goals. Evidence: `blockers/live-local-recheck.*`
and `blockers/live-local-results.json`.

One final isolated model-cold check used the same script with `--cold`: unload
only the test's configured model through the local API, confirm its absence in
`/api/ps`, then run the same five turns. **Exit 0**; first turn **3.687 s**,
subsequent model turns **0.719 / 0.828 / 0.594 s**, local repeat **0.016 s**;
again zero cloud calls and no tool execution. Cold means model unloaded, not a
cold OS/filesystem cache. Evidence: `blockers/live-local-cold.*` and
`blockers/live-local-cold-results.json`. No further retries were performed.

### Real voice checklist and review readiness

**Ready for independent Antigravity code/test review of this working-tree slice.**
Full automated Windows acceptance and actual local text recall/correction passed.
This is not yet a real microphone/TTS/Windows Hello acceptance pass. Reviewers
must retain the initial timeout and remaining Qt diagnostics as reported risks.

1. Close the old ASHER window normally so the next instance loads the changes.
2. From `D:\VOICE AI`, run `.\start_asher_live.ps1 -Local`. Ollama is already
   running; the existing ASHER standard-install-path lookup also works if the
   current terminal's PATH predates installation. Model selection is unchanged.
3. Use a public synthetic spoken idea: “Hey Asher, I have an idea for a plant
   watering reminder app.” Wait for final transcription and the spoken reply.
4. Wake again: “Hey Asher, what app idea did I choose?” Expect plant watering.
5. Wake again: “Hey Asher, change the idea to a book reading tracker instead.”
   Then wake and ask which idea is current. Expect the corrected book tracker.
6. Ask “Hey Asher, what were you saying?” Expect the previous scoped reply.
7. While speech is playing, use the existing stop control / Ctrl+Shift+Space;
   verify speech stops, no late reply returns, and text input remains usable.
8. Compare spoken transcripts with what was actually said. If ASR is wrong, use
   text fallback; record that as ASR failure, not evidence of memory loss.
9. Test explicit saved facts/preferences in the owner text session using the
   earlier restart checklist. A restricted shared microphone session cannot read
   owner memory or approve private actions. Windows Hello remains owner-operated.

Real microphone capture, wake/ASR accuracy, TTS device playback/stop, barge-in,
owner fullscreen interaction, Windows Hello and reboot/autostart behavior:
**NOT RUN / UNVERIFIED** in this follow-up. The complete UI runner is offscreen.
No new training, learning feature, voice authentication, UI restyling, security
permission change, owner-memory migration or model swap was introduced.

Final `git diff --check` returned exit 0 (line-ending warnings only);
`git diff --name-only -- asher/ui` was empty. A read-only final check reconfirmed
all reported success exit files and the installed model. The temporary installer
`%TEMP%\ASHER-OllamaSetup.exe` remains: automatic approval review rejected its
cleanup command with “blocked by policy.” This incidental cleanup does not block
the installed service or review; no deletion workaround was attempted.
# Later dialogue correction

The 2026-11-24 [name/project dialogue correction](PERSONAL_DIALOGUE_RELIABILITY.md) addresses ordinary self-introductions, local name/current-project queries and misleading Ollama service failures. Its final Windows runner passed **922 tests, exit 0**. Saved-profile permissions and reviewed cloud sharing remain unchanged. Physical speech recognition remains an open failed acceptance gate; see that handoff for exact scope and commands.
