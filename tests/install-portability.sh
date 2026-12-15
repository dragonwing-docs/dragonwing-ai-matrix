#!/usr/bin/env bash
# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
#
# Scenario tests for install.sh on hosts that are not a tidy Linux box: a Python that writes \r\n
# (native Windows), a `python3` that is only the Microsoft Store stub, a shell whose `ln -s` copies
# (Git Bash), a git configured with core.autocrlf=true, `sh install.sh`, homes with spaces, and the
# agents' own home overrides. Shims on PATH stand in for those hosts, so this runs anywhere, and
# on macOS and Windows CI it also runs against the real thing. Nothing needs the network.
#
# Usage:
#   tests/install-portability.sh                               # test this checkout's install.sh
#   INSTALL=/path/to/install.sh tests/install-portability.sh   # test another copy
#
# Exit status is 0 when every check passes.

set -euo pipefail

REPO="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
INSTALL="${INSTALL:-$REPO/install.sh}"
WORK="$(mktemp -d "${TMPDIR:-/tmp}/install-portability.XXXXXX")"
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

REAL_PY=""
for c in python3 python; do
  if "$c" -c 'import sys; sys.exit(sys.version_info < (3, 8))' >/dev/null 2>&1; then REAL_PY="$(command -v "$c")"; break; fi
done
[ -n "$REAL_PY" ] || { echo "no Python 3.8+ to run the tests with" >&2; exit 1; }

