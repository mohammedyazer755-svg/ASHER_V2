# Everyday workflow continuations

Date: 2026-11-23 (Asia/Calcutta). Checkout `D:\VOICE AI`; branch `feature/p15-personal-operator`; baseline HEAD `69493a2a79c79e977b1719acbd47779583dfcb8c`. Results below refer to the current working tree, not to HEAD alone.

## Scope and reused interfaces

The owner authorized the recommended three-workflow slice: conversation continuity, opening the requested project in an editor, and preparing a WhatsApp message for explicit approval. The checkout already had extensive continuity, routing, voice, UI-adapter, privacy and preference changes. Those changes, `apps.json`, the independent continuity review, memory databases and credentials were preserved. No reset, merge, commit, push, dependency upgrade, UI redesign or training occurred.

| Existing / reuse | Extend here | Still missing / unverified |
|---|---|---|
| `GoalDialogue` session/project context, inspection continuation, numbered contact selection | Missing message/recipient slots, editable pending message, editor/project continuation | Arbitrary natural-language goals remain model/capability dependent |
| `DeterministicPlanner`, strict provider-neutral plans, typed registry | Shared editor-project parser, incomplete-message parsing | No arbitrary shell or consumer IDE chat control |
| `AgentLoop`, one-shot exact confirmations, central policy, durable job/evidence journal | Revoke a superseded message approval; project checks remain on same tool path | No permission expansion, blind send replay or independent policy engine |
| `WindowsAppTools.open_project` and independent process/window verifier | Approved-root child names, ambiguity rejection, observation-only follow-up | This Antigravity build still needs its project picker; title evidence is not an editor API proof of an absolute workspace path |
| Local working memory, saved memories/preferences, explicit Gemini preview | Preserve the existing boundaries; verify actual local multi-turn correction | No automatic sharing, model training or blanket personality-learning claim |
| Existing microphone/wake/PTT/barge-in interfaces | Read-only actual device inventory, regression tests | Real speech/room/device tests require owner presence |

Plan followed: inspect Git/PRD/source and handoffs; reproduce conversations; extend existing dialogue/plans; preserve exact-message policy; harden project observation; run negative/focused checks; perform disposable Windows/local-model checks; run full Windows suite and document remaining gates.

## Confirmed failures and fixes

- **Missing WhatsApp body could become the wrong body.** `Send a WhatsApp message to Sarah` was interpreted as a complete send with literal text `a WhatsApp message`. The existing approval gate still prevented immediate transmission. It now asks for the message and preserves Sarah for the next turn.
- **Missing or unknown recipients lost a supplied body.** A message such as `Send a WhatsApp message saying Bring tea, and biscuits!` now retains the exact body while asking for a recipient. Unknown contacts also retain it for a full-name answer. Literal punctuation and leading `Please` survive slot filling.
- **Corrections did not replace an active send preview.** `Actually, change the message to ...` and `Actually, send it to Sam Lee` now revoke the old pending confirmation through `AgentLoop.reject`. The revised recipient/body needs a fresh preview. The old ID cannot send anything; voice-only approval remains denied. After any actual send attempt, including uncertain failure, the continuation does not blindly replay the send.
- **Opening an editor lost the project part of a later request.** `Open Antigravity` then `Now open the Voice AI project` now selects `app.open_project`, not an app named Voice AI. An unnamed project asks one folder question before launching. `Open it in Antigravity` can refer to the previously inspected folder. An invalid name can be corrected with an allowed absolute path.
- **Rechecking an unverified project could require another launch.** `Check the project`, `Is the project open` and `Continue opening the project` now perform an observation-only call. No matching project produces an explicit failure/pending manual action, with no new process. Multiple matching windows and ambiguous same-name folders are rejected. `.git`/`.venv` exclusions are case-insensitive, and canonical allowed-root checks remain enforced.

All continuation data is bounded by the existing 128-context session/project store. Cancel/stop/pause clears unapproved continuations; new conversation clears its scope. A new session cannot fill another session's message. This is transient dialogue state, not a second task ledger or permission grant. Actual execution/results remain canonical in the existing registry, loop and durable journal. Restart still requires normal reconciliation; private drafts are not automatically recovered and sent.

