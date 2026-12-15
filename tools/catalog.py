# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
"""Catalog loading, validation and profile resolution for dragonwing-hub."""
from __future__ import annotations
import argparse, json, os, re, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
CATALOG_DIR = ROOT / "catalog"

class CatalogError(Exception):
    def __init__(self, code: str, message: str):
        super().__init__(f"[{code}] {message}")
        self.code = code

def load_json(path: Path):
    with path.open(encoding="utf-8") as f:
        return json.load(f)

def load_all(root: Path = ROOT):
    c = root / "catalog"
    return {
        "sources": load_json(c / "sources.json"),
        "catalog": load_json(c / "catalog.json"),
        "mcp": load_json(c / "mcp-servers.json"),
        "profiles": load_json(c / "profiles.json"),
    }

def maps(data):
    return (
        {s["id"]: s for s in data["sources"]["sources"]},
        {s["name"]: s for s in data["catalog"]["skills"]},
        {s["id"]: s for s in data["mcp"]["servers"]},
        {p["id"]: p for p in data["profiles"]["profiles"]},
    )

def host_allowed(entry: dict, host_os: str) -> bool:
    hosts = entry.get("compatibility", {}).get("hostOs")
    return not hosts or host_os in hosts

def resolve_profile(profile_id: str, host_os: str = "linux", data: dict | None = None):
    data = data or load_all()
    sources, skills, servers, profiles = maps(data)
    if profile_id not in profiles:
        raise CatalogError("QDH050", f"catalog/profiles.json: unknown profile {profile_id}")
    visiting, seen = set(), set()
    out_skills, out_servers, skipped = [], [], []
    def add_skill(name):
        if name not in skills:
            raise CatalogError("QDH050", f"catalog/profiles.json: unknown skill {name}")
        if host_allowed(skills[name], host_os):
            if name not in out_skills:
                out_skills.append(name)
        else:
            skipped.append(name)
    def add_server(sid):
        if sid not in servers:
            raise CatalogError("QDH050", f"catalog/profiles.json: unknown mcp server {sid}")
        if host_allowed(servers[sid], host_os) and sid not in out_servers:
            out_servers.append(sid)
    def walk(pid):
        if pid in visiting:
            raise CatalogError("QDH052", f"catalog/profiles.json: include cycle at {pid}")
        if pid in seen:
            return
        if pid not in profiles:
            raise CatalogError("QDH050", f"catalog/profiles.json: unknown included profile {pid}")
        visiting.add(pid)
        p = profiles[pid]
        for inc in p.get("include", []):
            walk(inc)
        for name in p.get("skills", []): add_skill(name)
        for sid in p.get("mcpServers", []): add_server(sid)
        visiting.remove(pid); seen.add(pid)
    walk(profile_id)
    return out_skills, out_servers, skipped

# The baseline profile. Every other profile includes it (check-catalog.py QDH058).
BASE_PROFILE = "base"
# Not a catalog profile: on the command line it stands for every profile (QDH059 reserves it).
ALL_KEYWORD = "all"

class ProfileSelectionError(Exception):
    """The profiles asked for on the command line cannot be installed."""

def split_profile_ids(values) -> list[str]:
    """Flatten --profile values into unique profile IDs, in the order given.

    Accepts what the command line allows: separate arguments ("ubuntu" "ml"), comma lists
    ("ubuntu,ml") or a mix, and ignores stray blanks. A plain string counts as one value.
    """
    if isinstance(values, str):
        values = [values]
    ids: list[str] = []
    for value in values:
        for pid in re.split(r"[,\s]+", value):
            if pid and pid not in ids:
                ids.append(pid)
    return ids

def select_profiles(values, data: dict | None = None) -> list[str]:
    """Decide which profiles to install from raw --profile values.

    An ID that is not in catalog/profiles.json raises ProfileSelectionError, which names it and
    lists the available profiles, so a typo installs nothing. `all` stands for every profile in
    catalog order. `base` is the baseline every other profile includes, so it is kept only when
    it is the sole selection.
    """
    data = data or load_all()
    available = [p["id"] for p in data["profiles"]["profiles"]]
    ids = split_profile_ids(values)
    if not ids:
        raise ProfileSelectionError("No profile given.\nAvailable profiles: "
                                    f"{', '.join(available)}, or {ALL_KEYWORD} for every profile")
    unknown = [pid for pid in ids if pid not in available and pid != ALL_KEYWORD]
    if unknown:
        noun = "profile" if len(unknown) == 1 else "profiles"
        raise ProfileSelectionError(
            f"Cannot install unknown {noun} {', '.join(repr(u) for u in unknown)}.\n"
            f"Available profiles: {', '.join(available)}, or {ALL_KEYWORD} for every profile")
    if ALL_KEYWORD in ids:
        ids = list(available)
    if len(ids) > 1:
        ids = [pid for pid in ids if pid != BASE_PROFILE]
    return ids

