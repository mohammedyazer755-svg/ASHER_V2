# Voice-first acceptance: 2026-11-24

Environment: Windows 11 build 26300, Python 3.12.3, Qt 6.11.2; i7-13650HX, approximately 23.7 GiB RAM, RTX 4060 Laptop 8 GiB. Branch `feature/p15-personal-operator`, baseline `69493a2a79c79e977b1719acbd47779583dfcb8c`, dirty working tree. This is not a release certification.

| Gate | Status | Evidence and limit |
|---|---|---|
| Full Windows software regression | PASS | Final `run_tests.ps1` exit 0: 908 tests in 377.949 s, plus syntax/import and offline normalization smoke. Offscreen/unit tests are not microphone accuracy. |
| Conversation/approval continuity | PASS, fixtures | Status/continue preserve the original request token/confirmation; replacement goals revoke it; other sessions cannot adopt it. |
| Approved task notes and local earlier context | PASS, fixtures | Restart readback without tool replay, project isolation, clearing and cloud exclusion. |
| Everyday commands and negative paths | PASS, application replay | 100 bounded scenarios, including guest/expired sessions. Dry-run/disposable profile, no real Windows actions. Identical words with different authority are distinct scenarios. |
| English/Tamil configuration and finality | PASS, fixtures | English-only weights rejected for Tamil; partial/foreign-language transcripts blocked; quiet gain bounded and stationary noise not boosted. |
| Lock boundary | PASS, fixtures | Locked startup opens no mic; streaming wake stops before inference after a lock observation. Not a new live Win+L smoke. |
| Owner-present microphone recognition | **FAIL** | Both three-turn trials failed expected-command checks; owner confirmed hearing cues and speaking after each beep. |
| TTS handle Stop | PASS, limited live check | Cancelled handle completed in 41 ms / 31 ms in the two trials. No acoustic cutoff or duplex measurement. |
| Natural female Tamil voice | BLOCKED / NOT RUN | Basic robotic fallback only; gated Indic Parler setup/generation/listening acceptance unrun. |
| Scoped coding delegation | PASS, fixtures / live NOT RUN | Trusted profile, native-review boundary, hidden model schema and unavailable-profile denial. No owner profile/new live agent submission. |
| Local reasoner candidate | PARTIAL | Installed Qwen3:4b produced 4/5 expected schema/tool selections; failed clock case. Existing model not replaced. Not a matched semantic-quality benchmark. |
| Orb regression | PASS, public fixture only | Earlier native Qt fixture: 60 steady-state samples, zero dark samples, nearly-white fraction <=0.000304; hide/restore/resize checked. Not an owner voice/GPU soak. |
| Extended voice/performance | NOT RUN | 60 quiet/noisy turns, 20 physical interruptions, real simultaneous AI/render latency, two-hour soak and owner visual acceptance. |

## Actual owner microphone trials

Reports are ignored under `logs/voice-first/`; they contain no recordings or owner transcript text. The script opens the mic only after spoken prompts, executes **no tools**, and uses local ASR.

| Trial | English | Tamil | Mixed | Exit |
|---|---|---|---|---|
| Configured multilingual small | RMS .00214, confidence .403, low confidence, mismatch | RMS .00486, confidence .204, low confidence, mismatch | RMS .00401, confidence .3775, low confidence, mismatch | 1 |
| Installed Turbo candidate | RMS .04182, no speech/transcript | RMS .07566, confidence .655, accepted speech but wrong expected command | RMS .07356, Hindi detection, confidence .4455, low confidence, mismatch | 1 |

The second trial had a strong signal and applied no gain (1.0), so a disconnected/muted microphone is not supported by these observations. They do not isolate a unique acoustic/decoder root cause. Short-turn language detection and recognition require further diagnosis. No confidence or approval threshold was weakened. No owner phrase is reconstructed or quoted from a saved transcript.

## Repeat safely

Close the old ASHER instance normally before testing so another listener does not compete. From `D:\VOICE AI`:

```powershell
.\run_tests.ps1
.\.venv\Scripts\python.exe -B scripts/benchmark_personal_reliability.py --mode application --output logs/voice-first/NEW-application-report.json
# Owner present: opens mic after spoken cues; choose a new report filename.
.\.venv\Scripts\python.exe -B scripts/check_voice_acceptance.py --run --asr-size large-v3-turbo --output logs/voice-first/NEW-owner-voice-report.json
```

Do not retry indefinitely. Two live trials are already recorded; diagnose before another trial. The voice script's `may_execute` field is a pipeline gate observation, not proof that tools ran or the goal was correct. In actual use, use text fallback and inspect **Edit Spoken Text** when recognition is wrong.

After microphone accuracy is resolved, test wake -> final command -> verified Calculator window; interrupt TTS with PTT/Stop; confirm lock ends listening; then verify a saved task note after restart. Native approvals must be completed by the owner. Do not use a real external message as a microphone test.
