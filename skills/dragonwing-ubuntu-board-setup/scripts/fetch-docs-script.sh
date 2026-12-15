#!/usr/bin/env bash
# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
#
# Fetch install_ppa_pkgs.sh, unmodified, from the Dragonwing docs page
# "Install Required Software Packages" for a board, so the skill always runs what the docs publish.
#
# Usage: fetch-docs-script.sh <board> <out-dir>
#   board    iq9075-evk | iq8275-evk  (the slug in the docs URL)
#   out-dir  an empty directory; receives install_ppa_pkgs.sh and the page as page.md
#
# Prints the source URL, the script's sha256, the package lists the script installs (read from
# its PKG_LIST+=( ... ) blocks) and its other commands, tagged Desktop or Server where the script
# branches on the build type. Nothing in the script is changed.

set -euo pipefail

BASE=https://dragonwingdocs.qualcomm.com/Ubuntu/devices

die() { printf 'fetch-docs-script: %s\n' "$*" >&2; exit 1; }

[ "$#" -eq 2 ] || die "usage: $0 <board> <out-dir>"
board=$1 out=$2
[[ $board =~ ^[a-z0-9-]+$ ]] || die "bad board slug: $board"
mkdir -p "$out"
[ -z "$(ls -A "$out")" ] || die "$out is not empty"

url="$BASE/$board/Install_required_software_packages.md"
curl -fsSL --retry 2 -o "$out/page.md" "$url" || die "could not fetch $url (unknown board, or offline?)"

# The script is the first ```bash fence after the "install_ppa_pkgs.sh script:" heading.
awk '
	/install\\?_ppa\\?_pkgs\.sh script:/ { seen = 1; next }
	seen && !inside && /^```bash/        { inside = 1; next }
	inside && /^```[[:space:]]*$/        { exit }
	inside                               { print }
' "$out/page.md" >"$out/install_ppa_pkgs.sh"

script="$out/install_ppa_pkgs.sh"
[ -s "$script" ] || die "no install_ppa_pkgs.sh block on $url: unknown board slug, or the page layout changed"
[[ $(head -n1 "$script") == '#!/bin/bash'* ]] || die "extracted block does not start with #!/bin/bash"
grep -q '^main "\$@"' "$script" || die "extracted block looks truncated (no main \"\$@\")"
chmod +x "$script"

if command -v sha256sum >/dev/null; then sum=$(sha256sum "$script"); else sum=$(shasum -a 256 "$script"); fi

echo "source:  $url"
echo "script:  $script ($(wc -l <"$script" | tr -d ' ') lines)"
echo "sha256:  ${sum%% *}"
echo "packages, by the comment or function that adds them:"
awk '
	/^[a-z_]+\(\)/                         { where = $1 }
	/^[[:space:]]*#/ && !inlist            { note = $0; sub(/^[[:space:]]*#[[:space:]]*/, "", note) }
	/PKG_LIST\+=\(/                        { inlist = 1; pkgs = ""; next }
	inlist && /^[[:space:]]*\)/            { printf "  [%s]%s:%s\n", where, (note == "" ? "" : " " note), pkgs; inlist = 0; note = ""; next }
	inlist                                 { gsub(/[[:space:]]+/, " "); pkgs = pkgs $0 }
' "$script"
# Everything else the script does (PPAs, upgrades, files, reboot), tagged with the build branch
# it sits in, as the script tests for ubuntu-desktop.
echo "other steps, in script order:"
awk '
	/^[a-z_]+\(\)/                                  { where = $1; branch = "" }
	/^[[:space:]]*if .*ubuntu-desktop/              { branch = "Desktop"; next }
	/^[[:space:]]*else/ && branch == "Desktop"      { branch = "Server"; next }
	/^[[:space:]]*fi([[:space:]]|$)/                { branch = ""; next }
	/^[[:space:]]*(sudo |grep -qxF|sleep )/ {
		line = $0; sub(/^[[:space:]]+/, "", line); sub(/[[:space:]]+$/, "", line)
		printf "  [%s]%s %s\n", where, (branch == "" ? "" : " " branch ":"), line
	}
' "$script"