def profile_selection_arg(ids: list[str], data: dict | None = None) -> str:
    """The shortest --profile value that selects `ids` again: `all` when it is every profile."""
    data = data or load_all()
    everything = select_profiles([ALL_KEYWORD], data)
    return ALL_KEYWORD if len(ids) > 1 and set(ids) == set(everything) else ",".join(ids)

def _merge_unique(into: list, items) -> None:
    for item in items:
        if item not in into:
            into.append(item)

def resolve_profiles(profile_ids, host_os: str = "linux", data: dict | None = None):
    """resolve_profile() over several profiles, merged into one result without duplicates.

    Order follows the profiles as given, and each profile's own order within that. A skill or
    server that profiles share, or a skill skipped for the host, appears once.
    """
    data = data or load_all()
    out_skills: list[str] = []
    out_servers: list[str] = []
    skipped: list[str] = []
    for pid in split_profile_ids(profile_ids):
        skills, servers, skips = resolve_profile(pid, host_os, data)
        _merge_unique(out_skills, skills)
        _merge_unique(out_servers, servers)
        _merge_unique(skipped, skips)
    return out_skills, out_servers, skipped

SAFE_NAME = re.compile(r"^[a-z0-9][a-z0-9-]*$")

def safe_rel_path(path: str) -> bool:
    """A relative path that stays inside its source checkout."""
    parts = path.replace("\\", "/").split("/")
    return bool(path) and not path.startswith("/") and ":" not in path and ".." not in parts

def source_checkout_path(source: dict, sources_dir: Path):
    return sources_dir / source["id"]

def selected_install_rows(profile_ids, host_os: str, skill_filter: list[str] | None = None):
    data=load_all(); sources, skills, servers, profiles = maps(data)
    wanted, _servers, skipped = resolve_profiles(profile_ids, host_os, data)
    if skill_filter:
        missing=[s for s in skill_filter if s not in skills]
        if missing: raise CatalogError("QDH050", f"unknown skill(s): {', '.join(missing)}")
        wanted=[s for s in wanted if s in skill_filter]
    rows = [(name, skills[name]["source"], skills[name]["path"]) for name in wanted]
    for name, sid, path in rows:
        # Names become directory names under the agent's skills dir, and paths are joined onto a
        # checkout, so neither may climb out of where install.sh puts them.
        if not SAFE_NAME.match(name) or not SAFE_NAME.match(sid) or not safe_rel_path(path):
            raise CatalogError("QDH058", f"unsafe skill entry: name={name!r} source={sid!r} path={path!r}")
    return rows, skipped

RATING_TEXT = {
    "primary": "primary",
    "supported": "supported",
    "limited": "limited",
    "wsl2": "WSL2 only",
    "unsupported": "unsupported",
}
TARGET_TEXT = {
    "ubuntu-24.04-iot": "Ubuntu 24.04 IoT on device",
    "qualcomm-linux": "Qualcomm Linux (QLI)",
    "debian": "Debian (qcom-deb-images)",
    "host-only": "no board required",
}

def _allow_sigpipe():
    """Let `install.sh --list-profiles | head` exit quietly instead of tracing back."""
    try:
        import signal
        signal.signal(signal.SIGPIPE, signal.SIG_DFL)
    except (ImportError, AttributeError, ValueError):
        pass

def print_profiles(host_os: str):
    """Human-readable profile guide, used by `install.sh --list-profiles`."""
    _allow_sigpipe()
    data = load_all()
    for p in data["profiles"]["profiles"]:
        skills, servers, skipped = resolve_profile(p["id"], host_os, data)
        rating = p.get("hostSupport", {}).get(host_os, "unsupported")
        targets = ", ".join(TARGET_TEXT.get(t, t) for t in p.get("targets", [])) or "-"
        plural = lambda n, word: f"{n} {word}" + ("" if n == 1 else "s")
        print(f"  {p['id']}")
        print(f"      {p.get('displayName','')} | level: {p.get('level','any')} | board: {targets}")
        print(f"      on {host_os}: {RATING_TEXT.get(rating, rating)} | "
              f"{plural(len(skills), 'skill')}, {plural(len(servers), 'mcp server')}"
              + (f", {len(skipped)} skipped for this host" if skipped else ""))
        summary = p.get("summary", "")
        while summary:
            cut = summary[:96]
            if len(summary) > 96 and " " in cut:
                cut = cut[:cut.rfind(" ")]
            print(f"      {cut.strip()}")
            summary = summary[len(cut):].strip()
        for goal in p.get("goals", []):
            print(f"        - {goal}")
        print(f"      install: ./install.sh --profile {p['id']}")
        print("")

