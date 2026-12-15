# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
"""Render every generated file in the hub from the catalog.

Generated: README.md, docs/profiles.md, docs/routing.md, .claude-plugin/marketplace.json.
Never hand-edit those; run `python3 tools/gen-readme.py` (or `--check` in CI).
"""
from __future__ import annotations
import argparse, difflib, html, json, re, sys
from pathlib import Path
from catalog import load_all, maps, BASE_PROFILE, ALL_KEYWORD

ROOT = Path(__file__).resolve().parents[1]

# The README's lead line and the marketplace description.
TAGLINE = ("Agent skills and MCP servers that help your coding agent build, flash and develop on "
           "Qualcomm Dragonwing boards, from whatever OS you work on.")

HOST_LABEL = {
    "linux": "Linux",
    "macos": "macOS",
    "windows": "Windows",
}
HOST_SUPPORT_TEXT = {
    "primary": "**Primary** — the flow is developed and exercised here",
    "supported": "Supported",
    "limited": "Limited — some steps still need a Linux host",
    "wsl2": "Use WSL2 (Ubuntu); native Windows is not supported",
    "unsupported": "Not supported",
}
HOST_SUPPORT_CELL = {
    "primary": "✅ primary",
    "supported": "✅ supported",
    "limited": "⚠️ limited",
    "wsl2": "⚠️ WSL2 only",
    "unsupported": "❌",
}
LEVEL_CELL = {
    "beginner": "beginner",
    "intermediate": "intermediate",
    "expert": "expert",
    "any": "any level",
}
TARGET_LABEL = {
    "ubuntu-24.04-iot": "Canonical Ubuntu 24.04 IoT",
    "qualcomm-linux": "Qualcomm Linux (QLI)",
    "debian": "Debian (qcom-deb-images)",
    "host-only": "no board required",
}
HOST_ORDER = ["linux", "macos", "windows"]


def host_badge(entry: dict) -> str:
    hosts = entry.get("compatibility", {}).get("hostOs")
    if not hosts:
        return "any"
    return ", ".join(HOST_LABEL.get(h, h) for h in hosts)


def target_badge(entry: dict) -> str:
    targets = entry.get("compatibility", {}).get("targetOs")
    if not targets:
        return "agnostic"
    seen = []
    for t in targets:
        label = "Ubuntu" if t.get("os") == "ubuntu" else "Qualcomm Linux"
        if label not in seen:
            seen.append(label)
    return " / ".join(seen)


def profile_targets(profile: dict) -> str:
    return ", ".join(TARGET_LABEL.get(t, t) for t in profile.get("targets", [])) or "-"


def first_sentence(text: str) -> str:
    """First sentence, tolerant of version numbers like "Ubuntu 24.04 IoT"."""
    m = re.match(r"^(.*?[.!?])(?:\s|$)", text.strip())
    return (m.group(1) if m else text.strip())


