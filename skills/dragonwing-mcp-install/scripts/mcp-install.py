#!/usr/bin/env python3
# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
from __future__ import annotations

import argparse
import json
import os
import platform
import re
import shutil
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CLIENTS = ("claude", "codex", "cursor", "omp", "project", "vscode")


class AlreadyConfigured(SystemExit):
    """The client already has this server id; --profile skips it instead of failing."""


def load_server(sid: str) -> dict | None:
    with (ROOT / "catalog/mcp-servers.json").open(encoding="utf-8") as f:
        data = json.load(f)
    return next((server for server in data["servers"] if server["id"] == sid), None)


def host() -> str:
    name = platform.system().lower()
    return {"linux": "linux", "darwin": "macos", "windows": "windows"}.get(
        name, "windows" if "mingw" in name else name
    )


# Configs already backed up in this run: a --profile run writes the same file once per
# server, and a second copy would replace the pre-run backup with a half-updated config.
_backed_up: set[str] = set()


def backup(path: Path) -> None:
    key = os.path.realpath(path)
    if path.exists() and key not in _backed_up:
        shutil.copy2(path, str(path) + ".bak")
    _backed_up.add(key)


def atomic_write(path: Path, text: str) -> None:
    """Replace a config only after its complete new contents are safely written."""
    # Write through a symlinked config (e.g. dotfiles repos) instead of replacing the link.
    path = Path(os.path.realpath(path))
    fd, temporary = tempfile.mkstemp(prefix=f".{path.name}.", dir=path.parent)
    temp_path = Path(temporary)
    try:
        if path.exists():
            os.chmod(temp_path, path.stat().st_mode)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(text)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temp_path, path)
    except BaseException:
        temp_path.unlink(missing_ok=True)
        raise


def merge_json(
    path: Path, sid: str, entry: dict, force: bool = False, *, container: str = "mcpServers"
) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    if path.exists():
        with path.open(encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = {}
    servers = data.setdefault(container, {})
    if not isinstance(servers, dict):
        raise SystemExit(f"refusing to modify {path}: {container} is not an object")
    if sid in servers and not force:
        raise AlreadyConfigured(f"refusing to overwrite existing server id {sid} in {path}")
    backup(path)
    servers[sid] = entry
    atomic_write(path, json.dumps(data, indent=2) + "\n")


def strip_toml_server_tables(text: str, sid: str) -> tuple[str, bool]:
    """Remove one Codex server table and all its child tables, preserving every other table."""
    kept: list[str] = []
    dropping = False
    found = False
    prefixes = (f"mcp_servers.{sid}", f'mcp_servers."{sid}"', f"mcp_servers.'{sid}'")
    table_header = re.compile(r"^\s*\[([^\[\]]+)\]\s*(?:#.*)?$")
    for line in text.splitlines(keepends=True):
        match = table_header.match(line)
        if match:
            name = match.group(1).strip()
            dropping = any(name == prefix or name.startswith(prefix + ".") for prefix in prefixes)
            found = found or dropping
        if not dropping:
            kept.append(line)
    return "".join(kept), found


def merge_toml(path: Path, sid: str, entry: dict, force: bool = False) -> None:
    """Add or replace exactly one Codex MCP table without leaving stale child tables."""
    path.parent.mkdir(parents=True, exist_ok=True)
    old = path.read_text(encoding="utf-8") if path.exists() else ""
    kept, found = strip_toml_server_tables(old, sid)
    if found and not force:
        raise AlreadyConfigured(f"refusing to overwrite existing server id {sid} in {path}")
    backup(path)
    header = f"[mcp_servers.{sid}]"
    # json.dumps quoting is a valid TOML basic string for these ASCII values.
    block = f"{header}\ntype = {json.dumps(entry['type'])}\nurl = {json.dumps(entry['url'])}\n"
    text = (kept.rstrip() + "\n\n" if kept.strip() else "") + block
    atomic_write(path, text)


def profile_servers(profiles: list[str]) -> list[str]:
    """Every server the profiles resolve to on this host, baseline included, each listed once.

    `profiles` is the raw --profile value: IDs as separate arguments, comma lists, or both.
    """
    sys.path.insert(0, str(ROOT / "tools"))
    from catalog import (
        CatalogError,
        ProfileSelectionError,
        resolve_profiles,
        select_profiles,
    )

    try:
        ids = select_profiles(profiles)
        return resolve_profiles(ids, host())[1]
    except (CatalogError, ProfileSelectionError) as exc:
        raise SystemExit(str(exc)) from exc


def install(sid: str, args: argparse.Namespace) -> None:
    server = load_server(sid)
    if not server:
        raise SystemExit(f"unknown server: {sid}")
    if args.client != "project" and args.client not in server.get("clients", []):
        raise SystemExit(f"{sid} does not advertise support for client {args.client}")

    current_host = host()
    allowed = server.get("compatibility", {}).get("hostOs", [])
    if allowed and current_host not in allowed:
        raise SystemExit(f"{sid} refused: host {current_host} not in {allowed}")
    if server.get("notes"):
        print(f"note: {server['notes']}")

    entry = {"type": server["transport"], "url": server["url"]}
    home = Path.home()
    project = Path(args.project).resolve()
    if args.client == "claude":
        merge_json(home / ".claude.json", sid, entry, args.force)
    elif args.client == "omp":
        merge_json(home / ".omp/agent/mcp.json", sid, entry, args.force)
    elif args.client == "project":
        merge_json(project / ".mcp.json", sid, entry, args.force)
    elif args.client == "cursor":
        merge_json(project / ".cursor/mcp.json", sid, entry, args.force)
    elif args.client == "vscode":
        merge_json(project / ".vscode/mcp.json", sid, entry, args.force, container="servers")
    elif args.client == "codex":
        merge_toml(home / ".codex/config.toml", sid, entry, args.force)
    print(f"installed {sid} into {args.client}")


def main() -> int:
    parser = argparse.ArgumentParser()
    which = parser.add_mutually_exclusive_group(required=True)
    which.add_argument("--server", help="one server id from catalog/mcp-servers.json")
    which.add_argument(
        "--profile",
        action="extend",
        nargs="+",
        metavar="ID",
        help="every server in one or more profiles, space- or comma-separated "
        "(e.g. base for the docs servers, ubuntu ide, or all for every profile)",
    )
    parser.add_argument("--client", required=True, choices=CLIENTS)
    parser.add_argument("--project", default=".")
    parser.add_argument("--force", action="store_true")
    # Kept so existing commands keep working; board OS no longer gates installation.
    parser.add_argument("--yes-target-os", action="store_true", help=argparse.SUPPRESS)
    args = parser.parse_args()

    if args.server:
        install(args.server, args)
        return 0
    servers = profile_servers(args.profile)
    if not servers:
        raise SystemExit(f"profile {', '.join(args.profile)} has no MCP servers for this host")
    for sid in servers:
        try:
            install(sid, args)
        except AlreadyConfigured:
            print(f"skip {sid}: already configured for {args.client} (use --force to replace)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
