#!/usr/bin/env bash
# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
#
# Scenario tests for skills/dragonwing-hub-contribute/scripts/contribute.sh. Each scenario gets a
# throwaway clone of this checkout's HEAD, a bare local remote and its own HOME, so nothing is
# pushed and the real agent directories are never touched. The gh CLI is stubbed; nothing needs
# the network.
#
# Usage:
#   tests/contribute-routing.sh   # exit 0 when every check passes

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SCRIPT_REL="skills/dragonwing-hub-contribute/scripts/contribute.sh"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/contribute-routing.XXXXXX")"
trap 'rm -rf "$WORK"' EXIT
PASS=0
FAIL=0

check() {  # <description> <command...>
  local desc="$1"
  shift
  if "$@"; then
    echo "  PASS: $desc"
    PASS=$((PASS + 1))
  else
    echo "  FAIL: $desc"
    FAIL=$((FAIL + 1))
  fi
}

hub() { echo "$WORK/$1/hub"; }
log_has() { grep -Fq -- "$2" "$WORK/$1.log"; }
log_lacks() { ! grep -Fq -- "$2" "$WORK/$1.log"; }
exit_is() { [ "$(cat "$WORK/$1.exit")" = "$2" ]; }
branch_exists() { git -C "$(hub "$1")" rev-parse --verify --quiet "refs/heads/$2" >/dev/null; }
no_branches() { [ "$(git -C "$(hub "$1")" branch --list 'contribute/*' | wc -l | tr -d ' ')" = 0 ]; }
on_branch() { [ "$(git -C "$(hub "$1")" symbolic-ref --short HEAD)" = "$2" ]; }
fresh_commit() { [ "$(git -C "$(hub "$1")" rev-parse HEAD)" != "$(cat "$WORK/$1/base")" ]; }
last_files_are() { [ "$(git -C "$(hub "$1")" show --name-only --format= HEAD | paste -sd, -)" = "$2" ]; }
last_subject_is() { [ "$(git -C "$(hub "$1")" log -1 --format=%s)" = "$2" ]; }
# The message checks only count when the script actually made a commit.
body_has_real_blank_line() {
  fresh_commit "$1" && git -C "$(hub "$1")" log -1 --format=%B | grep -q '^$'
}
body_lacks_literal_escape() {
  fresh_commit "$1" && ! git -C "$(hub "$1")" log -1 --format=%B | grep -Fq '\n'
}
trailers_in_order() {  # Assisted-by must come before Signed-off-by
  local body a s
  fresh_commit "$1" || return 1
  body="$(git -C "$(hub "$1")" log -1 --format=%B)"
  a="$(printf '%s\n' "$body" | grep -n '^Assisted-by:' | cut -d: -f1 || true)"
  s="$(printf '%s\n' "$body" | grep -n '^Signed-off-by:' | cut -d: -f1 || true)"
  [ -n "$a" ] && [ -n "$s" ] && [ "$a" -lt "$s" ]
}

# A fresh hub clone for scenario <n>, with this checkout's script copied in, a bare remote for
# --pr, and a HOME whose agent skill directory links into the clone the way install.sh does.
new_hub() {
  local n="$1" h inherited
  h="$(hub "$n")"
  mkdir -p "$WORK/$n/home/.claude/skills"
  git clone -q "$REPO" "$h"
  # Start from a main branch at HEAD, and drop the branch the clone inherits from this checkout,
  # so that "no contribute/* branch" means what it says. A pull_request checkout is a detached
  # merge commit, so there may be no branch to inherit.
  inherited="$(git -C "$h" symbolic-ref --quiet --short HEAD || true)"
  git -C "$h" checkout -q -B main
  if [ -n "$inherited" ] && [ "$inherited" != main ]; then git -C "$h" branch -q -D "$inherited"; fi
  git -C "$h" config user.name t
  git -C "$h" config user.email t@t
  cp "$REPO/$SCRIPT_REL" "$h/$SCRIPT_REL"
  # Commit the script under test as the baseline, so the clone starts clean.
  git -C "$h" add -- "$SCRIPT_REL"
  git -C "$h" commit -q --allow-empty -m "test setup: script under test"
  git init -q --bare "$WORK/$n/remote.git"
  # GitHub Actions checks out a shallow repository; permit that fixture history in the local bare remote.
  git -C "$WORK/$n/remote.git" config receive.shallowUpdate true
  git -C "$h" remote set-url origin "$WORK/$n/remote.git"
  git -C "$h" push -q -u origin main
  git -C "$h" rev-parse HEAD >"$WORK/$n/base"
  ln -s "$h/skills/dragonwing-hub-install" "$WORK/$n/home/.claude/skills/dragonwing-hub-install"
  ln -s "$h/skills/dragonwing-hub-contribute" "$WORK/$n/home/.claude/skills/dragonwing-hub-contribute"
}
# Run the installed copy of the script, the way an agent does through its skill directory.
run_contribute() {  # <name> [args]
  local n="$1" rc=0
  shift
  HOME="$WORK/$n/home" PATH="$WORK/$n/bin:$PATH" \
    bash "$WORK/$n/home/.claude/skills/dragonwing-hub-contribute/scripts/contribute.sh" "$@" \
    >"$WORK/$n.log" 2>&1 || rc=$?
  echo "$rc" >"$WORK/$n.exit"
}
stub_gh() {  # <name>: a gh that records its arguments and succeeds
  mkdir -p "$WORK/$1/bin"
  printf '#!/bin/sh\nprintf "%%s\\n" "$@" >"%s/gh-args"\necho https://example.invalid/pr/1\n' "$WORK/$1" \
    >"$WORK/$1/bin/gh"
  chmod +x "$WORK/$1/bin/gh"
}

