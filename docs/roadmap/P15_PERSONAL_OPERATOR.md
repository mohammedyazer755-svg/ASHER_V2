# P15 personal operator

Baseline `57edf37746d869bb63208b42e6efa8f3f5d5150e`, clean worktree on `main` before work. Development branch `feature/p15-personal-operator` uses the existing `D:\VOICE AI` checkout. Historical phase worktrees and owner data are preserved.

## Audit and reuse inventory

| Area | Current evidence | P15 disposition |
|---|---|---|
| Canonical execution and policy | `CompanionController.handle_text`, `AgentLoop`, `ToolRegistry.execute`, `PolicyEngine.evaluate` | Reuse for every document/tool operation. |
| Typed steps and evidence | `types.PlanStep`, `TaskRequest`, `VerificationResult`, registry postcondition verification | Extend with conversation intent and discoverable capability metadata. |
| Durable tasks | `agent/jobs.py` persists dispatch, acknowledgment, checkpoints, actor and contract hashes | Reuse. Add bounded approved document-draft state to the same SQLite lifecycle. |
| File boundaries | `FileTools._resolve`, exclusive writes and read-back verifiers | Reuse canonical roots, reparse protection and no-overwrite behavior. |
| Working conversation | `WorkingMemory` is bounded by session/project and stays local | Reuse. Ordinary idea discussion stays transient. |
| Saved decisions/preferences | `MemoryStore`, project-scoped retrieval, explicit consent, correction/deletion and fixed preference hints | Reuse. Preferences remain data, never authorization. |
| Providers | `HybridPlanner` with deterministic, Ollama, OpenAI, Groq and Gemini routes | Add a conversation-only gate to prevent ideation/planning from dispatching tools. |
| Coding supervision | `ProjectSupervisor`, immutable `ProjectProfile`, `CodexAdapter`, `AntigravityAdapter` | Reuse configured profiles and capability checks. Absent configuration produces a blocked handoff. Historical P08 live evidence does not establish current connectivity. |
| Browser and Windows | Existing typed UIA, Playwright, apps and file tools | Keep their scope, approvals and verifiers. General-purpose computer autonomy remains partial. |
| Cinematic UI and voice | `CompanionDesktopController`, canonical updates and existing stop/approval controls | Expose results through those interfaces. Physical mic, WebGL and live-agent acceptance need separate evidence. |

`PROJECT_PROGRESS.md` contains historical baseline claims, including an empty Git directory and old model/test counts. Current Git/source and this phase's executed checks take precedence. Existing P00–P14 handoffs/reviews are historical evidence for their recorded revisions.

## Implementation plan

1. Record the current audit, branch and integration seams.
2. Add explicit IDEATE, PLAN, EXECUTE, REVIEW, PAUSED and RESUME intent metadata. Suppress action planning during discussion and planning turns.
3. Preserve a bounded session/project idea context, selected options and agreed notes. Resolve follow-ups or ask for a missing project folder.
4. Add a policy-checked document workflow using existing file primitives. Require an exact approved workspace and keep creation exclusive.
5. Persist approved drafts/manifests through a transactional migration. Independently read back files and reconcile matching artifacts after interruption.
6. Generate `PRD.md`, a requirements-derived roadmap, phase prompts and a ledger. Phase count follows the agreed scope.
7. Connect continuation/debrief to saved artifacts, existing jobs and configured coding profiles. Report unavailable delegation with an actionable blocked state.
8. Add focused integration/security/restart tests, run Windows regression checks, inspect the diff and write the acceptance matrix/handoff.

## Concrete integration seams

The controller classifies a turn before action planning. The provider planner receives an explicit conversation-only flag for IDEATE/PLAN. Artifact requests become ordinary `ProposedPlan`/`PlanStep` instances and enter `AgentLoop`. The existing registry enforces the sensitive file policy and strong authentication. Document tools reuse `FileTools` and write an approved bounded draft set. Draft/checkpoint metadata uses `Database.transaction`; it does not execute serialized model code or add a scheduler. Existing Tasks and conversation views receive the canonical execution updates.

## Scope and boundaries

The first slice targets typed idea discussion, PRD creation, phase preparation, artifact reconciliation and debrief. Markdown is the implemented editable format. Ordinary discussion is not automatically saved as long-term memory. Explicit document creation authorizes retention of its bounded, secret-screened source draft and provenance. Existing memory APIs remain the route for stable saved facts.

