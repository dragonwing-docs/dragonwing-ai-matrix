#!/usr/bin/env bash
# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
#
# Install Dragonwing agent skills into the directories your agents read.
#
# Usage:
#   ./install.sh --list-profiles                     # what each profile is for, on this host
#   ./install.sh --profile ubuntu                    # good starting point: Ubuntu on the board, apt
#   ./install.sh --profile qualcomm-linux            # Qualcomm Linux: your own Yocto image, kernel, BSP
#   ./install.sh --profile ubuntu ml                 # several profiles in one run (or ubuntu,ml)
#   ./install.sh --profile all                       # every profile
#   ./install.sh --profile base --targets claude,omp # baseline only, into chosen agents
#   ./install.sh --profile ubuntu --targets project --project DIR
#   ./install.sh --list                              # resolved skill list for the profile(s)
#
# Flags:
#   --profile ID...     one or more profiles from catalog/profiles.json, space- or comma-separated
#                       (default: base). Skills they share are installed once. An unknown ID installs
#                       nothing and lists the valid ones. base is the baseline every profile includes;
#                       all installs every profile.
#   --host-os OS        linux | macos | windows (default: detected from uname)
#   --targets LIST      claude,codex,cursor,omp,project (default: claude,codex,cursor)
#   --project DIR       required with --targets project; installs into DIR/.claude/skills
#   --skills LIST       restrict to named skills within the selected profiles
#   --sources-dir DIR   upstream checkouts (default: ~/.dragonwing/sources)
#   --copy              copy instead of symlink
#   --force             replace existing entries this catalog owns
#   --offline           do not fetch; use existing checkouts
#   --dry-run           print what would happen
#
# Targets:
#   claude -> ~/.claude/skills   codex -> ~/.codex/skills   cursor -> ~/.cursor/skills
#   omp    -> ~/.omp/skills      project -> <project>/.claude/skills
#   CLAUDE_CONFIG_DIR and CODEX_HOME move the claude and codex targets, as they do for the agents.
#
# Needs bash (3.2 or later), git and Python 3.8+ (python3, python or py -3; DRAGONWING_PYTHON
# overrides). On Windows run it from Git Bash; ~ is %USERPROFILE%, where Windows agents look.
#
# Safe to re-run: correct links are left alone, stale links into an old clone are repaired, and
# entries this catalog does not own are never touched without --force. Existing source checkouts
# are never reset: a clean clone on its default branch is fast-forwarded; one with uncommitted or
# local commits is kept as it is and reported with a warning (the exit status stays 0). A source you
# cannot reach (for example a private repo without credentials) only skips its own skills; everything
# else still installs, and the exit status is 1 so scripts notice. Where symlinks cannot be made
# (Windows without Developer Mode, FAT/exFAT or some network drives) skills are copied instead and
# each copy is marked; re-running refreshes marked copies, but never one you have edited.

# Started as `sh install.sh` or from zsh: re-run under bash before any bash syntax is parsed.
if [ -z "${BASH_VERSION:-}" ]; then exec bash "$0" "$@"; fi

set -euo pipefail

REPO_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
MODE=symlink
TARGETS="claude,codex,cursor"
SKILLS=""
PROJECT_DIR=""
PROFILE=""   # comma-joined IDs from every --profile; empty means the default, base
HOST_OS=""
SOURCES_DIR=""
FORCE=0
LIST=0
LIST_PROFILES=0
DRY_RUN=0
OFFLINE=0
HAD_ERR=0
NOT_UPDATED=""
KEPT_COPIES=""
COPY_NOTED=0
MARKER=.dragonwing-install

ok()   { echo "  [ok]   $*"; }
skip() { echo "  [skip] $*"; }
err()  { echo "  [err]  $*"; HAD_ERR=1; }
warn() { echo "  [warn] $*"; }
die()  { echo "$*" >&2; exit 1; }
usage() { sed -n '5,34p' "$0" | sed 's/^# \{0,1\}//'; }

