# Name, project context and failure-diagnostic corrections

2026-11-24, Asia/Calcutta. Existing checkout `D:\VOICE AI`, branch `feature/p15-personal-operator`, baseline `69493a2a79c79e977b1719acbd47779583dfcb8c`. The working tree was already substantially dirty; unrelated changes, owner data and settings were preserved. No commit/push/merge/reset, dependency change or model reinstall was performed. Root PRD and actual controller, memory, personal-profile, provider, voice and desktop paths were inspected before edits.

## Reproduced problems

The supplied conversation contained repeated recognition rejections, invented/irrelevant identity answers, an ignored self-introduction and a current-project request falling back to “local model unavailable.” Two new deterministic tests reproduced the name/project routing defects before editing: **2 tests, exit 1, both failed** because these requests reached the model planner rather than a local context handler.

Source evidence: `PersonalCompanion.plan` recognized `call me` but not ordinary self-introductions; name/project questions fell through `CompanionController._handle_text` to a model. `CompanionDesktopController._submit_text_request` previously treated any Ollama planner error as `ollama_unavailable`. A schema/validation failure therefore looked like a stopped service.

The exact cause of the owner's historical provider failure was not captured. It must not be retroactively called a connection or schema failure from the transcript alone. Independent current probes found Ollama **0.40.17** reachable, the existing **qwen2.5:3b** installed with verified local weights, and a valid public planner response in **4.912 s**, with zero proposed/executed actions. No restart/reinstallation was needed for that probe.

## Changed behavior and paths

| Path | Correction |
|---|---|
| `asher/personal/dialogue.py` (new) | Narrow local identity/project query recognition; validated English/Tamil self-introductions; compound/instruction-like names are not action plans. |
| `asher/memory/working.py` | Session/project-scoped conversation name, bounded by the existing 128-context budget and cleared/evicted with its conversation. No duplicate DB or permanent store. |
| `asher/personal/service.py` | Acknowledges/retrieves local names and project facts; `remember my name is ...` / `save my name as ...` reuse the existing native-approved profile tool. Guest/speech identities cannot read owner-only profiles. |
| `asher/agent/controller.py` | Local replies before model routing; name/project read queries preserve an existing task approval/context. Self-reported names are local model data only, never authentication. |
| `asher/brain/goals.py` | Source-labelled last requested project target and task outcome, without pretending to observe an IDE or ongoing work. |
| `asher/brain/providers.py` | Distinguishes unavailable service, missing/unverified model and invalid response. Private fallback says the model did not complete the request, rather than always claiming it was unavailable. No cloud fallback for private context. |
| `asher/ui/companion_adapter.py` | “Start Ollama Service” uses the structured service-failure reason, not the mere presence of the word Ollama in an error. |
| `asher/voice/pipeline.py` | Language misidentification feedback now describes uncertainty and offers Edit Spoken Text. Finality/confidence/language execution gates unchanged. **This is not a recognition fix.** |
| `tests/test_personal_dialogue.py` (new), `tests/test_bilingual_companion.py` | Reproductions, correction/clear/eviction/isolation, profile approval/restart/deletion, guest/expiry, existing-approval preservation, local-only context, provider errors and truthful speech feedback. |
| `docs/PERSONAL_COMPANION.md`, this handoff | Updated use instructions and limitations. |

An ordinary self-introduction is transient. It is not silently written to a stable profile. Existing separately opted-in experience capture retains its prior policy. Permanent profile changes still require the original typed tool, exact preview and native approval. Project memory scope, saved workspace records, last requested targets and the application source folder are labelled separately; none is a live foreground-window observation.

## Verification

All commands ran on the owner's Windows host. Unit tests use disposable profiles and fake device authentication; they do not establish a real owner approval or real speech quality. Evidence is ignored under `logs/personal-dialogue/`.

| Command / evidence | Result |
|---|---|
| `python -B -m unittest tests.test_personal_dialogue` before implementation | Exit 1; 2 reproduced failures. |
| Focused earlier subset: `tests.test_personal_dialogue tests.test_reasoning_routing tests.test_conversation_continuity tests.test_ui_adapter tests.test_bilingual_companion` | Exit 0; 73 tests, 25.403 s. |
| `.\.venv\Scripts\python.exe -B -m unittest tests.test_personal_dialogue tests.test_bilingual_companion tests.test_personal_companion tests.test_conversation_continuity tests.test_reviewed_cloud_context tests.test_operator_release_contracts tests.test_ui_adapter tests.test_reasoning_routing tests.test_reliability_upgrade` (`focused.*`) | Exit 0; 136 tests, 39.207 s. Predates the final Tamil-name fixture, which is covered below. |
| `.\.venv\Scripts\python.exe -B -m unittest tests.test_personal_dialogue` (`dialogue-final.*`) | Exit 0; 14 tests, 2.393 s. An intermediate test incorrectly accessed desktop turn `.text` instead of `.message`; corrected. The added Tamil fixture exposed a real question/self-introduction overlap; question recognition now takes precedence and the name is retained. |
| Public local Ollama capability/plan probe (`local-provider-probe.json`) | Exit 0; reachable/model installed/local weights verified, successful schema-valid text response, zero tool proposals/executions, no cloud or owner context. |
| `git diff --check` | Exit 0; CRLF conversion warnings only. |

Final command: `powershell -NoProfile -ExecutionPolicy Bypass -File run_tests.ps1`, evidence `logs/personal-dialogue/full-windows.stdout.txt` / `full-windows.exit.txt`: **exit 0; 922 tests in 177.754 s, OK**. Syntax/import checks and deterministic legacy voice normalization smoke also passed. This run includes all final dialogue, provider-diagnostic and feedback changes. These fixture/software results do not replace physical voice acceptance.

## Owner test and remaining limits

Close the old ASHER instance normally, then run from `D:\VOICE AI`:

```powershell
.\start_asher_live.ps1 -Online
```

First use **typed input**: `my name is Yazer` → `do u know my name` → `No, my name is ...` → `what is my name`. These replies should be local without a model invocation. For persistence, use `remember my name is Yazer`, approve in the existing UI/Windows device prompt, restart, and ask again. No name from the pasted conversation was automatically installed into the actual owner's profile during this development task.

Ask `what project are we working on`. A selected memory scope, last requested target or saved workspace should be labelled. Without those records, ASHER must not invent a project or claim the editor was inspected. Generic model conversation remains dependent on the configured local model when private context is needed. Gemini may receive selected context only via the existing exact reviewed-preview workflow; online mode alone does not grant that permission.

**Real speech recognition remains UNVERIFIED for these changes and previously failed acceptance.** The microphone was not opened again in this task. The new wording avoids blaming the owner for a detected-language error, but does not improve measured WER, wake accuracy or acoustic interruption. No claim of general intelligence, universal app control, model training, reinforcement learning or new speaker authentication is made. The [earlier failed live voice results](../../qa/VOICE_FIRST_ACCEPTANCE.md) remain open.
