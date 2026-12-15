#!/usr/bin/env python3
# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
"""Benchmark hub skills and profiles: static context cost, and `claude plugin eval` suites.

Each suite in bench/suites.json is a set of profiles plus eval cases under bench/evals/<suite>/.
`build` packs the suite's resolved skills and cases into a throwaway Claude Code plugin, `run`
evaluates it with `claude plugin eval` (with and without the skills, so every score comes with a
baseline), and `report` turns the results into Markdown.

    python3 tools/bench.py context                      # tokens each profile adds, no LLM
    python3 tools/bench.py run ubuntu --runs 1          # one suite, one run per case
    python3 tools/bench.py run --all --label nightly    # every suite
    python3 tools/bench.py run imsdk --skills-dir DIR --label other   # same cases, other skills
    python3 tools/bench.py report                       # latest result of every suite/label
"""
from __future__ import annotations

import argparse
import importlib.util
import json
import math
import os
import platform
import shutil
import stat
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tools"))
import catalog  # noqa: E402

_spec = importlib.util.spec_from_file_location("sync_upstream", ROOT / "tools" / "sync-upstream.py")
sync_upstream = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(sync_upstream)

BENCH_DIR = ROOT / "bench"
WORK_DIR = ROOT / ".dragonwing-cache" / "bench"
DEFAULT_SOURCES = ROOT / ".dragonwing-cache" / "sources"
CHARS_PER_TOKEN = 4  # rough English-prose ratio; good enough to compare profiles with each other
# Forwarded verbatim to `claude plugin eval`.
EVAL_FLAGS = ("runs", "case", "model", "judge_model", "max_cost_usd", "ablation", "concurrency")


def detect_host() -> str:
    return {"Darwin": "macos", "Windows": "windows"}.get(platform.system(), "linux")


def load_suites(root: Path = ROOT) -> dict[str, dict]:
    data = json.loads((root / "bench" / "suites.json").read_text(encoding="utf-8"))
    return {s["id"]: s for s in data["suites"]}


def git_rev(path: Path) -> str | None:
    r = subprocess.run(["git", "-C", str(path), "rev-parse", "--short", "HEAD"],
                       capture_output=True, text=True)
    return r.stdout.strip() or None


# --------------------------------------------------------------------------- #
# resolving skills to directories on disk
# --------------------------------------------------------------------------- #
def suite_skills(suite: dict, host_os: str, data: dict) -> list[str]:
    names: list[str] = []
    for pid in suite["profiles"]:
        skills, _servers, _skipped = catalog.resolve_profile(pid, host_os, data)
        names += [n for n in skills if n not in names]
    return names


def skill_dirs(names: list[str], data: dict, sources_dir: Path, offline: bool) -> dict[str, Path]:
    """name -> skill directory, fetching an upstream checkout the first time it is needed."""
    sources, skills, _servers, _profiles = catalog.maps(data)
    out, fetched = {}, set()
    for name in names:
        row = skills[name]
        if row.get("status") in ("removed-upstream", "unverified-path"):
            continue
        src = sources[row["source"]]
        if src["id"] == "hub":
            base = ROOT
        else:
            base = catalog.source_checkout_path(src, sources_dir)
            if not base.is_dir() and src["id"] not in fetched:
                if offline:
                    raise SystemExit(f"bench: no checkout of {src['id']} in {sources_dir} (drop --offline)")
                print(f"bench: fetching {src['repo']} into {sources_dir}", file=sys.stderr)
                sync_upstream.fetch(src, sources_dir)
                fetched.add(src["id"])
        path = base / row["path"]
        if not (path / "SKILL.md").is_file():
            raise SystemExit(f"bench: {name}: no SKILL.md at {path}")
        out[name] = path
    return out


def foreign_skill_dirs(root: Path) -> dict[str, Path]:
    """Every <dir>/SKILL.md below a folder of skills that is not in the catalog (for comparisons)."""
    out = {}
    for skill_md in sorted(root.rglob("SKILL.md")):
        fm = sync_upstream.parse_frontmatter(skill_md.read_text(encoding="utf-8"))
        out.setdefault(fm.get("name") or skill_md.parent.name, skill_md.parent)
    if not out:
        raise SystemExit(f"bench: no */SKILL.md under {root}")
    return out