# bash 3.2 portability helpers: membership tests over space-delimited strings,
# instead of bash 4+ associative arrays (see NEED_SRC / FAILED_SRC below).
in_needsrc()  { case " $NEED_SRC "  in *" $1 "*) return 0 ;; *) return 1 ;; esac; }
in_failedsrc() { case " $FAILED_SRC " in *" $1 "*) return 0 ;; *) return 1 ;; esac; }

# The machine this shell runs on, which --host-os does not change.
case "$(uname -s 2>/dev/null || echo unknown)" in
  Linux)                PLATFORM=linux ;;
  Darwin)               PLATFORM=macos ;;
  MINGW*|MSYS*|CYGWIN*) PLATFORM=windows ;;
  *)                    PLATFORM=linux ;;
esac

if [ "$PLATFORM" = windows ]; then
  # Without this, Git Bash's `ln -s` quietly makes a copy. Ask for real Windows symlinks and let
  # ln fail when they are not allowed, so the copy fallback below can mark what it copies.
  export MSYS="${MSYS:+$MSYS }winsymlinks:nativestrict"
  export CYGWIN="${CYGWIN:+$CYGWIN }winsymlinks:nativestrict"
fi

# Where the agents look for ~. Windows agents read %USERPROFILE%, which Git Bash's $HOME can differ from.
AGENT_HOME="${HOME:-}"
if [ "$PLATFORM" = windows ] && [ -n "${USERPROFILE:-}" ] && command -v cygpath >/dev/null 2>&1; then
  AGENT_HOME="$(cygpath -u "$USERPROFILE")"
fi
[ -n "$AGENT_HOME" ] || die "HOME is not set; cannot tell where your agents keep their skills."

while [ $# -gt 0 ]; do
  case "$1" in
    --copy)          MODE=copy; shift ;;
    --force)         FORCE=1; shift ;;
    --list)          LIST=1; shift ;;
    --list-profiles) LIST_PROFILES=1; shift ;;
    --dry-run)       DRY_RUN=1; shift ;;
    --offline)       OFFLINE=1; shift ;;
    --targets)       [ $# -ge 2 ] || die "--targets requires a value"; TARGETS="$2"; shift 2 ;;
    --targets=*)     TARGETS="${1#--targets=}"; shift ;;
    --skills)        [ $# -ge 2 ] || die "--skills requires a value"; SKILLS="$2"; shift 2 ;;
    --skills=*)      SKILLS="${1#--skills=}"; shift ;;
    --project)       [ $# -ge 2 ] || die "--project requires a path"; PROJECT_DIR="$2"; shift 2 ;;
    --project=*)     PROJECT_DIR="${1#--project=}"; shift ;;
    --profile|--profile=*)
      # One or more IDs, space- or comma-separated: --profile ubuntu ml, or --profile ubuntu,ml.
      # Every argument up to the next flag is an ID, and repeating the flag adds to the list.
      _ids=""; [ "$1" = --profile ] || _ids="${1#--profile=}"
      shift
      while [ $# -gt 0 ] && [ "${1#-}" = "$1" ]; do _ids="${_ids:+$_ids,}$1"; shift; done
      [ -n "$_ids" ] || die "--profile requires an id"
      PROFILE="${PROFILE:+$PROFILE,}$_ids" ;;
    --host-os)       [ $# -ge 2 ] || die "--host-os requires a value"; HOST_OS="$2"; shift 2 ;;
    --host-os=*)     HOST_OS="${1#--host-os=}"; shift ;;
    --sources-dir)   [ $# -ge 2 ] || die "--sources-dir requires a path"; SOURCES_DIR="$2"; shift 2 ;;
    --sources-dir=*) SOURCES_DIR="${1#--sources-dir=}"; shift ;;
    --help|-h)       usage; exit 0 ;;
    *)               die "Unknown argument: $1" ;;
  esac
done