# --------------------------------------------------------------------------- #
# README
# --------------------------------------------------------------------------- #
def render_readme(data: dict) -> str:
    sources, skills, servers, profiles = maps(data)
    plist = data["profiles"]["profiles"]
    L: list[str] = []
    add = L.append

    add("# Dragonwing Skills and MCP servers Matrix")
    add("")
    add(f"**{TAGLINE}**")
    add("")
    add(f"{len(data['catalog']['skills'])} skills from {len({s['source'] for s in data['catalog']['skills']})} "
        f"repositories · {len(data['mcp']['servers'])} MCP servers · {len(plist)} ready-made profiles")
    add("")
    add("Made for developers and small teams building on Qualcomm hardware. Pick a profile for "
        "the OS your board runs, and one command links the matching skills into the agent you "
        "already use: Claude Code, Codex, Cursor or omp. Skills come straight from the Qualcomm "
        "repositories that maintain them, so re-running the installer brings you the latest fixes. "
        "It works alongside QVSCE and QRAFT.")
    add("")

    # --- three ways --------------------------------------------------------
    mcp_cmd = "python3 skills/dragonwing-mcp-install/scripts/mcp-install.py"
    ide_url = "https://softwarecenter.qualcomm.com/catalog/item/qualcomm_ide_developer_edition"
    qraft_url = ("https://docs.qualcomm.com/doc/80-70030-100/topic/mcp-iq-products.html?product=1601111740076074&facet=Develop%20with%20agentic%20AI%20skills%20and%20MCP")
    add("## Three ways to equip your agent")
    add("")
    add("| | **[This hub](#quick-start)** | **[QVSCE](docs/qvsce.md)** | **[QRAFT](docs/qraft.md)** |")
    add("|---|---|---|---|")
    add("| What your agent gets | Curated skills: how to do it | Tools that do it on your board, SDKs and models | A large skills catalog |")
    add("| How | `install.sh` links skills into your agent | MCP server in the VS Code extension | MCP server that loads skills on demand |")
    add("| Best for | A guided start, grouped by goal | Device work with fewer tokens | Breadth across the platform |")
    add(f"| Get it | [Quick start](#quick-start) below | [Qualcomm Software Center]({ide_url}) | [Download page]({qraft_url}) |")
    add("| Learn more | [Choose a profile](#choose-a-profile) | [`docs/qvsce.md`](docs/qvsce.md) | [`docs/qraft.md`](docs/qraft.md) |")
    add("")
    add("**QVSCE.** Qualcomm's VS Code extension. Its tools flash, build, deploy and profile on your board. One tool call "
        "replaces a skill the agent would otherwise read and follow step by step, which saves tokens "
        "and turns. The tool definitions cost some tokens too, depending on whether your agent loads "
        "them up front or on demand. With VS Code running, add it with "
        f"`{mcp_cmd} --server qualcomm-ide --client claude`.")
    add("")
    add("**QRAFT.** More skills across the whole platform, less curated: the agent finds the right "
        "one itself.")
    add("")
    add("> [!TIP]")
    add("> **You can use all three together.**")
    add("")

    # --- quick start --------------------------------------------------------
    add("## Quick start")
    add("")
    add("**1. Install the skills for your board's OS.** Not sure? Start with Ubuntu "
        "([why](docs/board-os.md)).")
    add("")
    add("```bash")
    add("git clone https://github.com/dragonwing-docs/dragonwing-ai-matrix.git")
    add("cd dragonwing-ai-matrix")
    add("")
    add("./install.sh --profile ubuntu          # Canonical Ubuntu: a good starting point")
    add("./install.sh --profile qualcomm-linux  # Qualcomm Linux: build your own Yocto image")
    add("./install.sh --profile debian          # Debian, image built with debos")
    add("./install.sh --list-profiles           # every profile and what it adds on this machine")
    add("```")
    add("")
    add("**2. Add the documentation servers.** `install.sh` links skills only. One more command adds "
        "the MCP servers in a profile to your agent; `base` holds the documentation servers:")
    add("")
    add("```bash")
    add(f"{mcp_cmd} --profile base --client claude")
    add("```")
    add("")
    add("Use `--client codex`, `cursor`, `vscode` or `omp` for other agents. Re-running it skips "
        "servers you already have.")
    add("")
    add("**3. Restart your agent**, or start a new session. Re-run `install.sh` any time to update. "
        "It repairs broken links and never touches skills or settings you added yourself.")
    add("")
    add("On Ubuntu, add [QRAFT](docs/qraft.md) as well: the skills that prepare "
        "and flash a Canonical Ubuntu image ship there, and the `ubuntu` profile takes over after "
        "flashing to install the board's required packages.")
    add("")
    add("The installer needs bash, git and Python 3.8 or later, which every Linux and macOS machine "
        "has or can get. On Windows, run it from Git Bash (part of Git for Windows) with Python from "
        "python.org; `python`, `py -3` or a `python3` that is only the Microsoft Store alias are all "
        "handled. Where links can't be created, as on Windows without Developer Mode, it copies the "
        "skills instead, and re-running it updates those copies unless you've edited them.")
    add("")

    # --- board OS ----------------------------------------------------------
    add("## Choose your board OS")
    add("")
    add("Ubuntu, Qualcomm Linux or Debian? Compare them in [`docs/board-os.md`](docs/board-os.md).")
    add("")

    # --- profiles ----------------------------------------------------------
    add("## Choose a profile")
    add("")
    base = profiles[BASE_PROFILE]
    add(f"Every profile includes the `{BASE_PROFILE}` profile: {len(base['skills'])} skills plus the "
        "[documentation servers](#mcp-servers). To combine profiles, list them in one run, for "
        "example `./install.sh --profile ubuntu ml` or `--profile ubuntu,ml`; shared skills are "
        f"linked once. `./install.sh --profile {ALL_KEYWORD}` installs every profile.")
    add("")
    add("| Profile | What it's for | Board OS | Skills added | Install |")
    add("|---|---|---|---:|---|")
    for p in plist:
        own_servers = [] if p["id"] == BASE_PROFILE else p.get("mcpServers", [])
        cmds = []
        if p.get("skills") or not own_servers:
            cmds.append(f"`./install.sh --profile {p['id']}`")
        cmds += [f"`mcp-install.py --server {sid}`" for sid in own_servers]
        tagline = p.get("tagline") or first_sentence(p.get("summary", ""))
        add(f"| [`{p['id']}`](docs/profiles.md#{p['id']}) | {tagline} | {profile_targets(p)} | "
            f"{len(p.get('skills', [])) or '—'} | {' + '.join(cmds)} |")
    add("")
    add("Goals, contents and caveats for each profile: [`docs/profiles.md`](docs/profiles.md).")
    add("")

    # --- host OS -----------------------------------------------------------
    add("## Your own machine")
    add("")
    add("The installer detects your OS and skips skills that can't run on it, with a `[skip]` line "
        "for each one (`--host-os` overrides the detection).")
    add("")
    header = "| Profile | " + " | ".join(HOST_LABEL[h] for h in HOST_ORDER) + " |"
    add(header)
    add("|---" * (len(HOST_ORDER) + 1) + "|")
    for p in plist:
        cells = [HOST_SUPPORT_CELL.get(p.get("hostSupport", {}).get(h, "unsupported"), "?") for h in HOST_ORDER]
        add(f"| `{p['id']}` | " + " | ".join(cells) + " |")
    add("")
    add("- **Linux** is the primary host for everything here. Ubuntu 22.04 or 24.04 on x86_64 is "
        "the least surprising choice.")
    add("- **macOS** covers the documentation, IM SDK deployment, downloading Qualcomm Linux "
        "prebuilts and flashing Debian images. Yocto, kernel and the other Qualcomm Linux skills "
        "need Linux.")
    add("- **Windows** covers the documentation and the IM SDK app skills. For Qualcomm Linux and "
        "Debian work, use WSL2 with Ubuntu as your Linux host. WSL2 does not pass USB through by "
        "default, so flashing is easier from a native Linux machine.")
    add("")
    add("What the board runs never filters the install, because one machine manages many boards. "
        "Details in [`docs/compatibility.md`](docs/compatibility.md).")
    add("")

    # --- skills ------------------------------------------------------------
    add("## Skills catalog")
    add("")
    by: dict[str, list[dict]] = {}
    for s in data["catalog"]["skills"]:
        by.setdefault(s["source"], []).append(s)
    for sid, rows in sorted(by.items(), key=lambda kv: (kv[0] != "hub", kv[0])):
        src = sources[sid]
        internal = src.get("visibility") == "internal"
        enterprise = src.get("host", "github.com") != "github.com"
        title = src['displayName']
        if internal:
            title += (" — restricted access" if enterprise else " — private repository")
        # One collapsible block per source; the blank line after <summary> lets GitHub render
        # the markdown inside.
        add("<details>")
        add(f"<summary><strong>{html.escape(title)}</strong> ({len(rows)} "
            f"skill{'s' if len(rows) != 1 else ''})</summary>")
        add("")
        if internal:
            where = ("Qualcomm's internal GitHub Enterprise (`%s`)" % src["host"] if enterprise
                     else "a private repository on github.com")
            add(f"Owned by the **{src['team']}** team and hosted on {where}. The hub carries only the "
                f"catalog row; `install.sh` clones the repository itself, so you need access plus:")
            add("")
            add("```bash")
            add(f"gh auth login --hostname {src['host']}")
            add(f"./install.sh --profile <id>   # then the skill links like any other")
            add("```")
            add("")
            add("Without those credentials the installer names this exact command and continues with "
                "the sources you can reach. These skills are absent from the Claude Code marketplace "
                "because plugin fetching is unauthenticated and cannot read a restricted repository.")
            add("")
            if src.get("publicNote"):
                add(f"_{src['publicNote']}_")
                add("")
        add("| Skill | What it does | Host OS | Board OS | Profiles |")
        add("|---|---|---|---|---|")
        for s in sorted(rows, key=lambda x: x["name"]):
            status = f" _({s['status']})_" if s.get("status") else ""
            repo = src.get("homepage") or ""
            if repo and not internal:
                link = f"[`{s['name']}`]({repo}/tree/{src.get('defaultBranch','main')}/{s['path']})"
            else:
                link = f"`{s['name']}`"
            desc = s["description"]
            if len(desc) > 160:
                desc = desc[:157].rstrip() + "…"
            add(f"| {link}{status} | {desc} | {host_badge(s)} | {target_badge(s)} | "
                f"{', '.join('`%s`' % p for p in s.get('profiles', []))} |")
        add("")
        if any(r.get("status") == "unverified-path" for r in rows):
            add("_`unverified-path`: the catalog row is real but its path in the owning repository is "
                "not yet confirmed, so `install.sh` skips it and says so._")
            add("")
        add("</details>")
        add("")
    placeholders = [s for s in data["sources"]["sources"] if s.get("status") == "placeholder"]
    if placeholders:
        add("### Announced, not yet available")
        add("")
        for s in placeholders:
            add(f"- **{s['displayName']}** — {s.get('publicNote') or s.get('notes','')}")
        add("")

    # --- mcp ---------------------------------------------------------------
    add("## MCP servers")
    add("")
    add("The three documentation servers are the search endpoints that Mintlify, the host of "
        "Qualcomm's documentation sites, provides for each site. They let your agent search and read "
        "the Dragonwing, IM SDK and GenieX docs. Each also has a `submit_feedback` tool that "
        "sends a report about a docs page to the docs team, so your agent can send text to the "
        "site when it uses that tool. They are hosted and need no credentials. The QVSCE server "
        "is different: it runs on your machine and its tools act on your board.")
    add("")
    add("| Server | What it is | URL | Board OS |")
    add("|---|---|---|---|")
    for s in data["mcp"]["servers"]:
        add(f"| `{s['id']}` | {s['displayName']} | `{s['url']}` | {target_badge(s)} |")
    add("")
    add(f"Add one with `{mcp_cmd} --server <id> --client <agent>`, or every server in one or more "
        "profiles with `--profile <id> [<id> ...]`. It writes to your user config for "
        "`claude` (`~/.claude.json`), `codex` (`~/.codex/config.toml`) and `omp` "
        "(`~/.omp/agent/mcp.json`). For `cursor` (`.cursor/mcp.json`), `vscode` (`.vscode/mcp.json`) "
        "and `project` (`.mcp.json`) it writes into `--project DIR`, by default the current "
        "directory. It backs the file up, merges instead of overwriting, and refuses to replace a "
        "server id you already have (`--profile` skips it instead).")
    add("")
    for s in data["mcp"]["servers"]:
        if s.get("notes"):
            add(f"- `{s['id']}`: {s['notes']}")
    add("")

    # --- claude code -------------------------------------------------------
    add("## Claude Code plugin route")
    add("")
    add("```")
    add("/plugin marketplace add dragonwing-docs/dragonwing-ai-matrix")
    add("/plugin install <name>@dragonwing-ai-matrix")
    add("```")
    add("")
    add("The marketplace lists every skill in the catalog and one plugin per MCP server. Skills from "
        "other Qualcomm repositories are installed straight from those repositories.")
    add("")

    # --- how it works ------------------------------------------------------
    add("## What the installer does")
    add("")
    add("- **Fetches skills from where they are maintained.** Each Qualcomm skills repository is "
        "cloned to `~/.dragonwing/sources/` and refreshed every time you re-run the installer.")
    add("- **Links them into your agents.** Skills are symlinked into `~/.claude/skills`, "
        "`~/.codex/skills` and `~/.cursor/skills` by default. Choose other agents with `--targets`, "
        "install into one project with `--targets project --project DIR`, or pass `--copy` to get "
        "copies instead of links. It copies on its own where links can't be made, and marks each "
        "copy so a re-run can refresh it without touching one you've edited.")
    add("- **Skips what your machine can't run.** Skills that need another host OS are left out, "
        "with a `[skip]` line saying why.")
    add("- **Leaves MCP servers to you.** It prints the `mcp-install.py --profile` command that adds "
        "the servers of the profiles you picked, so nothing is written to your agent's settings "
        "without you running it.")
    add("- **Lets you fix what you find.** Edit an installed skill in place. "
        "`dragonwing-hub-contribute` then turns your edit into a commit for the repository the skill "
        "comes from.")
    add("")

    # --- footer ------------------------------------------------------------
    add("## More")
    add("")
    add("| Guide | What it covers |")
    add("|---|---|")
    add("| [Choose your board OS](docs/board-os.md) | Ubuntu, Qualcomm Linux and Debian compared |")
    add("| [Profile reference](docs/profiles.md) | Each profile's goals, skills, servers and host support |")
    add("| [Host and board compatibility](docs/compatibility.md) | What installs on Linux, macOS and Windows, and why the board OS never blocks an install |")
    add("| [QVSCE](docs/qvsce.md) | Its MCP tools, how they save tokens, and setup |")
    add("| [QRAFT](docs/qraft.md) | Qualcomm's large skills package and how it differs from this hub |")
    add("| [Contributing](CONTRIBUTING.md) | Open to the community and Qualcomm teams: fixing a skill, "
        "DCO sign-off and where each change goes |")
    add("| [Skill sources](docs/routing.md) | Which repository owns each skill |")
    add("| [Benchmarks](docs/benchmarking.md) | How the skills are tested and measured |")
    add("| [Roadmap](docs/roadmap.md) | What exists today and what is coming |")
    add("| [Agent map](AGENTS.md) | This repository, explained for coding agents |")
    add("")
    add("Found a skill that gets something wrong, or missing a workflow you need? Open an issue or a "
        "pull request.")
    add("")
    add("Licensed under BSD-3-Clause-Clear. See [`LICENSE.txt`](LICENSE.txt).")
    add("")
    return "\n".join(L)


