# Voice-first personal operator: implementation scope

2026-11-24. Existing checkout `D:\VOICE AI`, branch `feature/p15-personal-operator`, baseline `69493a2a79c79e977b1719acbd47779583dfcb8c`. This describes working-tree changes, not a released binary. See the [handoff](handoffs/VOICE_FIRST_OPERATOR.md) and [acceptance results](../qa/VOICE_FIRST_ACCEPTANCE.md).

The approved priorities are English/Tamil female voice, a conversation ending on sleep/Stop/lock or five minutes of silence, local personal context, reliable everyday tasks and then scoped project delegation. Initiative is limited to requests and approved routines. Selected Gemini context still requires an exact reviewed preview. Training, reinforcement learning and biometrics remain disabled.

## Reuse and integration

| Foundation | Reuse / extension | Remaining boundary |
|---|---|---|
| `CompanionController`, `AgentLoop`, policy, request context | Desktop task-status/continuation reuses the original live request context and approval. New goals revoke old authority. | No new policy engine or blanket autonomous scope. |
| `WorkingMemory`, `MemoryStore`, personal service | Bounded earlier local statements; approved project-scoped task notes; restart readback without replay. | Transient conversation is not silently retained forever. Restoring notes grants no execution permission. |
| Existing voice runtime, pipeline, FasterWhisper | Shared English/Tamil preferences, five-minute idle configuration, narrow command aliases, finality/language gates, bounded quiet-input gain, lock checks. | Real short-turn recognition failed; automatic mixed-language selection is unreliable. |
| Existing local Kokoro, sounddevice, TTSManager | Female English reused; owned cancellable Tamil inference worker, explicit basic fallback/readiness. | Natural Tamil model/setup/quality unverified; no acoustic full-duplex claim. |
| Existing project supervisor/adapters | Trusted local profile loading and explicit scoped delegation through the same typed policy path. | No configured owner project or new live coding submission in this slice. |
| Existing Three.js/Qt view | Retains earlier bounded audio envelope, stable brightness, one animation owner and corrected resize lifecycle. | Public fixture evidence is not a physical voice/GPU soak or owner visual acceptance. |

## Approved implementation sequence and disposition

1. Inspect current contracts, dirty work and installed capabilities: performed; preserved earlier changes.
2. Preserve goal/approval continuity across desktop follow-ups: implemented and regression tested.
3. Enable local multilingual configuration, command normalization and bounded audio preprocessing: implemented; real recognition remains blocked by failed acceptance.
4. Reuse female English and prepare isolated optional Tamil inference: basic fallback works in public synthesis; gated neural path not run.
5. Retain bounded earlier context and explicitly approved task notes across restart: implemented using existing stores; no blind replay.
6. Add explicit trusted project profiles and delegate through the existing supervisor: fixture tested; live owner project configuration required.
7. Evaluate public scenarios/model candidates and retain calm orb behavior: 100 application contract scenarios pass; Qwen3 candidate only 4/5 on a small raw-provider deck, not promoted.
8. Run Windows regressions and physical voice checks; document limitations: automated results and failed owner trials recorded separately. Extended acoustic/performance gates remain open.

## Trusted project configuration

An owner can create `project-profiles.json` in the configured runtime directory. This is local authority configuration, not a model-generated prompt or a preference. No actual profile was created for the owner in this task. Example only, with a disposable **existing** canonical Git repository and the exact current branch:

```json
{
  "version": 1,
  "profiles": [{
    "id": "public_demo",
    "repo": "D:\\DisposableDemo",
    "branch": "feature/demo",
    "allowed_files": ["app.py"],
    "adapter": "codex",
    "allow_cloud": true,
    "wall_seconds": 60,
    "max_retries": 0,
    "test_timeout_seconds": 15
  }]
}
```

This consent is for the named live coding provider, not for uploading personal ASHER history. Only the existing unittest command contract is supported; configuration cannot inject shell commands. Protected paths and independent Git/test review remain enforced. Invalid configuration disables delegation while text operation remains available. Provider capabilities and native confirmation are checked before dispatch. Antigravity unsupported capabilities must remain unsupported/manual handoff; opening its application is not proof of a coding task.

## Privacy and voice boundaries

Owner audio/transcripts were processed locally in memory for the trials; reports contain scalar signal/gate/timing results only. No recordings, owner transcripts or cloud speech calls were retained. No real WhatsApp message, destructive file operation or credential operation was performed. The automatic test deliberately executes no tools, including when the pipeline accepts an incorrect transcript. Confidence alone is not proof of intended-command accuracy.

The optional Tamil setup is owner-run after model terms/access; a hidden token is used for download and not saved. The worker receives a credential-stripped environment, local weights and bounded input/output; inference is not training. Model availability checks are not proof of successful generation, license clearance for redistribution or natural voice quality.

Full acoustic barge-in, long noisy-room trials, owner-approved real sends, automatic development-phase inference and universal app control are not completed by this slice. Reinforcement learning is unnecessary for diagnosing the current capture/language/continuity defects.
