#!/usr/bin/env bash
# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
#
# Fetch the docs' prepare_<board>_ubuntu_flashable.sh, unmodified, from the Dragonwing docs page
# "Flash Ubuntu using QDL" (Ubuntu host tab). That script downloads Canonical's image, dtb.bin,
# rawprogram0.xml and the board's boot firmware and assembles the folder QDL flashes; the
# production image replaces two files in that folder.
#
# Usage: fetch-prepare-script.sh <board> <out-dir>
#   board    iq9075-evk | iq8275-evk  (the slug in the docs URL)
#   out-dir  an empty directory; receives the script and the page as page.md
#
# Prints the source URL, the script's sha256 and the release it pins (image file names and the
# boot firmware URL). Nothing in the script is changed.

set -euo pipefail

BASE=https://dragonwingdocs.qualcomm.com/Ubuntu/devices

die() { printf 'fetch-prepare-script: %s\n' "$*" >&2; exit 1; }

[ "$#" -eq 2 ] || die "usage: $0 <board> <out-dir>"
board=$1 out=$2
[[ $board =~ ^[a-z0-9-]+$ ]] || die "bad board slug: $board"
mkdir -p "$out"
[ -z "$(ls -A "$out")" ] || die "$out is not empty"

url="$BASE/$board/update-software/flash-using-qdl.md"
curl -fsSL --retry 2 -o "$out/page.md" "$url" || die "could not fetch $url (unknown board, or offline?)"

# The script is the first ```bash fence after the "prepare_*_ubuntu_flashable.sh (full script)"
# accordion. It sits inside nested blockquotes ("> ... > "); strip exactly the fence's prefix.
name=$(grep -o -m1 'prepare\\\?_[a-z0-9]*\\\?_ubuntu\\\?_flashable\.sh (full script)' "$out/page.md" | sed 's/\\//g; s/ (full script)//') ||
	die "no prepare_*_ubuntu_flashable.sh accordion on $url: unknown board slug, or the page layout changed"
awk '
	/prepare\\?_[a-z0-9]+\\?_ubuntu\\?_flashable\.sh \(full script\)/ { seen = 1; next }
	seen && !inside && /```bash/ { inside = 1; prefix = substr($0, 1, index($0, "```") - 1); next }
	inside {
		line = $0
		if (index(line, prefix) == 1) line = substr(line, length(prefix) + 1)
		else { p = prefix; sub(/[[:space:]]+$/, "", p); if (index(line, p) == 1) line = substr(line, length(p) + 1) }
		if (line ~ /^```[[:space:]]*$/) exit
		print line
	}
' "$out/page.md" >"$out/$name"

script="$out/$name"
[ -s "$script" ] || die "empty $name block on $url"
[[ $(head -n1 "$script") == '#!/usr/bin/env bash' ]] || die "extracted block does not start with #!/usr/bin/env bash"
grep -q 'Flashable folder ready' "$script" || die "extracted block looks truncated"
chmod +x "$script"

if command -v sha256sum >/dev/null; then sum=$(sha256sum "$script"); else sum=$(shasum -a 256 "$script"); fi

echo "source:  $url"
echo "script:  $script ($(wc -l <"$script" | tr -d ' ') lines)"
echo "sha256:  ${sum%% *}"
echo "pins (edit nothing; a new release means a new docs page or new values here):"
grep -E '^(CANONICAL_BASE|SERVER_IMG_XZ|DESKTOP_IMG_XZ|BOOT_FW_URL_DEFAULT)=' "$script" | sed 's/^/  /'