def print_mcp_hint(profile_ids, host_os: str, repo_dir: str = ".", python: str = "python3"):
    """install.sh only links skills; tell the user how to add the profiles' MCP servers.

    One hint covers every profile given, with each server listed once.
    """
    # Same selection mcp-install.py applies, so the servers named here are the ones it adds.
    data = load_all()
    ids = select_profiles(profile_ids, data)
    _skills, servers, _skipped = resolve_profiles(ids, host_os, data)
    if not servers:
        return
    whose = "this profile's" if len(ids) == 1 else "these profiles'"
    print(f"MCP servers are not added by install.sh. Add {whose} {len(servers)} "
          f"({', '.join(servers)}) to your agent with:")
    print(f"  {python} {repo_dir}/skills/dragonwing-mcp-install/scripts/mcp-install.py --profile {profile_selection_arg(ids, data)} --client claude")
    print("  (use --client codex, cursor, vscode or omp for other agents)")
    print("")

# Files an agent or OS drops into a skill directory on its own; they are not user edits.
DIGEST_IGNORE = {".dragonwing-install", ".git", "__pycache__", ".DS_Store", "Thumbs.db"}

def tree_digest(root: str) -> str:
    """Content hash of a skill directory, used by install.sh to tell its own copies from user edits."""
    import hashlib
    h = hashlib.sha256()
    base = Path(root)
    for dirpath, dirnames, filenames in os.walk(base):
        dirnames[:] = sorted(d for d in dirnames if d not in DIGEST_IGNORE)
        for name in sorted(filenames):
            if name in DIGEST_IGNORE or name.endswith(".pyc"):
                continue
            path = Path(dirpath) / name
            rel = path.relative_to(base).as_posix()
            h.update(rel.encode("utf-8") + b"\0")
            if path.is_symlink():
                h.update(b"link:" + os.readlink(path).encode("utf-8"))
            elif path.is_file():
                h.update(path.read_bytes())
            h.update(b"\0")
    return h.hexdigest()

def main(argv=None):
    # install.sh reads this output with `read`: never emit \r\n, even from a native Windows Python.
    for stream in (sys.stdout, sys.stderr):
        try:
            stream.reconfigure(newline="\n", errors="replace")
        except (AttributeError, ValueError):
            pass
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest="cmd", required=True)
    r=sub.add_parser("resolve")
    r.add_argument("--profile", required=True, action="extend", nargs="+"); r.add_argument("--host-os", required=True)
    r.add_argument("--skills", default="")
    sel=sub.add_parser("select", help="check --profile values; print the profiles to install, comma-separated")
    sel.add_argument("--profile", required=True, action="extend", nargs="+")
    lp=sub.add_parser("profiles")
    lp.add_argument("--host-os", required=True)
    sp=sub.add_parser("source", help="host, repo, defaultBranch and status of one source, tab-separated; - when empty")
    sp.add_argument("--id", required=True)
    dg=sub.add_parser("digest", help="content hash of each directory, one per line")
    dg.add_argument("dirs", nargs="+")
    mh=sub.add_parser("mcp-hint")
    mh.add_argument("--profile", required=True, action="extend", nargs="+"); mh.add_argument("--host-os", required=True)
    mh.add_argument("--repo-dir", default="."); mh.add_argument("--python", default="python3")
    args=p.parse_args(argv)
    if args.cmd == "profiles":
        print_profiles(args.host_os)
        return 0
    if args.cmd == "source":
        src = next((x for x in load_all()["sources"]["sources"] if x["id"] == args.id), None)
        if src is None:
            print(f"unknown source {args.id}", file=sys.stderr); return 1
        print("\t".join(str(src.get(k) or "-") for k in ("host", "repo", "defaultBranch", "status")))
        return 0
    if args.cmd == "digest":
        for d in args.dirs:
            print(tree_digest(d) if os.path.isdir(d) else "-")
        return 0
    try:
        profile_ids = select_profiles(args.profile)
    except ProfileSelectionError as e:
        print(e, file=sys.stderr); return 1
    if args.cmd == "select":
        print(",".join(profile_ids))
        return 0
    if args.cmd == "mcp-hint":
        print_mcp_hint(profile_ids, args.host_os, args.repo_dir, args.python)
        return 0
    if args.cmd == "resolve":
        flt=[x for x in args.skills.split(',') if x]
        try:
            rows, skipped = selected_install_rows(profile_ids, args.host_os, flt or None)
        except CatalogError as e:
            print(e, file=sys.stderr); return 1
        catalog_skills = load_all()["catalog"]["skills"]
        for name in skipped:
            ent=next(s for s in catalog_skills if s["name"]==name)
            print(f"[skip] {name} (requires {','.join(ent.get('compatibility',{}).get('hostOs', []))})", file=sys.stderr)
        filtered=[]
        for row in rows:
            ent=next(s for s in catalog_skills if s["name"]==row[0])
            if ent.get("status") == "unverified-path":
                print(f"[skip] {row[0]} (unverified upstream path)", file=sys.stderr)
                continue
            if ent.get("status") == "removed-upstream":
                print(f"[skip] {row[0]} (removed from its owning repository)", file=sys.stderr)
                continue
            filtered.append(row)
        for row in filtered:
            print("\t".join(row))
    return 0
if __name__ == "__main__":
    raise SystemExit(main())