The changed production paths for this slice are `asher/agent/controller.py`, `asher/brain/{deterministic,goals,plans}.py`, and `asher/tools/windows.py`. `tests/test_everyday_workflow_continuations.py` and this handoff are new. All except Windows tools were already dirty before this slice; their total Git diff includes earlier authorized work.

## Verification evidence

Existing Windows Python 3.12 environment. Unit tests disable dotenv/shared voice and use offscreen Qt; native UI, messaging and authentication fixtures are explicitly synthetic. Evidence/helpers are ignored under `logs/everyday-workflows/`.

| Command | Actual result |
|---|---|
| `.\.venv\Scripts\python.exe -B -m unittest -v tests.test_everyday_workflow_continuations` before changes | Exit 1, **6 tests / 6 failures**, reproducing the original conversations. `before.txt`, `before.exit.txt`. |
| Same six-test slice after first implementation | Exit 1, 3 project failures: named children under approved roots were not resolved. Fixed with bounded child-name resolution and ambiguity rejection. `slice.txt`. |
| Related seven-module run | First: exit 1, **94 tests**, one current-project alias compatibility error and one recipient-wording assertion; both corrected. Second: **exit 0, 94 tests, 24.341 s, OK**. `focused-first.*`, `focused-second.*`. |
| Expanded ten-module focused run | Initial: exit 1, **145 tests**, one incorrect new fixture expectation that all WhatsApp approvals require Windows Hello. Existing external-message policy accepts exact non-voice UI approval; sensitive actions still require device proof. Fixture corrected without changing policy. `focused-final.*`. |
| `.\.venv\Scripts\python.exe -B -m unittest -v tests.test_everyday_workflow_continuations` expanded | **Exit 0, 17 tests, 4.457 s, OK**. `workflows-expanded.*`. |
| Final focused command below | **Exit 0, 145 tests, 30.592 s, OK**. `focused-confirmed.*`. |
| `powershell -NoProfile -ExecutionPolicy Bypass -File run_tests.ps1` | **Exit 0; 844 tests, 182.360 s, OK**. Syntax/import compilation and deterministic offline voice smoke passed. `full.stdout.txt`, `full.stderr.txt`, `full.exit.txt`. Existing WebEngine profile-release warnings remain; no rendering soak or leak-free claim. |
| `.\.venv\Scripts\python.exe -B logs/everyday-workflows/live_editor_smoke.py` | **Exit 0**. Actual VS Code project launch and independent follow-up both VERIFIED; **one launch total**, observed HWND `460390`, PID `23056`. No model, microphone or messaging calls. `live-editor.json`, `live-editor.{stdout,stderr,exit}.txt`. |
| `ollama --version`; `ollama list` | Installed 0.40.17 initially reported no running service. Started that existing executable with `serve`, bound explicitly to `127.0.0.1:11434`, with hidden helper window. Then **`ollama list` exit 0**, existing `qwen2.5:3b`, ID `357c53fb659c`; no model downloaded or changed. |
| `.\.venv\Scripts\python.exe -B logs/everyday-workflows/live_local_conversation.py` | **Exit 0**. Actual local `qwen2.5:3b` remembered synthetic SproutDesk, accepted correction to FernDesk, then recalled FernDesk in four controller turns. Every reply was Ollama/local with zero tool updates; cloud disabled. `live-local-conversation.json`, corresponding stdout/stderr/exit files. This does not establish arbitrary model quality or cross-restart raw-chat retention. |
| `.\.venv\Scripts\python.exe -B voice_diagnostics.py --json --runtime-dir logs/everyday-workflows/readiness-profile` | **Exit 0**, no microphone stream. Current default: Realtek Microphone Array, 44.1 kHz, reports PCM16 mono 16 kHz supported; unmuted 70%. Realtek output listed, not playback-tested; ASR `small.en`, weights NOT_CHECKED. `voice-readiness.json`, `voice-readiness.exit.txt`. No device configuration changed. |
| `git diff --check` | Exit 0; existing CRLF conversion warnings only. |

