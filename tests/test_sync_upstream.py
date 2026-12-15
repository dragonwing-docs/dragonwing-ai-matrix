# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "tools/sync-upstream.py"

SOURCE = {"id": "up", "displayName": "Upstream", "host": "github.com", "repo": "example/up",
          "visibility": "public", "defaultBranch": "main", "skillsRoot": "skills",
          "catalogFile": "skills.json"}


def row(name: str, **extra) -> dict:
    base = {"name": name, "displayName": name, "source": "up", "path": f"skills/{name}",
            "docPath": f"skills/{name}/SKILL.md", "description": "old", "audience": ["developers"],
            "category": "hub-category", "tags": ["hub-tag"], "profiles": ["p"],
            "compatibility": {"hostOs": ["linux"]}, "version": "0.1"}
    base.update(extra)
    return base


def manifest_skill(name: str, version: str, description: str) -> dict:
    return {"name": name, "displayName": name.title(), "description": description,
            "category": "upstream-category", "tags": ["upstream-tag"],
            "versions": [{"version": version, "path": f"skills/{name}",
                          "docPath": f"skills/{name}/SKILL.md",
                          "compatibility": {"hostOs": ["linux", "macos", "beos"],
                                            "targetOs": [{"os": "qualcomm_linux", "minVersion": "2.0",
                                                          "extra": "dropped"}]}}]}


class SyncUpstreamTests(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name) / "hub"
        self.cache = Path(self.tmp.name) / "cache"
        (self.root / "catalog").mkdir(parents=True)
        (self.root / "catalog/sources.json").write_text(json.dumps({"sources": [SOURCE]}))
        self.checkout = self.cache / "up"

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def write_upstream(self, manifest: list[dict], skills: dict[str, str]) -> None:
        (self.checkout).mkdir(parents=True, exist_ok=True)
        (self.checkout / "skills.json").write_text(json.dumps({"skills": manifest}))
        for name, frontmatter in skills.items():
            d = self.checkout / "skills" / name
            d.mkdir(parents=True, exist_ok=True)
            (d / "SKILL.md").write_text(f"---\n{frontmatter}\n---\n\n# {name}\n")

    def write_catalog(self, rows: list[dict]) -> None:
        (self.root / "catalog/catalog.json").write_text(json.dumps({"skills": rows}, indent=2) + "\n")

    def catalog(self) -> dict[str, dict]:
        return {s["name"]: s for s in json.loads((self.root / "catalog/catalog.json").read_text())["skills"]}

    def run_sync(self, *extra: str) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(SCRIPT), "--root", str(self.root), "--cache",
                               str(self.cache), "--offline", "--no-regen", *extra],
                              text=True, capture_output=True)

    def test_upstream_fields_update_and_hub_fields_survive(self) -> None:
        self.write_upstream([manifest_skill("alpha", "0.2", "new description")],
                            {"alpha": "name: alpha\ndescription: new description"})
        self.write_catalog([row("alpha")])
        self.assertEqual(self.run_sync().returncode, 0)
        alpha = self.catalog()["alpha"]
        self.assertEqual((alpha["version"], alpha["description"]), ("0.2", "new description"))
        self.assertEqual(alpha["compatibility"], {"hostOs": ["linux", "macos"],
                                                  "targetOs": [{"os": "qualcomm_linux", "minVersion": "2.0"}]})
        self.assertEqual((alpha["tags"], alpha["category"], alpha["profiles"]),
                         (["hub-tag"], "hub-category", ["p"]))

    def test_new_skill_lands_without_profile_and_removed_skill_is_flagged(self) -> None:
        self.write_upstream([manifest_skill("beta", "1.0", "beta skill")],
                            {"beta": "name: beta\ndescription: beta skill"})
        self.write_catalog([row("gone")])
        self.assertEqual(self.run_sync().returncode, 0)
        cat = self.catalog()
        self.assertEqual(cat["beta"]["profiles"], [])
        self.assertEqual(cat["beta"]["tags"], ["upstream-tag"])
        self.assertEqual(cat["gone"]["status"], "removed-upstream")

    def test_unlisted_and_oversized_skills_are_reported_not_applied(self) -> None:
        long = "x" * 1100
        self.write_upstream([], {"gamma": f"name: gamma\ndescription: \"{long}\"\nmetadata:\n  version: \"2.0\""})
        self.write_catalog([row("gamma", description="hub short copy")])
        problems = Path(self.tmp.name) / "problems.json"
        self.assertEqual(self.run_sync("--problems", str(problems)).returncode, 0)
        gamma = self.catalog()["gamma"]
        self.assertEqual((gamma["description"], gamma["version"]), ("hub short copy", "2.0"))
        messages = " ".join(p["message"] for p in json.loads(problems.read_text()))
        self.assertIn("1100 chars", messages)
        self.assertIn("not listed in skills.json", messages)

    def test_check_mode_reports_stale_without_writing(self) -> None:
        self.write_upstream([manifest_skill("alpha", "0.2", "new")], {"alpha": "name: alpha\ndescription: new"})
        self.write_catalog([row("alpha")])
        before = (self.root / "catalog/catalog.json").read_text()
        self.assertEqual(self.run_sync("--check").returncode, 1)
        self.assertEqual((self.root / "catalog/catalog.json").read_text(), before)
        self.assertEqual(self.run_sync().returncode, 0)
        self.assertEqual(self.run_sync("--check").returncode, 0)

    def test_frontmatter_description_only_seeds_new_rows(self) -> None:
        self.write_upstream([], {"delta": "name: delta\ndescription: >-\n  First line\n  continues. Use when asked.",
                                 "kept": "name: kept\ndescription: Trigger text. Use when asked."})
        self.write_catalog([row("kept", description="hub summary")])
        self.run_sync()
        cat = self.catalog()
        self.assertEqual(cat["delta"]["description"], "First line continues.")
        self.assertEqual(cat["kept"]["description"], "hub summary")


if __name__ == "__main__":
    unittest.main()