[ -n "$HOST_OS" ] || HOST_OS="$PLATFORM"
case "$HOST_OS" in
  linux|macos|windows) ;;
  *) die "--host-os must be linux, macos or windows" ;;
esac
[ -n "$SOURCES_DIR" ] || SOURCES_DIR="$AGENT_HOME/.dragonwing/sources"

[ -n "$PROFILE" ] || PROFILE=base

want_target() {
  case ",${TARGETS}," in
    *,"$1",*) return 0 ;;
    *)        return 1 ;;
  esac
}

for t in ${TARGETS//,/ }; do
  case "$t" in
    claude|codex|cursor|omp|project) ;;
    *) die "Unknown target: '$t' (valid: claude, codex, cursor, omp, project)" ;;
  esac
done

if want_target project; then
  [ -n "$PROJECT_DIR" ] || die "--project is required when using --targets project"
  mkdir -p "$PROJECT_DIR" || die "cannot create project directory $PROJECT_DIR"
  PROJECT_DIR="$(cd "$PROJECT_DIR" && pwd)"
fi

# --------------------------------------------------------------------------- #
# Find a real Python 3.8+. On Windows `python3` is often the Microsoft Store stub, which exits
# without running anything, and python.org installs only `python` and `py`.
# --------------------------------------------------------------------------- #
PY=()
try_python() {
  "$@" -c 'import sys; sys.exit(0 if sys.version_info >= (3, 8) else 1)' >/dev/null 2>&1 || return 1
  PY=("$@")
}
if [ -n "${DRAGONWING_PYTHON:-}" ]; then
  try_python "$DRAGONWING_PYTHON" || die "DRAGONWING_PYTHON=$DRAGONWING_PYTHON is not a working Python 3.8+."
else
  try_python python3 || try_python python || try_python py -3 || die "install.sh needs Python 3.8 or later.
  Install it (Linux: your package manager; macOS: xcode-select --install or python.org;
  Windows: python.org, ticking \"Add python.exe to PATH\"), or point DRAGONWING_PYTHON at one."
fi

# Every helper call goes through here: UTF-8 whatever the console code page, and no \r in what we read.
catalog() {
  PYTHONUTF8=1 PYTHONIOENCODING=utf-8 "${PY[@]}" "$REPO_DIR/tools/catalog.py" "$@" | tr -d '\r'
}

# Check --profile before anything else touches the disk, so a typo in one ID leaves nothing half
# installed. PROFILE becomes the profiles that will really be installed: comma-separated,
# without duplicates, every profile when "all" was listed, and without "base" when other profiles
# (which all include it) were listed too. --list-profiles does not use it.
if [ "$LIST_PROFILES" -eq 0 ]; then
  PROFILE="$(catalog select --profile="$PROFILE")" || exit 1
fi

if [ "$LIST_PROFILES" -eq 1 ]; then
  echo "Dragonwing hub profiles (host OS: $HOST_OS)"
  echo ""
  catalog profiles --host-os "$HOST_OS"
  echo "Board OS guidance: Ubuntu = prebuilt images, apt and on-device builds; a good starting point."
  echo "                   Qualcomm Linux = build your own image with Yocto/meta-qcom; kernel and BSP control."
  echo "Host OS guidance:  Linux is primary; macOS covers the Ubuntu path and docs;"
  echo "                   Windows works for the Ubuntu path, use WSL2 (Ubuntu) for Qualcomm Linux."
  echo "Combine profiles:  ./install.sh --profile ubuntu ml   (one run; shared skills are installed once)"
  echo "Every profile:     ./install.sh --profile all"
  exit 0
fi

# --------------------------------------------------------------------------- #
# Resolve the profile into "<name>\t<source id>\t<relative path>" rows.
# --------------------------------------------------------------------------- #
RESOLVE_CMD=(resolve --profile "$PROFILE" --host-os "$HOST_OS")
[ -n "$SKILLS" ] && RESOLVE_CMD+=(--skills "$SKILLS")
RESOLVE_TMP="$(mktemp)" || { err "cannot create a temporary file"; exit 1; }
trap 'rm -f "$RESOLVE_TMP"' EXIT
if ! catalog "${RESOLVE_CMD[@]}" >"$RESOLVE_TMP"; then exit 1; fi
RESOLVE_OUT=(); while IFS= read -r _line; do if [ -n "$_line" ]; then RESOLVE_OUT+=("$_line"); fi; done <"$RESOLVE_TMP"

if [ "$LIST" -eq 1 ]; then
  if [ "${#RESOLVE_OUT[@]}" -gt 0 ]; then
    printf '%s\n' "${RESOLVE_OUT[@]}" | awk -F '\t' '{printf "  %-44s %s/%s\n", $1, $2, $3}'
  fi
  exit 0
fi

if [ "${#RESOLVE_OUT[@]}" -eq 0 ]; then
  case "$PROFILE" in
    *,*) die "Profiles '${PROFILE//,/, }' select no skills for host OS $HOST_OS." ;;
    *)   die "Profile '$PROFILE' selects no skills for host OS $HOST_OS." ;;
  esac
