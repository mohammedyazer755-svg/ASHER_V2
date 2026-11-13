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