# --------------------------------------------------------------------------- #
# context: what a profile costs before the agent does anything
# --------------------------------------------------------------------------- #
def measure_skill(path: Path) -> dict:
    text = (path / "SKILL.md").read_text(encoding="utf-8")
    fm = sync_upstream.parse_frontmatter(text)
    end = text.find("\n---", 4)
    body = text[end + 4:] if text.startswith("---\n") and end > 0 else text
    refs = sum(f.stat().st_size for f in path.rglob("*")
               if f.is_file() and f.name != "SKILL.md" and ".git" not in f.parts)
    # What an agent keeps in context for every installed skill: its name and description.
    listing = len(fm.get("name", path.name)) + len(fm.get("description", ""))
    return {"listing": tokens(listing), "body": tokens(len(body)), "refs": tokens(refs),
            "descriptionChars": len(fm.get("description", ""))}


def tokens(chars: int) -> int:
    return math.ceil(chars / CHARS_PER_TOKEN)


def cmd_context(args) -> int:
    data = catalog.load_all()
    _sources, _skills, _servers, profiles = catalog.maps(data)
    wanted = args.profile or list(profiles)
    measured: dict[str, dict] = {}
    rows = []
    for pid in wanted:
        names, servers, skipped = catalog.resolve_profile(pid, args.host_os, data)
        dirs = skill_dirs(names, data, args.sources_dir, args.offline)
        for name, path in dirs.items():
            measured.setdefault(name, measure_skill(path))
        m = [measured[n] for n in dirs]
        rows.append({"profile": pid, "skills": len(dirs), "mcpServers": len(servers),
                     "skippedForHost": len(skipped), "listingTokens": sum(x["listing"] for x in m),
                     "bodyTokens": sum(x["body"] for x in m), "maxBodyTokens": max((x["body"] for x in m), default=0)})
    if args.json:
        print(json.dumps({"hostOs": args.host_os, "charsPerToken": CHARS_PER_TOKEN,
                          "profiles": rows, "skills": measured}, indent=2))
    else:
        print(f"Context cost on a {args.host_os} host (≈ tokens, {CHARS_PER_TOKEN} chars per token)\n")
        print("| Profile | Skills | MCP servers | Always loaded | All bodies | Largest body |")
        print("|---|---|---|---|---|---|")
        for r in rows:
            print(f"| `{r['profile']}` | {r['skills']} | {r['mcpServers']} | {r['listingTokens']:,} | "
                  f"{r['bodyTokens']:,} | {r['maxBodyTokens']:,} |")
        print("\n| Skill | Always loaded | Body | References |\n|---|---|---|---|")
        for name, x in sorted(measured.items(), key=lambda kv: -kv[1]["body"]):
            print(f"| `{name}` | {x['listing']:,} | {x['body']:,} | {x['refs']:,} |")
        print("\nAlways loaded = name + description, which the agent reads for every installed skill. "
              "The body loads when the skill fires; references load only if the body asks for them.")
    over = [r["profile"] for r in rows if args.max_listing_tokens and r["listingTokens"] > args.max_listing_tokens]
    if over:
        print(f"bench: always-loaded cost over {args.max_listing_tokens} tokens: {', '.join(over)}", file=sys.stderr)
        return 1
    return 0