fi

# --------------------------------------------------------------------------- #
# Fetch each upstream source the selection needs.
# --------------------------------------------------------------------------- #
# bash 3.2 portability: plain space-delimited strings instead of bash 4+ associative arrays.
NEED_SRC=" "
FAILED_SRC=" "
for row in "${RESOLVE_OUT[@]}"; do
  IFS=$'\t' read -r _name sid _rel <<<"$row"
  if [ "$sid" != hub ] && ! in_needsrc "$sid"; then
    NEED_SRC="$NEED_SRC $sid"
  fi
done

# A public clone must fail rather than wait at a password prompt nobody will answer.
export GIT_TERMINAL_PROMPT=0

# Why an existing clone must be left alone, or nothing if it is safe to fast-forward.
# Reads local state only, so a dry run can predict the outcome without fetching.
clone_blocker() {  # <dst> <branch>
  local dst="$1" branch="$2" cur
  cur="$(git -C "$dst" symbolic-ref --quiet --short HEAD 2>/dev/null || true)"
  if [ "$cur" != "$branch" ]; then
    echo "checked out at ${cur:-a detached HEAD} instead of $branch"
  elif ! git -C "$dst" diff --quiet || ! git -C "$dst" diff --cached --quiet; then
    echo "uncommitted changes"
  elif ! git -C "$dst" rev-parse --verify --quiet "origin/$branch" >/dev/null; then
    echo "no origin/$branch to update from"
  elif [ "$(git -C "$dst" rev-list --count "origin/$branch..HEAD")" -ne 0 ]; then
    echo "local commits not on origin/$branch"
  fi
}

# Fast-forward an existing clone to origin/<branch>. It is never reset: anything a
# fast-forward cannot do safely is reported as a warning and the checkout is kept.
update_checkout() {  # <sid> <dst> <branch>
  local sid="$1" dst="$2" branch="$3" before after reason
  reason="$(clone_blocker "$dst" "$branch")"
  if [ -n "$reason" ]; then
    warn "$sid not updated: $reason ($dst). Existing checkout kept."
    NOT_UPDATED="$NOT_UPDATED $sid"
    return
  fi
  before="$(git -C "$dst" rev-parse HEAD)"
  if ! git -C "$dst" merge --ff-only --quiet "origin/$branch"; then
    warn "$sid not updated: could not fast-forward to origin/$branch ($dst). Existing checkout kept."
    NOT_UPDATED="$NOT_UPDATED $sid"
    return
  fi
  after="$(git -C "$dst" rev-parse HEAD)"
  if [ "$before" = "$after" ]; then ok "$sid up to date"; else ok "$sid updated"; fi
}

