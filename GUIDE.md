# Local Consensus guide

## Run

[Install](README.md) with absolute paths under `$CODEX_HOME` (default ~/.codex),
~/.claude or ~/.gemini. Move incomplete copies outside skills before retrying.
Use `$local-consensus` in Codex or `/local-consensus` in Claude Code or
Antigravity. Gemini can host. Google votes require agy.

Preview from a trusted Git root after shell installation for Codex.

```sh
run="${CODEX_HOME:-$HOME/.codex}/skills/local-consensus/scripts"
python3 -EsB "$run/orchestrator.py" --config "$run/pair.json" --preview --repairs 2 -- "Fix one issue"
python3 -EsB "$run/orchestrator.py" --config "$run/trio.json" --preview --review-existing -- "Review changes"
```

Remove `--preview` to launch. Default policy is the target's agents.json.
Protect runner and Git metadata. Avoid concurrent edits, sparse checkouts
and submodules. Staging stays intact. Inspect `git diff HEAD TREE`.

## Limits

[Review order](skills/local-consensus/SKILL.md) follows policy. Caps include
all roles, failures and retries. Reviews use text diffs up to 60,000 bytes.
Codex uses workspace-write for edits and read-only otherwise. Claude and
sandboxed agy review in plan mode. Drift checks cannot prevent side effects.

One printable line per vote, with full tree ID and no second verdict word.
`APPROVE TREE` and `APPROVE_WITH_NOTE TREE suggestion` approve.
`BLOCK TREE reason` requires clearance on revision. Invalid votes prevent
approval. `--gate` stops at nonapproval or a missing required vote.

New tasks allow 0–3 repairs (default 0) and optional `--unittest` discovery.
Writers can receive blockers or assertion failure notices. The last 4,000
stderr characters stay local. Empty suites, ambiguous skip counts, errors,
timeouts and missing results stop execution. Tests run unsandboxed in a temporary export.
External symlinks stop testing. Ignored files and Git metadata are absent.

## Recovery

```sh
python3 -EsB "$run/orchestrator.py" --status
python3 -EsB "$run/orchestrator.py" --config "$run/pair.json" --resume --unpause Claude
```

Status reports history without verifying files. Failed calls pause agents.
Resume with identical runner, policy, HEAD, index and files. Inspect drift.
Archive private Git state `tiny-orchestrator.json` before fresh runs or after
incomplete replies. Save `git diff --binary HEAD TREE` externally before
objects expire. No automatic commit, push, merge or rollback.