# --------------------------------------------------------------------------- #
# build: one throwaway plugin per suite
# --------------------------------------------------------------------------- #
def build(suite_id: str, args, label: str) -> Path:
    suites = load_suites()
    if suite_id not in suites:
        raise SystemExit(f"bench: unknown suite {suite_id} (have: {', '.join(suites)})")
    suite = suites[suite_id]
    cases = BENCH_DIR / "evals" / suite_id
    if not cases.is_dir():
        raise SystemExit(f"bench: no cases in {cases.relative_to(ROOT)}")
    data = catalog.load_all()
    if args.skills_dir:
        dirs = foreign_skill_dirs(args.skills_dir)
        origin = {"skillsDir": str(args.skills_dir)}
    else:
        dirs = skill_dirs(suite_skills(suite, args.host_os, data), data, args.sources_dir, args.offline)
        origin = {"profiles": suite["profiles"], "hostOs": args.host_os}

    out = WORK_DIR / "plugins" / f"{suite_id}-{label}"
    if out.exists():
        shutil.rmtree(out)
    (out / ".claude-plugin").mkdir(parents=True)
    # Copies, not links: plugin eval refuses links that leave the plugin tree, and a copy also
    # freezes exactly what was measured.
    ignore = shutil.ignore_patterns(".git", "__pycache__")
    for name, path in dirs.items():
        shutil.copytree(path, out / "skills" / name, ignore=ignore)
    shutil.copytree(cases, out / "evals", ignore=ignore)
    manifest = {"name": f"dw-{suite_id}", "version": "0.0.0",
                "description": f"Dragonwing hub benchmark suite '{suite_id}' ({label})"}
    (out / ".claude-plugin" / "plugin.json").write_text(json.dumps(manifest, indent=2) + "\n")
    skills_meta = {}
    for name, path in dirs.items():
        rev = git_rev(path)
        skills_meta[name] = {"path": str(path), **({"rev": rev} if rev else {})}
    (out / "bench-manifest.json").write_text(json.dumps(
        {"suite": suite_id, "label": label, "hubRev": git_rev(ROOT), **origin, "skills": skills_meta},
        indent=2) + "\n")
    # plugin eval also refuses group- or world-writable trees.
    for p in [out, *out.rglob("*")]:
        if not p.is_symlink():
            p.chmod(p.stat().st_mode & ~(stat.S_IWGRP | stat.S_IWOTH))
    return out


def cmd_build(args) -> int:
    for suite_id in selected_suites(args):
        print(build(suite_id, args, args.label))
    return 0


# --------------------------------------------------------------------------- #
# run: `claude plugin eval` on each built suite
# --------------------------------------------------------------------------- #
def selected_suites(args) -> list[str]:
    if args.all:
        return list(load_suites())
    if not args.suite:
        raise SystemExit("bench: name a suite or pass --all")
    return args.suite


def eval_command(plugin: Path, result: Path, args, suite: dict) -> list[str]:
    cmd = [args.claude, "plugin", "eval", str(plugin), "--no-publish",
           "--json", str(result), "--output-dir", str(result.with_suffix(""))]
    for flag in EVAL_FLAGS:
        value = getattr(args, flag, None)
        if value is not None:
            cmd += [f"--{flag.replace('_', '-')}", str(value)]
    for flag in ("trust_plugin", "keep_temp"):
        if getattr(args, flag, False):
            cmd.append(f"--{flag.replace('_', '-')}")
    # A suite whose cases write files (code generation) grants Write itself; cases still have to
    # list it in their own allowed_tools.
    for tool in dict.fromkeys([*suite.get("allowTools", []), *(args.allow_tools or [])]):
        cmd += ["--allow-tools", tool]
    return cmd


def cmd_run(args) -> int:
    results_dir = WORK_DIR / "results"
    results_dir.mkdir(parents=True, exist_ok=True)
    status = 0
    for suite_id in selected_suites(args):
        plugin = build(suite_id, args, args.label)
        stamp = time.strftime("%Y%m%d-%H%M%S")
        result = results_dir / f"{stamp}-{suite_id}-{args.label}.json"
        cmd = eval_command(plugin, result, args, load_suites()[suite_id])
        print(f"bench: {suite_id} ({args.label}): {' '.join(cmd)}", file=sys.stderr)
        if args.dry_run:
            continue
        rc = subprocess.run(cmd).returncode
        if result.is_file():
            shutil.copy(plugin / "bench-manifest.json", result.with_suffix(".manifest.json"))
            print(f"bench: wrote {result.relative_to(ROOT)}", file=sys.stderr)
        # 1 = some case scored under the threshold, which is a result, not a failure of the run.
        if rc not in (0, 1) or not result.is_file():
            print(f"bench: {suite_id}: claude plugin eval exited {rc}", file=sys.stderr)
            status = 1
    return status


