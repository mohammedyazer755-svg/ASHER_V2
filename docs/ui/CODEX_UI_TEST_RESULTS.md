# Independent cinematic UI test record

Date: **2026-11-13** (Asia/Calcutta). Target: `D:\VOICE AI-CINEMATIC`, `feature/cinematic-ui-reconstruction`, **`5dade23da6f4f00d5a6a4a40d86daa88980ca285`**. Parent: `850f355fe3657b341e629474f9cb408fd037047e`. Worktree was clean before audit. No production code edits, commit, push, merge, reset, dependency installation or authentication changes were performed.

## Environment

| Item | Observed |
|---|---|
| OS | Windows 11 Home Single Language, 10.0.26300 / build 26300 |
| CPU | Intel Core i7-13650HX, 20 logical processors |
| Physical RAM | 25,480,257,536 bytes |
| GPU | NVIDIA GeForce RTX 4060 Laptop GPU, 8,188 MiB, driver 610.62 |
| Python / Qt | Existing `.venv`, Python 3.12.3, PySide6 6.11.2 |
| Live graphics | WebGL2 succeeded; observed devicePixelRatio 1.25 |
| Other software | VS Code and Antigravity open; performance results are not isolated |
| Live app configuration | Dry-run, separate `logs/ui-audit/runtime`, voice preload off, local-only reasoning; no cloud credential supplied |
| Automated tests | Existing runner sets dry-run, clears provider credentials for the child run, uses offscreen Qt |

The supplied owner reference was viewed in the conversation. No generated replacement was used, and no quantitative pixel similarity was calculated.

## Commands and exit codes

Commands below ran from `D:\VOICE AI-CINEMATIC` unless specified. Local raw logs and audit-only helpers are under ignored `logs/ui-audit/`. Portable selected results/screenshots are in `docs/ui/audit-evidence/`. Launch-command exit 0 is distinguished from an application process exit that was not captured.

| Command / operation | Exit | Actual result |
|---|---|---|
| `git status --short`; `git branch --show-current`; `git rev-parse HEAD`; `git diff --stat` | 0 | Clean initial cinematic worktree, branch/commit above, no uncommitted production diff |
| `git diff HEAD^ HEAD --stat`; `git diff HEAD^ HEAD --name-only`; `git diff HEAD^ HEAD --numstat` | 0 | 11 changed paths, 2,375 insertions/47 deletions; no test/dependency changes |
| `.\run_tests.ps1` (child PowerShell; stdout and stderr captured separately) | **0** | Syntax/import checks; **698 unittest tests in 193.205 s, OK**; deterministic legacy voice smoke passed; `All requested checks completed.` |
| `.\.venv\Scripts\python.exe -B -m compileall -q asher main.py` (inside runner) | 0 | Runner continued through complete success |
| `.\.venv\Scripts\python.exe -B -m unittest discover -s tests -p 'test_*.py' -v` (inside runner) | 0 | 698 tests; these are fixtures/offscreen tests, not real microphone acceptance |
| `.\.venv\Scripts\python.exe -B test_voice_accuracy.py` (inside runner) | 0 | `[PASSED] All offline voice-accuracy tests passed.` |
| `.\.venv\Scripts\python.exe -B -m unittest -v tests.test_web_orb tests.test_companion_mode tests.test_home_companion tests.test_ui_adapter tests.test_ui_consolidation` | **0** | **79 tests in 15.048 s, OK**. Subset of the 698; do not add counts together |
| `.\.venv\Scripts\python.exe -B logs/ui-audit/negative_probes.py` | **0** | Demonstrated defects and native fallback fixture; details below |
| `.\.venv\Scripts\python.exe -B logs/ui-audit/context_probe.py` (hidden `Start-Process -Wait -PassThru`) | **0** | Controlled actual GPU context loss/restoration; reported error selected native fallback |
| `.\.venv\Scripts\python.exe -B logs/ui-audit/component_probe.py` | Launch 0; app exit not captured | Live production orb plus default male/female components; timed shutdown after 240 s |
| `.\.venv\Scripts\python.exe -B logs/ui-audit/render_probe.py` | Launch 0; app exit not captured | Unmodified standby orb, diagnostics and RAF observer; minimized/restored/maximized, then closed through UI |
| `powershell -NoProfile -ExecutionPolicy Bypass -File logs/ui-audit/sample_render.ps1` | **0** | 55 process-family/global-GPU samples; read-only measurements |
| `.\.venv\Scripts\python.exe -B logs/ui-audit/companion_3d_probe.py` | Launch 0; app exit not captured | Test-only `ASHER_CHARACTER_RENDERER=vrm`; both procedural 3D characters ready, VRM asset files absent; timed shutdown |
| `.\.venv\Scripts\python.exe main.py --ui --runtime-dir "D:\VOICE AI-CINEMATIC\logs\ui-audit\runtime"` | Launch 0; app exit not captured | Actual assistant UI opened. Workspace/local-only/session status and emergency stop observed. Closed via Alt+F4 |
| `Invoke-RestMethod -Uri 'http://127.0.0.1:11434/api/tags' -TimeoutSec 3` (caught failure, result-only JSON wrapper) | Wrapper **0**; request failed | `reachable:false`, `error_type:WebException`. No inference, service restart or model download attempted |
| `Get-CimInstance Win32_OperatingSystem/Win32_Processor/Win32_ComputerSystem`; `nvidia-smi --query-gpu=name,driver_version,memory.total,memory.used,utilization.gpu --format=csv,noheader` | 0 | Environment inventory; no settings changed |

