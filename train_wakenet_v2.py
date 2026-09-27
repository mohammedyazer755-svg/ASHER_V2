"""Versioned WakeNet V2 training and explicitly separated final evaluation.

Train: python train_wakenet_v2.py train --dataset-root ... --output ...
Final: python train_wakenet_v2.py evaluate --dataset-root ... --output ... --negative-audio ...
Requires the user's existing CUDA Torch/torchaudio and labeled mixed-session data.
"""
from __future__ import annotations
import argparse
from dataclasses import asdict
import hashlib
import json
import math
from pathlib import Path
import random
import time
import wave
import numpy as np
import torch
from torch.utils.data import DataLoader, WeightedRandomSampler
from train_wakenet_v1 import (AUDIO, AudioConfig, WakeDataset, WakeNetV1, collect_probs,
                              metrics_at_threshold, read_pcm16_mono, seed_everything)
from asher.voice.streaming_wake import sha256


def read_manifest(root):
    path = root/'manifest_split_v2.json'
    rows=json.loads(path.read_text())
    split={key:[r for r in rows if r.get('split')==key] for key in ('train','validation','test')}
    known=set(); audio_hashes={}
    for key,items in split.items():
        if not items or {r['label'] for r in items} <= {'wake'} or not any(r['label']=='wake' for r in items):
            raise ValueError(f'{key} requires positives and negatives')
        sessions={r['session'] for r in items}
        if known & sessions: raise ValueError('Session leakage')
        known |= sessions
        for r in items:
            if r['label'] not in {'wake','nonwake','ambient'}: raise ValueError('Unknown label')
            p=(root/r['path']).resolve()
            if not p.is_relative_to(root.resolve()): raise ValueError('Audio path escapes dataset')
            digest=sha256(p)
            if digest in audio_hashes and audio_hashes[digest]!=key: raise ValueError('Identical audio crosses split boundaries')
            audio_hashes[digest]=key
    # Each split needs mixed speech sessions, not only label-exclusive sessions.
    for key,items in split.items():
        mixed=any({'wake','nonwake'} <= {r['label'] for r in items if r['session']==s} for s in {r['session'] for r in items})
        if not mixed: raise ValueError(f'{key} needs at least one mixed-label session')
    return path,split


class AugmentedDataset(WakeDataset):
    def _fit_length(self,audio):
        # Never randomly truncate the keyword while keeping a positive label.
        if audio.numel()>self.cfg.clip_samples:
            raise ValueError('A clip exceeds 1.6 seconds. Review boundaries or deliberately update the shared audio config.')
        fitted=super()._fit_length(audio)
        if self.training:
            noise=torch.randn_like(fitted)*random.uniform(0,.006)
            fitted=torch.clamp(fitted*random.uniform(.7,1.3)+noise,-1,1)
        return fitted


def select_threshold(probs,targets):
    candidates=[metrics_at_threshold(probs,targets,i/1000) for i in range(1,1000)]
    eligible=[m for m in candidates if m['false_positive_rate']<=.02]
    # If recall remains poor, report it honestly. Activation rejects that model.
    return max(eligible or candidates,key=lambda m:(-m['false_positive_rate'] if not eligible else m['recall'],m['f1'],m['threshold']))


def train(root,output,epochs):
    if output.exists(): raise ValueError('Use a NEW output directory; previous models are immutable')
    manifest,split=read_manifest(root)
    output.mkdir(parents=True)
    seed_everything(42)
    device=torch.device('cuda' if torch.cuda.is_available() else 'cpu')
    train_ds=AugmentedDataset(root,split['train'],training=True)
    counts={label:sum((r['label']=='wake')==label for r in split['train']) for label in (True,False)}
    weights=[1/counts[r['label']=='wake'] for r in split['train']]
    train_loader=DataLoader(train_ds,batch_size=32,sampler=WeightedRandomSampler(weights,len(weights),replacement=True))
    val_loader=DataLoader(AugmentedDataset(root,split['validation'],training=False),batch_size=32)
    model=WakeNetV1(dropout=.4).to(device)
    optimizer=torch.optim.AdamW(model.parameters(),lr=5e-4,weight_decay=.01)
    criterion=torch.nn.BCEWithLogitsLoss() # balanced sampler; no double class weighting
    best=float('inf');stale=0;history=[]
    for epoch in range(1,epochs+1):
        model.train();losses=[]
        for x,y in train_loader:
            x,y=x.to(device),y.to(device)
            optimizer.zero_grad(set_to_none=True)
            loss=criterion(model(x),y);loss.backward()
            torch.nn.utils.clip_grad_norm_(model.parameters(),5)
            optimizer.step();losses.append(float(loss.detach()))
        _,_,val_loss=collect_probs(model,val_loader,device)
        history.append({'epoch':epoch,'train_loss':sum(losses)/len(losses),'validation_loss':val_loss})
        print(history[-1],flush=True)
        if val_loss<best-1e-5:
            best=val_loss;stale=0
            torch.save({'model_name':'ASHER WakeNet V2','state_dict':model.state_dict(),'audio_config':asdict(AUDIO),
                        'dataset_sha256':sha256(manifest),'best_epoch':epoch},output/'wakenet_v2.pt')
        else: stale+=1
        if stale>=8: break
    data=torch.load(output/'wakenet_v2.pt',map_location=device,weights_only=True)
    model.load_state_dict(data['state_dict'])
    probs,targets,_=collect_probs(model,val_loader,device)
    selected=select_threshold(probs,targets)
    report={'threshold':selected['threshold'],'validation_metrics':selected,'history':history,
            'checkpoint_sha256':sha256(output/'wakenet_v2.pt'),'dataset_sha256':sha256(manifest),
            'deployment_ready':False,'note':'Test split not evaluated. Run final evaluation once after model selection.'}
    (output/'validation.json').write_text(json.dumps(report,indent=2))
    print('Validation:',selected,'\nNo model activated. Final evaluation is separate.')


