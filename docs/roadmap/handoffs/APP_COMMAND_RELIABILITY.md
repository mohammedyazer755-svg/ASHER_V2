# Chrome, WhatsApp and local Qwen verification

2026-11-24, Asia/Calcutta. Existing `D:\VOICE AI` checkout; branch `feature/p15-personal-operator`; baseline `69493a2a79c79e977b1719acbd47779583dfcb8c`. Extensive existing dirty work was preserved. No reset/merge/push, dependency upgrade, profile wipe, credential change or model switch. Root PRD, current launcher/controller/tool/policy/voice sources and tests were inspected first. README's obsolete claim that this checkout was on `main` was removed.

The owner clarified the current failures as `open whatsapp` and `open chrome`, with correctly displayed speech but an uncertainty/understanding response. Exact historical audio/confidence metadata was not retained, so its acoustic root cause is not claimed established.

## Audit and bounded plan

1. Check installed Ollama/Qwen and the active model without printing credentials; install only if missing.
2. Trace these exact commands through normalizer, deterministic planner, app catalog, shared-local policy and verifier.
3. Reproduce/fix Chrome's process identity and existing-window observation defects.
4. Reuse the existing owner-review panel for rejected **final** simple app-open transcripts, without lowering execution gates.
5. Test denied/partial/stale paths; open the two requested apps through the ordinary policy path and observe their windows independently.
6. Run focused/public replay/full Windows regression; document remaining limits.

## Existing / corrected / incomplete

| Area | Finding and result |
|---|---|
| Installed reasoner | Ollama **0.40.17**, configured **qwen2.5:3b**. Existing tags also include **qwen3:4b**, Qwen2.5-VL and EmbeddingGemma. No missing configured model; no pull/reinstall necessary. An empty initial `/api/ps` meant not loaded. |
| Direct planning/catalog | Both exact commands already resolve to `app.open`, with Chrome Start ID `Chrome` and the packaged WhatsApp ID. They require no model planning. |
| Chrome verification | `_expected_images` lacked the supported non-packaged Start-menu ID `Chrome`. Added its exact `chrome.exe` identity; other process names still fail. |
| Existing app windows | `open_app` only observed new handles. Chrome/WhatsApp can reuse existing windows. It now observes process-matched existing or new windows and labels an existing one as open; the verifier independently rechecks it. This does not certify foreground focus. |
| Uncertain voice recovery | A rejected final simple known app-open transcript can populate the existing `voice.review` panel. No automatic execution; owner approval resubmits canonical text through the existing controller/policy. No voice identity or permission grant. |
| Recognition quality | Earlier live microphone acceptance remains failed. This change does not lower thresholds, execute partials, force foreign-language recognition or claim improved WER. |
| Arbitrary tasks | Not universal. Messaging still needs exact recipient/text, supported live adapter and normal approval. UIA/browser/project work still depends on permitted profiles, roots/domains and supported provider surfaces. |

## Modified paths

- `asher/tools/windows.py`: exact Chrome process mapping; independent observation of reused app windows; truthful existing-window wording. Title-only matches remain insufficient.
- `asher/voice/review.py` (new): bounded canonical app-open proposal selector. No tools, model calls, contacts, permissions or external side effects.
- `asher/voice/pipeline.py`: low-confidence feedback points to review for eligible commands. `may_execute` remains false and all finality/confidence/language gates remain.
- `asher/ui/companion_adapter.py`: existing manual review integration, owner-session/lock/Stop/expiry checks, new-input revocation and no shadowing of real active confirmations.
- `tests/test_app_command_reliability.py` (new): app identity, reused windows under shared-local policy, explicit review-only dispatch, partial/compound/message refusal, stale/expired/Stop and native-confirmation protection.
- `README.md`, `docs/PERSONAL_COMPANION.md`, this handoff: factual branch/use/acceptance instructions.

