#!/usr/bin/env bash
# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
set -euo pipefail

SKILL=""
SUMMARY="update skill"
OPEN_PR=0
SOURCES_DIR="${HOME}/.dragonwing/sources"
INSTALLED=""

while [ $# -gt 0 ]; do
  case "$1" in
    --skill|--summary|--sources-dir|--installed)
      [ $# -ge 2 ] || { echo "$1 needs a value" >&2; exit 1; } ;;
  esac
  case "$1" in
    --skill) SKILL="$2"; shift 2 ;;
    --summary) SUMMARY="$2"; shift 2 ;;
    --pr) OPEN_PR=1; shift ;;
    --sources-dir) SOURCES_DIR="$2"; shift 2 ;;
    --installed) INSTALLED="$2"; shift 2 ;;
    *) echo "unknown arg: $1" >&2; exit 1 ;;
  esac
done

[ -n "$SKILL" ] || { echo "--skill is required" >&2; exit 1; }
case "$SKILL" in
  *[!a-z0-9-]*|'') echo "invalid skill name: $SKILL" >&2; exit 1 ;;
esac

if [ -z "$INSTALLED" ]; then
  for d in "$HOME/.claude/skills" "$HOME/.codex/skills" "$HOME/.cursor/skills" "$HOME/.omp/skills"; do
    [ -e "$d/$SKILL" ] && INSTALLED="$d/$SKILL" && break
  done
fi
[ -n "$INSTALLED" ] || { echo "skill not installed in known targets: $SKILL" >&2; exit 1; }
[ -e "$INSTALLED" ] || { echo "installed skill path does not exist: $INSTALLED" >&2; exit 1; }

# Python's realpath is portable across macOS and Linux; BSD readlink has no -f.
REAL="$(python3 - "$INSTALLED" <<'PY'
import os, sys
print(os.path.realpath(sys.argv[1]))
PY
)"
# Resolve physical parents because agents invoke this script through a symlinked skill directory.
ROOT="$(cd -P "$(dirname "${BASH_SOURCE[0]}")" && cd -P ../../.. && pwd -P)"
SID="hub"
for src in "$SOURCES_DIR"/*; do
  [ -d "$src" ] || continue
  src_real="$(cd -P "$src" && pwd -P)"
  case "$REAL" in "$src_real"/*) SID="$(basename "$src")" ;; esac
done
if [ "$SID" = hub ] && [ "$REAL" != "$ROOT/skills/$SKILL" ]; then
  echo "installed skill $SKILL is not in this hub checkout ($ROOT); it resolves to $REAL" >&2
  exit 1
fi

echo "source: $SID"
IFS='|' read -r CONTRIB OWNER_REPO OWNER_HOME <<<"$(python3 - "$ROOT" "$SID" <<'PY'
import json, sys
root, sid = sys.argv[1:]
s = next((x for x in json.load(open(root + '/catalog/sources.json'))['sources'] if x['id'] == sid), None)
if s is None:
    raise SystemExit(f'unknown catalog source: {sid}')
print('|'.join(str(s.get(k) or '') for k in ('contributeSkill', 'repo', 'homepage')))
PY
)"

# Upstream changes belong upstream. Hand off when possible; otherwise stop with an actionable URL.
if [ "$SID" != hub ]; then
  if [ -z "$CONTRIB" ]; then
    echo "source $SID declares no contribution skill; open the change in its repository: $OWNER_REPO ($OWNER_HOME)" >&2
    exit 1
  fi
  echo "handoff: $CONTRIB"
  exit 0
fi

IFS='|' read -r HUB_REPO HUB_BASE <<<"$(python3 - "$ROOT" <<'PY'
import json, sys
s = next(x for x in json.load(open(sys.argv[1] + '/catalog/sources.json'))['sources'] if x['id'] == 'hub')
print('|'.join([s['repo'], s.get('defaultBranch') or 'main']))
PY
)"
CURRENT_BRANCH="$(git -C "$ROOT" symbolic-ref --quiet --short HEAD 2>/dev/null || true)"
if [ "$CURRENT_BRANCH" != "$HUB_BASE" ]; then
  echo "start contributions from $HUB_BASE, not ${CURRENT_BRANCH:-a detached HEAD}" >&2
  exit 1
fi
if ! git -C "$ROOT" rev-parse --verify --quiet "origin/$HUB_BASE" >/dev/null \
  || [ "$(git -C "$ROOT" rev-parse HEAD)" != "$(git -C "$ROOT" rev-parse "origin/$HUB_BASE" 2>/dev/null)" ]; then
  echo "$HUB_BASE must match origin/$HUB_BASE before creating a contribution branch" >&2
  exit 1
fi

BRANCH="contribute/$SKILL"
if [ -z "$(git -C "$ROOT" status --porcelain -- "skills/$SKILL")" ]; then
  echo "no changes to contribute: skills/$SKILL matches the hub" >&2
  exit 1
fi
UNRELATED="$(git -C "$ROOT" status --porcelain -- . ":(exclude)skills/$SKILL")"
if [ -n "$UNRELATED" ]; then
  echo "unrelated changes in $ROOT; commit or stash them first so this commit stays atomic:" >&2
  printf '%s\n' "$UNRELATED" >&2
  exit 1
fi
if git -C "$ROOT" rev-parse --verify --quiet "refs/heads/$BRANCH" >/dev/null; then
  echo "branch $BRANCH already exists; check it out, rename it or delete it first" >&2
  exit 1
fi

git -C "$ROOT" checkout -q -b "$BRANCH"
git -C "$ROOT" add -- "skills/$SKILL"
WHY="Why: route the skill update through the owning Dragonwing hub source."
TRAILER="Assisted-by: ${AGENT_NAME:-agent}:${MODEL_VERSION:-unknown}"
printf 'skills/%s: %s\n\n%s\n\n%s\n' "$SKILL" "$SUMMARY" "$WHY" "$TRAILER" \
  | git -C "$ROOT" commit -s -F -

if [ "$OPEN_PR" -eq 1 ]; then
  git -C "$ROOT" push -q -u origin "$BRANCH"
  gh pr create --repo "$HUB_REPO" --base "$HUB_BASE" --head "$BRANCH" \
    --title "skills/$SKILL: $SUMMARY" --body "$WHY"
fi