# --------------------------------------------------------------------------- #
# report
# --------------------------------------------------------------------------- #
def load_result(path: Path) -> dict:
    result = json.loads(path.read_text(encoding="utf-8"))
    side = path.with_suffix(".manifest.json")
    result["_bench"] = json.loads(side.read_text(encoding="utf-8")) if side.is_file() else {}
    result["_bench"].setdefault("suite", path.stem)
    result["_bench"].setdefault("label", "?")
    result["_file"] = path.name
    return result


def latest_results(results_dir: Path) -> list[Path]:
    latest: dict[tuple, Path] = {}
    for path in sorted(results_dir.glob("*.json")):
        if path.name.endswith(".manifest.json"):
            continue
        b = load_result(path)["_bench"]
        latest[(b["suite"], b["label"])] = path  # sorted by timestamp, so the last one wins
    return list(latest.values())


def mean(values: list[float]) -> float | None:
    return sum(values) / len(values) if values else None


def fmt(value: float | None, pct: bool = False, money: bool = False) -> str:
    if value is None:
        return "–"
    if pct:
        return f"{value:.0%}"
    if money:
        return f"${value:.3f}"
    return f"{value:.1f}"


def case_stats(case: dict) -> dict:
    with_runs = case["arms"].get("with", [])
    without_runs = case["arms"].get("without", [])
    fired = [all(g["passed"] for g in r["graders"] if g.get("withOnly")) for r in with_runs
             if any(g.get("withOnly") for g in r["graders"])]
    failing = sorted({g["name"] for r in with_runs for g in r["graders"]
                      if g.get("scored", True) and not g["passed"]})
    return {"with": mean([r["score"] for r in with_runs]),
            "without": mean([r["score"] for r in without_runs]),
            "fired": mean([1.0 if f else 0.0 for f in fired]),
            "turns": mean([r["turns"] for r in with_runs]),
            "cost": mean([r["costUsd"] for r in with_runs]),
            "seconds": mean([r["durationSeconds"] for r in with_runs]),
            "errors": sum(1 for r in with_runs + without_runs if r.get("error")),
            "failing": failing}


def render_report(results: list[dict]) -> str:
    L = ["# Dragonwing hub benchmark", ""]
    L += ["| Suite | Label | Model | Cases passed | Score (with) | Score (without) | Δ | Skill fired | Cost |",
          "|---|---|---|---|---|---|---|---|---|"]
    for r in results:
        b, agg = r["_bench"], r["aggregates"]
        stats = [case_stats(c) for c in r["cases"]]
        model = r.get("suite", {}).get("model") or b.get("model") or "default"
        L.append(f"| `{b['suite']}` | {b['label']} | {model} | {agg['casesPassed']}/{agg['casesTotal']} | "
                 f"{fmt(agg.get('overallScore'), pct=True)} | "
                 f"{fmt(mean([s['without'] for s in stats if s['without'] is not None]), pct=True)} | "
                 f"{fmt(agg.get('meanDelta'), pct=True)} | "
                 f"{fmt(mean([s['fired'] for s in stats if s['fired'] is not None]), pct=True)} | "
                 f"{fmt(r.get('costUsd'), money=True)} |")
    L.append("")
    for r in results:
        b = r["_bench"]
        L += [f"## `{b['suite']}` — {b['label']}", "",
              f"`{r['_file']}`, hub `{b.get('hubRev', '?')}`, Claude Code {r.get('claudeVersion', '?')}"
              + (", partial (cost ceiling hit)" if r.get("partial") else ""), "",
              "| Case | With | Without | Δ | Fired | Turns | Cost/run | Time/run | Failing graders |",
              "|---|---|---|---|---|---|---|---|---|"]
        for c in r["cases"]:
            s = case_stats(c)
            delta = None if s["with"] is None or s["without"] is None else s["with"] - s["without"]
            failing = ", ".join(s["failing"]) + (f" ({s['errors']} errored)" if s["errors"] else "")
            L.append(f"| `{c['name']}` | {fmt(s['with'], pct=True)} | {fmt(s['without'], pct=True)} | "
                     f"{fmt(delta, pct=True)} | {fmt(s['fired'], pct=True)} | {fmt(s['turns'])} | "
                     f"{fmt(s['cost'], money=True)} | {fmt(s['seconds'])}s | {failing or '–'} |")
        L.append("")
    L += ["*With* runs the case with the suite's skills installed, *without* is the same model with no "
          "skills. *Fired* is how often the skill the case is about was invoked. Scores average every "
          "scored grader over every run.", ""]
    return "\n".join(L)