# Clone with LF line endings whatever the user's core.autocrlf says, so skill scripts still run
# on Windows; the setting is stored in the clone, so later fast-forwards keep it. Older git
# without partial clone gets a full clone.
git_clone() {  # <dst> <git clone args...>
  local dst="$1"
  shift
  git clone -c core.autocrlf=false -c core.eol=lf --filter=blob:none --quiet "$@" "$dst" 2>/dev/null && return 0
  rm -rf "$dst"
  git clone -c core.autocrlf=false -c core.eol=lf --quiet "$@" "$dst"
}

fetch_source() {
  local sid="$1" host repo branch status dst reason
  IFS=$'\t' read -r host repo branch status <<<"$(catalog source --id "$sid")"
  [ "$host" = - ] && host=github.com
  [ "$repo" = - ] && repo=""
  [ "$branch" = - ] && branch=main
  [ "$status" = - ] && status=""
  dst="$SOURCES_DIR/$sid"

  if [ "$status" = placeholder ]; then
    skip "$sid (announced, no repository yet)"
    FAILED_SRC="$FAILED_SRC $sid"
    return
  fi
  if [ -z "$repo" ]; then
    err "$sid has no repository in catalog/sources.json"
    FAILED_SRC="$FAILED_SRC $sid"
    return
  fi
  if ! command -v git >/dev/null 2>&1; then
    err "$sid needs git: install it (macOS: xcode-select --install; Windows: Git for Windows), then re-run"
    FAILED_SRC="$FAILED_SRC $sid"
    return
  fi
  if [ -e "$dst" ] && [ ! -d "$dst/.git" ]; then
    err "$sid: $dst exists but is not a git checkout; move it aside and re-run"
    FAILED_SRC="$FAILED_SRC $sid"
    return
  fi

  if [ "$DRY_RUN" -eq 1 ]; then
    # Predict, do not fetch: a dry run must show the same skips a real run would.
    if [ -d "$dst/.git" ]; then
      reason="$(clone_blocker "$dst" "$branch")"
      if [ -n "$reason" ]; then
        warn "$sid would not be updated: $reason ($dst). Existing checkout kept."
        NOT_UPDATED="$NOT_UPDATED $sid"
      else
        skip "$sid (dry-run, would fast-forward to origin/$branch)"
      fi
    elif [ "$OFFLINE" -eq 1 ]; then
      err "$sid offline checkout missing at $dst"
      FAILED_SRC="$FAILED_SRC $sid"
    elif [ "$host" != github.com ] && ! { command -v gh >/dev/null 2>&1 && gh auth status --hostname "$host" >/dev/null 2>&1; }; then
      err "$sid needs: gh auth login --hostname $host"
      FAILED_SRC="$FAILED_SRC $sid"
    else
      skip "$sid (dry-run, would clone $repo)"
    fi
    return
  fi

  if [ "$OFFLINE" -eq 1 ]; then
    if [ -d "$dst/.git" ]; then
      skip "$sid (offline, using existing checkout)"
    else
      err "$sid offline checkout missing at $dst"
      FAILED_SRC="$FAILED_SRC $sid"
    fi
    return
  fi

  if ! mkdir -p "$SOURCES_DIR"; then
    err "$sid: cannot create $SOURCES_DIR"
    FAILED_SRC="$FAILED_SRC $sid"
    return
  fi

  if [ -d "$dst/.git" ]; then
    if git -C "$dst" fetch --prune --quiet; then
      update_checkout "$sid" "$dst" "$branch"
    else
      # The existing clone still works offline, so its skills stay installed.
      warn "$sid fetch failed; using the existing checkout at $dst."
      NOT_UPDATED="$NOT_UPDATED $sid"
    fi
    return
  fi

  if [ "$host" != github.com ]; then
    # Another GitHub host (e.g. GitHub Enterprise): let gh supply the credentials for it.
    if ! command -v gh >/dev/null 2>&1; then
      err "$sid needs the GitHub CLI: install gh, then gh auth login --hostname $host"
      FAILED_SRC="$FAILED_SRC $sid"
      return
    fi
    if ! gh auth status --hostname "$host" >/dev/null 2>&1; then
      err "$sid needs: gh auth login --hostname $host"
      FAILED_SRC="$FAILED_SRC $sid"
      return
    fi
    if GH_HOST="$host" gh repo clone "$repo" "$dst" -- -c core.autocrlf=false -c core.eol=lf --filter=blob:none --quiet; then
      ok "$sid cloned from $host"
    else
      rm -rf "$dst"
      err "$sid clone failed ($host/$repo); check your access"
      FAILED_SRC="$FAILED_SRC $sid"
    fi
    return
  fi

  if git_clone "$dst" "https://github.com/$repo.git"; then
    ok "$sid cloned"
  else
    rm -rf "$dst"
    err "$sid clone failed (github.com/$repo); check your network or proxy"
    FAILED_SRC="$FAILED_SRC $sid"
  fi
}