External delegation requires an existing approved coding profile, canonical repository, allowed files, immutable test command and supported adapter. A generic IDE window or a historical CLI check is insufficient. General browser/desktop tasks keep the existing capability limits. No unattended remote push or new voice biometric behavior is part of this slice.

## Delivered slice

`GoalDialogue` projects explicit document requests into the existing planner/loop. IDEATE and PLAN turns receive no tool schemas; the controller also rejects an action-bearing reply in those modes. Numbered ideas can be selected and a missing folder produces one clarification. The context is bounded to 128 session/project entries and eight notes/options. It is transient until document creation is authorized.

Schema 8 adds `operator_projects` and `operator_artifacts` to the existing database. Approved task drafts retain owner/project identity, source session, request ID, timestamps, content hashes and planned/verified checkpoints. Up to 32 projects per owner, 12 artifacts per stage and bounded draft text are supported. This is task state, not a new conversation archive, training system or policy engine. `operator.forget` removes retained drafts/metadata and preserves disk files. Existing P10 memory review/correction/export/deletion remains available separately.

The Markdown writer creates `PRD.md`, `ROADMAP.md`, variable-count `PHASE_XX.md` prompts and `TASK_LEDGER.md`. Content is a deterministic structured draft from discussion notes; it does not invent a full specification or execute its acceptance criteria. Every artifact is exclusively created, then independently hashed through the existing file implementation. Existing different content is preserved and blocks continuation. Cancellation may leave matching partial work for explicit reconciliation; a partly written file with a different hash needs owner review. A fresh reconciliation request requires fresh policy/strong-auth approval. Approval binds the workspace and saved manifest hash; replacing a saved scope invalidates a pending continuation.

`ToolRegistry.capabilities_for` exposes the existing typed contracts, approval requirement, idempotency and verifier. Registration is explicitly distinguished from runtime readiness. No second capability executor exists. Existing tool ordering is preserved to avoid displacing earlier schemas from the provider context budget.

## Try the typed workflow

Launch the normal application from this checkout using `START_ASHER.cmd` (or `powershell -NoProfile -ExecutionPolicy Bypass -File start_asher_live.ps1`). Use the owner's authenticated text conversation and a disposable subfolder of an existing allowed root:

1. `use project habit-demo` selects a memory/document scope. It does not authorize a filesystem path.
2. `I have an idea for a local habit tracker` then `It should keep daily streaks`. Discuss or select `use the second idea` only if alternatives were offered.
3. `make a plan for it` stays conversational.
4. `Create its PRD in "D:\YOUR-APPROVED-ROOT\habit-demo"`. Review the real preview and complete the existing native approval. The reply reports the exact verified path.
5. `prepare development phases`, approve, then `review my project` for fresh read-back.
6. After interruption/relaunch, select the same project and say `resume project documents`. Matching files are not rewritten; missing approved drafts are created after fresh approval.
7. `continue development` currently reports **BLOCKED**, with the required profile/files/adapter/test-command handoff. No external session is submitted.
8. `forget project draft` requires approval and removes retained task drafts. Disk artifacts remain yours.

Replace the example root with a folder already allowed by ASHER. The default allowed root is the configured runtime directory; `ASHER_ALLOWED_ROOTS` extends it using Windows semicolon-separated paths. Do not allow an entire drive to avoid selecting a specific project folder. Every document tool retains the existing SENSITIVE/strong-auth file policy, including read-only project debrief. Scope approval is not a permanent permission grant. Cloud reasoning still requires the existing configured/approved route; document writing itself uses no cloud API.

## Partial and missing

- General natural-language goal decomposition, rich PRD drafting/quality review and richer pronoun resolution remain partial. These explicit phrase workflows are supported; arbitrary goals are not guaranteed.
- Automatic binding of a document workspace to an immutable `ProjectProfile` and supported live agent is **not implemented**. Existing P07/P08 supervision remains separately usable with its configured profiles. No live Codex/Antigravity success is claimed here.
- Owner edits to tracked files are detected and preserved. Accepting revised drafts, operator-draft export UI, cross-project selection/search and quota scheduling for these new workflows are follow-up work. Existing memory export does not export operator task drafts.
- Intent metadata reaches typed plans/requests/replies; current UI continues to use canonical execution updates. No new intent dashboard, visual redesign or measured microphone/barge-in improvement is included.
- Working idea context is not restored after restart. Explicitly approved artifact drafts are. An expired/revoked owner session must authenticate again.

Executed checks and remaining live gates are recorded in [the handoff](handoffs/P15.md) and [acceptance matrix](../qa/P15_ACCEPTANCE_MATRIX.md). Historical phase claims are not current live acceptance.
