# Live checkout recovery - 2026-11-13

Canonical working folder: `D:\VOICE AI`, branch `main`. The recovered source baseline is `fed7a1a4a8ddf086e3261ca60dcdf39fc439eb5b` (cinematic correction history), with focused live-launch, rendering, input and provider fixes on top. This preserves the accumulated desktop architecture rather than claiming that every historical roadmap gate has passed.

## Folder and data preservation

Only `D:\VOICE AI` remains among the `D:\VOICE AI*` project directories. Linked phase worktrees were moved with `git worktree move` into `.git/asher-recovery/worktrees/`; they were not deleted. Their dirty/staged files and local runtime files remain recoverable. The original root's unrelated dirty work was stashed, including untracked files, as `fdd73d8677d7a4cccb313625d7237a86ba416eb2` (`asher-consolidation-owner-work-20261113`). Inventory and recovery metadata are under `.git/asher-recovery/20261113/`.

The existing environment, private `.env`, model installations, owner profile database and credentials were retained. No force reset, force push, authentication substitution or environment wipe was used. Recovery archives and `.env` are not staged or uploaded.

## What changed

* `START_ASHER.cmd` / `start_asher_live.ps1` launch the actual UI with `--live`, the command center and existing restricted shared-microphone mode. The ordinary launcher explicitly keeps reasoning offline. Shared microphone mode does not identify a speaker or confer private-data permissions.
* The WebChannel now registers one canonical ID per QObject. Duplicate aliases prevented the correct JS proxies from receiving HUD updates. The observed live view now receives CPU/RAM/GPU readings and speech/state updates. Strong keyboard focus and a text/Send field connect to the existing controller dispatch path.
* The existing orb geometry/layout is retained. Excessive additive glow and random panel flashing were reduced; execution, error, paused and locked states remain distinct. This is not a claim that every cursor/compositor flicker has been measured away.
* Provider badges distinguish unprobed/configured services from successful responses. Failed/cancelled/paused task rows are not presented as successful completion. Static weather was replaced with an unavailable indication.
* Optional Groq reasoning uses its documented Responses endpoint, strict validated plan JSON, nonstreaming output, bounded context/output and zero SDK retries. The existing policy engine still executes tools. Cloud use requires explicit online consent; a key alone does not enable it. Groq credentials are separate from OpenAI speech credentials.
* The clock returns its actual observed value with a fresh, sourced read-back verifier. Pause dispatch uses the existing worker path. Syntax scanning prunes Git recovery/runtime/build directories rather than parsing archived copies as current product source.
* Private local settings select installed `qwen2.5:3b` and CPU/int8 Whisper. The installed 9B model is retained; it timed out at 120.569 seconds during the initial concurrent workload. This is a measured launch choice, not an unmeasured quality comparison.

## Windows evidence

Environment: owner's Windows PC, existing Python 3.12.3 environment, PySide6 6.11.2. Exact raw logs and disposable probes are local under `logs/recovery-live/`, not public conversation transcripts.

| Command / observation | Actual result |
|---|---|
| `git status --short`, `git branch --show-current`, `git rev-parse HEAD`, worktree inventory | Inspected before changes; owner changes preserved as above. Main fast-forwarded to the cinematic history. |
| `powershell -NoProfile -ExecutionPolicy Bypass -File run_tests.ps1` (first recovery run) | Exit 1, 726 tests; archived Python scan and legacy four-phase JS assertion failed. Both causes were corrected without weakening policy tests. |
| Same full runner, intermediate run | Exit 1, 727 tests; clock verifier was missing its evidence source. That field was corrected. |
| `.\.venv\Scripts\python.exe -B -m unittest -v tests.test_live_recovery` after clock fix | Exit 0; 6 tests in 1.479 s. Includes consent, strict transport/privacy, unsupported provider, clock and truthful HUD fixtures. |
| Same full Windows runner after sourced clock fix | Exit 0; 727 tests in 169.721 s, syntax/import checks and offline voice smoke passed. |
| Same targeted recovery command after the final multi-step guard | Exit 0; 7 tests in 1.684 s. Added a negative case proving a later denied tool is not hidden by a successful clock step. |
| Final `powershell -NoProfile -ExecutionPolicy Bypass -File run_tests.ps1`, after all production changes | **Exit 0; 728 tests in 165.574 s, OK; syntax/import checks and deterministic offline voice smoke passed.** Logs: `release-full-stdout.txt`, `release-full-stderr.txt`, `release-full-exit.txt`. |
| `.\.venv\Scripts\python.exe -B logs/recovery-live/live_smoke.py` (confirmed run, `dry_run=false`) | Exit 0. Clock VERIFIED in 0.055 s, Calculator open VERIFIED by independent window observation in 2.113 s; local Ollama recursion answer in 7.062 s. Windows session notification monitor registered. Conversation answer is not a verified external action. |
| Windows SAPI `build_default_tts().speak(..., timeout=15)` | `success=True`, `cancelled=False`, no error, elapsed 5.187 s. Owner hearing/physical audio quality not asserted. |
| `start_asher_live.ps1` actual live window | Command center visible, keyboard input available, speech preload ready, real resource readings observed. App left running for the owner. |
| `git diff --check` | Exit 0; line-ending notices only. |

