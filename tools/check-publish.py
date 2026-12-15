#!/usr/bin/env python3
# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
"""Refuse to push maintainer-only content to a repository that is not access-restricted.

`internal/` is maintainer-audience. Committing it is fine while the hub lives on a private or
GitHub Enterprise remote, and NOT fine on a public github.com repository, where every reader gets
it. `.gitattributes export-ignore` does not help here: it only affects `git archive` output, never
what a push publishes.

Run directly, or install as a pre-push hook:

    git config core.hooksPath hooks

Exit status: 0 = safe to push (possibly with a warning), 1 = refuse.
"""
from __future__ import annotations

import argparse
import json
import os
import re
import subprocess
import sys
import urllib.error
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
GUARDED = ("internal",)


def run(cmd: list[str], **kw) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=ROOT, text=True, capture_output=True, **kw)


def tracked_guarded_paths() -> list[str]:
    """Guarded directories that git actually tracks (untracked/ignored ones are safe)."""
    found = []
    for d in GUARDED:
        cp = run(["git", "ls-files", "--", d])
        if cp.returncode == 0 and cp.stdout.strip():
            found.append(d)
    return found


def remote_url(remote: str) -> str | None:
    cp = run(["git", "remote", "get-url", remote])
    return cp.stdout.strip() if cp.returncode == 0 and cp.stdout.strip() else None


def parse_remote(url: str) -> tuple[str, str] | None:
    """-> (host, owner/repo) for https/ssh/scp URLs, or ("", path) for a local remote."""
    url = url.strip()
    if url.startswith("file://") or url.startswith("/") or url.startswith(".") or url.startswith("~"):
        return "", url          # a local path or mirror publishes to nobody
    m = re.match(r"^(?:https?://|ssh://git@|git@)([^/:]+)[/:](.+?)(?:\.git)?/?$", url)
    if not m:
        return None
    return m.group(1), m.group(2)


def visibility(host: str, repo: str) -> tuple[str, str]:
    """-> (verdict, evidence). verdict: public | restricted | unknown."""
    if not host:
        return "restricted", f"local remote {repo}"
    # Authoritative when gh has credentials for the host.
    if run(["gh", "auth", "status", "--hostname", host]).returncode == 0:
        env = dict(os.environ, GH_HOST=host)
        cp = subprocess.run(["gh", "api", f"repos/{repo}", "--jq", ".visibility // (.private|tostring)"],
                            cwd=ROOT, text=True, capture_output=True, env=env)
        if cp.returncode == 0:
            v = cp.stdout.strip()
            if v in ("public", "false"):
                return "public", f"gh api repos/{repo} -> {v}"
            if v:
                return "restricted", f"gh api repos/{repo} -> {v}"
        return "unknown", f"gh api repos/{repo} failed: {cp.stderr.strip().splitlines()[:1]}"

    # No credentials: the unauthenticated API still proves *public* on github.com.
    if host == "github.com":
        try:
            with urllib.request.urlopen(f"https://api.github.com/repos/{repo}", timeout=15) as r:
                data = json.load(r)
            return ("public" if not data.get("private") else "restricted",
                    f"api.github.com/repos/{repo} -> private={data.get('private')}")
        except urllib.error.HTTPError as e:
            if e.code == 404:
                return "unknown", f"api.github.com/repos/{repo} -> 404 (private, or does not exist)"
            return "unknown", f"api.github.com/repos/{repo} -> HTTP {e.code}"
        except Exception as e:  # network off, proxy, DNS
            return "unknown", f"api.github.com unreachable: {e}"

    # A non-github.com host is an enterprise/self-hosted install: access-restricted by construction.
    return "restricted", f"{host} is not github.com (enterprise or self-hosted)"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--remote", default="origin", help="git remote to inspect (default: origin)")
    ap.add_argument("--url", help="inspect this URL instead of a configured remote")
    ap.add_argument("--strict", action="store_true",
                    help="also refuse when visibility cannot be proven restricted")
    args = ap.parse_args()

    guarded = tracked_guarded_paths()
    if not guarded:
        print("check-publish: no maintainer-only paths are tracked; nothing to protect")
        return 0

    url = args.url or remote_url(args.remote)
    if not url:
        print(f"check-publish: no remote '{args.remote}' configured; nothing pushed yet")
        return 0

    parsed = parse_remote(url)
    if not parsed:
        print(f"check-publish: cannot parse remote URL {url!r}; refusing to guess", file=sys.stderr)
        return 1
    host, repo = parsed
    verdict, evidence = visibility(host, repo)
    tracked = ", ".join(f"{d}/" for d in guarded)

    if verdict == "public":
        print(f"""check-publish: REFUSING to push {tracked} to a public repository.

  remote:   {url}
  evidence: {evidence}

{tracked} is maintainer-only. Pushing it to a public repository publishes it to everyone with
read access, and `.gitattributes export-ignore` does not prevent that — it only affects
`git archive` output.

Pick one:

  1. Push to a private or GitHub Enterprise remote instead.

  2. Stop tracking it here and keep the files locally / in a private repo:
       git rm -r --cached internal
       echo 'internal/' >> .gitignore
       git commit -m 'internal: keep maintainer docs out of the public repo'

  3. Deliberate publication, reviewed and signed off:
       git push --no-verify   (or run this check with --url and ignore it)
""", file=sys.stderr)
        return 1

    if verdict == "restricted":
        print(f"check-publish: ok — {tracked} stays access-restricted ({evidence})")
        return 0

    msg = (f"check-publish: cannot prove {url} is access-restricted ({evidence}). "
           f"{tracked} is tracked, so confirm the repository is private before pushing.")
    if args.strict:
        print(msg + " Refusing because --strict was passed.", file=sys.stderr)
        return 1
    print("WARNING: " + msg, file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
