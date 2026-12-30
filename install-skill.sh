#!/bin/sh
set -eu
unset CDPATH
: "${HOME:?set HOME}"
cd -- "$(dirname -- "$0")/skills/local-consensus/scripts"
[ "$#" -eq 1 ] || set -- invalid
case "$1" in
    codex) root="${CODEX_HOME:-$HOME/.codex}/skills" ;;
    claude) root="$HOME/.claude/skills" ;;
    gemini|agy) root="$HOME/.gemini/skills" ;;
    *) echo 'Usage: sh install-skill.sh codex|claude|gemini|agy' >&2; exit 2 ;;
esac
case "$root" in
    /*) ;;
    *) echo 'Absolute paths required.' >&2; exit 2 ;;
esac
dst="$root/local-consensus"
host=$1
set -- orchestrator.py adapters.py git_ops.py pair.json trio.json codex-agy.json final.json
for f in "$@" ../SKILL.md ../agents/openai.yaml; do
    [ -f "$f" ] || { echo "Missing $f" >&2; exit 1; }
done
umask 077
mkdir -p "$root"
mkdir "$dst" || exit 1
mkdir "$dst/scripts"
cp "$@" "$dst/scripts/"
if [ "$host" = codex ]; then mkdir "$dst/agents"; cp ../agents/openai.yaml "$dst/agents/"; fi
cp ../SKILL.md "$dst/"
printf 'Installed %s\n' "$dst"
