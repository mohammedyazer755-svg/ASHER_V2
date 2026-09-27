"""Connect an installed local Ollama model, verify a real ASHER reply, then save it."""
from __future__ import annotations
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import time
import urllib.request
from urllib.parse import urlparse

ROOT = Path(__file__).resolve().parent

def save_model(path: Path, model: str) -> None:
    if not re.fullmatch(r'[A-Za-z0-9_.:/-]+', model):
        raise ValueError('Invalid model name')
    old = path.read_text(encoding='utf-8-sig') if path.exists() else ''
    lines = [line for line in old.splitlines() if not re.match(r'^\s*(?:export\s+)?ASHER_OLLAMA_MODEL\s*=', line)]
    lines.append('ASHER_OLLAMA_MODEL=' + model)
    if path.exists():
        backup = path.with_name(path.name + '.backup-' + str(time.time_ns()))
        shutil.copy2(path, backup)
    temporary = path.with_name(path.name + '.tmp')
    temporary.write_text('\n'.join(lines) + '\n', encoding='utf-8')
    os.replace(temporary, path)

def model_names(base: str) -> list[str]:
    with urllib.request.urlopen(base + '/api/tags', timeout=4) as response:
        data = json.load(response)
    return sorted({m['name'] for m in data.get('models', []) if isinstance(m.get('name'), str)})

def main() -> int:
    from dotenv import load_dotenv
    load_dotenv(ROOT / '.env')
    from asher.config import AsherConfig
    config = AsherConfig.load()
    base = config.ollama_url
    if urlparse(base).hostname not in {'localhost', '127.0.0.1', '::1'}:
        print('This setup only configures local Ollama. Your remote settings were preserved.')
        return 1
    try:
        names = model_names(base)
    except (OSError, ValueError):
        binary = shutil.which('ollama')
        installed = Path(os.getenv('LOCALAPPDATA', '.')) / 'Programs/Ollama/ollama.exe'
        if binary is None and installed.is_file():
            binary = str(installed)
        if binary is None:
            print('Install Ollama from https://ollama.com/download/windows, then run SETUP_BRAIN.cmd again.')
            return 1
        print('Starting local Ollama...')
        subprocess.Popen([binary, 'serve'], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        for _ in range(20):
            time.sleep(.5)
            try:
                names = model_names(base)
                break
            except (OSError, ValueError):
                continue
        else:
            print('Ollama did not become ready. Open Ollama from Start, then retry.')
            return 1
    if not names:
        print('No model installed. In a terminal run: ollama pull qwen2.5:3b')
        print('Then run SETUP_BRAIN.cmd again. Model download is about 1.9 GB.')
        return 1
    print('\nInstalled models (choose a local chat/instruct model):')
    for index, name in enumerate(names, 1):
        print(f'  {index}. {name}')
    default = names.index(config.ollama_model) + 1 if config.ollama_model in names else 1
    raw = input(f'Model number [Enter = {default}]: ').strip()
    index = int(raw) if raw else default
    if not 1 <= index <= len(names):
        raise ValueError('Choose a listed model number')
    model = names[index - 1]
    print(f'Testing {model} with the actual ASHER planner. First model load may take a while...')
    from asher.brain.providers import OllamaProvider
    from asher.tools.registry import ToolRegistry
    from asher.security.policy import PolicyEngine
    from asher.security.confirmations import ConfirmationStore
    from asher.security.audit import AuditLog
    import tempfile
    with tempfile.TemporaryDirectory() as directory:
        registry = ToolRegistry(policy=PolicyEngine(), confirmations=ConfirmationStore(), audit=AuditLog(Path(directory)/'audit.jsonl'))
        answer = OllamaProvider(base, model, timeout=120).plan(
            'Explain machine learning in one short sentence. Do not use any tools.',
            context={}, tool_schemas=[], registry=registry)
        if not answer.response.strip() or answer.steps:
            raise ValueError('Model did not produce the requested conversation reply')
        print('ASHER test reply:', answer.response)
    save_model(ROOT / '.env', model)
    print('Connected and saved. Restart ASHER using START_ASHER_SHARED.cmd.')
    return 0

if __name__ == '__main__':
    try:
        raise SystemExit(main())
    except (Exception, KeyboardInterrupt) as error:
        print(f'Setup did not complete: {error}')
        raise SystemExit(1)
