# Personal companion: local memory, reviewed experience and everyday skills

These features extend the current ASHER checkout. They do not train a model, enroll a speaker or grant new Windows permissions.

## Start and configure

Close the old instance normally, then start from `D:\VOICE AI`:

This upgrade adds SQLite schema 9. A private pre-upgrade backup was created while ASHER was closed at `%LOCALAPPDATA%\ASHER-private-backups\pre-personal-schema9-20261123-be692d74` (database/app catalog only). Older binaries can refuse a newer database. For rollback, use `scripts/profile_backup.py restore` into a **new** profile folder and select that profile; never overwrite the active profile. See [release and recovery](RELEASE_AND_RECOVERY.md).

```powershell
.\start_asher_live.ps1 -Online
# Or keep reasoning entirely local:
.\start_asher_live.ps1 -Local
```

The current local selection is `asher_female_bilingual`: English uses Kokoro `af_heart`; Tamil currently uses a **basic, robotic eSpeak fallback**, not the proposed neural Tamil voice. The optional neural Tamil model is access-gated and has not been installed or accepted in a listening test. Tamil failure is reported instead of silently reading Tamil through English SAPI. Set `ASHER_VOICE_PROFILE=asher_female_neural` for the English-only neural profile, or `asher_female` for Windows speech. No cloud speech key is required.

The configured speech languages are `ASHER_SPEECH_LANGUAGES=en,ta`; the conversation idle timeout is `ASHER_VOICE_IDLE_SECONDS=300`. This does not extend an authenticated session or override lock, Stop, permissions or required confirmations. Short mixed-language recognition is **not ready**: the owner-present tests detected microphone signal but did not reliably recognize the three expected commands. See [voice-first acceptance](qa/VOICE_FIRST_ACCEPTANCE.md).

Optional owner-run neural Tamil setup, after accepting the model-access terms yourself:

```powershell
.\.venv\Scripts\python.exe -B scripts/setup_tamil_voice.py --download --install-worker
```

The script asks for a hidden Hugging Face read token locally. Do not paste it in chat. It downloads inference weights and installs a separate inference environment under the existing runtime model folder; it does not train a model or replace app dependencies. Successful setup is not proof of voice quality or latency. This setup was **not run** in the current verification.

Fresh source environments can install the optional speech/screen dependencies and public models with:

```powershell
.\.venv\Scripts\python.exe -B -m pip install -r requirements-personal.txt
.\.venv\Scripts\python.exe -B scripts/setup_personal_models.py --voice --embeddings --vision
```

Ollama must be installed and running locally for its model downloads/inference. The voice installer uses the upstream release's sizes and published SHA256 digests when present, refuses mismatched existing assets and records public asset hashes. Weights live in the private runtime model folder/Ollama cache, not Git. Downloads do not train anything. Existing packaged EXEs need rebuilding before they contain these source changes; this task did not produce a new installer. Keep third-party licenses with redistributed optional speech dependencies and models.

## Personal profile

`my name is Yazer` now acknowledges the name and keeps it in this conversation, without sending it to a model or silently saving a permanent profile. `Do you know my name?`, `do u know my name` and `Do you know who I am?` answer from that statement or the approved local profile. Corrections such as `No, my name is ...` replace the conversation name. Tamil name statements/questions are also recognized in text. A name is never authentication.

To retain the name across restarts, say `remember my name is Yazer` or `call me Yazer`, review the exact local profile change and complete the existing approval yourself. Unsaved names disappear with **new conversation**, session loss or app restart. Saved names can be removed with `delete my profile name` through the same approval path. Context and profiles remain project scoped.

`what project are we working on` answers locally from selected project scope, recorded project targets and saved workspace records. These are labelled by their source; they do not establish the current foreground IDE or prove ongoing work. If no active project is recorded, the authenticated owner sees ASHER's actual application folder separately and is asked for the intended work folder. Neither query requires Ollama/Gemini. See [the dialogue reliability handoff](roadmap/handoffs/PERSONAL_DIALOGUE_RELIABILITY.md).

Open **Memory → Personal profile and learning**. Choose a field, enter its value and select **Review profile change**. Read the exact pending action in Confirmations and complete the existing device-authentication requirement yourself.

Examples:

```text
call me Yazer
I prefer concise answers
set my profile default_project to D:\VOICE AI
show my profile
delete my profile name
```

Supported fields: preferred name, response style, language preference, default-project fact and pronunciation notes. Response style accepts `concise`, `detailed`, `direct`, `warm` or `balanced`. These reuse existing editable memory records with provenance and expiry support. A default-project fact does not authorize access outside allowed roots. Language/pronunciation facts do not install new speech languages or a phoneme dictionary.

Profiles are scoped to the selected project; the page displays that scope. Global facts do not silently cross into another project. Profile data stays local during ordinary reasoning. A verified profile operation means the requested value was saved/read back; it is not independent verification of the fact itself.