[Actual live command center capture](ui/recovery-live/command-center.jpg): taken from the canonical application, not an audit preview or generated reference. It shows live resource readings and the ready speech pipeline. It predates the final removal of the static weather tile and is evidence of that captured state only. It is not a visual-fidelity or performance benchmark.

The Qt test run emits existing WebEngine profile-lifetime and occasional native QColor alpha warnings. No sustained memory/GPU leak measurement is inferred from these warnings.

## Remaining owner/manual gates

No authenticated Groq request was performed: enter your own key locally using [ONLINE_SETUP.md](../ONLINE_SETUP.md), then launch `START_ASHER_ONLINE.cmd`. SDK/schema/privacy fixture passes do not prove an account's live quota or model access.

Mic/wake accuracy, repeated barge-in, physical speaker quality, high-DPI matrix, long GPU/voice contention, prolonged flicker/soak, sensitive Windows Hello actions, mobile device operation and every project-agent workflow were not exhaustively rerun. Existing confirmations/authentication remain required; speaker biometrics remain deferred. The user began using the live app during recovery, so further automated foreground input was stopped to avoid interfering with their requests.

Restart once using `START_ASHER.cmd` to load any final Python/HTML edits made after the currently open process started. Try `what time is it`, `open Calculator`, then a short conversation. Use the square Stop control or Ctrl+Shift+Space to interrupt. This report establishes a usable live baseline, not blanket completion of all roadmap requirements.

## Online setup follow-up - 2026-11-13

The reported missing-key startup was reproduced: the owner-entered Groq key existed in `.env.example`, while `.env` had no Groq entry. It was moved locally to ignored `.env`, preserving other settings, and cleared from the tracked template; no value was printed or committed. The exact online launcher credential check then exited 0.

A live public greeting exposed HTTP 400 for an empty argument object's `required: []` constraint. One diagnostic reproduction confirmed the schema error. The Groq transport now omits only that vacuous constraint, retaining `additionalProperties: false`, strict output and unchanged local validation. OpenAI's schema remains unchanged. The corrected live request, including an empty-argument fixture tool schema, passed in **3.105 s**, provider `groq_responses`, model `openai/gpt-oss-20b`, **zero tool steps**. No private context was transmitted and no tools executed.

`.\.venv\Scripts\python.exe -B -m unittest -q tests.test_live_recovery tests.test_reasoning_routing` exited **0**, **29 tests in 2.976 s, OK**. This includes the new schema constraint regression and existing routing/privacy/denial cases. The 728-test full run above predates this small provider compatibility fix; it was not repeated for this follow-up. The earlier unverified-cloud statement records the initial recovery, and is superseded by this connection test only. Restart via `START_ASHER_ONLINE.cmd` to use the corrected provider.

## Microphone and command reliability repair on 2026-11-14

Windows Core Audio reported the default capture endpoint **muted**, with input volume **24%**. It was unmuted and raised to **70%** as part of the requested microphone repair. Read-back confirmed both changes. The initial eight-second capture had maximum frame RMS 0.000016 and no recognized words. A later capture had maximum frame RMS 0.002165 and no recognized words. Neither capture established a successful owner-spoken command. Audio was processed in memory and discarded. Local Whisper completed both attempts. Hardware mute was a confirmed fault, while owner speech, wake accuracy and recognition remain acceptance checks.

The launcher previously preloaded the speech model while leaving capture inactive. The live launcher now sets `ASHER_START_LISTENING=1`, and the existing worker starts listening after the window opens. A real local ASHER launch was observed with an `ui_listening` started audit event. The microphone button remains available to pause/resume. Readiness diagnostics now include Windows default-input mute and volume.

Compound project requests could fall through to the greedy generic app-opening pattern. They now use `app.open_project` with canonical allowed roots, explicit editor identity, cancellation checks and independent project-window observation. Unknown compound requests proceed to planning instead of silently becoming one app launch. Windows junctions resolve before root checks, and Git metadata/environment directories are denied as targets. A real `open this project in Visual Studio Code` request returned **VERIFIED in 0.064 s** against the existing `VOICE AI` editor window. This observation checks the project-named window and executable identity.