for sid in $NEED_SRC; do
  fetch_source "$sid"
done

# <name> <source id> <relative path>: true when none of them can escape the directory it is joined to.
safe_entry() {
  case "$1" in ''|.*|*/*|*\\*) return 1 ;; esac
  case "$2" in ''|.*|*/*|*\\*) return 1 ;; esac
  case "/$3/" in //|*//*|*/../*|*/./*|*\\*) return 1 ;; esac
}

# Keep only rows whose source is actually available; an unreachable source must not
# block the skills that are.
INSTALL_ROWS=()
UNAVAILABLE=0
for row in "${RESOLVE_OUT[@]}"; do
  IFS=$'\t' read -r name sid rel <<<"$row"
  # The resolver already rejects these; check again because the names become paths below.
  if ! safe_entry "$name" "$sid" "$rel"; then
    err "$name: unsafe catalog entry (source $sid, path $rel); skipped"
    UNAVAILABLE=$((UNAVAILABLE + 1))
    continue
  fi
  if in_failedsrc "$sid"; then
    skip "$name (source $sid unavailable)"
    UNAVAILABLE=$((UNAVAILABLE + 1))
  else
    INSTALL_ROWS+=("$row")
  fi
done

if [ "${#INSTALL_ROWS[@]}" -eq 0 ]; then
  echo ""
  die "Nothing to install: every selected skill belongs to a source that could not be fetched."
fi

# --------------------------------------------------------------------------- #
# Link (or copy) the selected skills into each target directory.
# --------------------------------------------------------------------------- #
is_catalog_entry() {
  local path="$1" base
  base="$(basename "$path")"
  grep -qF "\"name\": \"$base\"" "$REPO_DIR/catalog/catalog.json" || return 1
  [ -L "$path" ] || [ -e "$path/SKILL.md" ]
}

# Same directory on disk, however each path is spelled (/tmp vs /private/tmp, /c/ vs C:/).
same_dir() {
  [ -d "$1" ] && [ -d "$2" ] && [ "$(cd "$1" && pwd -P)" = "$(cd "$2" && pwd -P)" ]
}

# Whether <dir> can hold a working directory symlink. Windows needs Developer Mode or admin;
# FAT/exFAT and some network shares cannot do it at all.
can_symlink() {  # <dir>
  local probe="$1/.dragonwing-linktest.$$" rc=1
  mkdir "$probe" 2>/dev/null || return 1
  mkdir "$probe/t" && : >"$probe/t/f"
  if ln -s "$probe/t" "$probe/l" 2>/dev/null && [ -L "$probe/l" ] && [ -f "$probe/l/f" ]; then rc=0; fi
  rm -rf "$probe"
  return "$rc"
}

recorded_digest() {  # <copy>: the digest written when the installer made it
  sed -n 's/^digest=//p' "$1/$MARKER" 2>/dev/null | tr -d '\r' | head -n 1
}

