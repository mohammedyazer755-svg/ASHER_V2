from __future__ import annotations

import argparse
import json
import math
import random
import time
import wave
from collections import Counter
from dataclasses import asdict, dataclass
from pathlib import Path

import numpy as np
import torch
import torch.nn as nn
from torch.utils.data import DataLoader, Dataset
import torchaudio


@dataclass(frozen=True)
class AudioConfig:
    sample_rate: int = 16000
    clip_seconds: float = 1.6
    n_fft: int = 512
    win_length: int = 400
    hop_length: int = 160
    n_mels: int = 64
    f_min: int = 40
    f_max: int = 7600

    @property
    def clip_samples(self) -> int:
        return int(self.sample_rate * self.clip_seconds)


@dataclass(frozen=True)
class TrainConfig:
    seed: int = 42
    epochs: int = 40
    batch_size: int = 32
    learning_rate: float = 1e-3
    weight_decay: float = 1e-4
    patience: int = 8
    dropout: float = 0.25


AUDIO = AudioConfig()


def seed_everything(seed: int) -> None:
    random.seed(seed)
    np.random.seed(seed)
    torch.manual_seed(seed)
    if torch.cuda.is_available():
        torch.cuda.manual_seed_all(seed)


def read_pcm16_mono(path: Path, expected_sr: int) -> np.ndarray:
    with wave.open(str(path), "rb") as w:
        sr = w.getframerate()
        channels = w.getnchannels()
        width = w.getsampwidth()
        raw = w.readframes(w.getnframes())

    if sr != expected_sr:
        raise RuntimeError(f"{path}: expected {expected_sr} Hz, got {sr}")
    if channels != 1:
        raise RuntimeError(f"{path}: expected mono, got {channels} channels")
    if width != 2:
        raise RuntimeError(f"{path}: expected 16-bit PCM, got {width * 8}-bit")

    return np.frombuffer(raw, dtype=np.int16).astype(np.float32) / 32768.0


class WakeDataset(Dataset):
    def __init__(
        self,
        root: Path,
        rows: list[dict],
        *,
        training: bool,
        audio_cfg: AudioConfig = AUDIO,
    ) -> None:
        self.root = root
        self.rows = rows
        self.training = training
        self.cfg = audio_cfg
        self.mel = torchaudio.transforms.MelSpectrogram(
            sample_rate=audio_cfg.sample_rate,
            n_fft=audio_cfg.n_fft,
            win_length=audio_cfg.win_length,
            hop_length=audio_cfg.hop_length,
            n_mels=audio_cfg.n_mels,
            f_min=audio_cfg.f_min,
            f_max=audio_cfg.f_max,
            power=2.0,
        )

    def __len__(self) -> int:
        return len(self.rows)

    def _fit_length(self, audio: torch.Tensor) -> torch.Tensor:
        target = self.cfg.clip_samples
        n = int(audio.numel())

        if n == target:
            return audio

        if n > target:
            if self.training:
                start = random.randint(0, n - target)
            else:
                start = (n - target) // 2
            return audio[start : start + target]

        pad_total = target - n
        if self.training:
            left = random.randint(0, pad_total)
        else:
            left = pad_total // 2
        right = pad_total - left
        return torch.nn.functional.pad(audio, (left, right))

    def __getitem__(self, index: int):
        row = self.rows[index]
        path = self.root / row["path"]

        audio_np = read_pcm16_mono(path, self.cfg.sample_rate)
        audio = torch.from_numpy(audio_np.copy())

        if self.training:
            # Mild gain variation only. Keep V1 simple and interpretable.
            gain = random.uniform(0.85, 1.15)
            audio = torch.clamp(audio * gain, -1.0, 1.0)

        audio = self._fit_length(audio)
        mel = self.mel(audio)
        log_mel = torch.log(mel + 1e-6)
        log_mel = (log_mel - log_mel.mean()) / (log_mel.std() + 1e-5)
        log_mel = log_mel.unsqueeze(0)  # [1, mel, time]

        target = torch.tensor(1.0 if row["label"] == "wake" else 0.0, dtype=torch.float32)
        return log_mel, target