def evaluate(root,output,negative_audio):
    manifest,split=read_manifest(root)
    if (output/'evaluation.json').exists(): raise ValueError('Evaluation already exists. Preserve it; do not tune on test data.')
    report=json.loads((output/'validation.json').read_text())
    checkpoint=output/'wakenet_v2.pt'
    if sha256(checkpoint)!=report['checkpoint_sha256'] or sha256(manifest)!=report['dataset_sha256']:
        raise ValueError('Checkpoint or dataset changed since validation')
    data=torch.load(checkpoint,map_location='cpu',weights_only=True)
    model=WakeNetV1(dropout=0).eval();model.load_state_dict(data['state_dict'])
    probs,targets,_=collect_probs(model,DataLoader(AugmentedDataset(root,split['test'],training=False),batch_size=32),torch.device('cpu'))
    report['test_metrics']=metrics_at_threshold(probs,targets,report['threshold'])
    # Run the SAME sliding window, two-hit and cooldown logic as live inference.
    from asher.voice.streaming_wake import StreamingWakeNet
    import torchaudio
    detector=object.__new__(StreamingWakeNet)
    detector.cfg=AUDIO;detector.torch=torch;detector.model=model;detector.threshold=report['threshold']
    detector.mel=torchaudio.transforms.MelSpectrogram(sample_rate=AUDIO.sample_rate,n_fft=AUDIO.n_fft,
        win_length=AUDIO.win_length,hop_length=AUDIO.hop_length,n_mels=AUDIO.n_mels,f_min=AUDIO.f_min,f_max=AUDIO.f_max,power=2.)
    # No artifact can change in this evaluator's in-memory model. Its input hashes are bound in the report.
    detector.check_current=lambda:None
    detector.manifest_path=manifest;detector._manifest_hash=sha256(manifest);detector._paths={};detector._hashes={}
    detector.reset();false_wakes=0;sample_count=0
    with wave.open(str(negative_audio),'rb') as stream:
        if (stream.getframerate(),stream.getnchannels(),stream.getsampwidth())!=(16000,1,2):
            raise ValueError('Negative recording must be 16 kHz mono PCM16 WAV without the wake phrase')
        while pcm:=stream.readframes(320):
            sample_count+=len(pcm)//2
            false_wakes+=int(detector.feed(pcm,16000))
    hours=sample_count/16000/3600
    report['continuous']={'hours':hours,'false_activations':false_wakes,
        'false_activations_per_hour':false_wakes/max(hours,1e-9),'source_sha256':sha256(negative_audio)}
    report['deployment_ready']=all(report[k]['recall']>=.90 and report[k]['false_positive_rate']<=.02 for k in ('validation_metrics','test_metrics')) and hours>=1 and false_wakes/max(hours,1e-9)<=1
    evaluation=output/'evaluation.json';evaluation.write_text(json.dumps(report,indent=2))
    if report['deployment_ready']:
        deployment={'schema_version':1,'phrase':'Hey Asher'}
        for key,path in [('checkpoint',checkpoint),('dataset',manifest),('evaluation',evaluation)]:
            deployment[key]={'path':str(path.resolve()),'sha256':sha256(path)}
        (output/'wakenet_runtime.json').write_text(json.dumps(deployment,indent=2))
        print('Gates passed. Set ASHER_WAKENET_MANIFEST to',output/'wakenet_runtime.json')
    else: print('Not eligible for activation. Keep transcript fallback. Collect new training/validation data; do not tune on this test set.')
    print(json.dumps({k:v for k,v in report.items() if k!='history'},indent=2))


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('mode',choices=['train','evaluate'])
    parser.add_argument('--dataset-root',type=Path,required=True)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--epochs',type=int,default=60)
    parser.add_argument('--negative-audio',type=Path)
    args=parser.parse_args()
    if args.mode=='train': train(args.dataset_root,args.output,args.epochs)
    elif args.negative_audio: evaluate(args.dataset_root,args.output,args.negative_audio)
    else: parser.error('evaluate requires --negative-audio')
if __name__=='__main__': main()
