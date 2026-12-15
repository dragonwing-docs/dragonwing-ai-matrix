# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
"""check-catalog.py must refuse a skill folder that no catalog row ships.

Without this check, a skill folder can sit in the repo with no catalog row: no profile installs it,
no marketplace entry lists it, and the per-skill checks never look at it.
Each test runs the checker on a throwaway copy of the repository.
"""
from __future__ import annotations

import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
COPIED = ("catalog", "skills", "tools", "docs", ".claude-plugin", "README.md")


class SkillFoldersAreCatalogedTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self._tmp.cleanup)
        self.root = Path(self._tmp.name)
        for name in COPIED:
            src = ROOT / name
            if src.is_dir():
                shutil.copytree(src, self.root / name, ignore=shutil.ignore_patterns("__pycache__"))
            else:
                shutil.copy2(src, self.root / name)

    def check(self) -> subprocess.CompletedProcess:
        return subprocess.run([sys.executable, str(self.root / "tools/check-catalog.py")],
                              capture_output=True, text=True)

    def edit_catalog(self, edit) -> None:
        path = self.root / "catalog/catalog.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        edit(data["skills"])
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    def test_the_real_tree_passes(self) -> None:
        result = self.check()
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_every_skill_folder_has_a_hub_row(self) -> None:
        rows = json.loads((ROOT / "catalog/catalog.json").read_text(encoding="utf-8"))["skills"]
        hub = {row["path"] for row in rows if row["source"] == "hub"}
        folders = {p.relative_to(ROOT).as_posix() for p in (ROOT / "skills").iterdir() if p.is_dir()}
        self.assertEqual(folders - hub, set())

    def test_a_folder_without_a_row_fails(self) -> None:
        folder = self.root / "skills/dragonwing-unlisted"
        folder.mkdir()
        (folder / "SKILL.md").write_text("---\nname: dragonwing-unlisted\ndescription: x\n---\n", encoding="utf-8")
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("[QDH007] skills/dragonwing-unlisted: not in catalog/catalog.json", result.stderr)

    def test_dropping_a_hub_row_orphans_its_folder(self) -> None:
        self.edit_catalog(lambda rows: rows.remove(
            next(r for r in rows if r["name"] == "dragonwing-export-for-hexagon-npu")))
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("[QDH007] skills/dragonwing-export-for-hexagon-npu: not in catalog", result.stderr)

    def test_a_hub_row_must_point_at_its_own_folder(self) -> None:
        def misplace(rows: list[dict]) -> None:
            row = next(r for r in rows if r["name"] == "dragonwing-export-for-hexagon-npu")
            row["path"] = "skills/export-for-hexagon-npu"
        self.edit_catalog(misplace)
        shutil.move(self.root / "skills/dragonwing-export-for-hexagon-npu",
                    self.root / "skills/export-for-hexagon-npu")
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("[QDH007] catalog/catalog.json: hub skill dragonwing-export-for-hexagon-npu path must be",
                      result.stderr)


    def test_a_server_row_must_match_its_profile_membership(self) -> None:
        path = self.root / "catalog/mcp-servers.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        next(s for s in data["servers"] if s["id"] == "dragonwing-docs")["profiles"] = ["all"]
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("[QDH057] catalog/mcp-servers.json: dragonwing-docs profiles ['all']", result.stderr)

    def test_a_skill_name_that_is_not_a_plain_folder_name_fails(self) -> None:
        def rename(rows: list[dict]) -> None:
            next(r for r in rows if r["source"] != "hub")["name"] = "../escape"
        self.edit_catalog(rename)
        result = self.check()
        self.assertEqual(result.returncode, 1)
        self.assertIn("[QDH060]", result.stderr)

    def test_a_path_that_climbs_out_of_the_checkout_fails(self) -> None:
        for bad in ("../outside", "skills/../../outside", "/abs/skill"):
            with self.subTest(path=bad):
                def move(rows: list[dict]) -> None:
                    next(r for r in rows if r["source"] != "hub")["path"] = bad
                self.edit_catalog(move)
                result = self.check()
                self.assertEqual(result.returncode, 1)
                self.assertIn("[QDH060]", result.stderr)


class InstallRowGuardTests(unittest.TestCase):
    """tools/catalog.py refuses rows that would install outside the agent's skills directory."""

    def setUp(self) -> None:
        import importlib.util
        spec = importlib.util.spec_from_file_location("catalog", ROOT / "tools/catalog.py")
        self.catalog = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.catalog)

    def test_safe_paths(self) -> None:
        for path in ("skills/a", "plugins/x/skills/y", "a.b/c_d"):
            with self.subTest(path=path):
                self.assertTrue(self.catalog.safe_rel_path(path))

    def test_unsafe_paths(self) -> None:
        for path in ("", "/etc", "..", "a/../../b", "a\\..\\b", "C:/x"):
            with self.subTest(path=path):
                self.assertFalse(self.catalog.safe_rel_path(path))

    def test_unsafe_names(self) -> None:
        for name in ("..", ".hidden", "a/b", "A", "-x", ""):
            with self.subTest(name=name):
                self.assertIsNone(self.catalog.SAFE_NAME.match(name))


if __name__ == "__main__":
    unittest.main()