# Scenario layout: $WORK/<n>/home is HOME, $WORK/<n>/sources holds a clone of the fixture.
home_of() { echo "$WORK/$1/home"; }
clone_dir() { echo "$WORK/$1/sources/qcom-linux-skills"; }
skill_dir() { echo "$(home_of "$1")/.claude/skills/qcom-device-info"; }
log_has() { grep -Fq -- "$2" "$WORK/$1.log"; }
log_lacks() { ! grep -Fq -- "$2" "$WORK/$1.log"; }
exit_is() { [ "$(cat "$WORK/$1.exit")" = "$2" ]; }
file_has() { grep -Fq -- "$2" "$1"; }
no_cr() { ! grep -q "$(printf '\r')" "$1"; }
is_link() { [ -L "$1" ]; }
is_copy() { [ ! -L "$1" ] && [ -f "$1/.dragonwing-install" ] && [ -f "$1/SKILL.md" ]; }
no_cr_in_links() {  # every link target under <dir> is free of \r
  local l
  for l in "$1"/*; do
    if [ -L "$l" ]; then case "$(readlink "$l")" in *"$(printf '\r')"*) return 1 ;; esac; fi
  done
}

# Fixture upstream: one skill on main, with a script so line endings can be checked.
mkdir -p "$WORK/upstream/skills/qcom-device-info"
printf -- '---\nname: qcom-device-info\ndescription: test skill\n---\n\noriginal body\n' \
  >"$WORK/upstream/skills/qcom-device-info/SKILL.md"
printf '#!/bin/sh\necho ok\n' >"$WORK/upstream/skills/qcom-device-info/run.sh"
git -C "$WORK/upstream" init -q -b main
git -C "$WORK/upstream" add -A
git -C "$WORK/upstream" -c user.name=t -c user.email=t@t commit -qm init

new_env() {  # <name>: a fresh clone of the fixture, plus a HOME for the install
  mkdir -p "$(home_of "$1")"
  git clone -q "$WORK/upstream" "$(clone_dir "$1")"
}
upstream_commit() {  # <message>: a new commit on the fixture's main
  printf -- '\nupstream change: %s\n' "$1" >>"$WORK/upstream/skills/qcom-device-info/SKILL.md"
  git -C "$WORK/upstream" -c user.name=t -c user.email=t@t commit -qam "$1"
}
# run_as <name> <shell> [env...] -- [args]: install with extra environment; args override defaults.
run_as() {
  local n="$1" shell="$2" rc=0
  shift 2
  local envs=()
  while [ $# -gt 0 ] && [ "$1" != -- ]; do envs+=("$1"); shift; done
  [ $# -gt 0 ] && shift
  env HOME="$(home_of "$n")" USERPROFILE="$(home_of "$n")" CLAUDE_CONFIG_DIR="" CODEX_HOME="" \
    ${envs[@]+"${envs[@]}"} "$shell" "$INSTALL" --profile board-bringup --skills qcom-device-info \
    --targets claude --host-os linux --sources-dir "$WORK/$n/sources" "$@" \
    >"$WORK/$n.log" 2>&1 || rc=$?
  echo "$rc" >"$WORK/$n.exit"
}
run_install() { local n="$1"; shift; run_as "$n" bash -- "$@"; }

# Shims standing in for other hosts.
SHIMS="$WORK/shims"
mkdir -p "$SHIMS/crlf" "$SHIMS/store-stub" "$SHIMS/copying-ln"
# Native Windows Python: \r\n on every line it prints.
cat >"$SHIMS/crlf/python3" <<EOF
#!/usr/bin/env bash
"$REAL_PY" "\$@" | sed 's/\$/\r/'
exit "\${PIPESTATUS[0]}"
EOF
# The Microsoft Store alias: python3 exists but runs nothing; the real one is `python`.
cat >"$SHIMS/store-stub/python3" <<'EOF'
#!/usr/bin/env bash
echo "Python was not found; run without arguments to install from the Microsoft Store" >&2
exit 9009
EOF
printf '#!/usr/bin/env bash\nexec "%s" "$@"\n' "$REAL_PY" >"$SHIMS/store-stub/python"
# Git Bash without native symlinks: `ln -s` succeeds but leaves a copy.
cat >"$SHIMS/copying-ln/ln" <<'EOF'
#!/usr/bin/env bash
if [ "$1" = -s ]; then shift; cp -R "$1" "$2"; else exec /bin/ln "$@"; fi
EOF
chmod +x "$SHIMS"/*/*

echo "P1 Python writes CRLF: links still point at real paths"
new_env p1
run_as p1 bash PATH="$SHIMS/crlf:$PATH" --
check "exit 0" exit_is p1 0
check "skill readable through the link" file_has "$(skill_dir p1)/SKILL.md" "original body"
check "no CR in any link target" no_cr_in_links "$(home_of p1)/.claude/skills"
check "no verification failure" log_lacks p1 "verification failed"

echo "P2 python3 is the Microsoft Store stub: falls back to python"
new_env p2
run_as p2 bash PATH="$SHIMS/store-stub:$PATH" --
check "exit 0" exit_is p2 0
check "skill installed" file_has "$(skill_dir p2)/SKILL.md" "original body"
# On Windows the repo path comes back as D:/a/... from a native Python; either spelling works.
hint_uses_python() {  # prints the hint it got when it is not the expected one
  grep -Eq '^  python [^ ]+/skills/dragonwing-mcp-install/scripts/mcp-install.py ' "$WORK/$1.log" && return 0
  grep -F "mcp-install.py" "$WORK/$1.log" >&2 || true
  return 1
}
check "MCP hint names the Python that worked" hint_uses_python p2

echo "P3 no usable Python: a clear message, nothing written"
new_env p3
run_as p3 bash DRAGONWING_PYTHON="$WORK/no-such-python" --
check "exit 1" exit_is p3 1
check "says what is missing" log_has p3 "is not a working Python 3.8+"
check "no skills directory created" test ! -e "$(home_of p3)/.claude"

echo "P4 started with sh: re-runs itself under bash"
new_env p4
run_as p4 sh --
check "exit 0" exit_is p4 0
check "skill installed" file_has "$(skill_dir p4)/SKILL.md" "original body"

echo "P5 ln -s quietly copies (Git Bash): marked copy, then refreshed on re-run"
new_env p5
run_as p5 bash PATH="$SHIMS/copying-ln:$PATH" --
check "exit 0" exit_is p5 0
check "warns that it copies" log_has p5 "symlinks cannot be created"
check "installed as a marked copy" is_copy "$(skill_dir p5)"
run_as p5 bash PATH="$SHIMS/copying-ln:$PATH" --
check "second run: exit 0" exit_is p5 0
check "second run: copy up to date, no error" log_has p5 "qcom-device-info (copy up to date)"
upstream_commit p5
run_as p5 bash PATH="$SHIMS/copying-ln:$PATH" --
check "upstream change: copy refreshed" log_has p5 "qcom-device-info (copy refreshed)"
check "upstream change: new text visible" file_has "$(skill_dir p5)/SKILL.md" "upstream change: p5"
check "upstream change: still a marked copy" is_copy "$(skill_dir p5)"

echo "P6 an edited copy is kept, and --force replaces it"
new_env p6
run_install p6 --copy
check "first run: exit 0" exit_is p6 0
check "installed as a marked copy" is_copy "$(skill_dir p6)"
echo "USER EDIT: keep me" >>"$(skill_dir p6)/SKILL.md"
mkdir -p "$(skill_dir p6)/__pycache__" && : >"$(skill_dir p6)/__pycache__/x.pyc"
upstream_commit p6
run_install p6 --copy
check "edited: exit 0" exit_is p6 0
check "edited: warns and keeps it" log_has p6 "was edited after install"
check "edited: user edit survives" file_has "$(skill_dir p6)/SKILL.md" "USER EDIT: keep me"
run_install p6 --copy --force
check "--force: exit 0" exit_is p6 0
check "--force: upstream text now visible" file_has "$(skill_dir p6)/SKILL.md" "upstream change: p6"

echo "P7 a copy left by an old install is replaced by a link once links work"
new_env p7
run_install p7 --copy
run_install p7
check "exit 0" exit_is p7 0
check "now a link" is_link "$(skill_dir p7)"

echo "P8 a skill directory you made yourself is never touched"
new_env p8
mkdir -p "$(skill_dir p8)"
echo "MINE" >"$(skill_dir p8)/SKILL.md"
run_install p8
check "exit 1 (reported)" exit_is p8 1
check "names the conflict" log_has p8 "was not installed by this script"
check "your file is untouched" file_has "$(skill_dir p8)/SKILL.md" "MINE"

echo "P9 core.autocrlf=true in the user's git config: a new clone still has LF"
mkdir -p "$WORK/p9/home"
printf '[core]\n\tautocrlf = true\n' >"$WORK/p9/gitconfig"
run_as p9 bash GIT_CONFIG_GLOBAL="$WORK/p9/gitconfig" -- --sources-dir "$WORK/p9/sources-new" --offline
check "offline without a clone reports it" log_has p9 "offline checkout missing"
# The real clone path needs the network; exercise the same git flags against the fixture.
GIT_CONFIG_GLOBAL="$WORK/p9/gitconfig" git clone -q -c core.autocrlf=false -c core.eol=lf "$WORK/upstream" "$WORK/p9/clone"
check "script in the clone has no CR" no_cr "$WORK/p9/clone/skills/qcom-device-info/run.sh"
check "the clone keeps autocrlf=false" test "$(git -C "$WORK/p9/clone" config core.autocrlf)" = false
check "install.sh clones with those flags" grep -q 'git clone -c core.autocrlf=false -c core.eol=lf' "$INSTALL"

echo "P10 spaces in HOME and the sources path"
mkdir -p "$WORK/p 10/home dir"
git clone -q "$WORK/upstream" "$WORK/p 10/src dir/qcom-linux-skills"
rc=0
env HOME="$WORK/p 10/home dir" USERPROFILE="$WORK/p 10/home dir" CLAUDE_CONFIG_DIR="" CODEX_HOME="" \
  bash "$INSTALL" --profile board-bringup --skills qcom-device-info --targets claude,omp --host-os linux \
  --sources-dir "$WORK/p 10/src dir" >"$WORK/p10.log" 2>&1 || rc=$?
echo "$rc" >"$WORK/p10.exit"
check "exit 0" exit_is p10 0
check "claude skill readable" file_has "$WORK/p 10/home dir/.claude/skills/qcom-device-info/SKILL.md" "original body"
check "omp skill readable" file_has "$WORK/p 10/home dir/.omp/skills/qcom-device-info/SKILL.md" "original body"

echo "P11 CLAUDE_CONFIG_DIR and CODEX_HOME move those targets"
new_env p11
run_as p11 bash CLAUDE_CONFIG_DIR="$WORK/p11/claude-cfg" CODEX_HOME="$WORK/p11/codex-home" -- --targets claude,codex
check "exit 0" exit_is p11 0
check "claude skill under CLAUDE_CONFIG_DIR" file_has "$WORK/p11/claude-cfg/skills/qcom-device-info/SKILL.md" "original body"
check "codex skill under CODEX_HOME" file_has "$WORK/p11/codex-home/skills/qcom-device-info/SKILL.md" "original body"

echo ""
echo "RESULT: $PASS passed, $FAIL failed"
[ "$FAIL" -eq 0 ]
