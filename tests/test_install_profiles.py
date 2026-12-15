# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
"""Several profiles in one `install.sh --profile` run (issue #2).

The selection and merge logic is checked on a small synthetic catalog. install.sh is then run
end to end against the real catalog, each run with its own HOME so the real agent directories
are never touched. Nothing here needs the network: every real install uses hub-owned skills.
"""
from __future__ import annotations

import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
INSTALL = ROOT / "install.sh"
MCP_INSTALL = ROOT / "skills/dragonwing-mcp-install/scripts/mcp-install.py"

_spec = importlib.util.spec_from_file_location("catalog", ROOT / "tools/catalog.py")
catalog = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(catalog)


def tiny_catalog() -> dict:
    """Profile `base` (skill `core`) is in every profile, a and b share `shared`, and b adds two skills that need Linux."""

    def skill(name: str, hosts: list[str] | None = None) -> dict:
        row = {"name": name, "source": "hub", "path": f"skills/{name}"}
        if hosts:
            row["compatibility"] = {"hostOs": hosts}
        return row

    return {
        "sources": {"sources": [{"id": "hub"}]},
        "catalog": {"skills": [
            skill("core"), skill("shared"), skill("only-a"), skill("only-b"),
            skill("linux-one", ["linux"]), skill("linux-two", ["linux"]),
        ]},
        "mcp": {"servers": [{"id": "docs"}, {"id": "ide"}]},
        "profiles": {"profiles": [
            {"id": "base", "skills": ["core"], "mcpServers": ["docs"]},
            {"id": "a", "include": ["base"], "skills": ["shared", "only-a", "linux-one"]},
            {"id": "b", "include": ["base"], "skills": ["shared", "only-b", "linux-one", "linux-two"],
             "mcpServers": ["ide"]},
        ]},
    }


class SelectionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = tiny_catalog()

    def test_ids_split_on_commas_and_blanks_keep_order_and_drop_repeats(self) -> None:
        split = catalog.split_profile_ids
        self.assertEqual(split(["a", "b"]), ["a", "b"])
        self.assertEqual(split(["a,b", "c"]), ["a", "b", "c"])
        self.assertEqual(split(["a, b  c", ",", "a"]), ["a", "b", "c"])
        self.assertEqual(split("b,a"), ["b", "a"])
        self.assertEqual(split([""]), [])

    def test_valid_ids_come_back_in_the_order_given(self) -> None:
        self.assertEqual(catalog.select_profiles(["b", "a", "b"], self.data), ["b", "a"])

    def test_an_unknown_id_is_named_and_the_valid_ones_listed(self) -> None:
        with self.assertRaises(catalog.ProfileSelectionError) as ctx:
            catalog.select_profiles(["a", "nope"], self.data)
        self.assertEqual(
            str(ctx.exception),
            "Cannot install unknown profile 'nope'.\nAvailable profiles: base, a, b, or all for every profile",
        )

    def test_every_unknown_id_is_named_at_once(self) -> None:
        with self.assertRaises(catalog.ProfileSelectionError) as ctx:
            catalog.select_profiles(["x", "a", "y"], self.data)
        self.assertIn("unknown profiles 'x', 'y'", str(ctx.exception))

    def test_all_selects_every_profile_in_catalog_order(self) -> None:
        # base is in every profile, so the expansion leaves it out instead of resolving it twice.
        for values in (["all"], ["all", "all"], ["b", "all"], ["a", "all", "base"], ["a,all"]):
            with self.subTest(values=values):
                self.assertEqual(catalog.select_profiles(values, self.data), ["a", "b"])

    def test_base_alone_is_kept_and_next_to_other_profiles_is_dropped(self) -> None:
        self.assertEqual(catalog.select_profiles(["base"], self.data), ["base"])
        self.assertEqual(catalog.select_profiles(["base", "base"], self.data), ["base"])
        self.assertEqual(catalog.select_profiles(["a", "base", "b"], self.data), ["a", "b"])
        self.assertEqual(catalog.select_profiles(["base,b"], self.data), ["b"])

    def test_all_resolves_to_the_union_of_every_profile(self) -> None:
        ids = catalog.select_profiles(["all"], self.data)
        skills, servers, _skipped = catalog.resolve_profiles(ids, "linux", self.data)
        self.assertEqual(skills, ["core", "shared", "only-a", "linux-one", "only-b", "linux-two"])
        self.assertEqual(servers, ["docs", "ide"])

    def test_the_mcp_command_names_all_only_for_every_profile(self) -> None:
        arg = catalog.profile_selection_arg
        self.assertEqual(arg(["a", "b"], self.data), "all")
        self.assertEqual(arg(["b", "a"], self.data), "all")
        self.assertEqual(arg(["a"], self.data), "a")
        self.assertEqual(arg(["base"], self.data), "base")

    def test_an_unknown_id_is_refused_even_next_to_all(self) -> None:
        with self.assertRaises(catalog.ProfileSelectionError):
            catalog.select_profiles(["all", "nope"], self.data)

    def test_no_ids_is_refused_with_the_valid_ones_listed(self) -> None:
        for values in ([], [","], [""]):
            with self.subTest(values=values), self.assertRaises(catalog.ProfileSelectionError) as ctx:
                catalog.select_profiles(values, self.data)
            self.assertIn("Available profiles: base, a, b, or all for every profile", str(ctx.exception))