## Experience learning and review

Capture is **off by default**. Select **Enable experience capture** or type `experience learning on`, then approve its preview. The collector stores selected local owner-text interactions and controlled tool outcome/grade metadata. It does not collect microphone recordings, private external-message transcripts, raw tool evidence, hidden reasoning or cloud-generated replies.

Examples start as **pending**, never as training labels. They expire after 30 days and the store has row/byte budgets. Expired examples are excluded from retrieval/export and are physically purged on capture or ASHER startup. Turn capture off immediately with `experience learning off`; this does not require a second device approval and cannot enable anything. Existing records remain until expiry or explicit deletion.

In the review panel, copy an experience ID and:

```text
correct learning EXPERIENCE_ID: Your preferred answer here.
approve learning EXPERIENCE_ID
reject learning EXPERIENCE_ID
delete learning EXPERIENCE_ID
remember learning EXPERIENCE_ID as a useful memory key
```

Correction review shows the original question/response and is bound to that source snapshot. A changed source requires a fresh review. Saving a corrected example as memory is a separate explicit action; it can then be edited/deleted through Memory. Deleting an experience does not automatically delete a separately approved memory copy.

Approving an example without supplying a distinct preferred answer does **not** create a DPO pair. Tool observations are reviewable experience but are not automatically turned into tool-policy training data. Explicit profile/preference changes affect current context; they do not update model weights.

Known cloud-derived conversation context pauses capture, including a local follow-up after a cloud answer. Use `new conversation` to clear that transient context before collecting fresh local examples. The panel reports this pause. This prevents a cloud answer from being relabelled as locally generated training data; it does not establish the copyright/provenance of arbitrary text pasted by a user.

## Semantic recall

Enable local semantic memory, then index approved normal-sensitivity memories:

```text
semantic memory on
index my memories
semantic memory off
```

EmbeddingGemma runs on loopback with two CPU threads to reduce GPU contention. Indexing handles up to 100 pending/stale records per request; repeat for the next batch. Already-current vectors are skipped. Memory edits/deletion invalidate vectors. Existing ACLs, project scope and expiry filter records before semantic ranking. Interactive inference is bounded and falls back to keyword recall if embeddings are unavailable; it never falls back to a cloud embedding API. Known simple tool commands skip semantic inference. Disabling semantic recall removes that project's cached vectors.

## Saved routines and local notifications

```text
save routine desk: open Visual Studio Code; what time is it
run routine desk
list my routines
delete routine desk
remind me at 18:30 to take a break
daily briefing at 09:00
list my reminders
delete reminder REMINDER_ID
```

Routines contain one to five allowlisted local steps. Their complete step snapshot is reviewed, tied to a digest and checked again before execution; each step still passes normal policy. Saved routines cannot include arbitrary shell, external messages, deletions, credential actions or silent file writes. They are not an authorization to run while unattended or after uncertain restart.

Notifications are local UI banners. They run no tools and speak no private text. ASHER must be running with its window available and an active unlocked owner session. Due notifications are claimed transactionally, not repeatedly replayed; this is best-effort delivery, not an OS alarm/service. Daily cadence is 24 hours using the chosen local offset, not a general DST-aware scheduling service. A global briefing reads actual recent job statuses, including failures/unverified results; a project scope does not silently aggregate other projects.

## Health and selected-window help

```text
check Asher health
repair local runtime
```

Health distinguishes installed local weights, device listing and configured cloud access from successful generation/playback. Repair only attempts the existing local Ollama startup; it does not reinstall models, change Windows services or modify security settings.

For screen help, use **List windows** in the personal panel, choose the intended non-sensitive window, enter a question and select **Review local screen analysis**. The target is bound to its handle, PID and process creation identity. Device approval precedes capture. Secure/elevated targets, recognized credential-related titles and password controls are rejected. If safety metadata is unavailable, capture is refused.

Only that window is captured into memory. Raw screenshots are not saved and no cloud fallback is allowed. Local Qwen2.5-VL returns text only, with no execution tools; its interpretation remains **unverified**, not factual proof. This is not universal secret detection—ensure a selected window contains no confidential credential text. Do not select `.env`, API-key pages or password windows. There is no continuous screen recording.

## Future training preparation

```text
export learning dataset
```

Review the local destination/digest and approve. Only approved, distinct preferred/rejected conversation pairs are exported, with source IDs and stable exact-prompt train/validation splits. Tool observations, pending/rejected/expired examples and known cloud-derived interactions are excluded. Export files are separate private copies; deleting the original example does not erase exported copies. Keep exports out of Git and cloud uploads.

Evaluate an installed local candidate without running its tool proposals:

