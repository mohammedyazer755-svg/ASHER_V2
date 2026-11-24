"""Owner-run, opt-in neural Tamil model setup; no training or saved credentials."""
from __future__ import annotations
import argparse
import getpass
import hashlib
import json
from pathlib import Path
import subprocess
import sys

sys.path.insert(0,str(Path(__file__).resolve().parents[1]))


def download(root,token):
    from huggingface_hub import model_info,snapshot_download
    repository='ai4bharat/indic-parler-tts'
    info=model_info(repository,token=token)
    snapshot_download(repository,revision=info.sha,local_dir=root,token=token,
        allow_patterns=['*.json','*.safetensors','*.model','*.txt','LICENSE*','README.md'])
    config=json.loads((root/'config.json').read_text(encoding='utf-8'))
    encoder=config.get('text_encoder',{}).get('_name_or_path','google/flan-t5-large')
    if encoder not in {'google/flan-t5-large','google/flan-t5-base','google/t5-v1_1-large'}:
        raise ValueError('The description tokenizer is unsupported; setup stopped without executing model code.')
    encoder_info=model_info(encoder,token=False)
    snapshot_download(encoder,revision=encoder_info.sha,local_dir=root/'description-tokenizer',token=False,
        allow_patterns=['tokenizer*.json','special_tokens_map.json','added_tokens.json','spiece.model','config.json'])
    weights={}
    for path in root.glob('*.safetensors'):
        with path.open('rb') as source:weights[path.name]={'bytes':path.stat().st_size,'sha256':hashlib.file_digest(source,'sha256').hexdigest()}
    if not weights:raise ValueError('Model weights are missing.')
    (root/'asher-model-manifest.json').write_text(json.dumps({'repository':repository,'revision':info.sha,
        'description_tokenizer':encoder,'tokenizer_revision':encoder_info.sha,'weights':weights,
        'speaker':'Jaya','training_performed':False},indent=2),encoding='utf-8')


def install_worker(root):
    python=root/('Scripts/python.exe' if sys.platform=='win32' else 'bin/python')
    if not python.exists():subprocess.run([sys.executable,'-m','venv',str(root)],check=True,timeout=120)
    # Isolated inference environment: do not downgrade the app's HF/tokenizer
    # dependencies to Parler's older, constrained Transformers version.
    subprocess.run([str(python),'-m','pip','install','--disable-pip-version-check',
        '--index-url','https://download.pytorch.org/whl/cpu','torch==2.6.0','torchaudio==2.6.0'],check=True,timeout=1800)
    subprocess.run([str(python),'-m','pip','install','--disable-pip-version-check',
        'parler-tts==0.2.3','transformers==4.46.1','numpy==2.2.6','sentencepiece==0.2.0','protobuf==5.29.5'],check=True,timeout=1800)
    subprocess.run([str(python),'-m','pip','check'],check=True,timeout=30)


def main():
    parser=argparse.ArgumentParser();parser.add_argument('--download',action='store_true')
    parser.add_argument('--install-worker',action='store_true');parser.add_argument('--runtime-dir')
    args=parser.parse_args()
    if not (args.download or args.install_worker):parser.error('Choose --download and/or --install-worker.')
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[1]/'.env')
    from asher.paths import RuntimePaths
    models=RuntimePaths.discover(args.runtime_dir).models
    try:
        if args.download:
            print('First accept the model-access terms at https://huggingface.co/ai4bharat/indic-parler-tts')
            token=getpass.getpass('Hugging Face read token (hidden; used only for this download, never saved): ').strip()
            if not token:raise ValueError('No download credential supplied; nothing was changed.')
            try:download(models/'indic-parler-tts',token)
            finally:token=''
        if args.install_worker:install_worker(models/'tamil-worker')
        print('Local Tamil assets/dependencies prepared. Neural generation and owner listening acceptance still require testing.')
        return 0
    except Exception as error:
        print('Tamil setup did not complete ('+type(error).__name__+'). No credential or model text was logged.',file=sys.stderr)
        return 1


if __name__=='__main__':raise SystemExit(main())
