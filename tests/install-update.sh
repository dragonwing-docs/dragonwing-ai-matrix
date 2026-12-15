#!/usr/bin/env bash
# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
#
# Scenario tests for how install.sh treats existing source checkouts. Every scenario gets its own
# clone of a local fixture upstream and its own HOME, so the real ~/.claude and ~/.dragonwing are
# never touched. Nothing needs the network.
#
# Usage:
#   tests/install-update.sh                               # test this checkout's install.sh
#   INSTALL=/path/to/install.sh tests/install-update.sh   # test another copy
#
# Exit status is 0 when every check passes.

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INSTALL="${INSTALL:-$REPO/install.sh}"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/install-update.XXXXXX")"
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

# Helpers over a scenario named <n>.
clone_dir() { echo "$WORK/$1/sources/qcom-linux-skills"; }
link_file() { echo "$WORK/$1/home/.claude/skills/qcom-device-info/SKILL.md"; }
log_has() { grep -Fq -- "$2" "$WORK/$1.log"; }
log_lacks() { ! grep -Fq -- "$2" "$WORK/$1.log"; }
exit_is() { [ "$(cat "$WORK/$1.exit")" = "$2" ]; }
file_has() { grep -Fq -- "$2" "$1"; }
file_lacks() { ! grep -Fq -- "$2" "$1"; }
head_is() { [ "$(git -C "$(clone_dir "$1")" rev-parse HEAD)" = "$2" ]; }
ref_is() { [ "$(git -C "$(clone_dir "$1")" rev-parse "$2")" = "$3" ]; }  # <name> <ref> <sha>
branch_is() { [ "$(git -C "$(clone_dir "$1")" symbolic-ref --short HEAD)" = "$2" ]; }

# Fixture upstream: one skill on main.
mkdir -p "$WORK/upstream/skills/qcom-device-info"
printf -- '---\nname: qcom-device-info\ndescription: test skill\n---\n\noriginal body\n' \
  >"$WORK/upstream/skills/qcom-device-info/SKILL.md"
git -C "$WORK/upstream" init -q -b main
git -C "$WORK/upstream" add -A
git -C "$WORK/upstream" -c user.name=t -c user.email=t@t commit -qm init

new_env() {  # <name>: a fresh clone of the fixture, plus a HOME for the install
  mkdir -p "$WORK/$1/home"
  git clone -q "$WORK/upstream" "$(clone_dir "$1")"
  git -C "$(clone_dir "$1")" config user.name t
  git -C "$(clone_dir "$1")" config user.email t@t
}
upstream_commit() {  # <message>: a new commit on the fixture's main
  printf -- '\nupstream change: %s\n' "$1" >>"$WORK/upstream/skills/qcom-device-info/SKILL.md"
  git -C "$WORK/upstream" -c user.name=t -c user.email=t@t commit -qam "$1"
}
run_install() {  # <name> [args]: install into the scenario; later args override the defaults
  local n="$1" rc=0
  shift
  # USERPROFILE too: on Windows the installer takes the agents' home from it, not from HOME.
  HOME="$WORK/$n/home" USERPROFILE="$WORK/$n/home" CLAUDE_CONFIG_DIR="" CODEX_HOME="" bash "$INSTALL" --profile board-bringup --skills qcom-device-info \
    --targets claude --host-os linux --sources-dir "$WORK/$n/sources" "$@" \
    >"$WORK/$n.log" 2>&1 || rc=$?
  echo "$rc" >"$WORK/$n.exit"
}

echo "S1 clean clone, upstream ahead: fast-forwards"
new_env s1
upstream_commit "s1"
run_install s1
check "exit 0" exit_is s1 0
check "reports the clone updated" log_has s1 "qcom-linux-skills updated"
check "no warnings" log_lacks s1 "[warn]"
check "new upstream text visible through the symlink" file_has "$(link_file s1)" "upstream change: s1"

echo "S2 clean clone, already current: reports up to date"
new_env s2
run_install s2
check "exit 0" exit_is s2 0
check "reports up to date" log_has s2 "qcom-linux-skills up to date"