class MergeTests(unittest.TestCase):
    def setUp(self) -> None:
        self.data = tiny_catalog()

    def test_shared_skills_and_servers_appear_once_in_profile_order(self) -> None:
        skills, servers, skipped = catalog.resolve_profiles(["a", "b"], "linux", self.data)
        self.assertEqual(skills, ["core", "shared", "only-a", "linux-one", "only-b", "linux-two"])
        self.assertEqual(servers, ["docs", "ide"])
        self.assertEqual(skipped, [])
        skills, _servers, _skipped = catalog.resolve_profiles(["b", "a"], "linux", self.data)
        self.assertEqual(skills, ["core", "shared", "only-b", "linux-one", "linux-two", "only-a"])

    def test_host_filtering_applies_to_each_profile_and_skips_are_reported_once(self) -> None:
        skills, _servers, skipped = catalog.resolve_profiles(["a", "b"], "macos", self.data)
        self.assertEqual(skills, ["core", "shared", "only-a", "only-b"])
        # linux-one is skipped by both profiles but reported once.
        self.assertEqual(skipped, ["linux-one", "linux-two"])

    def test_one_profile_resolves_exactly_as_before_on_every_real_profile(self) -> None:
        data = catalog.load_all()
        for profile in data["profiles"]["profiles"]:
            for host in ("linux", "macos", "windows"):
                with self.subTest(profile=profile["id"], host=host):
                    self.assertEqual(
                        catalog.resolve_profiles([profile["id"]], host, data),
                        catalog.resolve_profile(profile["id"], host, data),
                    )