class WakeNetV1(nn.Module):
    def __init__(self, dropout: float = 0.25) -> None:
        super().__init__()
        self.features = nn.Sequential(
            nn.Conv2d(1, 16, kernel_size=3, padding=1),
            nn.BatchNorm2d(16),
            nn.ReLU(inplace=True),
            nn.MaxPool2d((2, 2)),
            nn.Conv2d(16, 32, kernel_size=3, padding=1),
            nn.BatchNorm2d(32),
            nn.ReLU(inplace=True),
            nn.MaxPool2d((2, 2)),
            nn.Conv2d(32, 64, kernel_size=3, padding=1),
            nn.BatchNorm2d(64),
            nn.ReLU(inplace=True),
            nn.MaxPool2d((2, 1)),
        )
        # 64 mel bins -> 32 -> 16 -> 8 after pooling.
        self.gru = nn.GRU(
            input_size=64 * 8,
            hidden_size=64,
            num_layers=1,
            batch_first=True,
            bidirectional=True,
        )
        self.head = nn.Sequential(
            nn.Dropout(dropout),
            nn.Linear(128, 64),
            nn.ReLU(inplace=True),
            nn.Dropout(dropout),
            nn.Linear(64, 1),
        )

    def forward(self, x: torch.Tensor) -> torch.Tensor:
        x = self.features(x)  # [B, C, F, T]
        x = x.permute(0, 3, 1, 2).contiguous()  # [B, T, C, F]
        x = x.flatten(2)  # [B, T, C*F]
        x, _ = self.gru(x)
        x = x.mean(dim=1)
        return self.head(x).squeeze(1)


@torch.no_grad()
def collect_probs(model: nn.Module, loader: DataLoader, device: torch.device):
    model.eval()
    probs: list[float] = []
    targets: list[int] = []
    losses: list[float] = []
    criterion = nn.BCEWithLogitsLoss(reduction="none")

    for x, y in loader:
        x = x.to(device, non_blocking=True)
        y = y.to(device, non_blocking=True)
        logits = model(x)
        batch_loss = criterion(logits, y)
        losses.extend(batch_loss.detach().cpu().tolist())
        probs.extend(torch.sigmoid(logits).detach().cpu().tolist())
        targets.extend(y.detach().cpu().int().tolist())

    return probs, targets, float(np.mean(losses)) if losses else float("nan")


def metrics_at_threshold(probs: list[float], targets: list[int], threshold: float) -> dict:
    preds = [1 if p >= threshold else 0 for p in probs]
    tp = sum(1 for p, y in zip(preds, targets) if p == 1 and y == 1)
    tn = sum(1 for p, y in zip(preds, targets) if p == 0 and y == 0)
    fp = sum(1 for p, y in zip(preds, targets) if p == 1 and y == 0)
    fn = sum(1 for p, y in zip(preds, targets) if p == 0 and y == 1)

    accuracy = (tp + tn) / max(1, len(targets))
    precision = tp / max(1, tp + fp)
    recall = tp / max(1, tp + fn)
    f1 = 2 * precision * recall / max(1e-12, precision + recall)
    false_positive_rate = fp / max(1, fp + tn)
    false_negative_rate = fn / max(1, fn + tp)

    return {
        "threshold": float(threshold),
        "accuracy": float(accuracy),
        "precision": float(precision),
        "recall": float(recall),
        "f1": float(f1),
        "false_positive_rate": float(false_positive_rate),
        "false_negative_rate": float(false_negative_rate),
        "tp": tp,
        "tn": tn,
        "fp": fp,
        "fn": fn,
        "count": len(targets),
    }


def choose_validation_threshold(probs: list[float], targets: list[int]) -> tuple[float, dict]:
    best_threshold = 0.5
    best_metrics = metrics_at_threshold(probs, targets, best_threshold)

    # Calibrate using validation only. Primary objective: F1.
    # On ties, prefer fewer false wakes, then the higher threshold.
    for i in range(5, 100):
        threshold = i / 100.0
        m = metrics_at_threshold(probs, targets, threshold)
        key = (m["f1"], -m["false_positive_rate"], threshold)
        best_key = (
            best_metrics["f1"],
            -best_metrics["false_positive_rate"],
            best_threshold,
        )
        if key > best_key:
            best_threshold = threshold
            best_metrics = m

    return best_threshold, best_metrics


def format_metrics(m: dict) -> str:
    return (
        f"acc={m['accuracy']*100:5.1f}% "
        f"prec={m['precision']*100:5.1f}% "
        f"rec={m['recall']*100:5.1f}% "
        f"F1={m['f1']*100:5.1f}% "
        f"FPR={m['false_positive_rate']*100:5.1f}% "
        f"FNR={m['false_negative_rate']*100:5.1f}%"
    )