Full runner logs: `logs/ui-audit/full-stdout.txt`, `full-stderr.txt`. Focused logs: `focused-stdout.txt`, `focused-stderr.txt`. Renderer/failure logs: `render-*`, `component-*`, `context-*`, `companion-3d-*`. Source searches for guessed/missing filenames produced a few exploratory `rg` exit codes 1/2 before real paths were found; these were not treated as application/test failures. An unavailable `psutil` was detected without installing it; process sampling used native PowerShell instead.

Selected test output:

```text
----------------------------------------------------------------------
Ran 698 tests in 193.205s

OK
[PASSED] All offline voice-accuracy tests passed.
All requested checks completed.
EXIT=0

----------------------------------------------------------------------
Ran 79 tests in 15.048s

OK
EXIT=0
```

## Controlled defect probes

The helpers instantiate production classes or patch dependencies **only inside isolated test processes**. They do not modify source or simulate successful live voice/tool/agent work. Helper exit 0 means the observation completed, not that every observed behavior passed acceptance.

| Probe | Observed | Acceptance |
|---|---|---|
| Failed Win32 metric calls / absent nvidia-smi | RAM 45, CPU 12, GPU 0 returned without unknown/error status | FAIL — invented fallback readings |
| Collector thread identity | `poller.thread() == QApplication.thread()` true | Confirms GUI-thread collector |
| GPU helper delayed 250 ms + 20 ms heartbeat | Max heartbeat gap **255.13 ms** | FAIL — blocking path reproduced; not a claim every ordinary poll takes this long |
| Synthetic unknown HUD payload logging | Credential-like synthetic string appeared verbatim in in-memory log capture | FAIL — raw logging; no actual secret used |
| Manual entry, microphone false | Immediate companion=true/fullscreen=true; after `_refresh_status`, workspace=true/fullscreen=false | FAIL — explicit entry reset |
| F11 method from workspace | Returned false | FAIL against new tooltip/documented entry behavior |
| Pause handler | Called `cancel_current_task` | FAIL — cancellation instead of pause |
| Registered HUD action inventory | emergency_stop, exit_command_center, minimize, pause_task, toggle_fullscreen, toggle_mic, toggle_workspace | Settings/navigation absent; visible extra controls unsupported |
| Explicit low-resource selection | uses_webgl=false, native path available | PASS — fixture, not physical GPU-unavailable trial |
| Default companion diagnostics | STATIC FALLBACK MODE; web ready false; optional male/female VRMs absent | Honest fixture diagnostics; default images confirmed by live capture |

[Machine-readable probe results](audit-evidence/negative-results.json).

Actual WebGL failure injection used `canvas.getContext('webgl2').getExtension('WEBGL_lose_context')` in an isolated production-component window:

| Point | Browser / Python result |
|---|---|
| Before loss (~6 s) | Context healthy, uses_webgl=true |
| During loss (10 s) | Context lost=true, **uses_webgl=true, error empty** — FAIL for host failure reporting |
| After explicit restore (16 s) | Context lost=false, renderer available — PASS for this bounded restoration |
| After synthetic reported renderer error (21 s) | uses_webgl=false, reason displayed through fallback path — PASS |
| Poller after fallback | Still active — FAIL for per-view collection suspension |

The context run emitted one Chromium `SharedImageManager::ProduceSkia ... non-existent mailbox` error during forced loss. Normal rendering did not emit shader compilation errors in captured stderr. Forced shader compilation failure was **NOT RUN**; the above injected bridge error is not a shader compiler test. [Context results](audit-evidence/context-results.jsonl).

## Real Windows UI observations

Input/capture used the documented Windows computer-use APIs, targeting only audit/ASHER windows. Screenshots are unedited window captures; they can include normal window chrome. Component windows are identified explicitly.