# Copy <src> to <dst> through a temporary name, so a failure never leaves half a skill behind.
copy_entry() {  # <src> <dst>
  local src="$1" dst="$2" tmp digest
  tmp="$dst.dragonwing-tmp.$$"
  rm -rf "$tmp"
  if ! cp -R "$src" "$tmp"; then
    rm -rf "$tmp"
    return 1
  fi
  digest="$(catalog digest "$tmp")" || { rm -rf "$tmp"; return 1; }
  printf 'Copied by dragonwing-ai-matrix install.sh; re-running it refreshes this copy unless you edit it.\nsource=%s\ndigest=%s\n' \
    "$src" "$digest" >"$tmp/$MARKER" || { rm -rf "$tmp"; return 1; }
  if ! { rm -rf "$dst" && mv "$tmp" "$dst"; }; then
    rm -rf "$tmp"
    return 1
  fi
}

install_entry() {  # <src> <dst> <mode>
  local src="$1" dst="$2" mode="$3" name current digests now upstream recorded
  name="$(basename "$dst")"

  if [ "$DRY_RUN" -eq 1 ]; then
    ok "$name -> $src (dry-run$([ "$mode" = copy ] && echo ", copy"))"
    return
  fi
  if [ ! -f "$src/SKILL.md" ]; then
    err "$name - $src has no SKILL.md; the source checkout may be incomplete"
    return
  fi

  if [ -L "$dst" ]; then
    current="$(readlink "$dst")"
    if [ "$mode" = symlink ] && { [ "$current" = "$src" ] || same_dir "$dst" "$src"; }; then
      skip "$name (already linked)"
      return
    fi
    skip "$name (replacing link: $current)"
    rm -f "$dst" || { err "$name - cannot remove the old link $dst"; return; }
  elif [ -e "$dst" ]; then
    if [ -f "$dst/$MARKER" ]; then
      # A copy this installer made: refresh it, unless someone has edited it since.
      recorded="$(recorded_digest "$dst")"
      digests="$(catalog digest "$dst" "$src")" || { err "$name - could not read $dst"; return; }
      now="$(echo "$digests" | sed -n 1p)"
      upstream="$(echo "$digests" | sed -n 2p)"
      if [ -n "$recorded" ] && [ "$now" = "$recorded" ]; then
        if [ "$mode" = copy ] && [ "$now" = "$upstream" ]; then
          skip "$name (copy up to date)"
          return
        fi
      elif [ "$FORCE" -eq 1 ]; then
        skip "$name (replacing your edited copy because --force was passed)"
      else
        warn "$name not updated: $dst was edited after install. Kept as it is (--force replaces it)."
        KEPT_COPIES="$KEPT_COPIES $name"
        return
      fi
    elif [ "$FORCE" -eq 1 ] && is_catalog_entry "$dst"; then
      skip "$name (replacing existing entry because --force was passed)"
    else
      err "$name - $dst exists and was not installed by this script; skipping (use --force to replace catalog entries)"
      return
    fi
    if [ "$mode" = copy ]; then
      if copy_entry "$src" "$dst"; then ok "$name (copy refreshed)"; else err "$name - could not copy into $dst"; fi
      return
    fi
    rm -rf "$dst" || { err "$name - cannot remove $dst (is a file in it open?)"; return; }
  fi

  if [ "$mode" = symlink ]; then
    if ln -s "$src" "$dst" 2>/dev/null && [ -L "$dst" ] && [ -f "$dst/SKILL.md" ]; then
      ok "$name -> $src"
      return
    fi
    # The link failed, or a shell quietly made something else: fall back to a marked copy.
    rm -rf "$dst"
  fi
  if copy_entry "$src" "$dst"; then
    ok "$name (copied)"
  else
    err "$name - could not copy into $dst"
  fi
}