class InstallShTests(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name) / "home"
        self.home.mkdir()
        self.sources = Path(tmp.name) / "sources"
        self.data = catalog.load_all()
        self.available = [p["id"] for p in self.data["profiles"]["profiles"]]

    def install(self, *args: str, host: str = "linux") -> subprocess.CompletedProcess:
        env = os.environ.copy()
        env["HOME"] = str(self.home)
        return subprocess.run(
            ["bash", str(INSTALL), "--host-os", host, "--sources-dir", str(self.sources), *args],
            cwd=ROOT, env=env, text=True, capture_output=True,
        )

    def listed(self, *args: str, host: str = "linux") -> list[str]:
        result = self.install(*args, "--list", host=host)
        self.assertEqual(result.returncode, 0, result.stderr)
        return [line.split()[0] for line in result.stdout.splitlines() if line.strip()]

    def resolved(self, profile: str, host: str = "linux") -> tuple[list[str], list[str], list[str]]:
        return catalog.resolve_profile(profile, host, self.data)

    def union(self, profiles: list[str], index: int = 0, host: str = "linux") -> list[str]:
        merged: list[str] = []
        for profile in profiles:
            merged += [x for x in self.resolved(profile, host)[index] if x not in merged]
        return merged

    def left_behind(self) -> list[str]:
        """What an install leaves on disk: agent skill directories, and a sources checkout directory.

        Only these, not every file under HOME: an interpreter may cache bytecode there on its own
        (Apple's system Python does, under ~/Library/Caches).
        """
        found = [d for d in (".claude", ".codex", ".cursor", ".omp", ".dragonwing") if (self.home / d).exists()]
        return found + (["sources"] if self.sources.exists() else [])

    # -- accepted spellings and the merged result --------------------------------------------

    def test_every_spelling_selects_the_same_skills(self) -> None:
        expected = self.listed("--profile", "ubuntu", "ml")
        spellings = (
            ["--profile", "ubuntu,ml"],
            ["--profile=ubuntu", "ml"],
            ["--profile=ubuntu,ml"],
            ["--profile", "ubuntu", "--profile", "ml"],
            ["--profile", "ubuntu,ml", "--profile", "ml"],
            ["--profile", "ubuntu, ml"],
        )
        for args in spellings:
            with self.subTest(args=args):
                self.assertEqual(self.listed(*args), expected)

    def test_the_list_is_the_union_of_the_single_profile_lists(self) -> None:
        # The baseline is shared by both profiles; the oracle is the unchanged one-profile resolver.
        self.assertEqual(self.listed("--profile", "ubuntu", "ml"), self.union(["ubuntu", "ml"]))

    def test_skills_that_profiles_share_are_listed_once(self) -> None:
        shared = set(self.resolved("qualcomm-linux")[0]) & set(self.resolved("board-bringup")[0])
        self.assertTrue(shared, "pick two profiles that really share skills")
        names = self.listed("--profile", "qualcomm-linux", "board-bringup")
        self.assertEqual(len(names), len(set(names)))
        self.assertEqual(names, self.union(["qualcomm-linux", "board-bringup"]))

    def test_skipped_skills_are_reported_once_for_the_whole_set(self) -> None:
        result = self.install("--profile", "qualcomm-linux", "board-bringup", "--list", host="macos")
        self.assertEqual(result.returncode, 0, result.stderr)
        skips = [line for line in result.stderr.splitlines() if line.startswith("[skip]")]
        self.assertEqual(len(skips), len(set(skips)), "a skill shared by two profiles was reported twice")
        expected = set(self.union(["qualcomm-linux", "board-bringup"], index=2, host="macos"))
        self.assertTrue(expected, "pick profiles that have skills this host cannot run")
        self.assertEqual({line.split()[1] for line in skips}, expected)

    def test_flags_after_the_profiles_still_apply(self) -> None:
        result = self.install("--profile", "ubuntu", "ml", "--targets", "codex", "--dry-run", "--offline")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("Targets: codex", result.stdout)
        self.assertNotIn("[claude]", result.stdout)

    # -- unknown IDs fail fast ----------------------------------------------------------------

    def test_an_unknown_profile_installs_nothing_and_lists_the_valid_ones(self) -> None:
        for args in (["--profile", "ubuntu", "nope"], ["--profile", "nope,ubuntu"], ["--profile", "all", "nope"]):
            with self.subTest(args=args):
                result = self.install(*args, "--targets", "claude,codex", "--offline")
                self.assertEqual(result.returncode, 1)
                self.assertEqual(result.stdout, "")
                self.assertIn("Cannot install unknown profile 'nope'.", result.stderr)
                self.assertIn("Available profiles: " + ", ".join(self.available), result.stderr)
                self.assertEqual(self.left_behind(), [], "a failed run still installed something")

    def test_an_id_that_looks_like_a_flag_is_reported_as_unknown(self) -> None:
        result = self.install("--profile=-x", "--list")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Cannot install unknown profile '-x'.", result.stderr)
        self.assertNotIn("usage:", result.stderr)

    def test_every_unknown_profile_is_named_at_once(self) -> None:
        result = self.install("--profile", "mll", "ubuntu", "foo", "--list")
        self.assertEqual(result.returncode, 1)
        self.assertIn("Cannot install unknown profiles 'mll', 'foo'.", result.stderr)

    def test_a_profile_flag_needs_an_id(self) -> None:
        for args in (["--profile"], ["--profile", "--list"], ["--profile", ""], ["--profile="]):
            with self.subTest(args=args):
                result = self.install(*args)
                self.assertEqual(result.returncode, 1)
                self.assertIn("--profile requires an id", result.stderr)

    def test_a_list_with_no_ids_is_refused_and_the_valid_ones_listed(self) -> None:
        result = self.install("--profile", ",", "--list")
        self.assertEqual(result.returncode, 1)
        self.assertIn("No profile given.", result.stderr)
        self.assertIn("Available profiles: " + ", ".join(self.available), result.stderr)

    def test_list_profiles_still_works_with_a_bad_profile_flag(self) -> None:
        # It is how a user finds the valid IDs, so a typo next to it must not stop it.
        result = self.install("--profile", "nope", "--list-profiles")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("install: ./install.sh --profile ubuntu", result.stdout)

    # -- base and all -------------------------------------------------------------------------

    def test_no_profile_flag_installs_the_base_profile(self) -> None:
        self.assertEqual(self.listed(), self.resolved("base")[0])

    def test_every_profile_inherits_base(self) -> None:
        base = self.resolved("base")
        for pid in self.available:
            with self.subTest(profile=pid):
                skills, servers, _skipped = self.resolved(pid)
                self.assertLessEqual(set(base[0]), set(skills))
                self.assertLessEqual(set(base[1]), set(servers))

    def test_all_lists_the_union_of_every_profile(self) -> None:
        everything = self.union(self.available)
        self.assertEqual(sorted(self.listed("--profile", "all")), sorted(everything))
        self.assertEqual(sorted(self.listed("--profile", "ubuntu", "all")), sorted(everything))

    def test_base_next_to_other_profiles_adds_nothing_and_drops_nothing(self) -> None:
        result = self.install("--profile", "ubuntu", "base", "ml", "--list")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual([line.split()[0] for line in result.stdout.splitlines()],
                         self.listed("--profile", "ubuntu", "ml"))
        self.assertNotIn("[warn]", result.stderr)

    def test_a_dry_run_with_all_names_every_profile_and_one_short_mcp_command(self) -> None:
        # --skills keeps the run on hub-owned skills, so no upstream checkout is needed offline.
        result = self.install("--profile", "all", "--skills", "dragonwing-hub-install",
                              "--dry-run", "--offline", "--targets", "claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        selected = [pid for pid in self.available if pid != "base"]
        self.assertIn("\nProfiles: " + ", ".join(selected) + "\n", result.stdout)
        self.assertIn("mcp-install.py --profile all --client claude", result.stdout)

    def test_a_real_install_with_base_links_only_the_baseline(self) -> None:
        result = self.install("--profile", "base", "--offline", "--targets", "claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertIn("\nProfile: base\n", result.stdout)
        linked = sorted(p.name for p in (self.home / ".claude/skills").iterdir())
        self.assertEqual(linked, sorted(self.resolved("base")[0]))
        self.assertIn("mcp-install.py --profile base --client claude", result.stdout)

    # -- a real install -----------------------------------------------------------------------

    def test_a_real_install_links_the_union_once_and_a_rerun_changes_nothing(self) -> None:
        args = ("--profile", "ubuntu", "ml", "--offline", "--targets", "claude,codex")
        first = self.install(*args)
        self.assertEqual(first.returncode, 0, first.stderr)
        self.assertIn("\nProfiles: ubuntu, ml\n", first.stdout)
        self.assertEqual(self.left_behind(), [".claude", ".codex"], "left_behind() must see a real install")
        want = sorted(self.union(["ubuntu", "ml"]))
        for agent in (".claude", ".codex"):
            skills = self.home / agent / "skills"
            self.assertEqual(sorted(p.name for p in skills.iterdir()), want)
            for name in want:
                self.assertTrue((skills / name / "SKILL.md").is_file(), f"{agent}/{name} does not resolve")
        again = self.install(*args)
        self.assertEqual(again.returncode, 0, again.stderr)
        self.assertEqual(again.stdout.count("(already linked)"), 2 * len(want))

    # -- the MCP hint -------------------------------------------------------------------------

    def test_one_mcp_hint_covers_the_whole_set_and_the_command_it_prints_works(self) -> None:
        result = self.install("--profile", "ide", "ubuntu", "--dry-run", "--offline", "--targets", "claude")
        self.assertEqual(result.returncode, 0, result.stderr)
        servers = catalog.resolve_profiles(["ide", "ubuntu"], "linux", self.data)[1]
        self.assertEqual(len(servers), len(set(servers)))
        self.assertGreater(len(servers), len(self.resolved("ubuntu")[1]), "ide should add a server")
        self.assertEqual(result.stdout.count("MCP servers are not added by install.sh"), 1)
        self.assertIn(f"Add these profiles' {len(servers)} ({', '.join(servers)}) to your agent", result.stdout)

        command = next(line for line in result.stdout.splitlines() if "mcp-install.py" in line)
        self.assertTrue(command.endswith("mcp-install.py --profile ide,ubuntu --client claude"), command)
        env = os.environ.copy()
        env["HOME"] = str(self.home)
        run = subprocess.run(
            [sys.executable, str(MCP_INSTALL), *command.split("mcp-install.py", 1)[1].split()],
            cwd=ROOT, env=env, text=True, capture_output=True,
        )
        self.assertEqual(run.returncode, 0, run.stderr)
        self.assertEqual(run.stdout.count("installed "), len(servers))

    # -- nothing changes for one profile ------------------------------------------------------

    def test_one_profile_and_the_default_read_as_they_always_did(self) -> None:
        one = self.install("--profile", "ubuntu", "--dry-run", "--offline", "--targets", "claude")
        self.assertEqual(one.returncode, 0, one.stderr)
        self.assertIn("\nProfile: ubuntu\n", one.stdout)
        self.assertIn(f"Add this profile's {len(self.resolved('ubuntu')[1])} (", one.stdout)
        self.assertIn("mcp-install.py --profile ubuntu --client claude", one.stdout)
        default = self.install("--dry-run", "--offline", "--targets", "claude")
        self.assertEqual(default.returncode, 0, default.stderr)
        self.assertIn("\nProfile: base\n", default.stdout)

    def test_help_and_profile_list_mention_combining_profiles(self) -> None:
        helped = self.install("--help")
        self.assertEqual(helped.returncode, 0, helped.stderr)
        self.assertIn("./install.sh --profile ubuntu ml", helped.stdout)
        # --help prints a fixed line range of the header comment: it must still reach the Targets block.
        self.assertIn("project -> <project>/.claude/skills", helped.stdout)
        profiles = self.install("--list-profiles")
        self.assertEqual(profiles.returncode, 0, profiles.stderr)
        self.assertIn("./install.sh --profile ubuntu ml", profiles.stdout)


if __name__ == "__main__":
    unittest.main()