def main() -> None:
    parser = argparse.ArgumentParser(description="Train ASHER WakeNet V1")
    parser.add_argument(
        "--dataset-root",
        type=Path,
        default=Path(r"D:\ASHER_DATA\wakeword_processed_v1"),
    )
    parser.add_argument("--epochs", type=int, default=40)
    parser.add_argument("--batch-size", type=int, default=32)
    args = parser.parse_args()

    root = args.dataset_root.resolve()
    manifest_path = root / "manifest_split_v1.json"
    output_dir = root / "training_v1"
    output_dir.mkdir(parents=True, exist_ok=True)

    cfg = TrainConfig(epochs=args.epochs, batch_size=args.batch_size)
    seed_everything(cfg.seed)

    if not manifest_path.is_file():
        raise SystemExit(f"Missing split manifest: {manifest_path}")

    rows = json.loads(manifest_path.read_text(encoding="utf-8"))
    split_rows = {
        split: [r for r in rows if r.get("split") == split]
        for split in ("train", "validation", "test")
    }

    for split, selected in split_rows.items():
        if not selected:
            raise RuntimeError(f"Split {split!r} is empty")
        sessions = {r["session"] for r in selected}
        for other_split, other in split_rows.items():
            if other_split == split:
                continue
            overlap = sessions & {r["session"] for r in other}
            if overlap:
                raise RuntimeError(f"Session leakage between {split} and {other_split}: {overlap}")

    train_counts = Counter(1 if r["label"] == "wake" else 0 for r in split_rows["train"])
    positives = train_counts[1]
    negatives = train_counts[0]
    if positives == 0 or negatives == 0:
        raise RuntimeError("Training split must contain both wake and negative examples")

    device = torch.device("cuda:0" if torch.cuda.is_available() else "cpu")

    print("=" * 72)
    print("ASHER WAKENET V1")
    print("=" * 72)
    print(f"Dataset   : {root}")
    print(f"Manifest  : {manifest_path}")
    print(f"Torch     : {torch.__version__}")
    print(f"Device    : {device}")
    if device.type == "cuda":
        print(f"GPU       : {torch.cuda.get_device_name(0)}")
    print()

    for split in ("train", "validation", "test"):
        counts = Counter(r["label"] for r in split_rows[split])
        print(
            f"{split:10s}: total={len(split_rows[split]):3d} "
            f"wake={counts['wake']:3d} "
            f"nonwake={counts['nonwake']:3d} "
            f"ambient={counts['ambient']:3d}"
        )

    print()
    print(f"Positive class weight = {negatives / positives:.4f}")

    train_ds = WakeDataset(root, split_rows["train"], training=True)
    val_ds = WakeDataset(root, split_rows["validation"], training=False)
    test_ds = WakeDataset(root, split_rows["test"], training=False)

    loader_kwargs = dict(
        batch_size=cfg.batch_size,
        num_workers=0,  # Windows-safe and dataset is tiny.
        pin_memory=(device.type == "cuda"),
    )
    train_loader = DataLoader(train_ds, shuffle=True, **loader_kwargs)
    val_loader = DataLoader(val_ds, shuffle=False, **loader_kwargs)
    test_loader = DataLoader(test_ds, shuffle=False, **loader_kwargs)

    model = WakeNetV1(dropout=cfg.dropout).to(device)
    parameter_count = sum(p.numel() for p in model.parameters())
    print(f"Model parameters = {parameter_count:,}")
    print()

    pos_weight = torch.tensor([negatives / positives], dtype=torch.float32, device=device)
    criterion = nn.BCEWithLogitsLoss(pos_weight=pos_weight)
    optimizer = torch.optim.AdamW(
        model.parameters(),
        lr=cfg.learning_rate,
        weight_decay=cfg.weight_decay,
    )
    scheduler = torch.optim.lr_scheduler.ReduceLROnPlateau(
        optimizer,
        mode="min",
        factor=0.5,
        patience=2,
    )

    best_val_loss = float("inf")
    best_epoch = 0
    stale_epochs = 0
    history: list[dict] = []
    best_state_path = output_dir / "wakenet_v1_best_state.pt"

    print("Training...")
    print()
    started = time.time()

    for epoch in range(1, cfg.epochs + 1):
        model.train()
        train_loss_sum = 0.0
        train_count = 0

        for x, y in train_loader:
            x = x.to(device, non_blocking=True)
            y = y.to(device, non_blocking=True)

            optimizer.zero_grad(set_to_none=True)
            logits = model(x)
            loss = criterion(logits, y)
            loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(), max_norm=5.0)
            optimizer.step()

            batch_size = y.numel()
            train_loss_sum += float(loss.detach()) * batch_size
            train_count += batch_size

        train_loss = train_loss_sum / max(1, train_count)
        val_probs, val_targets, val_loss = collect_probs(model, val_loader, device)
        val_metrics_05 = metrics_at_threshold(val_probs, val_targets, 0.5)
        scheduler.step(val_loss)
        lr = optimizer.param_groups[0]["lr"]

        row = {
            "epoch": epoch,
            "train_loss": train_loss,
            "validation_loss": val_loss,
            "learning_rate": lr,
            "validation_at_0_5": val_metrics_05,
        }
        history.append(row)

        print(
            f"Epoch {epoch:02d}/{cfg.epochs:02d} | "
            f"train={train_loss:.4f} | val={val_loss:.4f} | "
            f"F1@.50={val_metrics_05['f1']*100:5.1f}% | "
            f"FPR={val_metrics_05['false_positive_rate']*100:5.1f}% | "
            f"lr={lr:.2e}"
        )

        if val_loss < best_val_loss - 1e-5:
            best_val_loss = val_loss
            best_epoch = epoch
            stale_epochs = 0
            torch.save(model.state_dict(), best_state_path)
        else:
            stale_epochs += 1

        if stale_epochs >= cfg.patience:
            print(f"Early stopping after {cfg.patience} epochs without validation-loss improvement.")
            break

    elapsed = time.time() - started

    model.load_state_dict(torch.load(best_state_path, map_location=device, weights_only=True))

    val_probs, val_targets, val_loss = collect_probs(model, val_loader, device)
    threshold, val_metrics = choose_validation_threshold(val_probs, val_targets)

    # TEST IS TOUCHED ONLY ONCE, after model selection + threshold calibration.
    test_probs, test_targets, test_loss = collect_probs(model, test_loader, device)
    test_metrics = metrics_at_threshold(test_probs, test_targets, threshold)

    checkpoint_path = output_dir / "wakenet_v1.pt"
    metrics_path = output_dir / "wakenet_v1_metrics.json"

    checkpoint = {
        "schema_version": 1,
        "model_name": "ASHER WakeNet V1",
        "model_class": "WakeNetV1",
        "state_dict": model.state_dict(),
        "threshold": threshold,
        "audio_config": asdict(AUDIO),
        "train_config": asdict(cfg),
        "labels": {"negative": 0, "wake": 1},
        "best_epoch": best_epoch,
        "dataset_manifest": str(manifest_path),
        "note": "Wake-word classifier only. This checkpoint does not authenticate speaker identity.",
    }
    torch.save(checkpoint, checkpoint_path)

    report = {
        "model_name": "ASHER WakeNet V1",
        "device": str(device),
        "gpu": torch.cuda.get_device_name(0) if device.type == "cuda" else None,
        "parameter_count": parameter_count,
        "best_epoch": best_epoch,
        "best_validation_loss": best_val_loss,
        "calibrated_threshold": threshold,
        "validation_loss": val_loss,
        "validation_metrics": val_metrics,
        "test_loss": test_loss,
        "test_metrics": test_metrics,
        "training_seconds": elapsed,
        "audio_config": asdict(AUDIO),
        "train_config": asdict(cfg),
        "history": history,
        "split_counts": {
            split: Counter(r["label"] for r in split_rows[split])
            for split in ("train", "validation", "test")
        },
        "limitations": [
            "All speech in this V1 dataset is from the owner, so the model is a wake-word detector, not a speaker authenticator.",
            "Ambient clips overlap within each ambient session; session-level train/validation/test separation prevents cross-split leakage.",
            "Live laptop-microphone evaluation is still required because the current speech recordings were captured on an iPhone.",
        ],
    }
    metrics_path.write_text(json.dumps(report, indent=2, default=dict), encoding="utf-8")

    print()
    print("=" * 72)
    print("TRAINING COMPLETE")
    print("=" * 72)
    print(f"Best epoch             = {best_epoch}")
    print(f"Best validation loss   = {best_val_loss:.4f}")
    print(f"Calibrated threshold   = {threshold:.2f}")
    print(f"Validation             = {format_metrics(val_metrics)}")
    print(f"Test                   = {format_metrics(test_metrics)}")
    print(f"Confusion matrix test  = TP={test_metrics['tp']} FP={test_metrics['fp']} TN={test_metrics['tn']} FN={test_metrics['fn']}")
    print(f"Training time          = {elapsed:.1f}s")
    if device.type == "cuda":
        print(f"GPU peak memory        = {torch.cuda.max_memory_allocated() / (1024**2):.1f} MB")
    print()
    print(f"Checkpoint = {checkpoint_path}")
    print(f"Metrics    = {metrics_path}")
    print()
    print("IMPORTANT: This V1 model detects the phrase 'Hey Asher'.")
    print("It does NOT prove that the speaker is the owner.")


if __name__ == "__main__":
    main()
