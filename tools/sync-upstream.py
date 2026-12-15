#!/usr/bin/env python3
# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
"""Sync upstream-owned skill metadata from each source repository into catalog/catalog.json.

The owning repository is the source of truth for a skill's description, version, paths and
compatibility; the hub owns profiles, tags, audience and category. This tool overwrites only the
upstream-owned fields, adds new upstream skills with no profile (so check-catalog fails until a
person picks one), and flags skills that disappeared upstream instead of deleting them.

    python3 tools/sync-upstream.py                  # fetch, update catalog, regenerate docs
    python3 tools/sync-upstream.py --check          # exit 1 if the catalog is out of date
    python3 tools/sync-upstream.py --report r.md --problems problems.json
"""
from __future__ import annotations

import argparse
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_CACHE = ROOT / ".dragonwing-cache" / "sources"
DESCRIPTION_LIMIT = 1024

# Fields the owning repository controls. Everything else on a catalog row belongs to the hub.
UPSTREAM_FIELDS = ("displayName", "path", "docPath", "description", "compatibility", "version", "triggers")
COMPAT_FIELDS = ("hostOs", "targetOs", "devkits", "sdks")
TARGET_FIELDS = ("os", "variant", "minVersion")
HOSTS = {"linux", "macos", "windows"}


# --------------------------------------------------------------------------- #
# fetching
# --------------------------------------------------------------------------- #
def git(*args: str, cwd: Path | None = None) -> None:
    subprocess.run(["git", *args], cwd=cwd, check=True, capture_output=True, text=True)


def fetch(source: dict, cache: Path) -> Path:
    """Shallow-fetch the source's default branch into a cache the tool owns outright."""
    dst = cache / source["id"]
    branch = source.get("defaultBranch") or "main"
    url = f"https://github.com/{source['repo']}.git"
    if (dst / ".git").is_dir():
        git("fetch", "--depth", "1", "--quiet", "origin", branch, cwd=dst)
        git("reset", "--hard", "--quiet", "FETCH_HEAD", cwd=dst)
    else:
        cache.mkdir(parents=True, exist_ok=True)
        git("clone", "--depth", "1", "--quiet", "--branch", branch, url, str(dst))
    return dst


def syncable(source: dict) -> bool:
    return (source.get("id") != "hub" and source.get("host") == "github.com"
            and source.get("visibility") == "public" and bool(source.get("repo"))
            and source.get("status") != "placeholder")


# --------------------------------------------------------------------------- #
# reading upstream
# --------------------------------------------------------------------------- #
def unquote(value: str) -> str:
    value = value.strip()
    if len(value) >= 2 and value[0] == value[-1] == '"':
        return value[1:-1].replace('\\"', '"')
    if len(value) >= 2 and value[0] == value[-1] == "'":
        return value[1:-1].replace("''", "'")
    return value


def parse_frontmatter(text: str) -> dict:
    """The SKILL.md frontmatter subset skills use: scalars, folded blocks, one level of nesting."""
    if not text.startswith("---\n"):
        return {}
    end = text.find("\n---", 4)
    lines = text[4:end].splitlines() if end > 0 else []
    out: dict = {}
    i = 0
    while i < len(lines):
        m = re.match(r"^([A-Za-z0-9_-]+):\s*(.*)$", lines[i])
        i += 1
        if not m:
            continue
        key, value = m.group(1), m.group(2).strip()
        block = []
        while i < len(lines) and (lines[i].startswith(" ") or not lines[i].strip()):
            block.append(lines[i])
            i += 1
        if value in (">", ">-", "|", "|-"):
            joiner = "\n" if value.startswith("|") else " "
            out[key] = joiner.join(b.strip() for b in block if b.strip())
        elif value:
            out[key] = unquote(value)
        else:
            nested = {}
            for b in block:
                n = re.match(r"^\s+([A-Za-z0-9_-]+):\s*(.*)$", b)
                if n:
                    nested[n.group(1)] = unquote(n.group(2))
            out[key] = nested
    return out


def clean_compat(compat: dict) -> dict:
    out = {}
    for field in COMPAT_FIELDS:
        if field not in compat:
            continue
        value = compat[field]
        if field == "hostOs":
            value = [h for h in value if h in HOSTS]
        elif field == "targetOs":
            value = [{k: t[k] for k in TARGET_FIELDS if k in t} for t in value]
        elif field == "sdks":
            value = [{k: s[k] for k in ("id", "minVersion") if k in s} for s in value]
        out[field] = value
    return out