# --------------------------------------------------------------------------- #
# docs/profiles.md
# --------------------------------------------------------------------------- #
def render_profiles_doc(data: dict) -> str:
    sources, skills, servers, profiles = maps(data)
    L: list[str] = []
    add = L.append
    add("# Profile reference")
    add("")
    add("Generated by `tools/gen-readme.py` from `catalog/profiles.json`. Do not hand-edit.")
    add("")
    add("A profile is a named set of skills and MCP servers for one way of working. Every profile "
        f"includes `{BASE_PROFILE}`, so you always get the hub tooling and the documentation servers. "
        "`install.sh` links the skills and prints the `mcp-install.py --profile` command that adds "
        "the servers. "
        "To install several profiles in one run, list them: `./install.sh --profile ubuntu ml` or "
        "`--profile ubuntu,ml`. Shared skills are linked once and the installer prints one "
        f"`mcp-install.py` command for the whole set. `--profile {ALL_KEYWORD}` installs every profile "
        "below.")
    add("")
    for p in data["profiles"]["profiles"]:
        add(f"## `{p['id']}`")
        add("")
        add(f"**{p['displayName']}** · {LEVEL_CELL.get(p.get('level','any'))} · board OS: "
            f"{profile_targets(p)}")
        add("")
        add(p.get("summary", ""))
        add("")
        if p.get("goals"):
            add("**Choose it when you want to:**")
            add("")
            for g in p["goals"]:
                add(f"- {g}")
            add("")
        if p.get("notFor"):
            add(f"**Not for:** {p['notFor']}")
            add("")
        add("**Host support:**")
        add("")
        for h in HOST_ORDER:
            rating = p.get("hostSupport", {}).get(h, "unsupported")
            add(f"- {HOST_LABEL[h]}: {HOST_SUPPORT_TEXT.get(rating, rating)}")
        add("")
        add("```bash")
        add(f"./install.sh --profile {p['id']}")
        add("```")
        add("")
        if p.get("include"):
            add(f"Inherits: {', '.join('`%s`' % i for i in p['include'])}")
            add("")
        own = p.get("skills", [])
        if own:
            add("**Skills added by this profile:**")
            add("")
            for name in own:
                s = skills[name]
                blurb = first_sentence(s["description"])
                if len(blurb) > 170:
                    blurb = blurb[:167].rstrip() + "…"
                add(f"- `{name}` — {blurb} ({host_badge(s)}; source `{s['source']}`)")
            add("")
        else:
            add("**Skills added by this profile:** none beyond the inherited baseline.")
            add("")
        srv = p.get("mcpServers", [])
        if srv:
            add("**MCP servers added by this profile:**")
            add("")
            for sid in srv:
                add(f"- `{sid}` — {servers[sid]['displayName']} (`{servers[sid]['url']}`)")
            add("")
        from catalog import resolve_profile
        eff_s, eff_m, _ = resolve_profile(p["id"], "linux", data)
        add(f"**Effective on Linux:** {len(eff_s)} skill{'' if len(eff_s)==1 else 's'}, "
            f"{len(eff_m)} MCP server{'' if len(eff_m)==1 else 's'}.")
        add("")
    return "\n".join(L)


