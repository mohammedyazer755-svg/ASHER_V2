# P02 owner voice trials — not yet run

The software regression gate is green; the real speech gate is **OPEN**. Run the following on
the owner's Windows machine. Do not substitute fixture timings or event counts for real speech metrics.
Use non-private test phrases. No recording is retained by the runtime by default; transcription uses
a temporary WAV that is deleted when its worker finishes. Do not enable diagnostic audio recording
unless you explicitly choose to keep consented test clips outside Git.

Worktree: `D:\VOICE AI-P02`. English; wake phrase `Hey Asher`. Existing speaker/session policy applies:
without a valid existing enrollment, voice receives guest access. These tests do not enroll a speaker
or grant owner permissions. Use public clock/conversation requests; expected policy denials are not ASR errors.

## Readiness without recording

```powershell
Set-Location -LiteralPath 'D:\VOICE AI-P02'
.\.venv\Scripts\python.exe -B voice_diagnostics.py --json --runtime-dir 'D:\VOICE AI-P02\logs\p02\owner-profile'
```

This lists selected microphone/speaker and checks input format capability. It does not capture audio,
play a speaker test, load Whisper weights, authenticate anyone, or measure wake/ASR accuracy.
The actual inventory on 2026-11-05 listed the Realtek microphone/speakers, accepted 16 kHz mono PCM16,
and showed no enrollment in the isolated profile. Whisper weights were **NOT CHECKED**.

Keep ASHER local and in dry run during these trials. Stop any other ASHER voice instance first.
The diagnostic `--test` path forces dry-run action mode and uses the normal authentication/controller.
It can load/download the configured Whisper weights if they are absent; model startup is separate
from warmed-turn latency. Do not change biometric thresholds or enable shared access to make a trial pass.

## Twenty spoken turns: ten quiet, ten noisy

Run each block to a new report path. Reports are never overwritten. Each test is bounded to ten minutes;
Ctrl+C also stops it. Terminal diagnostic events print kinds and request IDs, not speech/reply text.

```powershell
.\.venv\Scripts\python.exe -B voice_diagnostics.py --test --environment quiet --max-seconds 600 --runtime-dir 'D:\VOICE AI-P02\logs\p02\owner-profile' --timing-report 'D:\VOICE AI-P02\logs\p02\quiet-01.json'
.\.venv\Scripts\python.exe -B voice_diagnostics.py --test --environment noisy --max-seconds 600 --runtime-dir 'D:\VOICE AI-P02\logs\p02\owner-profile' --timing-report 'D:\VOICE AI-P02\logs\p02\noisy-01.json'
```

For each block, say `Hey Asher`, wait for activation/any acknowledgement to finish, then make ten
short complete requests. Example public requests: `what time is it`, `explain binary search briefly`,
`what is two plus two`, `explain what a microphone does`. Include repeats and natural pauses.
Use safe background fan/room noise, with the same microphone distance. Record the actual conditions,
device, volume level and distance manually; do not assume all noise settings are equivalent.

For each turn, note: reference phrase, final recognized phrase in the UI when using the desktop,
expected vs observed behavior, confidence clarification/denial, and whether mic/TTS returned to a usable state.
Do not enter new speech while ASHER is talking except in the interruption block below.
The command executes only after VAD silence or explicit PTT release and a final decoder result.
Hitting the 15-second capture limit is a rejected unfinished utterance, not a finalized command.

Inspect each JSON report's `timings`:

- `capture`: capture interval, including wait for speech. It is not pure endpoint latency.
- `transcription`: final local/explicitly configured fallback pipeline duration.
- `controller`: intent, policy and reply work through the existing controller.
- `finalized_to_reply`: post-capture finalization to reply availability; excludes the speaking duration.
- `tts_submit`: queue submission cost, not first audible speech.
- `tts_completion`: submission through provider completion, including queue/playback; cancelled samples are separate.

Each stage reports count, last, p50 and p95 over up to 100 completed samples. Percentiles use nearest
rank, `ceil(p*n)`, on sorted durations. Failed/cancelled operations remain in `stages`, but do not enter
completed-sample percentiles. Startup stages are separate. Verify counts against your trial sheet;
an empty/missing stage is **NOT MEASURED**, not zero latency. Never label these as microphone-to-action
or audible-onset latency. Stage events contain only fixed stage/outcome names, monotonic timestamps,
durations and request IDs; no audio, transcript, contact names or replies.

