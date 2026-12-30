"""Snapshot the working tree without staging user files."""
import json
import os
from pathlib import Path
import subprocess
import tempfile


def run(*args):
    return subprocess.check_output(args).decode().strip()


def snapshot():
    with tempfile.TemporaryDirectory() as directory:
        env = dict(os.environ, GIT_INDEX_FILE=os.path.join(directory, 'index'))
        for args in [('read-tree', 'HEAD'), ('add', '-A'), ('write-tree',)]:
            tree = subprocess.check_output(['git', *args], env=env)
        return tree.decode().strip()


def save(path, state):
    with tempfile.NamedTemporaryFile('w', dir=path.parent, delete=False) as f:
        json.dump(state, f, indent=2)
        f.write('\n')
    os.replace(f.name, path)


def state_path():
    if run('git', 'rev-parse', '--show-prefix'):
        raise SystemExit('Run from the repository root.')
    return Path(run('git', 'rev-parse', '--git-dir')) / 'tiny-orchestrator.json'