def read_upstream(source: dict, checkout: Path, problems: list[dict]) -> dict[str, dict]:
    """name -> upstream-owned fields, from the manifest first and SKILL.md frontmatter second."""
    def problem(skill: str, message: str) -> None:
        problems.append({"source": source["id"], "repo": source["repo"], "skill": skill, "message": message})

    found: dict[str, dict] = {}
    manifest = source.get("catalogFile")
    if manifest and (checkout / manifest).is_file():
        for s in json.loads((checkout / manifest).read_text(encoding="utf-8")).get("skills", []):
            versions = s.get("versions") or [{}]
            latest = versions[-1]
            entry = {"displayName": s.get("displayName"), "description": s.get("description"),
                     "version": latest.get("version"), "path": latest.get("path"),
                     "docPath": latest.get("docPath"), "triggers": s.get("triggers"),
                     "_seed": {"category": s.get("category"), "tags": s.get("tags")}}
            if "compatibility" in latest:
                entry["compatibility"] = clean_compat(latest["compatibility"])
            if not entry["path"] or not (checkout / entry["path"] / "SKILL.md").is_file():
                problem(s["name"], f"{manifest} points at `{entry['path']}`, which has no SKILL.md")
            found[s["name"]] = {k: v for k, v in entry.items() if v is not None}
    elif manifest:
        problem("-", f"catalogFile `{manifest}` is declared in catalog/sources.json but missing upstream")

    root = checkout / (source.get("skillsRoot") or "skills")
    for skill_md in sorted(root.glob("*/SKILL.md")):
        fm = parse_frontmatter(skill_md.read_text(encoding="utf-8"))
        name = fm.get("name") or skill_md.parent.name
        rel = skill_md.parent.relative_to(checkout).as_posix()
        if name != skill_md.parent.name:
            problem(name, f"`{rel}/SKILL.md` frontmatter name does not match its directory")
        desc = fm.get("description", "")
        if len(desc) > DESCRIPTION_LIMIT:
            problem(name, f"`{rel}/SKILL.md` description is {len(desc)} chars (limit {DESCRIPTION_LIMIT})")
        if name in found:
            continue
        if manifest:
            problem(name, f"`{rel}` exists but is not listed in {manifest}")
        # Frontmatter descriptions are agent trigger text, not the one-line catalog summary, so
        # they only seed a new row and never overwrite an existing one.
        entry = {"path": rel, "docPath": f"{rel}/SKILL.md", "_seed": {"description": first_sentence(desc)}}
        version = (fm.get("metadata") or {}).get("version") if isinstance(fm.get("metadata"), dict) else None
        if version:
            entry["version"] = version
        found[name] = entry
    return found


# --------------------------------------------------------------------------- #
# merging
# --------------------------------------------------------------------------- #
def first_sentence(text: str) -> str:
    m = re.match(r"(.+?[.!?])(\s|$)", text)
    return m.group(1) if m else text


def fit_description(text: str) -> str:
    if len(text) <= DESCRIPTION_LIMIT:
        return text
    cut = text[:DESCRIPTION_LIMIT - 1]
    stop = cut.rfind(". ")
    return cut[:stop + 1] if stop > DESCRIPTION_LIMIT // 2 else cut.rstrip() + "…"


def merge(catalog: dict, source_id: str, upstream: dict[str, dict]) -> dict:
    """Apply upstream fields in place; return what changed for the report."""
    rows = {s["name"]: s for s in catalog["skills"] if s["source"] == source_id}
    changes = {"added": [], "removed": [], "updated": {}}
    for name, up in upstream.items():
        seed = up.pop("_seed", {})
        row = rows.get(name)
        if row is None:
            row = {"name": name, "displayName": up.get("displayName", name), "source": source_id,
                   "path": up["path"], "docPath": up["docPath"],
                   "description": fit_description(up.get("description") or seed.get("description") or name),
                   "audience": ["developers"], "category": seed.get("category") or "general",
                   "tags": seed.get("tags") or [], "profiles": [],
                   "compatibility": up.get("compatibility", {}), "version": up.get("version", "0.1")}
            if up.get("triggers"):
                row["triggers"] = up["triggers"]
            catalog["skills"].append(row)
            changes["added"].append(name)
            continue
        diffs = []
        for field in UPSTREAM_FIELDS:
            if field not in up:
                continue
            value = up[field]
            if field == "description":
                if len(value) > DESCRIPTION_LIMIT:
                    continue  # keep the hub's shortened copy; the problem is reported upstream
            if row.get(field) != value:
                row[field] = value
                diffs.append(field)
        if row.get("status") == "removed-upstream":
            del row["status"]
            diffs.append("status")
        if diffs:
            changes["updated"][name] = diffs
    for name, row in rows.items():
        if name not in upstream and row.get("status") != "removed-upstream":
            row["status"] = "removed-upstream"
            changes["removed"].append(name)
    return changes