# --------------------------------------------------------------------------- #
# marketplace + routing
# --------------------------------------------------------------------------- #
def render_marketplace(data: dict) -> str:
    sources, skills, servers, profiles = maps(data)
    plugins = []
    for s in sorted(data["catalog"]["skills"], key=lambda x: x["name"]):
        src = sources[s["source"]]
        if s["source"] == "hub":
            source, skillspec = "./", [f"./skills/{s['name']}"]
        elif src.get("visibility") == "public":
            source = {"source": "git-subdir", "url": f"https://github.com/{src['repo']}.git",
                      "path": s["path"], "ref": src.get("defaultBranch", "main")}
            skillspec = None
        else:
            continue
        p = {"name": s["name"], "displayName": s.get("displayName", s["name"]),
             "description": s["description"], "source": source,
             "category": s.get("category", "dragonwing"), "tags": s.get("tags", []),
             "metadata": {"compatibility": s.get("compatibility", {}), "source": s["source"],
                          "profiles": s.get("profiles", [])}}
        if skillspec:
            p["skills"] = skillspec
        plugins.append(p)
    # An MCP plugin's source must not hold a skills/ folder, or Claude Code installs every hub skill
    # with it. .claude-plugin/ holds only this file.
    for srv in sorted(data["mcp"]["servers"], key=lambda x: x["id"]):
        plugins.append({
            "name": f"{srv['id']}-mcp", "displayName": srv["displayName"],
            "description": f"Connect your agent to the {srv['displayName']} MCP server.",
            "source": "./.claude-plugin",
            "mcpServers": {srv["id"]: {"type": srv["transport"], "url": srv["url"]}},
            "defaultEnabled": srv["id"] != "qualcomm-ide",
            "metadata": {"compatibility": srv.get("compatibility", {}),
                         "source": srv.get("source", srv["id"])}})
    # Claude Code requires `owner` and rejects the marketplace without it.
    return json.dumps({"name": "dragonwing-ai-matrix", "owner": {"name": "Qualcomm Dragonwing"},
                       "description": TAGLINE, "plugins": plugins}, indent=2) + "\n"