def cmd_report(args) -> int:
    paths = args.results or latest_results(WORK_DIR / "results")
    if not paths:
        raise SystemExit("bench: no results yet; run `tools/bench.py run <suite>` first")
    results = [load_result(Path(p)) for p in paths]
    results.sort(key=lambda r: (r["_bench"]["suite"], r["_bench"]["label"]))
    text = render_report(results)
    if args.out:
        args.out.write_text(text, encoding="utf-8")
    else:
        print(text)
    return 0


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = ap.add_subparsers(dest="cmd", required=True)

    def common(p):
        p.add_argument("--host-os", default=detect_host(), choices=["linux", "macos", "windows"])
        p.add_argument("--sources-dir", type=Path, default=DEFAULT_SOURCES,
                       help="upstream checkouts (default: the sync cache; ~/.dragonwing/sources "
                            "benchmarks what you have installed)")
        p.add_argument("--offline", action="store_true", help="never fetch missing checkouts")

    c = sub.add_parser("context", help="tokens each profile adds to an agent's context (no LLM)")
    common(c)
    c.add_argument("--profile", action="append")
    c.add_argument("--json", action="store_true")
    c.add_argument("--max-listing-tokens", type=int, help="exit 1 if a profile's always-loaded cost exceeds this")

    for name in ("build", "run"):
        p = sub.add_parser(name, help="pack suites into plugins" if name == "build"
                           else "evaluate suites with `claude plugin eval`")
        common(p)
        p.add_argument("suite", nargs="*")
        p.add_argument("--all", action="store_true", help="every suite in bench/suites.json")
        p.add_argument("--label", default="hub", help="names this arm in results, e.g. hub or other")
        p.add_argument("--skills-dir", type=Path,
                       help="use every SKILL.md under this folder instead of the suite's profiles")
        if name == "run":
            p.add_argument("--claude", default="claude", help="claude executable")
            p.add_argument("--runs", type=int, help="runs per case (default: each case's runs, 3)")
            p.add_argument("--case", help="only cases whose name matches this glob")
            p.add_argument("--model")
            p.add_argument("--judge-model", help="model for llm graders (default: plugin eval's)")
            p.add_argument("--max-cost-usd", type=float)
            p.add_argument("--ablation", choices=["with-without", "none"])
            p.add_argument("-j", "--concurrency", type=int)
            p.add_argument("--allow-tools", action="append", help="forwarded to plugin eval")
            p.add_argument("--trust-plugin", action="store_true",
                           help="forwarded; skips plugin eval's first-run trust prompt")
            p.add_argument("--keep-temp", action="store_true",
                           help="forwarded; keeps each run's scaffold and trace.jsonl for reading answers")
            p.add_argument("--dry-run", action="store_true", help="build and print the commands only")

    r = sub.add_parser("report", help="Markdown summary of results")
    r.add_argument("results", nargs="*", type=Path, help="result files (default: latest per suite and label)")
    r.add_argument("--out", type=Path)

    args = ap.parse_args()
    return {"context": cmd_context, "build": cmd_build, "run": cmd_run, "report": cmd_report}[args.cmd](args)


if __name__ == "__main__":
    raise SystemExit(main())
