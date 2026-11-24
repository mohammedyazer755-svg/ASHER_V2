# Female voice and reviewed Gemini context

Worktree: `D:\VOICE AI`; branch `feature/p15-personal-operator`; baseline HEAD `69493a2a79c79e977b1719acbd47779583dfcb8c`. The checkout already contained substantial uncommitted continuity/reliability work. That work, owner data and the cinematic design were preserved. No commit, push, reset, training or speaker recognition was performed for this change.

## Implemented scope

The existing provider personality now requests calm, warm, concise responses, useful next actions, restrained humour when welcome and adaptation to explicit corrections. It still forbids invented memories, capabilities and success claims. This changes instructions, not the underlying model weights, and does not establish that ASHER understands every habit or can perform every task.

The ignored local `.env` now selects `ASHER_VOICE_PROFILE=asher_female`. The installed Windows voice selected by ASHER is Microsoft Zira Desktop (`TTS_MS_EN-US_ZIRA_11.0`). Female online profiles now fall back to the existing local female profile rather than the male profile. Restart the application to load this configuration. No credential was copied into this document or into source control.

The owner explicitly authorized selected personal context to Gemini **after reviewing and approving a preview**. The new one-reply path extends the existing controller, typed registry, confirmation store, job journal, cancellation and sensitive-action policy. It does not enable automatic history sharing.

## Use it

Start in the existing checkout:

```powershell
cd 'D:\VOICE AI'
.\start_asher_live.ps1 -Online
```

Gemini must already be configured and online reasoning enabled. In the authenticated owner text workspace, enter one of these:

```text
preview cloud reply: Help me think through my current idea.
preview cloud reply with memories: Suggest a plan based on my saved project decisions.
preview cloud reply with both: Help me decide the next step for this project.
```

The default selection is chat. `with chat` selects up to four recent turns from the current session/project; `with memories` selects up to three relevant normal-sensitivity approved memories and existing opted-in style hints; `with both` selects both. Content is redacted and bounded before the preview is made. Older turns and unrelated projects are excluded. This does not automatically retrieve the entire conversation archive or all saved memories.

Open **Confirmations** and inspect `outbound_request` in the full preview. This shows the exact question/context text supplied as the provider's user request; the existing generic ASHER system instructions and empty tool schema also accompany it. If the selection is inappropriate, reject it and create a new preview. Approval is for this snapshot and one answer only. The existing sensitive-action policy requires local approval and Windows device authentication; a spoken approval or checkbox boolean is insufficient. Do not enter credentials into ASHER chat.

On approval Gemini generates a conversational answer, with no executable tools. The answer is explicitly not independently fact-checked. It can be spoken by local SAPI; this path never automatically forwards it to another cloud speech provider. If an online voice profile is selected, this reviewed reply remains text-only.

For existing local preference feedback, use `preference learning on`, have a normal conversation, then say `Keep your answers shorter`, `Explain more` or `Be more direct`. These existing controls save explicit feedback locally; they do not train Qwen, silently record every conversation or grant tool permissions. To share those style hints with Gemini, request a memories/both preview and approve the resulting text.

## Privacy and failure boundaries

- Ordinary personal follow-ups and saved context remain local unless this explicit preview flow is used. An ordinary standalone online question can still send the text of that question under the existing online-mode policy.
- Preview snapshots are bounded, in RAM only, and expire with the existing 90-second confirmation lifetime. The durable job stores contract/status and evidence identifiers rather than the private prompt body. The tool arguments contain only an opaque draft ID.
- The internal consent tool is hidden from model tool schemas. The model cannot grant itself approval or use this answer path to execute returned actions.
- Approval is bound to the exact preview, actor, session and project. Rejection, stop and new-conversation controls clear drafts. Restart cannot recover a private snapshot for automatic submission.
- Changed/deleted selected memories, revoked memory/preferences, provider/model changes, offline mode, expired sessions and locked desktop cause fresh validation or refusal. A new preview is required after relevant changes.
- A draft is consumed before dispatch. Transport failure cannot blindly replay it; a new owner preview/approval is required. An already dispatched network request cannot be recalled by Stop.
- No files are automatically opened for this selection. Conversation snippets can contain personal information or prior file summaries: review all displayed text before approving. Cloud processing necessarily transfers the approved text off this PC; this feature does not guarantee provider-side retention or training policy.

## Modified paths in this slice

`asher/brain/personality.py`; `asher/voice/tts.py`; `asher/agent/context_sharing.py` (new); additive edits to already-dirty `asher/agent/controller.py`, `asher/tools/registry.py`, `asher/ui/companion_adapter.py`; `tests/test_reviewed_cloud_context.py` (new); `tests/test_tts.py`; this handoff. The private `.env` voice setting remains ignored.

## Verification

Logs/helpers are under ignored `logs/companion-style/`. Tests use synthetic text, fake Gemini and fixture device authentication, never real Windows Hello proof or personal uploads.

| Command | Observed result |
|---|---|
| `.\.venv\Scripts\python.exe -B -m unittest -v tests.test_reviewed_cloud_context tests.test_tts tests.test_release tests.test_preferences tests.test_reasoning_routing tests.test_reasoning_mode_commands tests.test_conversation_continuity tests.test_ui_adapter` | Final: **exit 0, 105 tests, 20.194 s, OK**. Logs `focused-final.*`. Initial run: 103 tests, exit 1, one rejection-cleanup failure and one project-change fixture error; corrected and rerun. |
| `.\.venv\Scripts\python.exe -B logs/companion-style/voice_check.py` | Final: **exit 0**, selected `asher_female` / Zira; actual local `SapiSpeechProvider.speak` returned in **5.25 s** for a public test sentence. Initial helper exit 1 due to its import path; helper corrected. This is API completion, not owner-confirmed audibility or conversational latency. Logs `voice-final.*`. |
| `powershell -NoProfile -ExecutionPolicy Bypass -File run_tests.ps1` | **Exit 0; 827 tests, 181.877 s, OK**; syntax/import checks and deterministic offline voice smoke passed. Logs `full.stdout.txt`, `full.stderr.txt`, `full.exit.txt`. Existing WebEngine profile-release warnings remain; this is not proof of leak-free rendering or real voice acceptance. |
| `git diff --check` | Exit 0; existing CRLF conversion warnings, no whitespace errors. |

Focused checks exercise exact preview/send equality, the real offscreen Qt confirmation widget, no upload before approval, rejection cleanup, native-proof requirement with a fake verifier, wrong actor/speech denial, expiry/tampering, provider/project changes, changed/deleted memories, bounded project isolation, dry-run, failed transport and replay refusal, restart/emergency stop, local default privacy, and avoiding a second cloud TTS upload.

## Remaining owner checks

Real owner-approved personal Gemini request, actual Windows Hello interaction for this new flow, listening quality, wake/barge-in, female voice audibility/naturalness and end-to-end spoken interaction are **NOT RUN / UNVERIFIED** for this slice. No private context was sent live for testing. After restarting, listen to a normal short reply, then test with a harmless preview whose entire contents you are comfortable sending. Review and approve it yourself; verify that the answer arrives and the one-shot confirmation cannot be reused. Reject a second preview and verify that no answer is requested.

This is a tested personalization/consent foundation, not a claim of universal autonomy or model training. Broader natural-language consent controls, richer editable personality profiles and owner voice-quality acceptance remain separate work.