Final focused command:

```powershell
.\.venv\Scripts\python.exe -B -m unittest -v tests.test_everyday_workflow_continuations tests.test_operator_reliability_audit tests.test_conversation_continuity tests.test_live_recovery tests.test_agent_integration tests.test_tools_safety tests.test_reasoning_routing tests.test_reviewed_cloud_context tests.test_personal_operator tests.test_flagship_workflows
```

One combined shell command containing a local HTTP readiness probe plus the focused runner was rejected by automatic execution review before it ran; no exit code exists for that command. The safer installed `ollama list` diagnostic and separate focused runner completed successfully. No approval bypass or credential operation was used.

## Live acceptance and limitations

| Workflow | Evidence / status |
|---|---|
| Multi-turn name recall and correction | **PASS for the four actual local typed turns above**, plus deterministic scoped/context/privacy regression tests. Real voice and arbitrary follow-ups remain UNVERIFIED. |
| Open correct project in an editor | **PASS for the disposable VS Code window observation**. Existing installed CLI help confirmed path arguments and `--new-window` support (VS Code 1.147.0). The tool resolves an allowed canonical path and verifies editor executable + unique exact project-name title. It does not inspect an editor's full absolute workspace identity through a structured API; duplicate/ambiguous titles remain fail-closed. |
| Antigravity project loading | **PARTIAL / owner handoff**. Installed executable exists, but this build lacks the expected VS Code-style `resources/app/product.json` and has no documented editor CLI in its installed `resources/bin` (language server only). Existing project-picker handoff is preserved; automatic app opening is not project-selection proof. No Antigravity IDE chat, private database or hidden token was accessed. |
| WhatsApp prepare/correct/approve | **PASS in fixtures**, including missing slots, changed target, stale approval, no send before review, wrong-chat refusal and one-time approved send through a recording adapter. **Actual WhatsApp recipient UI and transmission NOT RUN**; no real recipient/message was supplied or sent. |
| Microphone / wake / ASR / female voice / barge-in | **NOT RUN physically in this slice**. A presence question was sent; absence of an answer was not treated as microphone consent. Read-only device readiness is not speech recognition proof. Previous female-voice configuration remains untouched. Speaker authentication stays deferred. |
| Privacy and other regression coverage | Existing explicit Gemini context preview and default local history/memory policy retained; no real private-context upload occurred. No permissions or live-send switches were loosened. Full suite result above is the automated gate, not a universal live certification. |

## Try it after restarting ASHER

```powershell
cd 'D:\VOICE AI'
.\start_asher_live.ps1 -Online
# Or: .\start_asher_live.ps1 -Local
```

The existing local Ollama service is running now. It must remain alive for private contextual reasoning; this slice did not install a new Windows service or change startup settings. A provider outage must still be reported honestly rather than exporting history automatically.

In the owner text workspace:

1. `Open Visual Studio Code` → `Now open the Voice AI project` → `Check the project`.
2. `Open Antigravity and open the project` → give the allowed folder. If its project picker is required, select that folder yourself and ask `Check the project`. An unobserved selection remains pending, never reported complete.
3. `Send a WhatsApp message to FULL CONTACT NAME` → enter the exact message → inspect the pending preview. Try `Actually, change the message to ...` or `Actually, send it to FULL OTHER CONTACT NAME`. Verify the old preview disappears. **Reject** disposable trials; approve only a real message you intend to send. Existing contacts, live-send opt-in and UI observation support are still required.
4. For an owner-present voice check: confirm the intended microphone in Settings, say `Hey Asher, what time is it?`, inspect the final transcript and actual spoken reply, then interrupt with PTT/Stop. Test quiet speech and a noisy room separately. Never treat a device being listed as proof that it heard you.

The live editor probe left one disposable **ASHER Workflow Smoke** VS Code window open at `logs/everyday-workflows/editor-smoke-e9fa0cee/ASHER Workflow Smoke`; it contains only a public test README and can be closed normally. No owner window or personal file was closed or deleted.