## Ten explicit interruptions

Launch the desktop with the same profile in default dry run:

```powershell
.\run_asher.ps1 -Mode ui -RuntimeDir 'D:\VOICE AI-P02\logs\p02\owner-profile'
```

1. Start hands-free listening, then request a long public explanation so TTS is active.
2. Use the existing Push-to-Talk/Stop control to interrupt. Repeat five times in quiet conditions
   and five times with the same safe background noise as above. Include early/middle/late speech stops.
3. For PTT, hold the control through the echo tail; wait for `ptt_ready`/fresh listening before speaking,
   then release after the full command. Check the previous ASHER speech never becomes a user command.
4. Cancel halfway through PTT twice. No captured fragment may execute after cancel or on the next press.
5. Separately test Emergency stop during TTS and confirm subsequent tool work is denied until explicit reset.

Record the user-control timestamp and the **audible** stop timestamp using an owner-controlled stopwatch
or an explicitly consented local recording. Runtime `interruption` is control-call duration only;
it is not proof of audible stop. GUI coordination may stop playback before the runtime PTT method, so
do not use its counter as the authoritative number of interruption trials.
Record p50/p95 audible stop for the ten labeled interruptions; retain outliers and failures.

PTT/keyboard/Stop interruption is supported in this slice. **Hands-free acoustic barge-in during TTS
is not implemented or qualified**: ingestion is intentionally suppressed until playback and a 400 ms
echo tail have ended. There is no acoustic echo-cancellation reference in the current SAPI interface.
Do not disable that guard or treat ASHER's own spoken wake phrase as owner intent.

## Sleep/disconnect and fallback

- While idle, suspend/resume the laptop manually, then try a fresh turn. If a USB mic is available,
  unplug/reconnect that selected device during a capture. A partial turn must not execute.
- On an input error, the runtime discards the capture, drops the old voice session, and attempts at most
  two reopen operations on the **same** configured device. It does not silently change microphones.
- An incompatible sample rate is rejected. Choose a 16 kHz mono-capable device in normal settings and
  explicitly restart voice; no unmeasured resampler or global audio reinitialization is introduced.
- Check Stop remains responsive, the meter resets, and typed `what time is it` still works.
- Close the UI and verify its Python process exits. P01 observed a process outliving the closed window;
  the broader startup/shutdown path has not been qualified by this P02 slice.

## Quality measurements and report sheet

Wake acceptance/rejection counters describe observed decisions, not ground truth. For wake recall,
label actual positive utterances and false activations during known negative audio independently.
For WER, compare the final transcript with the reference phrase using the existing evaluation tools
and owner-supplied, consented fixtures. Do not invent labels from ASHER's own confidence scores.
Follow `docs/WAKE_V2.md` for independent held-out sessions and the one-hour negative-audio gate;
this short turn trial cannot establish a trustworthy false-wake rate.

| Measurement | Quiet | Noisy |
| --- | --- | --- |
| Spoken turns / expected 10 each | NOT RUN | NOT RUN |
| Successful complete responses / denied as expected / failures | NOT RUN | NOT RUN |
| ASR p50 / p95 (ms, report count) | NOT MEASURED | NOT MEASURED |
| Finalized-to-reply p50 / p95 (ms, report count) | NOT MEASURED | NOT MEASURED |
| Audible interruptions / expected 5 each | NOT RUN | NOT RUN |
| Audible-stop p50 / p95 (ms) | NOT MEASURED | NOT MEASURED |
| Reference-labeled WER | NOT MEASURED | NOT MEASURED |
| Independently labeled missed/false wakes and negative-audio duration | NOT MEASURED | NOT MEASURED |
| Sleep/disconnect recovery and UI process shutdown | NOT RUN | NOT RUN |

Keep the gate open until these observations exist. Share only the numeric/sanitized report and exact
failure steps; do not upload raw recordings, private transcripts, enrollment registries or credentials.
