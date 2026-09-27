"""Read-only preflight. No downloads, device recording, model loading or secrets."""
from __future__ import annotations
import argparse
import importlib.util
import json
import os
from pathlib import Path
import platform
import sys
from urllib.request import urlopen
from urllib.error import URLError


def inspect(check_ollama=False):
    root=Path(__file__).resolve().parent
    checks={'python':{'ok':sys.version_info >= (3,11),'detail':platform.python_version()},
            'platform':{'ok':os.name=='nt','detail':platform.system()+' (Windows is required for SAPI/actions)'}}
    for name in ('dotenv','numpy','PySide6','sounddevice','faster_whisper','pyttsx3','speechbrain','torch','torchaudio'):
        checks[name]={'ok':importlib.util.find_spec(name) is not None,'detail':'module discovery only'}
    dependencies=['index.html','bridge.js','companion_scene.js','procedural_character.js',
                  'vendor/three/three.module.min.js','vendor/three/three.core.min.js',
                  'vendor/three/addons/loaders/GLTFLoader.js','vendor/three/addons/utils/BufferGeometryUtils.js',
                  'vendor/three/addons/utils/SkeletonUtils.js','vendor/three-vrm/three-vrm.module.min.js']
    missing=[p for p in dependencies if not (root/'asher/ui/home_companion'/p).is_file()]
    checks['3d_assets']={'ok':not missing,'detail':missing or 'Renderer dependencies present; anime artwork is the default, no anime VRM bundled'}
    checks['wake_mode']={'ok':True,'detail':'Transcript fallback; no neural accuracy claimed'}
    path=os.getenv('ASHER_WAKENET_MANIFEST','').strip()
    if path:
        try:
            from asher.voice.streaming_wake import validate_deployment
            validate_deployment(path)
            checks['wake_mode']={'ok':True,'detail':'Streaming manifest passed integrity/evaluation checks'}
        except Exception as e: checks['wake_mode']={'ok':False,'detail':str(e)}
    if check_ollama:
        try:
            # Fixed loopback endpoint only. Explicitly requested health probe.
            with urlopen('http://127.0.0.1:11434/api/tags',timeout=3) as response:
                data=json.load(response)
            names=[m['name'] for m in data.get('models',[])]
            configured=os.getenv('ASHER_OLLAMA_MODEL','qwen3.5:9b')
            checks['ollama']={'ok':configured in names,'detail':{'configured':configured,'installed':names,'next':'Run SETUP_BRAIN.cmd if the configured model is missing'}}
        except (OSError,ValueError) as e: checks['ollama']={'ok':False,'detail':type(e).__name__}
    return checks

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--ollama',action='store_true')
    args=parser.parse_args()
    try:
        from dotenv import load_dotenv
        load_dotenv(Path(__file__).with_name('.env'))
    except ImportError: pass
    print(json.dumps(inspect(args.ollama),indent=2))
