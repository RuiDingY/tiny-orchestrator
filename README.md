# Local Consensus

Coordinate code reviews across Codex, Claude Code and Antigravity without copy-pasting feedback.

Every reviewer you choose must approve the same version. On new tasks, Codex can fix blockers and request fresh votes. Existing changes get review only.

## Quick start

Requires macOS or Linux, Python 3.9+, Git and authenticated agent CLIs.

```sh
npx skills@1.13.1 add RuiDingY/tiny-orchestrator --skill local-consensus
```

In a new session, ask “Use local-consensus to preview a review by Claude and Codex.”

[Skills.sh](https://skills.sh/ruidingy/tiny-orchestrator/local-consensus) · [Guide](GUIDE.md) · [Shell installer](install-skill.sh) (`sh install-skill.sh codex` from a trusted checkout)

**Privacy** · The local runner uses only Python’s standard library. No telemetry or direct network calls. Agent CLIs may share code, including untracked files, and use your quota. Tests run with your privileges.

**Contributing** · Small PRs welcome. Test fixes, explain permission changes and add no dependencies.
