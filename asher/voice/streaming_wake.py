"""Optional continuously evaluated WakeNet. No Torch import until explicit activation.

The deployment manifest binds checkpoint, dataset manifest and evaluation report.
Wake detection never grants identity; VoiceGuard still runs after activation.
"""
from __future__ import annotations
from collections import deque
import hashlib
import json
import math
from pathlib import Path


def sha256(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def validate_deployment(path):
    path = Path(path).resolve()
    manifest = json.loads(path.read_text())
    if manifest.get('schema_version') != 1 or manifest.get('phrase') != 'Hey Asher':
        raise ValueError('Unsupported wake deployment')
    paths = {}
    for kind in ('checkpoint', 'dataset', 'evaluation'):
        value = manifest[kind]
        p = (path.parent / value['path']).resolve()
        if sha256(p) != value['sha256']:
            raise ValueError(f'{kind} changed; rerun evaluation')
        paths[kind] = p
    evaluation = json.loads(paths['evaluation'].read_text())
    if evaluation.get('checkpoint_sha256') != manifest['checkpoint']['sha256']:
        raise ValueError('Evaluation belongs to another checkpoint')
    if evaluation.get('dataset_sha256') != manifest['dataset']['sha256']:
        raise ValueError('Evaluation belongs to another dataset')
    if not evaluation.get('deployment_ready'):
        raise ValueError('Wake model has not passed deployment gates')
    for split in ('validation_metrics', 'test_metrics'):
        metrics = evaluation[split]
        if not (.90 <= float(metrics['recall']) <= 1 and 0 <= float(metrics['false_positive_rate']) <= .02):
            raise ValueError('Wake accuracy gate failed')
    continuous = evaluation['continuous']
    if not (math.isfinite(continuous['hours']) and continuous['hours'] >= 1 and 0 <= continuous['false_activations_per_hour'] <= 1):
        raise ValueError('Continuous negative-audio gate failed')
    if not 0 < float(evaluation['threshold']) < 1:
        raise ValueError('Invalid wake threshold')
    return manifest, paths, evaluation


class StreamingWakeNet:
    def __init__(self, manifest_path):
        manifest, paths, report = validate_deployment(manifest_path)
        self.manifest_path = Path(manifest_path)
        self._manifest_hash = sha256(self.manifest_path)
        self._paths = paths
        self._hashes = {key: manifest[key]['sha256'] for key in paths}
        self.threshold = float(report['threshold'])
        import torch
        import torchaudio
        from train_wakenet_v1 import WakeNetV1, AudioConfig
        self.torch = torch
        data = torch.load(paths['checkpoint'], map_location='cpu', weights_only=True)
        if data.get('model_name') != 'ASHER WakeNet V2':
            raise ValueError('Only explicitly evaluated V2 checkpoints are supported')
        self.cfg = AudioConfig(**data['audio_config'])
        self.model = WakeNetV1(dropout=0).eval()
        self.model.load_state_dict(data['state_dict'])
        self.mel = torchaudio.transforms.MelSpectrogram(
            sample_rate=self.cfg.sample_rate,n_fft=self.cfg.n_fft,win_length=self.cfg.win_length,
            hop_length=self.cfg.hop_length,n_mels=self.cfg.n_mels,f_min=self.cfg.f_min,f_max=self.cfg.f_max,power=2.0)
        self._signatures = self._stat_signatures()
        self.reset()

    def _stat_signatures(self):
        return tuple((str(p),p.stat().st_mtime_ns,p.stat().st_size) for p in [self.manifest_path,*self._paths.values()])

    def check_current(self):
        # Cheap per-window change detection; full fingerprints before accepting.
        if self._stat_signatures() != self._signatures:
            raise ValueError('Active wake artifact changed')

    def reset(self):
        self._buffer = bytearray()
        self._since = 0
        self._hits = 0
        self.last_score = 0.0
        self._cooldown = 0

    @property
    def audio(self):
        return bytes(self._buffer)

    def feed(self, pcm16, sample_rate):
        if sample_rate != self.cfg.sample_rate or len(pcm16) % 2:
            raise ValueError('WakeNet requires mono PCM16 at its trained sample rate')
        self._buffer.extend(pcm16)
        target = self.cfg.clip_samples * 2
        if len(self._buffer) > target:
            del self._buffer[:-target]
        self._since += len(pcm16)
        self._cooldown = max(0,self._cooldown-len(pcm16))
        if len(self._buffer) < target or self._since < 3200 or self._cooldown:
            return False
        self._since = 0
        self.check_current()
        import numpy as np
        audio = self.torch.from_numpy(np.frombuffer(self.audio,dtype='<i2').astype('float32')/32768)
        with self.torch.inference_mode():
            mel=self.torch.log(self.mel(audio)+1e-6)
            mel=(mel-mel.mean())/(mel.std()+1e-5)
            score=float(self.torch.sigmoid(self.model(mel[None,None]))[0])
        self.last_score = score
        self._hits = self._hits+1 if math.isfinite(score) and score >= self.threshold else 0
        if self._hits < 2:
            return False
        if sha256(self.manifest_path) != self._manifest_hash or any(sha256(p)!=self._hashes[k] for k,p in self._paths.items()):
            raise ValueError('Wake binding revoked or changed')
        self._hits=0
        self._cooldown=3*self.cfg.sample_rate*2
        return True
