"""Hash and inspect a public release tree before archive/installer creation."""
import argparse
import importlib.metadata
import json
from pathlib import Path
import subprocess
import sys
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from asher.release import artifact_manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('root', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    repo = Path(__file__).resolve().parents[1]
    report = artifact_manifest(args.root)
    report['release'] = json.loads((repo / 'release.json').read_text())
    report['source_commit'] = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=repo, text=True).strip()
    report['source_dirty'] = bool(subprocess.check_output(['git', 'status', '--porcelain'], cwd=repo, text=True))
    report['python'] = sys.version.split()[0]
    report['packages'] = sorted(({'name': d.metadata['Name'], 'version': d.version}
                                for d in importlib.metadata.distributions()), key=lambda d: d['name'].lower())
    args.output.write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    print('Public artifact inventory passed; files:', len(report['files']))


if __name__ == '__main__': main()
