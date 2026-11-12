"""Independently verify bundle hashes and frozen model-free text fallback."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asher.release import artifact_manifest


def verify(root, manifest):
    expected = json.loads(Path(manifest).read_text(encoding='utf-8'))
    actual = artifact_manifest(root)
    if actual['files'] != expected['files']:
        raise ValueError('Release file hashes do not match manifest')
    env = {key: value for key, value in os.environ.items()
           if key not in {'OPENAI_API_KEY', 'ASHER_CREDENTIAL_STORE', 'ASHER_ALLOW_REMOTE_OLLAMA'}}
    env.update(ASHER_REASONING_MODE='offline_only', ASHER_ALLOW_CLOUD_REASONING='false',
               ASHER_DRY_RUN='true', ASHER_OLLAMA_URL='http://127.0.0.1:1',
               HF_HUB_OFFLINE='1', TRANSFORMERS_OFFLINE='1')
    with tempfile.TemporaryDirectory(prefix='asher-frozen-smoke-') as directory:
        temporary = Path(directory)
        env['HF_HOME'] = str(temporary / 'empty-model-cache')
        result = subprocess.run([str(Path(root).resolve() / 'ASHER.exe'), '--release-smoke',
            '--runtime-dir', str(temporary / 'profile'), '--report', str(temporary / 'report.json')],
            cwd=temporary, env=env, timeout=60, capture_output=True)
        if result.returncode != 0 or not (temporary / 'report.json').is_file():
            raise RuntimeError('Frozen smoke failed (exit %s); no successful text fallback established' % result.returncode)
        report = json.loads((temporary / 'report.json').read_text())
        if not report.get('passed') or not report.get('dry_run'):
            raise ValueError('Frozen smoke report did not establish dry-run success')
        return {'hashes_verified': True, 'frozen_text_fallback': report}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--manifest', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    try:
        report = verify(args.root, args.manifest)
    except Exception as error:
        print('Release verification failed:', type(error).__name__, str(error) if isinstance(error, RuntimeError) else '', file=sys.stderr)
        return 1
    with args.output.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, indent=2)
    print('Bundle hashes and frozen text fallback verified.')
    return 0


if __name__ == '__main__': raise SystemExit(main())