The installed standalone Antigravity app opened, but its generic window title did not establish project selection. Its current documented workflow uses New Project, Add Folder, and Create. The command reports a manual project-picker handoff for this installed surface. An inherited `ELECTRON_RUN_AS_NODE=1` was also detected in the developer environment and is removed from editor launch subprocesses. Automatic Antigravity project selection remains **UNVERIFIED**. The desktop inspection helper failed to connect its native pipe on the initial request, retry and reset recovery, so no visual acceptance was credited. [Google project workflow](https://antigravity.google/docs/getting-started)

WhatsApp app opening initially lacked process verification for the installed packaged executable. Registry matching now checks the actual Windows package family. A real open returned **VERIFIED in 1.564 s**. The messaging observer uniquely selected the official native host and rejected same-title WebView/browser candidates. Live sending was enabled in the private `.env` following the owner's request. No actual message was sent because a recipient and body have not been supplied.

The local contact catalogue was empty. Explicit recipient text can now reach the existing exact-chat-header verification on first use. Configured-contact ambiguity handling, recipient checks and message approval remain in the execution path. Natural `send a WhatsApp message to NAME saying TEXT` syntax is supported. A denied private request from shared voice now produces an expiring local review panel with the heard text. Local approval submits that request through the existing owner session, and sending still requires its own exact preview. Cancellation clears the review, while provisional transcripts remain presentation-only.

Gemini support uses Google's documented OpenAI-compatible Chat Completions endpoint through the installed SDK. Provider selection and key lookup include Gemini, and the online launcher checks the selected provider. The local configuration selects `gemini-3.1-flash-lite`. The key remains owner-entered. A real Gemini request is **NOT RUN** because `GEMINI_API_KEY` is empty. Structured plans, omitted private memory, incomplete-response rejection and consent are covered by deterministic tests. [Google transport](https://aistudio.google.com/docs/openai), [free-tier and data-use information](https://aistudio.google.com/docs/pricing#gemini-3.1-flash-lite)

Executed checks include the following commands.

* `powershell -NoProfile -ExecutionPolicy Bypass -File run_tests.ps1` returned **0**, with **735 tests in 156.005 s, OK**, syntax/import checks and offline voice smoke passing. This run preceded the final first-use message parser adjustment.
* `.\.venv\Scripts\python.exe -B -m unittest -q tests.test_live_recovery tests.test_agent_integration tests.test_flagship_workflows tests.test_tools_safety` returned **0**, with **36 tests in 7.669 s, OK**, after that adjustment.
* The next full runner returned **1**, with **736 tests in 256.188 s**, because an existing immersive-mode fixture entered automatic mode and raced the idle-status timer. Its source used `_set_companion_mode(True)` while asserting manual selection persisted. The fixture now explicitly selects `manual=True` and keeps its assertions. This addresses test timing without changing the automatic idle behavior.
* `.\.venv\Scripts\python.exe -B -m unittest -q tests.test_live_recovery tests.test_agent_integration tests.test_flagship_workflows tests.test_tools_safety tests.test_reasoning_routing` returned **0**, with **58 tests in 9.458 s, OK**, after the final spoken project-handoff and literal-message-body fixes.
* `.\.venv\Scripts\python.exe -B -m unittest -q tests.test_companion_mode tests.test_live_recovery` returned **0**, with **26 tests in 4.456 s, OK**, after correcting the manual-mode fixture.
* The next full runner returned **1**, with **737 tests in 188.518 s**, because the timeout fixture asserted total elapsed time below 150 ms and observed 266 ms on this run. The returned result was still a non-retryable timeout. That fixture now holds the handler behind a gate and asserts the registry returns before releasing it, which tests the nonblocking contract directly.
* `.\.venv\Scripts\python.exe -B -m unittest -q tests.test_tools_safety tests.test_live_recovery tests.test_companion_mode` returned **0**, with **30 tests in 3.880 s, OK**, after the fixture correction.
* The final `powershell -NoProfile -ExecutionPolicy Bypass -File run_tests.ps1` returned **0**, with **737 tests in 164.482 s, OK**, syntax/import checks and deterministic offline voice smoke passing. Logs are under `logs/recovery-live/complete-full-*`. This run includes every production change in this repair.

Outstanding owner checks are a spoken command through the live microphone, an owner-entered Gemini credential, a chosen WhatsApp recipient/body followed by preview approval, and Antigravity's project picker. The currently open app began before the final message-parser adjustment and needs one normal restart to load all saved changes.