# --------------------------------------------------------------------------- #
# reporting
# --------------------------------------------------------------------------- #
def render_report(results: list[tuple[dict, dict]], problems: list[dict], failures: list[str]) -> str:
    L = ["## Upstream skill sync", ""]
    for source, ch in results:
        if not (ch["added"] or ch["removed"] or ch["updated"]):
            continue
        L += [f"### {source['displayName']} (`{source['repo']}`)", ""]
        for name in ch["added"]:
            L.append(f"- **new** `{name}` — needs a profile in `catalog/profiles.json` and the row's `profiles`")
        for name in ch["removed"]:
            L.append(f"- **removed upstream** `{name}` — drop it from `catalog/catalog.json` and every profile")
        for name, fields in ch["updated"].items():
            L.append(f"- `{name}`: {', '.join(fields)}")
        L.append("")
    if problems:
        L += ["### Problems in the owning repositories", ""]
        for p in problems:
            L.append(f"- `{p['repo']}` / `{p['skill']}`: {p['message']}")
        L.append("")
    if failures:
        L += ["### Sources that could not be fetched", ""] + [f"- {f}" for f in failures] + [""]
    L += ["New or removed skills fail `check-catalog.py` (QDH051 / QDH056) until a person resolves "
          "them; that is intentional. Hub-owned fields (profiles, tags, audience, category) are never "
          "overwritten.", ""]
    return "\n".join(L)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--source", action="append", help="limit to these source ids")
    ap.add_argument("--cache", type=Path, default=DEFAULT_CACHE, help="where upstream clones live")
    ap.add_argument("--offline", action="store_true", help="use existing clones in --cache, do not fetch")
    ap.add_argument("--check", action="store_true", help="change nothing; exit 1 if the catalog is stale")
    ap.add_argument("--no-regen", action="store_true", help="do not run tools/gen-readme.py afterwards")
    ap.add_argument("--report", type=Path, help="write a Markdown summary (for the PR body)")
    ap.add_argument("--problems", type=Path, help="write upstream problems as JSON (for issue filing)")
    ap.add_argument("--root", type=Path, default=ROOT, help=argparse.SUPPRESS)
    args = ap.parse_args()

    catalog_path = args.root / "catalog" / "catalog.json"
    sources = json.loads((args.root / "catalog" / "sources.json").read_text(encoding="utf-8"))["sources"]
    original = catalog_path.read_text(encoding="utf-8")
    catalog = json.loads(original)

    results, problems, failures = [], [], []
    for source in sources:
        if not syncable(source) or (args.source and source["id"] not in args.source):
            continue
        checkout = args.cache / source["id"]
        if not args.offline:
            try:
                checkout = fetch(source, args.cache)
            except subprocess.CalledProcessError as e:
                failures.append(f"`{source['id']}` ({source['repo']}): {(e.stderr or '').strip() or e}")
                continue
        if not checkout.is_dir():
            failures.append(f"`{source['id']}`: no checkout at {checkout}")
            continue
        upstream = read_upstream(source, checkout, problems)
        if not upstream:
            failures.append(f"`{source['id']}`: no skills found upstream; leaving its rows alone")
            continue
        results.append((source, merge(catalog, source["id"], upstream)))

    rendered = json.dumps(catalog, indent=2) + "\n"
    stale = rendered != original
    if args.report:
        args.report.write_text(render_report(results, problems, failures), encoding="utf-8")
    if args.problems:
        args.problems.write_text(json.dumps(problems, indent=2) + "\n", encoding="utf-8")
    for f in failures:
        print(f"sync-upstream: {f}", file=sys.stderr)

    if args.check:
        print("sync-upstream: catalog is " + ("STALE" if stale else "up to date"))
        return 1 if stale else 0
    if stale:
        catalog_path.write_text(rendered, encoding="utf-8")
        if not args.no_regen:
            subprocess.run([sys.executable, str(args.root / "tools" / "gen-readme.py")], check=True)
    summary = ", ".join(f"{s['id']}: +{len(c['added'])} -{len(c['removed'])} ~{len(c['updated'])}"
                        for s, c in results)
    print(f"sync-upstream: {summary or 'no syncable sources'}; {len(problems)} upstream problem(s)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
