from __future__ import annotations

import dataclasses
import json
import sys

import torch

from asher.paths import RuntimePaths
from asher.voiceguard import (
    EnrollmentManager,
    ReadinessPolicy,
    SpeechBrainECAPAAdapter,
    TrainingConfig,
    VoiceGuardTrainer,
)


def _print_report(name: str, report) -> None:
    print()
    print(f"------------ {name} ------------")
    try:
        if hasattr(report, "to_dict"):
            payload = report.to_dict()
        elif dataclasses.is_dataclass(report):
            payload = dataclasses.asdict(report)
        else:
            print(report)
            return
        print(json.dumps(payload, indent=2, default=str))
    except Exception as exc:
        print(f"Report exists but display failed: {exc!r}")


def main() -> int:
    root = RuntimePaths.discover().root
    voiceguard_root = root / "voiceguard"

    print("==============================================")
    print("ASHER VOICEGUARD - ECAPA SPEAKER AUTH TRAINING")
    print("==============================================")
    print(f"Project root = {root}")
    print(f"VoiceGuard root = {voiceguard_root}")
    print(f"Torch = {torch.__version__}")
    print(f"CUDA available = {torch.cuda.is_available()}")

    if not torch.cuda.is_available():
        print("ABORT: CUDA is not available in this Python environment.")
        return 2

    print(f"GPU = {torch.cuda.get_device_name(0)}")
    print()

    manager = EnrollmentManager(voiceguard_root)

    policy = ReadinessPolicy(
        minimum_samples_per_session=3,
        minimum_sessions_per_class=3,
        minimum_session_separation_seconds=0.0,
    )

    config = TrainingConfig(
        task="speaker_auth",
        seed=0,
        max_iterations=1000,
    )

    readiness = manager.assess_training_readiness(
        config=config,
        policy=policy,
    )

    print("Dataset readiness")
    print("-----------------")
    print(f"Ready = {readiness.ready}")
    print(f"Samples = {readiness.sample_count}")
    print(f"Sessions = {readiness.session_count}")
    print(f"Classes = {readiness.class_count}")
    print(f"Authorized samples = {readiness.authorized_sample_count}")
    print(f"Unauthorized samples = {readiness.unauthorized_sample_count}")

    if not readiness.ready:
        print()
        print("ABORT: dataset is not training-ready.")
        for issue in getattr(readiness, "issues", ()):
            print(f" - {issue}")
        return 3

    extractor = SpeechBrainECAPAAdapter(
        device="cuda:0",
        savedir=voiceguard_root / "pretrained" / "ecapa-voxceleb",
    )

    trainer = VoiceGuardTrainer(
        extractor=extractor,
        separation_seconds=0.0,
    )

    torch.cuda.reset_peak_memory_stats()

    print()
    print("Starting REAL training and activation...")
    print("ECAPA backbone = speechbrain/spkrec-ecapa-voxceleb")
    print("Embedding device = cuda:0")
    print()

    result = manager.retrain(
        trainer=trainer,
        config=config,
        policy=policy,
    )

    print()
    print("==============================================")
    print("TRAINING + ACTIVATION SUCCESS")
    print("==============================================")
    print(f"Task = {result.model.task}")
    print(f"Model version = {result.model.model_version}")
    print(f"Authorized labels = {result.model.authorized_labels}")

    threshold = getattr(result.model, "threshold", None)
    if threshold is None:
        threshold = getattr(result.model, "acceptance_threshold", None)
    print(f"Threshold = {threshold}")

    metadata = getattr(result.model, "metadata", None)
    if isinstance(metadata, dict):
        print()
        print("Model metadata")
        print("--------------")
        print(json.dumps(metadata, indent=2, default=str))

    artifacts = getattr(result, "artifacts", None)
    if artifacts is not None:
        print()
        print("Artifacts")
        print("---------")
        print(f"Model = {artifacts.model_path}")
        print(f"Validation = {artifacts.validation_report_path}")
        print(f"Test = {artifacts.test_report_path}")

    _print_report("VALIDATION", result.validation_report)
    _print_report("TEST", result.test_report)

    print()
    print(
        "GPU peak memory = "
        f"{torch.cuda.max_memory_allocated() / (1024 ** 2):.2f} MB"
    )

    print()
    print("VOICEGUARD SPEAKER-AUTH MODEL IS NOW ACTIVE")
    print("==============================================")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except KeyboardInterrupt:
        print("\nTraining interrupted by user.", file=sys.stderr)
        raise SystemExit(130)
