# WakeNet V2: reproducible personal-data workflow

Keep `D:\ASHER_DATA\wakeword_raw` immutable. V1 is retained unchanged. The release does not activate V1 or reduce VoiceGuard thresholds.

## Capture mixed-label sessions

Use your laptop microphone. Close ASHER before recording. Each session randomizes 15 positives and 20 negatives. Press Enter for each take, speak after GO, listen to playback, and explicitly accept only complete correctly labeled phrases. Original takes are retained even when rejected. Clips exceeding the 1.6-second trained window are rejected rather than silently truncated.

Run from `D:\VOICE AI` with the existing virtual environment:

```powershell
.\.venv\Scripts\python.exe record_wake_session.py --session M1_quiet --split train --output D:\ASHER_DATA\wakeword_processed_v2 --raw-root D:\ASHER_DATA\wakeword_raw_v2
.\.venv\Scripts\python.exe record_wake_session.py --session M2_fan --split train --output D:\ASHER_DATA\wakeword_processed_v2 --raw-root D:\ASHER_DATA\wakeword_raw_v2
.\.venv\Scripts\python.exe record_wake_session.py --session M3_distance --split validation --output D:\ASHER_DATA\wakeword_processed_v2 --raw-root D:\ASHER_DATA\wakeword_raw_v2
.\.venv\Scripts\python.exe record_wake_session.py --session M4_next_day --split test --output D:\ASHER_DATA\wakeword_processed_v2 --raw-root D:\ASHER_DATA\wakeword_raw_v2
```

These four sessions are a starting experiment, not sufficient evidence of robustness. Add more days, positions and environments, keeping complete sessions in one split. Do not treat your own negative phrases as other-speaker authentication examples.

The manifest is `manifest_split_v2.json`, an array with `path`, `label`, `session`, `split`. Labels: `wake`, `nonwake`, `ambient`. Audio: 16 kHz mono PCM16. All audio paths must stay inside the dataset root. The script checks session leakage, duplicate audio across splits and mixed-label session presence.

## Train without using test predictions

```powershell
.\.venv\Scripts\python.exe train_wakenet_v2.py train --dataset-root D:\ASHER_DATA\wakeword_processed_v2 --output D:\ASHER_DATA\wakeword_processed_v2\training_v2_01
```

Use a new output folder for every experiment. This reuses the proven V1 CNN/BiGRU architecture with stronger dropout, weight decay, balanced sampling, gain/noise augmentation and non-truncating padding. It does not claim a new architecture. Validation selects the checkpoint; threshold selection maximizes recall subject to a 2% clip false-positive cap. If recall is poor, the result is rejected later rather than hidden.

The training stage validates test metadata/files for split integrity but does not run test predictions. Neither raw audio nor earlier model folders are rewritten.

## Final evaluation and activation

First record at least one hour of realistic **negative-only** laptop-microphone audio as a 16 kHz mono PCM16 WAV: conversation, typing, fan, music/TV and near-miss phrases, with no actual “Hey Asher”. Review the recording's content. This is an explicit recording you prepare, not background recording by ASHER. Keep it separate from training data.

```powershell
.\.venv\Scripts\python.exe train_wakenet_v2.py evaluate --dataset-root D:\ASHER_DATA\wakeword_processed_v2 --output D:\ASHER_DATA\wakeword_processed_v2\training_v2_01 --negative-audio D:\ASHER_DATA\wakeword_negative_hour.wav
```

Evaluation uses the frozen validation threshold. The continuous test uses the same 1.6-second windows, 100 ms evaluation stride, two consecutive detections and three-second cooldown as streaming runtime. It separately reports clip metrics and false activations per hour. Do not confuse clip recall with continuous positive-stream recall; real spoken positive trials are still required.

A `wakenet_runtime.json` is written only if validation and test recall are at least 90%, clip FPR is at most 2%, and a minimum one-hour continuous negative test produces at most one activation per hour. These are engineering gates, not production/security certification. A one-hour sample has limited statistical confidence.

Only if generated, add the absolute deployment-manifest path to `.env`:

```dotenv
ASHER_WAKENET_MANIFEST=D:\ASHER_DATA\wakeword_processed_v2\training_v2_01\wakenet_runtime.json
```

Runtime verifies hashes for checkpoint, dataset manifest and evaluation, checks for artifact changes, and leaves existing stale/corrupt legacy bindings in control. Missing/rejected V2 falls back only through the existing allowed fallback behavior. VoiceGuard independently verifies identity after wake detection.

Once the test set has informed a decision, do not repeatedly tune against it. Collect a new held-out final evaluation set for the next iteration. Do not fabricate evaluation reports to activate a poor model.
