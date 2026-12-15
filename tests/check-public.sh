#!/usr/bin/env bash
# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
set -euo pipefail

ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
FIXTURE="$ROOT/skills/.check-public-fixture.md"
C_FIXTURE="$ROOT/skills/.check-public-fixture.c"
LOG="$(mktemp "${TMPDIR:-/tmp}/check-public.XXXXXX")"
trap 'rm -f "$FIXTURE" "$C_FIXTURE" "$LOG"' EXIT

python3 "$ROOT/tools/check-public.py" >/dev/null
printf 'example device: %s.%s.%s.%s\n' 10 20 30 40 >"$FIXTURE"
if python3 "$ROOT/tools/check-public.py" >"$LOG" 2>&1; then
  echo "check-public unexpectedly accepted a private address" >&2
  exit 1
fi
grep -Fq '[QDH082]' "$LOG"
printf 'SDK host %s.%s.%s.%s\n' 10 20 30 40 >"$FIXTURE"
if python3 "$ROOT/tools/check-public.py" >"$LOG" 2>&1; then
  echo "check-public unexpectedly accepted an address after an SDK token" >&2
  exit 1
fi
grep -Fq '[QDH082]' "$LOG"
printf 'Hexagon SDK %s.%s.%s.%s, Hexagon_SDK/Linux/Debian/%s.%s.%s.%s/, QEMU %s.%s.%s.%s\n' \
  6 7 0 0 6 7 0 0 14 0 1 0 >"$FIXTURE"
if ! python3 "$ROOT/tools/check-public.py" >"$LOG" 2>&1; then
  echo "check-public rejected SDK/QEMU version numbers" >&2
  cat "$LOG" >&2
  exit 1
fi
rm -f "$FIXTURE"
printf 'private repo: github.%s/example/repo\n' qualcomm.com >"$FIXTURE"
if python3 "$ROOT/tools/check-public.py" >"$LOG" 2>&1; then
  echo "check-public unexpectedly accepted a private repository URL" >&2
  exit 1
fi
grep -Fq '[QDH083]' "$LOG"
rm -f "$FIXTURE"
printf '/* board at %s.%s.%s.%s */\n' 192 168 1 20 >"$C_FIXTURE"
if python3 "$ROOT/tools/check-public.py" >"$LOG" 2>&1; then
  echo "check-public unexpectedly accepted an address in a C source" >&2
  exit 1
fi
grep -Fq '[QDH082]' "$LOG"
printf '/* ask jdoe@%s */\n' qualcomm.com >"$C_FIXTURE"
if python3 "$ROOT/tools/check-public.py" >"$LOG" 2>&1; then
  echo "check-public unexpectedly accepted a personal email address" >&2
  exit 1
fi
grep -Fq '[QDH085]' "$LOG"
rm -f "$C_FIXTURE"
python3 "$ROOT/tools/check-public.py" >/dev/null
echo "check-public scenarios: PASS"