echo "T1 installed copy, hub skill edited: commits only that skill, with a clean message"
new_hub t1
echo "tightened wording" >>"$(hub t1)/skills/dragonwing-hub-install/SKILL.md"
run_contribute t1 --skill dragonwing-hub-install --summary "tighten wording"
check "exit 0" exit_is t1 0
check "branch created from the hub" on_branch t1 contribute/dragonwing-hub-install
check "commit touches only the skill" last_files_are t1 skills/dragonwing-hub-install/SKILL.md
check "subject is skills/<name>: <summary>" last_subject_is t1 "skills/dragonwing-hub-install: tighten wording"
check "body has real line breaks, not a literal \\n" body_lacks_literal_escape t1
check "body has a blank line before the trailers" body_has_real_blank_line t1
check "Assisted-by comes before Signed-off-by" trailers_in_order t1

echo "T2 unrelated uncommitted changes in the hub: refuses, commits nothing"
new_hub t2
echo "tightened wording" >>"$(hub t2)/skills/dragonwing-hub-install/SKILL.md"
echo "not mine" >"$(hub t2)/docs/unrelated-notes.md"
run_contribute t2 --skill dragonwing-hub-install --summary "tighten wording"
check "exit 1" exit_is t2 1
check "explains that unrelated changes block the commit" log_has t2 "unrelated changes"
check "no branch created" no_branches t2
check "unrelated file left alone" test -f "$(hub t2)/docs/unrelated-notes.md"

echo "T3 nothing changed in the skill: refuses"
new_hub t3
run_contribute t3 --skill dragonwing-hub-install --summary "nothing"
check "exit 1" exit_is t3 1
check "says there is nothing to contribute" log_has t3 "no changes"
check "no branch created" no_branches t3

echo "T4 contribution branch already exists: refuses before touching the tree"
new_hub t4
git -C "$(hub t4)" branch contribute/dragonwing-hub-install
echo "tightened wording" >>"$(hub t4)/skills/dragonwing-hub-install/SKILL.md"
run_contribute t4 --skill dragonwing-hub-install --summary "tighten wording"
check "exit 1" exit_is t4 1
check "says the branch exists" log_has t4 "already exists"
check "stays on main" on_branch t4 main

echo "T5 skill from an upstream source that declares a contribution skill: hands off"
new_hub t5
mkdir -p "$WORK/t5/sources/qcom-linux-skills/skills/qcom-device-info"
echo "x" >"$WORK/t5/sources/qcom-linux-skills/skills/qcom-device-info/SKILL.md"
run_contribute t5 --skill qcom-device-info --sources-dir "$WORK/t5/sources" \
  --installed "$WORK/t5/sources/qcom-linux-skills/skills/qcom-device-info"
check "exit 0" exit_is t5 0
check "names the handoff skill" log_has t5 "handoff: qcom-skills-contribute"
check "no branch created" no_branches t5

echo "T6 upstream source with no contribution skill: stops and says where to go"
new_hub t6
mkdir -p "$WORK/t6/sources/imsdk-skills/skills/qimsdk-deploy"
echo "x" >"$WORK/t6/sources/imsdk-skills/skills/qimsdk-deploy/SKILL.md"
run_contribute t6 --skill qimsdk-deploy --sources-dir "$WORK/t6/sources" \
  --installed "$WORK/t6/sources/imsdk-skills/skills/qimsdk-deploy"
check "exit 1 (not routed)" exit_is t6 1
check "says no contribution skill is declared" log_has t6 "declares no contribution skill"
check "points at the source repository" log_has t6 "qualcomm/qimsdk-agentic-skills"
check "no branch created in the hub" no_branches t6

echo "T7 installed skill that does not resolve to this hub: refuses"
new_hub t7
mkdir -p "$WORK/t7/elsewhere/dragonwing-hub-install"
echo "x" >"$WORK/t7/elsewhere/dragonwing-hub-install/SKILL.md"
run_contribute t7 --skill dragonwing-hub-install --installed "$WORK/t7/elsewhere/dragonwing-hub-install"
check "exit 1" exit_is t7 1
check "says it is not in this hub" log_has t7 "not in this hub checkout"
check "no branch created" no_branches t7

echo "T8 --pr: pushes the branch and opens the PR against the hub repository"
new_hub t8
stub_gh t8
echo "tightened wording" >>"$(hub t8)/skills/dragonwing-hub-install/SKILL.md"
run_contribute t8 --skill dragonwing-hub-install --summary "tighten wording" --pr
check "exit 0" exit_is t8 0
check "branch pushed to the remote" git -C "$WORK/t8/remote.git" rev-parse --verify --quiet refs/heads/contribute/dragonwing-hub-install
check "gh targets the hub repository" grep -Fq "dragonwing-docs/dragonwing-ai-matrix" "$WORK/t8/gh-args"
check "gh uses the pushed branch as head" grep -Fq "contribute/dragonwing-hub-install" "$WORK/t8/gh-args"

echo "T9 default branch with an unpushed commit: refuses to publish prior work"
new_hub t9
git -C "$(hub t9)" commit -q --allow-empty -m "unrelated prior commit"
echo "tightened wording" >>"$(hub t9)/skills/dragonwing-hub-install/SKILL.md"
run_contribute t9 --skill dragonwing-hub-install --summary "tighten wording"
check "exit 1" exit_is t9 1
check "requires main to match origin/main" log_has t9 "must match origin/main"
check "no contribution branch created" no_branches t9

echo ""
echo "RESULT: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
