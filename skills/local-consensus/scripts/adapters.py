"""Fixed CLI arguments. Configuration selects providers, never shell commands."""
import contextlib
import signal
import json
import os
import subprocess
from pathlib import Path


def command(provider, edit):
    if provider == 'codex':
        return ['codex', 'exec', '--ephemeral', '--sandbox',
                'workspace-write' if edit else 'read-only', '-']
    if provider == 'agy':
        return ['agy', '--sandbox', *([] if edit else ['--mode', 'plan']), '--print']
    if provider == 'claude':
        return ['claude', *([] if edit else ['--permission-mode', 'plan']),
                '--no-session-persistence', '-p']
    raise ValueError(f'Unknown provider: {provider}')


def policy(path):
    cfg = json.loads(Path(path).read_text())
    agents = cfg['agents']
    if not isinstance(agents, dict) or set(cfg) != {
            'agents', 'implementer', 'advisors', 'reviewers', 'required', 'paused'}:
        raise ValueError('Invalid agent policy')
    for name, spec in agents.items():
        if not name.isidentifier() or set(spec) != {'provider', 'calls'}:
            raise ValueError(f'Invalid agent: {name}')
        command(spec['provider'], False)
        if type(spec['calls']) is not int or spec['calls'] < 0:
            raise ValueError(f'Invalid call limit for {name}')
    if cfg['implementer'] not in agents:
        raise ValueError('Unknown implementer')
    for role in ('advisors', 'reviewers', 'required', 'paused'):
        names = cfg[role]
        if not isinstance(names, list) or len(names) != len(set(names)) or set(names) - agents.keys():
            raise ValueError(f'Invalid {role}')
    if not cfg['required'] or set(cfg['required']) - set(cfg['reviewers']):
        raise ValueError('Require at least one reviewer, all scheduled')
    return cfg


@contextlib.contextmanager
def process(args, io=subprocess.PIPE, **kw):
    with subprocess.Popen(args, stdin=io, stdout=io, stderr=subprocess.PIPE, start_new_session=True,
                          env=dict(os.environ, TINY_ORCHESTRATOR_CHILD='1'), **kw) as proc:
        try:
            yield proc
        finally:
            with contextlib.suppress(ProcessLookupError):
                os.killpg(proc.pid, signal.SIGKILL)


def ask(provider, prompt, edit=False):
    args = command(provider, edit)
    if provider == 'agy':
        args += ['', '--input-format', 'stream-json', '--output-format', 'stream-json']
        prompt = json.dumps(dict(event='user', message=dict(content=prompt))) + '\n'
    with process(args, text=True) as proc:
        out, err = proc.communicate(prompt, timeout=900 if edit else 240)
        if proc.returncode:
            raise subprocess.CalledProcessError(proc.returncode, args, stderr=err)
    if provider == 'agy':
        try:
            result = json.loads(out.rstrip().split('\n')[-1])['result']
            out = result['response'] if result['status'] == 'SUCCESS' else ''
        except (TypeError, KeyError):
            raise ValueError('Invalid agy result')
    if not isinstance(out, str) or not out.strip():
        raise ValueError('Empty response')
    return out.rstrip('\n')