echo "S3 uncommitted edit through the symlink is kept"
new_env s3
upstream_commit "s3"
run_install s3
echo "USER EDIT: keep me" >>"$(link_file s3)"
run_install s3
check "exit 0 (warnings do not fail the run)" exit_is s3 0
check "warning names uncommitted changes" log_has s3 "[warn] qcom-linux-skills not updated: uncommitted changes"
check "summary names the source" log_has s3 "Not updated, existing checkouts kept: qcom-linux-skills"
check "summary says done with warnings" log_has s3 "Done with warnings"
check "user edit survives" file_has "$(link_file s3)" "USER EDIT: keep me"
check "clone still on main" branch_is s3 main

echo "S4 committed but unpushed work, and upstream also moved (diverged)"
new_env s4
run_install s4
echo "local change" >>"$(clone_dir s4)/skills/qcom-device-info/SKILL.md"
git -C "$(clone_dir s4)" commit -qam "local unpushed edit"
LOCAL4="$(git -C "$(clone_dir s4)" rev-parse HEAD)"
upstream_commit "s4"
run_install s4
check "exit 0" exit_is s4 0
check "warns about local commits" log_has s4 "local commits not on origin/main"
check "local commit is still in main's history" git -C "$(clone_dir s4)" merge-base --is-ancestor "$LOCAL4" HEAD

echo "S5 committed but unpushed work, upstream unchanged (ahead only)"
new_env s5
git -C "$(clone_dir s5)" commit -q --allow-empty -m "local only"
LOCAL5="$(git -C "$(clone_dir s5)" rev-parse HEAD)"
run_install s5
check "warns about local commits" log_has s5 "local commits not on origin/main"
check "local commit still at HEAD" head_is s5 "$LOCAL5"

echo "S6 clone checked out on a contribution branch"
new_env s6
upstream_commit "s6"
git -C "$(clone_dir s6)" checkout -q -b contribute/qcom-device-info
run_install s6
check "exit 0" exit_is s6 0
check "warns it is on another branch" log_has s6 "checked out at contribute/qcom-device-info instead of main"
check "branch untouched" branch_is s6 contribute/qcom-device-info

echo "S7 fetch fails: the existing checkout still installs"
new_env s7
git -C "$(clone_dir s7)" remote set-url origin "$WORK/does-not-exist"
run_install s7
check "exit 0 (the skill works)" exit_is s7 0
check "warns that the fetch failed" log_has s7 "qcom-linux-skills fetch failed"
check "skill installed and readable" file_has "$(link_file s7)" "original body"

echo "S8 dry run predicts the warning and changes nothing"
new_env s8
run_install s8
echo "DRY EDIT" >>"$(link_file s8)"
upstream_commit "s8"
BEFORE8="$(git -C "$(clone_dir s8)" rev-parse origin/main)"
run_install s8 --dry-run
check "exit 0" exit_is s8 0
check "predicts the uncommitted-changes warning" log_has s8 "would not be updated: uncommitted changes"
check "does not fetch (origin/main unmoved)" ref_is s8 origin/main "$BEFORE8"
check "keeps the user edit" file_has "$(link_file s8)" "DRY EDIT"

echo "S9 dry run on a clean clone predicts a fast-forward and changes nothing"
new_env s9
run_install s9
upstream_commit "s9"
run_install s9 --dry-run
check "predicts a fast-forward" log_has s9 "would fast-forward to origin/main"
check "clone not fast-forwarded" file_lacks "$(clone_dir s9)/skills/qcom-device-info/SKILL.md" "upstream change: s9"

echo "S10 --offline is unchanged: no fetch, no warning"
new_env s10
upstream_commit "s10"
run_install s10 --offline
check "exit 0" exit_is s10 0
check "no warnings" log_lacks s10 "[warn]"
check "not fetched" file_lacks "$(clone_dir s10)/skills/qcom-device-info/SKILL.md" "upstream change: s10"

echo ""
echo "RESULT: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
