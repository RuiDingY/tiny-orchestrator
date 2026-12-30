"""Run from a clean, dedicated Git branch. Python 3, no dependencies."""
import subprocess as sp
import sys


def run(*args):
    return sp.check_output(args, stderr=None).decode().strip()


def snapshot():
    run('git', 'add', '-A')
    return run('git', 'write-tree')


def ask(agent, prompt):
    cmd = ['claude', '-p', prompt] if agent == 'Claude' else [
        'codex', 'exec', '--sandbox', 'workspace-write', prompt]
    print(f'\n--- {agent} ---', flush=True)
    result = run(*cmd)
    print(result, flush=True)
    return result


def main():
    if run('git', 'status', '--porcelain'):
        raise SystemExit('Start with a clean, dedicated Git branch.')
    task = ' '.join(sys.argv[1:]) or 'Improve this orchestrator in one small PR.'
    rules = ('Small. Transparent. Safe. Zero runtime dependencies. '
             'Jointly decide the design and PR scope. Keep changes small. '
             'Never push, merge, access secrets, or change global settings. '
             'Preserve bootstrap.py during this run. Run relevant tests.')
    if input('Both CLI agents may read and edit this repository. Continue? [y/N] ') != 'y':
        return
    base = snapshot()
    a = ask('Claude', f'{rules}\n{task}\nPropose a plan only; do not edit.')
    b = ask('Codex', f'{rules}\n{task}\nClaude proposes:\n{a}\nCritique and propose a plan only; do not edit.')
    if snapshot() != base:
        raise SystemExit('Planning changed files; inspect manually.')
    feedback = f'Claude plan:\n{a}\nCodex plan:\n{b}'
    for i in range(5):
        author = ['Claude', 'Codex'][i % 2]
        ask(author, f'{rules}\n{task}\n{feedback}\nImplement or revise one small candidate and test it.')
        tree = snapshot()
        votes = []
        for reviewer in ['Claude', 'Codex']:
            reply = ask(reviewer, f'{rules}\n{task}\nReview staged changes against HEAD and test. Do not edit or stage anything. Candidate tree: {tree}. If acceptable, end with exactly APPROVE {tree}; otherwise explain objections.')
            if snapshot() != tree:
                raise SystemExit('Review changed candidate; inspect manually.')
            votes.append(reply)
        if all(v.splitlines() and v.splitlines()[-1].strip() == f'APPROVE {tree}' for v in votes):
            print(f'Both approved tree {tree}. Inspect git diff --cached; no commit or push performed.')
            return
        feedback = '\n'.join(votes)
    raise SystemExit('No unanimous approval; inspect staged changes.')


if __name__ == '__main__':
    main()