| Check | Status | Evidence / qualification |
|---|---|---|
| Actual app startup and normal workspace | PASS | `main.py --ui`, isolated dry-run runtime, local-only privacy badge, mic off |
| Session-unavailable/expired message | PASS | Local verification required/expired message shown; no authentication automated |
| Normal navigation | PASS | Actual conversation/activity views observed after UI settled |
| F11 from workspace | FAIL | Stayed windowed workspace, consistent with source; [capture](audit-evidence/workspace-f11.jpg) |
| Persistent manual command center | FAIL | UI entry did not remain; deterministic production-window fixture confirmed refresh reset |
| Actual emergency stop | PASS, limited | Stopped/microphone stopped and disabled continuation visible in disposable app. No running external task; [capture](audit-evidence/emergency-stop-workspace.jpg) |
| Live orb component | PASS rendering / FAIL factual HUD | Standby/zero audio diagnostic snapshot; task72%, Online agents/models and Listening/Speaking visible |
| Resize/maximize at 125% | PARTIAL | Stable canvas after settling at 1280×760 and 1536×794 CSS pixels. Bottom controls clipped at 1274×730 CSS viewport in tabbed component |
| Minimize/restore | PARTIAL | Animation inactive/document hidden while minimized; restored without observed fatal error. Poller continued |
| Default male/female | PASS fallback / NOT default 3D | Both are images; separate component captures |
| Opt-in male/female 3D | PASS component rendering | Both actual procedural 3D characters loaded; missing optional VRMs did not prevent procedural rendering |
| Fullscreen live voice + ESC return | NOT RUN | Real authenticated microphone/voice session not established; source/fixtures identify entry and exit-contract issues |
| Physical wake/ASR/TTS/barge-in | NOT RUN | Owner participation was requested but not received during the audit |
| End-to-end typed response | NOT RUN | Disposable session required reauthentication/expired; no bypass attempted |

The actual app's session condition is not claimed to be a new cinematic regression. A renderer preview does not remove the need to validate the real controller/task/permission flow.

## Screenshots and provenance

| File | Actual content |
|---|---|
| `audit-evidence/workspace-initial.jpg` | Initial actual workspace capture; JPEG bytes preserved without image editing |
| `audit-evidence/workspace-f11.jpg` | Actual app after F11; normal workspace, expired-session message, local-only privacy |
| `audit-evidence/emergency-stop-workspace.jpg` | Actual app after real emergency-stop click, no active external task |
| `audit-evidence/idle-orb-125pct.jpg` | Live production orb component in a 1274×730 CSS viewport, DPR1.25; bottom clipping |
| `audit-evidence/idle-orb-1280x760.jpg` | Standalone production component; standby state, false operational HUD |
| `audit-evidence/idle-orb-maximized-125pct.jpg` | Settled maximized component at 1536×794 CSS pixels; not a full-screen authenticated voice session |
| `audit-evidence/male-component.jpg` | Default flat image fallback |
| `audit-evidence/female-component.jpg` | Default flat image fallback |
| `audit-evidence/opt-in-procedural-companions.jpg` | Explicit test-only opt-in: two genuine procedural 3D characters |

No independent Listening, Thinking, Speaking or Working screenshots were captured because those real operational states were not reproduced. The decorative HUD labels in idle screenshots are defects, not evidence of those states. No independently verified immersive fullscreen screenshot is claimed. Implementer-provided screenshots under `docs/ui/screenshots/` were reviewed but not substituted for independent live evidence.

## Short performance observation

Read-only process sampling included the probe's process descendants; CPU is normalized by 20 logical processors. Working sets are summed and may double-count shared pages; private bytes are reported separately. The NVIDIA query measures the whole GPU, not this process. Sampling and other desktop applications can affect results.

| Metric | Result |
|---|---|
| First ready observation | By 2.69 s, sampled every 2 s; warm component, not precise cold startup |
| RAF scheduling proxy | 952 intervals, median49.9 ms (~20.04Hz), p95 66.6 ms at elapsed44.719 s |
| Visible median, samples2–20 | CPU7.565% machine /151.3% one logical CPU; working set1,674.2 MiB; private1,632.8 MiB |
| Minimized median, samples35–54 | CPU median rounded0%; working set1,490.4 MiB; private1,453.9 MiB |
| Global GPU range across55 samples | 13–66%; no process attribution or ASHER VRAM claim |
| Memory growth | Selected visible private range1,581.5–1,683.1 MiB during warmup; lower/flat minimized. No leak conclusion |
| Mode transition latency | Only offscreen fixture call13.41 ms; real display transition NOT MEASURED |

