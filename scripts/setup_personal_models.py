"""Explicit public model installation. No private content or credentials uploaded."""
from __future__ import annotations
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import urllib.request
from uuid import uuid4
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from asher.paths import RuntimePaths

RELEASE='https://api.github.com/repos/thewh1teagle/kokoro-onnx/releases/tags/model-files-v1.1'
ASSETS=('kokoro-v1.0.onnx','voices-v1.0.bin')


def voice(root):
    root=Path(root).resolve();root.mkdir(parents=True,exist_ok=True)
    with urllib.request.urlopen(urllib.request.Request(RELEASE,headers={'User-Agent':'ASHER-model-setup'}),timeout=30) as response:
        metadata=json.loads(response.read(1048576))
    manifest={}
    for name in ASSETS:
        asset=next(x for x in metadata['assets'] if x['name']==name)
        if not 1000<asset['size']<400*1024*1024:raise ValueError('Unexpected public model asset size.')
        target=root/name
        expected=asset.get('digest','').removeprefix('sha256:')
        if target.exists():
            with target.open('rb') as source:digest=hashlib.file_digest(source,'sha256').hexdigest()
            if target.stat().st_size!=asset['size'] or (expected and digest!=expected):
                raise ValueError('Existing model differs from the public release; it was not overwritten.')
        else:
            temporary=root/(name+'.'+uuid4().hex+'.partial')
            try:
                count=0;hasher=hashlib.sha256()
                with urllib.request.urlopen(asset['browser_download_url'],timeout=30) as source, temporary.open('xb') as output:
                    while chunk:=source.read(1024*1024):
                        count+=len(chunk)
                        if count>asset['size']:raise ValueError('Model exceeded declared size.')
                        output.write(chunk);hasher.update(chunk)
                digest=hasher.hexdigest()
                if count!=asset['size'] or (expected and digest!=expected):raise ValueError('Public model hash/size mismatch.')
                temporary.rename(target)
            except Exception:
                temporary.unlink(missing_ok=True)
                raise
        manifest[name]={'sha256':digest,'bytes':asset['size'],'release_digest_available':bool(expected)}
        print('Verified public voice asset: '+name,flush=True)
    # Public metadata only; no user recordings, memory or keys.
    (root/'asset-manifest.json').write_text(json.dumps(manifest,indent=2),encoding='utf-8')
    print('Kokoro Apache-2.0 model / MIT wrapper; retain upstream licenses when redistributing.',flush=True)


def main():
    from dotenv import load_dotenv
    load_dotenv()
    parser=argparse.ArgumentParser()
    parser.add_argument('--voice',action='store_true');parser.add_argument('--embeddings',action='store_true')
    parser.add_argument('--vision',action='store_true');parser.add_argument('--runtime-dir')
    parser.add_argument('--multilingual-asr',action='store_true')
    parser.add_argument('--asr-size',choices=['small','large-v3-turbo'],default='small')
    args=parser.parse_args()
    if not any((args.voice,args.embeddings,args.vision,args.multilingual_asr)):parser.error('Choose a public model to install.')
    if args.multilingual_asr:
        from huggingface_hub import snapshot_download,model_info
        repository={'small':'Systran/faster-whisper-small','large-v3-turbo':'mobiuslabsgmbh/faster-whisper-large-v3-turbo'}[args.asr_size]
        root=RuntimePaths.discover(args.runtime_dir).models/('whisper-'+args.asr_size+'-multilingual')
        info=model_info(repository,token=False)
        snapshot_download(repository,revision=info.sha,local_dir=root,token=False,
                          allow_patterns=['config.json','model.bin','tokenizer.json','vocabulary.txt','vocabulary.json','preprocessor_config.json'])
        (root/'asher-model-manifest.json').write_text(json.dumps({'repository':info.id,'revision':info.sha,
            'languages':['en','ta'],'training_performed':False}),encoding='utf-8')
        print('Installed public multilingual ASR weights. Owner microphone accuracy remains unverified.',flush=True)
    if args.voice:voice(RuntimePaths.discover(args.runtime_dir).models/'kokoro')
    models=[]
    if args.embeddings:models.append('embeddinggemma')
    if args.vision:models.append('qwen2.5vl:3b')
    for model in models:
        executable=shutil.which('ollama')
        if not executable:raise RuntimeError('Existing Ollama executable is unavailable.')
        environment=dict(os.environ,OLLAMA_HOST='127.0.0.1:11434')
        result=subprocess.run([executable,'pull',model],shell=False,timeout=1800,env=environment)
        if result.returncode:return result.returncode
    return 0

if __name__=='__main__':raise SystemExit(main())
