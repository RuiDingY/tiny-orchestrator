# Local Consensus

Codex writes. Reviewers must approve the same Git tree. Optional repairs
send blockers back to Codex. Existing changes get review only.

[Skill](skills/local-consensus/SKILL.md) · [Installer](install-skill.sh) · [Guide](GUIDE.md)

## Install

Use a trusted macOS or Linux checkout, Python 3.9+, Git and authenticated
CLIs. The runner is free. You supply CLI quota and cover provider costs.

| Host | Command |
| --- | --- |
| Codex | `sh install-skill.sh codex` |
| Claude Code | `sh install-skill.sh claude` |
| Antigravity and Gemini CLI | `sh install-skill.sh agy` once |

Or use npm for Codex.

```sh
npx skills@1.13.1 add ./skills/local-consensus -g -a codex
```

Try “Use local-consensus to preview a Claude and Codex review” in a new session.

## What leaves your machine

The [runner](skills/local-consensus/scripts/orchestrator.py) uses Python's
standard library with no telemetry or direct network calls. [Agent CLIs](skills/local-consensus/scripts/adapters.py)
may send code to providers. Check nonignored new files for secrets.
Keep CLI safeguards enabled. Optional tests run with your privileges.

## Contributions welcome

Small PRs, zero new dependencies. Test fixes and explain permission or
data sharing changes. Run `python3 -B -m unittest -q`.