```powershell
.\.venv\Scripts\python.exe -B scripts/evaluate_personal_model.py --model qwen2.5:3b --output logs/candidate-evaluation.json
# Optionally use held-out rows from a reviewed local export:
.\.venv\Scripts\python.exe -B scripts/evaluate_personal_model.py --model YOUR_LOCAL_MODEL --dataset PATH_TO_REVIEWED_JSONL --output logs/heldout-evaluation.json
```

These checks measure schema/tool-name matching and optional exact preferred-text matching, not general intelligence or factual quality. Empty held-out sets are refused. The current raw Qwen baseline failed two of five public cases; no model was promoted. Normal known commands still use the existing deterministic handlers first. Actual LoRA/QLoRA/DPO training, adapter activation, continual weight updates and voice biometrics remain **disabled/not implemented**. A later authorized training task needs an independent evaluation deck, hardware budget, data/license review and rollback.

## Acceptance still needing you

Approve your profile/capture choices through the real UI; inspect/correct/delete an example; listen to the voice; test your actual wake phrase and PTT/Stop. The earlier [personal-upgrade handoff](roadmap/handoffs/PERSONAL_COMPANION_UPGRADE.md) predates the owner-present microphone trials. The newer [voice-first handoff](roadmap/handoffs/VOICE_FIRST_OPERATOR.md) records their failures and the remaining physical acceptance gates.

## Current task continuity and coding handoff

For `open chrome` / `open whatsapp`, use direct text commands first. These use the existing app launcher without an LLM call. Chrome's Start-menu process identity and observation of already-open app windows were corrected and both real Windows app opens were verified in the [app reliability handoff](roadmap/handoffs/APP_COMMAND_RELIABILITY.md).

When recognition produces a **final but rejected** simple known app-open transcript, the desktop can now show its canonical command in **Confirmations**. Review it and click Approve only if it is what you intended; execution then follows the normal desktop policy path. Nothing executes merely because a transcript looks like an app command. Partial utterances, messages, compound goals and unsupported names do not get this shortcut. New input, Stop, expiry or lock revoke the pending review; it never replaces an existing tool confirmation. **Edit Spoken Text** remains available.

This is a recovery option, not a measured improvement to ASR accuracy. The later owner-authorized model selection installed and selected **`qwen3.5:4b`**, retaining `qwen2.5:3b` and `qwen3:4b`. It stayed within the observed 6 GiB budget with the multilingual-small ASR model loaded. The small raw-model test tied the older candidate at 5/8, so this is not a proven general-intelligence upgrade. `ollama list` checks installed models; an empty `ollama ps` means none is currently loaded, not that weights are missing. See [the model/profile handoff](roadmap/handoffs/CHROME_PROFILES_AND_LOCAL_MODEL.md).

## Choose an existing Chrome account/profile

These commands refer to **Chrome profiles already configured on this PC**. They do not sign into a new Google account or switch Google website accounts inside a single profile.

```text
open Chrome and let me choose an account
the second one
```

Alternatively, use the exact displayed label: `use Work account`, `open Chrome with the Work profile`, or `open Chrome using Work`. `show Chrome profiles` lists local choices. After opening ordinary Chrome, `which account` also opens the chooser flow. Plain `open Chrome` retains its existing behavior. Names are matched exactly, ignoring case; duplicate names require the listed directory (`Default`, `Profile 1`, etc.). Missing or stale choices never fall back to another account or create a new profile.

The chooser uses the existing local owner workspace. Anonymous shared-microphone requests are offered for local owner review; finish the numbered choice in the owner workspace. Profile labels and lookup metadata are excluded from model schemas and remain local. Existing browser data, credentials and sign-in state are not modified by ASHER; Chrome opens a new blank window using the selected existing directory.

The owner-operated live test opened the chosen profile and the owner confirmed the account visually. Automatic native-avatar verification was unavailable on this host, so the backend correctly remained **DISPATCHED_UNVERIFIED**. A generic Chrome window is not proof of an exact account. Check Chrome's avatar when that status appears.

To use the newly selected model after closing the old ASHER instance:

```powershell
.\start_asher_live.ps1 -Local
# Online mode retains Gemini and its existing privacy/preview rules:
.\start_asher_live.ps1 -Online
```

`what is my current task` and `continue` inspect an existing waiting task without discarding its original approval/request token. A new goal supersedes the previous approval. `save my current task context` previews an explicitly approved project-scoped memory; `restore my task context` restores those local notes after restart **without executing or replaying actions**. Recovered uncertain effects still need reconciliation.

Explicit coding delegation uses `delegate to profile PROFILE_ID: EXACT GOAL`. An owner-maintained `project-profiles.json` in the runtime directory must already define the repository, exact allowed files, branch, provider, cloud consent and budgets. It is excluded from Git and protected from assistant file tools. See [configuration and boundaries](roadmap/VOICE_FIRST_OPERATOR.md). An unconfigured provider/project is blocked. A generic “continue development” cannot invent the next authorized coding task or control an existing IDE conversation.