install_into() {
  local dst_dir="$1" label="$2" row name sid rel src checked=0 missing=0 mode="$MODE"
  echo ""
  echo "[$label] Skills -> $dst_dir"
  if [ "$DRY_RUN" -eq 0 ] && ! mkdir -p "$dst_dir" 2>/dev/null; then
    err "$label: cannot create $dst_dir"
    return 0
  fi

  if [ "$mode" = symlink ] && [ "$DRY_RUN" -eq 0 ] && ! can_symlink "$dst_dir"; then
    mode=copy
    warn "$label: symlinks cannot be created in $dst_dir, so skills are copied. Re-run install.sh to update them."
    if [ "$PLATFORM" = windows ] && [ "$COPY_NOTED" -eq 0 ]; then
      warn "On Windows, turn on Developer Mode (Settings > System > For developers) to get links instead."
      COPY_NOTED=1
    fi
  fi

  for row in "${INSTALL_ROWS[@]}"; do
    IFS=$'\t' read -r name sid rel <<<"$row"
    if [ "$sid" = hub ]; then
      src="$REPO_DIR/$rel"
    else
      src="$SOURCES_DIR/$sid/$rel"
    fi
    install_entry "$src" "$dst_dir/$name" "$mode"
  done

  for row in "${INSTALL_ROWS[@]}"; do
    IFS=$'\t' read -r name sid rel <<<"$row"
    checked=$((checked + 1))
    if [ "$DRY_RUN" -eq 0 ] && [ ! -f "$dst_dir/$name/SKILL.md" ]; then
      missing=$((missing + 1))
    fi
  done

  if [ "$missing" -eq 0 ]; then
    ok "$label verified ($checked skills visible$([ "$UNAVAILABLE" -gt 0 ] && echo ", $UNAVAILABLE unavailable"))"
  else
    err "$label verification failed ($missing of $checked skills missing)"
  fi
  return 0
}

echo "Mode: $MODE"
echo "Targets: $TARGETS"
case "$PROFILE" in
  *,*) echo "Profiles: ${PROFILE//,/, }" ;;
  *)   echo "Profile: $PROFILE" ;;
esac
echo "Host OS: $HOST_OS"
echo "Sources: $SOURCES_DIR"
[ -n "$SKILLS" ] && echo "Skills: $SKILLS"
[ -n "$PROJECT_DIR" ] && echo "Project: $PROJECT_DIR"
if [ "$PLATFORM" = linux ] && grep -qi microsoft /proc/version 2>/dev/null; then
  echo "Note: this is WSL, so skills go to the WSL home ($AGENT_HOME). For agents that run on"
  echo "      Windows itself, run install.sh from Git Bash on Windows as well."
fi

if want_target claude; then install_into "${CLAUDE_CONFIG_DIR:-$AGENT_HOME/.claude}/skills" claude; fi
if want_target codex;  then install_into "${CODEX_HOME:-$AGENT_HOME/.codex}/skills"         codex; fi
if want_target cursor; then install_into "$AGENT_HOME/.cursor/skills"                      cursor; fi
if want_target omp;    then install_into "$AGENT_HOME/.omp/skills"                         omp; fi
if want_target project; then install_into "$PROJECT_DIR/.claude/skills"                    project; fi

echo ""
catalog mcp-hint --profile "$PROFILE" --host-os "$HOST_OS" --repo-dir "$REPO_DIR" --python "${PY[*]}" || true
if [ -n "$NOT_UPDATED" ]; then
  echo "Not updated, existing checkouts kept:$NOT_UPDATED. Their skills may be older than upstream."
fi
if [ -n "$KEPT_COPIES" ]; then
  echo "Edited copies kept as they are:$KEPT_COPIES."
fi
if [ "$HAD_ERR" -ne 0 ]; then
  echo "Finished with errors: see the [err] lines above. Installed skills are usable."
  exit 1
fi
if [ -n "$NOT_UPDATED" ] || [ -n "$KEPT_COPIES" ]; then
  echo "Done with warnings: see the [warn] lines above. Restart your agent to pick up new skills."
  exit 0
fi
echo "Done. Restart your agent, or start a new session, to pick up new skills."