def render_routing(data: dict) -> str:
    sources, skills, servers, profiles = maps(data)
    L = ["# Where each skill comes from", "",
         "Generated by `tools/gen-readme.py`. Do not hand-edit.", "",
         "A fix to a skill goes to the repository the skill comes from. Changes to the catalog, "
         "profiles, installer and tools go to this repository.", "",
         "| Skill | Source | Repository | Contribution route |", "|---|---|---|---|"]
    for s in sorted(data["catalog"]["skills"], key=lambda x: x["name"]):
        src = sources[s["source"]]
        route = src.get("contributeSkill") or "pull request"
        L.append(f"| `{s['name']}` | `{s['source']}` | `{src.get('repo') or '-'}` | `{route}` |")
    L += ["", "| MCP server | Source | Install skill |", "|---|---|---|"]
    for srv in data["mcp"]["servers"]:
        L.append(f"| `{srv['id']}` | `{srv.get('source','hub')}` | `{srv.get('installSkill','-')}` |")
    L.append("")
    return "\n".join(L)


def render_all() -> dict[str, str]:
    data = load_all(ROOT)
    return {
        "README.md": render_readme(data),
        "docs/profiles.md": render_profiles_doc(data),
        "docs/routing.md": render_routing(data),
        ".claude-plugin/marketplace.json": render_marketplace(data),
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true", help="diff instead of writing; non-zero on drift")
    args = ap.parse_args()
    ok = True
    for rel, content in render_all().items():
        p = ROOT / rel
        if args.check:
            old = p.read_text(encoding="utf-8") if p.exists() else ""
            if old != content:
                ok = False
                sys.stdout.writelines(difflib.unified_diff(
                    old.splitlines(True), content.splitlines(True),
                    fromfile=rel, tofile=rel + ".generated"))
        else:
            p.parent.mkdir(parents=True, exist_ok=True)
            p.write_text(content, encoding="utf-8")
    return 0 if ok else 1


if __name__ == "__main__":
    raise SystemExit(main())