The RAF observer is independent instrumentation; it does not measure GPU execution time or guarantee the scene rendered every callback. Renderer snapshot state remained standby. No 60FPS claim is supported. [Portable performance summary](audit-evidence/performance-summary.json).

**NOT RUN:** clean cold startup benchmark; adaptive quality comparisons; native fallback performance benchmark; per-process GPU/VRAM attribution; simultaneous Qwen/ASR/TTS contention; actual speech latency; 8-hour soak; multiple monitors; full 100–200% DPI matrix. These are missing acceptance evidence, not fabricated passes.

## Existing functionality coverage

| Feature | Automated regression evidence | New live acceptance in this audit |
|---|---|---|
| Text/controller conversation, memory | PASS in full suite | End-to-end typed response/memory UI NOT RUN |
| Wake, capture, ASR, TTS, interruption | PASS fixture/offline tests in full suite | Physical device behavior NOT RUN |
| Local/cloud provider routing | PASS provider/privacy fixtures | Cloud inference NOT RUN; local API unavailable, no inference run |
| Windows/file/browser typed tools | PASS tool/policy/security fixtures | Real external effects NOT RUN; no personal files touched |
| Task/job creation, persistence, cancellation | PASS deterministic full-suite coverage | Active external job pause/cancel/fullscreen preservation NOT RUN |
| Project/Codex/Antigravity supervision | PASS existing adapter/mock coverage | No new live coding-agent task or quota/session smoke |
| Permissions, denial, stale events, emergency stop | PASS existing fixtures | Actual emergency stop in idle app PASS; no owner approval/authentication automated |
| WebGL/native fallback | PASS focused fixtures and live reported-error component probe | Physical unsupported-GPU startup and shader compiler failure NOT RUN |
| Male/female | PASS existing tests and separate live components | Real TTS animation, prolonged switching/resource soak NOT RUN |

Speaker authentication is deferred, not a failure.

## Owner/manual verification after a separate correction task

Use a disposable runtime/demo project and normal documented launch procedure; leave the original profile and personal files untouched. The owner completes any Windows verification prompt themselves.

1. Start in offline mode with Ollama stopped and no cloud configuration. Check explicit unavailable/disabled badges, zero-task/agent state and no invented progress. Then start the configured local provider and verify its actual name/readiness and one public typed response.
2. Enter command center with microphone off, wait several refresh periods, press ESC, repeat with F11. Check task/session identity survives. Repeat while a harmless durable fixture job is paused and while an owner confirmation is pending.
3. With the owner present, exercise public phrases through wake/PTT → final transcript → reply → actual TTS. Record real Listening/Thinking/Speaking/Working, then pause/error. Interrupt speech repeatedly and confirm playback and visual state stop. Do not execute tools on partial transcripts.
4. Verify Pause is resumable; Cancel cancels; Emergency stop remains reachable with keyboard and pointer in every mode and size. Run only safe dry-run/demo actions through existing policy. Never automate authentication or weaken approvals to complete a test.
5. Test 1280×720,1920×1080,2560×1440 and 100/125/150/200% scale on available displays. Check long text, confirmations, keyboard focus, screen reader labels, reduced motion and stop visibility. Compare actual immersive screenshots to the supplied reference, recording deviations.
6. Test disconnected mic, unavailable local/cloud backend, agent disconnected, missing optional avatar asset and reported WebGL failures in controlled fixtures. Confirm honest messages and text/native fallback. Inject context/shader failure only in a disposable component process.
7. Measure startup, actual scene/GPU timings, heartbeat, audio latency, process memory/VRAM with representative AI workloads. Compare quality modes. Minimize/restore and repeat mode switching; run an 8-hour soak if feasible. Report environment and unrun gates explicitly.

These steps remain future acceptance work; this checklist is not an execution claim. See [the audit](CODEX_UI_AUDIT.md) and [the correction list](CODEX_UI_FIX_LIST.md) for the FAIL verdict and scoped recommendations.

## Final repository check

`git status --short`, `git diff --stat`, `git diff --check` and `git rev-parse HEAD` were repeated after report creation (exit 0). HEAD stayed `5dade23da6f4f00d5a6a4a40d86daa88980ca285`; tracked production diff remained empty. The only new untracked paths in the cinematic worktree were these three reports and `docs/ui/audit-evidence/`. Audit helpers/runtime/logs remain ignored under `logs/ui-audit/`. Relative report links resolved and JSON summaries parsed successfully. The original `D:\VOICE AI` dirty-path/branch/commit snapshot was unchanged. All audit ASHER/component windows were closed; other owner applications were left open.