Neither `.env`, actual owner app catalog, saved memories, permissions nor the cinematic design was changed. Audit helpers/reports are ignored under `logs/app-task-reliability/`.

## Actual commands and proof

| Command / evidence | Actual result |
|---|---|
| Git status/branch/HEAD and source reads | Baseline above, dirty work preserved. No AGENTS.md found. |
| Loopback `/api/version`, `/api/tags`, `/api/ps` | Reachable; version above; configured model and candidate present. |
| App catalog + deterministic inspection | Chrome and WhatsApp resolve correctly; no app launched by this read-only inspection. |
| `.\.venv\Scripts\python.exe -B -m unittest tests.test_app_command_reliability` before fixes | Exit 1; 3 tests / 4 failures (one test had two subcases). Reproduced process mismatch, existing-window unverified outcomes and absent rejected-app review. |
| `python -B -m unittest tests.test_app_command_reliability tests.test_voice_wake_capture tests.test_live_recovery tests.test_flagship_workflows tests.test_verified_operations` | Exit 0; 62 tests, 4.801 s. |
| `python -B -m unittest tests.test_app_command_reliability tests.test_voice_reliability tests.test_bilingual_companion tests.test_ui_adapter tests.test_live_recovery tests.test_flagship_workflows tests.test_verified_operations` | Exit 0; 112 tests, 11.617 s. OS boundaries fake; not microphone acceptance. |
| `python -B logs/app-task-reliability/live_apps.py` (`live-apps.json`, `live-apps.exit.txt`) | **Exit 0, real Windows apps.** Exact combined command `open chrome and open whatsapp`, existing shared-local session/policy, **both `app.open` results VERIFIED / evidence CONFIRMED**, combined VERIFIED, 2.219 s. No screenshots, microphone, chat reading or message sends. Apps left open. Temporary ASHER profile removed normally after the trial. |
| Same live helper, public local Qwen probe | **qwen2.5:3b ready**, local weights verified; successful structured response in 5.258 s, no tool proposals. Only a public directory-explanation prompt, no owner context or cloud reasoning. Not a general intelligence benchmark. |
| `.\.venv\Scripts\python.exe -B scripts/benchmark_personal_reliability.py --mode application --output logs/app-task-reliability/application-100.json` | Exit 0; **100/100** existing application contract scenarios, disposable/dry-run, no real actions or model inference. |
| `git diff --check` | Exit 0; existing CRLF conversion warnings only. |

Final command: `powershell -NoProfile -ExecutionPolicy Bypass -File run_tests.ps1`, evidence `logs/app-task-reliability/full-windows.stdout.txt` / `full-windows.exit.txt`: **exit 0; 931 tests in 260.808 s, OK**, plus syntax/import checks and deterministic offline voice normalization smoke. These software tests do not certify physical recognition or arbitrary app tasks. Existing-window evidence wording was also corrected from “appeared” to “observed”; no new-window claim is made for a reused handle.

## Owner use and limits

Close the old ASHER instance normally before restarting the source checkout with `.\start_asher_live.ps1 -Online` (from `D:\VOICE AI`). Type `open chrome`, then `open whatsapp`; neither should depend on Qwen/Gemini availability. Say the same commands once physical listening is active. If the final transcript is rejected but the review shows the correct app, approve it locally or use Edit Spoken Text. Do not approve text that does not match your intent.

This task did not repeat the failed physical voice trial. The actual app tests used explicit text through the normal shared-local policy, without mocks or substituted authentication. They prove opening and window presence, not speech decoding, clicking arbitrary controls or sending a real message. No additional account/access scope was enabled. New review proposals never include external sends or consequential file operations.

Broader audit observations remain open: some compound commands swallow later clauses into project names, bare app lists/pronouns are incomplete, and coverage checks do not yet catch every missing goal. These were observed in source/public parser probes but were not silently bundled into this focused app-opening fix. A larger model alone cannot supply missing execution/verification contracts. Further work should use exact failing tasks and real postconditions, not claim “everything works.”
