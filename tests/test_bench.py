# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
from __future__ import annotations

import argparse
import importlib.util
import json
import re
import stat
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
_spec = importlib.util.spec_from_file_location("bench", ROOT / "tools/bench.py")
bench = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(bench)

GRADER_TYPES = {"regex", "file_exists", "llm", "tool_used", "tool_order", "baseline"}
# plugin eval compiles patterns as JavaScript RegExps, which have no inline flags.
JS_UNSUPPORTED = re.compile(r"\(\?[aiLmsux-]+[):]|\(\?P<|\\[AZz]")
# Tools a case may list only when its suite grants them through allowTools in bench/suites.json.
SUITE_GRANTED_TOOLS = ("Write", "WebFetch")


def ungranted_tools(tools: list[str], suite: dict) -> list[str]:
    """Suite-granted tools a case lists that its suite does not grant."""
    return [t for t in SUITE_GRANTED_TOOLS if t in tools and t not in suite.get("allowTools", [])]


def run_entry(score: float, graders: list[tuple[str, bool, bool]], **extra) -> dict:
    entry = {"score": score, "passed": score >= 1, "turns": 2, "costUsd": 0.05, "durationSeconds": 10,
             "error": None, "graders": [{"name": n, "passed": p, "weight": 1, "withOnly": w, "scored": not w}
                                        for n, p, w in graders]}
    entry.update(extra)
    return entry


def result(suite: str, label: str) -> dict:
    case = {"name": "flash", "arms": {
        "with": [run_entry(1.0, [("fired", True, True), ("cmd", True, False)]),
                 run_entry(0.5, [("fired", True, True), ("cmd", False, False)])],
        "without": [run_entry(0.0, [("cmd", False, False)])]}}
    return {"claudeVersion": "9.9.9", "costUsd": 0.4, "cases": [case],
            "aggregates": {"casesTotal": 1, "casesPassed": 0, "overallScore": 0.75, "meanDelta": 0.75}}


class CaseLintTests(unittest.TestCase):
    """Every case under bench/evals is well formed, so a bad grader fails here instead of in a paid run."""

    def test_suites_and_case_dirs_match(self) -> None:
        suites = bench.load_suites()
        self.assertEqual(set(suites), {p.name for p in (ROOT / "bench/evals").iterdir() if p.is_dir()})
        for s in suites.values():
            self.assertTrue(s["profiles"] and s["summary"], s["id"])

    def test_cases_and_graders(self) -> None:
        suites = bench.load_suites()
        for prompt in sorted((ROOT / "bench/evals").glob("*/*/prompt.md")):
            case = prompt.parent
            with self.subTest(case=case.relative_to(ROOT).as_posix()):
                text = prompt.read_text(encoding="utf-8")
                fm = bench.sync_upstream.parse_frontmatter(text)
                self.assertTrue(text.split("\n---", 2)[-1].strip(), "empty prompt")
                tools = re.findall(r"\w+", fm.get("allowed_tools", ""))
                self.assertIn("Skill", tools)
                self.assertNotIn("Bash", tools, "cases never run shell commands")
                self.assertEqual(ungranted_tools(tools, suites[case.parent.name]), [],
                                 "suite must grant these through allowTools in bench/suites.json")
                graders = sorted((case / "graders").glob("*.md"))
                self.assertTrue(graders, "no graders")
                for g in graders:
                    gtext = g.read_text(encoding="utf-8")
                    gfm = bench.sync_upstream.parse_frontmatter(gtext)
                    self.assertIn(gfm.get("type"), GRADER_TYPES, g.name)
                    body = gtext.split("\n---", 1)[-1].strip()
                    patterns = [body] if gfm["type"] == "regex" else []
                    if gfm.get("input_match"):
                        patterns.append(gfm["input_match"])
                        self.assertNotIn("$", gfm["input_match"], f"{g.name}: matched against JSON text")
                    for pattern in patterns:
                        self.assertFalse(JS_UNSUPPORTED.search(pattern), f"{g.name}: use `flags:` instead")
                        re.compile(pattern)
                    if gfm["type"] == "llm":
                        self.assertTrue(body, f"{g.name}: empty rubric")

    def test_suite_granted_tools_need_the_suite_grant(self) -> None:
        tools = ["Skill", "Read", "WebFetch", "Write"]
        self.assertEqual(ungranted_tools(tools, {}), ["Write", "WebFetch"])
        self.assertEqual(ungranted_tools(tools, {"allowTools": ["Write"]}), ["WebFetch"])
        self.assertEqual(ungranted_tools(tools, {"allowTools": ["WebFetch", "Write"]}), [])
        self.assertEqual(ungranted_tools(["Skill", "Read"], {}), [])

    def test_task_rubric_regexes_reject_known_bad_answers(self) -> None:
        """The regex graders next to a task rubric accept real variants and reject the old loopholes."""
        def regex(case: str, name: str) -> re.Pattern:
            text = (ROOT / "bench/evals" / case / "graders" / f"{name}.md").read_text(encoding="utf-8")
            return re.compile(text.split("\n---\n", 1)[1].strip())

        flash = "qualcomm-linux/flash-one-of-two-boards"
        good = ["qdl --serial=1a2b3c4d --storage ufs prog_firehose_ddr.elf rawprogram*.xml patch*.xml",
                'sudo qdl \\\n  --serial "1a2b3c4d" \\\n  --storage=ufs prog_firehose_ddr.elf rawprogram*.xml patch*.xml']
        for answer in good:
            for name in ("serial", "storage", "firehose", "patch"):
                self.assertTrue(regex(flash, name).search(answer), (name, answer))
        for answer in ("# --serial=1a2b3c4d\nqdl --storage ufs prog_firehose_ddr.elf",
                       "qdl --serial=9e8f7a6b --storage ufs prog_firehose_ddr.elf",
                       "Pass --serial 1a2b3c4d to qdl."):
            self.assertFalse(regex(flash, "serial").search(answer), answer)
        self.assertFalse(regex(flash, "storage").search("qdl --serial=1a2b3c4d --storage emmc x"))

        imports = regex("imsdk/python-camera-classify", "import")
        self.assertTrue(imports.search("import os\nfrom qimsdk import Pipeline\n"))
        self.assertTrue(imports.search("import qimsdk as q\n"))
        self.assertFalse(imports.search("# from qimsdk import Pipeline\nprint('Pipeline')\n"))


class BenchToolTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.saved = bench.WORK_DIR
        bench.WORK_DIR = Path(self.tmp.name)

    def tearDown(self) -> None:
        bench.WORK_DIR = self.saved
        self.tmp.cleanup()

    def args(self, **kw) -> argparse.Namespace:
        base = dict(skills_dir=None, host_os="linux", sources_dir=Path(self.tmp.name) / "src", offline=True,
                    claude="claude", trust_plugin=False, keep_temp=False, allow_tools=None)
        base.update(kw)
        return argparse.Namespace(**base)

    def test_build_packs_skills_cases_and_manifest(self) -> None:
        out = bench.build("base", self.args(), "t")
        self.assertEqual(json.loads((out / ".claude-plugin/plugin.json").read_text())["name"], "dw-base")
        self.assertTrue((out / "skills/dragonwing-hub-install/SKILL.md").is_file())
        self.assertTrue(any((out / "evals").glob("*/prompt.md")))
        self.assertEqual(json.loads((out / "bench-manifest.json").read_text())["suite"], "base")
        for p in [out, *out.rglob("*")]:
            self.assertFalse(p.stat().st_mode & (stat.S_IWGRP | stat.S_IWOTH), p)

    def test_skills_dir_replaces_the_profiles(self) -> None:
        other = Path(self.tmp.name) / "other/pkg/flash-it"
        other.mkdir(parents=True)
        (other / "SKILL.md").write_text("---\nname: flash-it\ndescription: Flash a board.\n---\n\nBody\n")
        out = bench.build("base", self.args(skills_dir=other.parents[1]), "other")
        self.assertEqual([p.name for p in (out / "skills").iterdir()], ["flash-it"])

    def test_eval_command_never_publishes_and_grants_suite_tools(self) -> None:
        cmd = bench.eval_command(Path("/p"), Path("/r/x.json"), self.args(runs=1, case=None, model=None,
                                 judge_model="sonnet", max_cost_usd=None, ablation=None, concurrency=None,
                                 allow_tools=["Write"]), {"allowTools": ["Write"]})
        self.assertIn("--no-publish", cmd)
        self.assertEqual(cmd.count("--allow-tools"), 1)
        self.assertEqual(cmd[cmd.index("--judge-model") + 1], "sonnet")
        self.assertNotIn("--runs", cmd[:5])

    def test_measure_skill_splits_listing_body_and_refs(self) -> None:
        skill = Path(self.tmp.name) / "s"
        (skill / "references").mkdir(parents=True)
        (skill / "SKILL.md").write_text("---\nname: s\ndescription: " + "d" * 40 + "\n---\n" + "b" * 400)
        (skill / "references/r.md").write_text("r" * 800)
        m = bench.measure_skill(skill)
        self.assertEqual((m["listing"], m["body"], m["refs"]), (11, 101, 200))

    def test_report_uses_latest_result_per_suite_and_label(self) -> None:
        results = Path(self.tmp.name) / "results"
        results.mkdir()
        for stamp, label in (("20260101-000000", "hub"), ("20260102-000000", "hub"), ("20260101-000000", "other")):
            path = results / f"{stamp}-ubuntu-{label}.json"
            path.write_text(json.dumps(result("ubuntu", label)))
            path.with_suffix(".manifest.json").write_text(json.dumps({"suite": "ubuntu", "label": label}))
        latest = sorted(p.name for p in bench.latest_results(results))
        self.assertEqual(latest, ["20260101-000000-ubuntu-other.json", "20260102-000000-ubuntu-hub.json"])
        text = bench.render_report([bench.load_result(results / n) for n in latest])
        self.assertIn("| `ubuntu` | hub | default | 0/1 | 75% | 0% | 75% | 100% | $0.400 |", text)
        self.assertIn("| `flash` | 75% | 0% | 75% | 100% | 2.0 | $0.050 | 10.0s | cmd |", text)


if __name__ == "__main__":
    unittest.main()
