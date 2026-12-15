# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "skills/dragonwing-mcp-install/scripts/mcp-install.py"


class McpInstallTests(unittest.TestCase):
    def run_installer(self, home: Path, project: Path, client: str, *extra: str) -> subprocess.CompletedProcess:
        env = os.environ.copy()
        env["HOME"] = str(home)
        return subprocess.run(
            [
                sys.executable,
                str(SCRIPT),
                "--server",
                "dragonwing-docs",
                "--client",
                client,
                "--project",
                str(project),
                *extra,
            ],
            cwd=ROOT,
            env=env,
            text=True,
            capture_output=True,
        )

    def test_every_supported_client_writes_expected_config(self) -> None:
        cases = {
            "claude": ("home", ".claude.json", "mcpServers"),
            "codex": ("home", ".codex/config.toml", None),
            "cursor": ("project", ".cursor/mcp.json", "mcpServers"),
            "omp": ("home", ".omp/agent/mcp.json", "mcpServers"),
            "project": ("project", ".mcp.json", "mcpServers"),
            "vscode": ("project", ".vscode/mcp.json", "servers"),
        }
        for client, (base, relative, container) in cases.items():
            with self.subTest(client=client), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                home, project = root / "home", root / "project"
                home.mkdir()
                project.mkdir()
                result = self.run_installer(home, project, client)
                self.assertEqual(result.returncode, 0, result.stderr)
                path = (home if base == "home" else project) / relative
                self.assertTrue(path.is_file())
                if container:
                    data = json.loads(path.read_text(encoding="utf-8"))
                    self.assertEqual(
                        data[container]["dragonwing-docs"]["url"],
                        "https://dragonwingdocs.qualcomm.com/mcp",
                    )
                else:
                    text = path.read_text(encoding="utf-8")
                    self.assertEqual(text.count("[mcp_servers.dragonwing-docs]"), 1)

    def test_codex_force_replaces_parent_and_child_tables(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home, project = root / "home", root / "project"
            home.mkdir()
            project.mkdir()
            path = home / ".codex/config.toml"
            path.parent.mkdir()
            path.write_text(
                """[mcp_servers.other]
type = "http"
url = "https://example.invalid/other"

[mcp_servers.dragonwing-docs]
type = "http"
url = "https://old.example.invalid/mcp"

[mcp_servers.dragonwing-docs.headers]
Authorization = "Bearer stale-secret"
""",
                encoding="utf-8",
            )
            result = self.run_installer(home, project, "codex", "--force")
            self.assertEqual(result.returncode, 0, result.stderr)
            text = path.read_text(encoding="utf-8")
            self.assertEqual(text.count("[mcp_servers.dragonwing-docs]"), 1)
            self.assertIn("[mcp_servers.other]", text)
            self.assertNotIn("old.example.invalid", text)
            self.assertNotIn("dragonwing-docs.headers", text)
            self.assertNotIn("stale-secret", text)
            self.assertTrue(Path(str(path) + ".bak").is_file())

    def test_existing_server_is_refused_without_force(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home, project = root / "home", root / "project"
            home.mkdir()
            project.mkdir()
            self.assertEqual(self.run_installer(home, project, "cursor").returncode, 0)
            result = self.run_installer(home, project, "cursor")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("refusing to overwrite", result.stderr)

    def test_board_os_does_not_gate_install(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home, project = root / "home", root / "project"
            home.mkdir()
            project.mkdir()
            env = os.environ.copy()
            env["HOME"] = str(home)
            command = [
                sys.executable,
                str(SCRIPT),
                "--server",
                "qualcomm-ide",
                "--client",
                "vscode",
                "--project",
                str(project),
            ]
            installed = subprocess.run(command, cwd=ROOT, env=env, text=True, capture_output=True)
            self.assertEqual(installed.returncode, 0, installed.stderr)
            self.assertIn("note: Runs inside VS Code", installed.stdout)
            self.assertIn("qualcomm-ide", (project / ".vscode/mcp.json").read_text())
            # The old confirmation flag is still accepted.
            again = subprocess.run(command + ["--yes-target-os", "--force"], cwd=ROOT, env=env,
                                   text=True, capture_output=True)
            self.assertEqual(again.returncode, 0, again.stderr)

    def test_profile_installs_every_server_and_skips_existing(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            home, project = root / "home", root / "project"
            home.mkdir()
            project.mkdir()
            env = os.environ.copy()
            env["HOME"] = str(home)
            command = [sys.executable, str(SCRIPT), "--profile", "base", "--client", "claude"]
            first = subprocess.run(command, cwd=ROOT, env=env, text=True, capture_output=True)
            self.assertEqual(first.returncode, 0, first.stderr)
            servers = json.loads((home / ".claude.json").read_text())["mcpServers"]
            self.assertEqual(set(servers), {"dragonwing-docs", "imsdk-docs", "geniex-docs"})
            # Re-running is safe: configured servers are skipped, not an error.
            again = subprocess.run(command, cwd=ROOT, env=env, text=True, capture_output=True)
            self.assertEqual(again.returncode, 0, again.stderr)
            self.assertEqual(again.stdout.count("skip "), 3)
            ide = subprocess.run(command[:3] + ["ide"] + command[4:], cwd=ROOT, env=env, text=True,
                                 capture_output=True)
            self.assertEqual(ide.returncode, 0, ide.stderr)
            self.assertIn("installed qualcomm-ide into claude", ide.stdout)
            unknown = subprocess.run(command[:3] + ["nope"] + command[4:], cwd=ROOT, env=env,
                                     text=True, capture_output=True)
            self.assertNotEqual(unknown.returncode, 0)

    def test_profile_backup_keeps_the_config_from_before_the_run(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            config = home / ".claude.json"
            original = '{"theme": "dark"}\n'
            config.write_text(original, encoding="utf-8")
            result = self.run_profiles(home, "--profile", "base")
            self.assertEqual(result.returncode, 0, result.stderr)
            self.assertEqual(len(json.loads(config.read_text())["mcpServers"]), 3)
            self.assertEqual((home / ".claude.json.bak").read_text(encoding="utf-8"), original)

    def run_profiles(self, home: Path, *argv: str) -> subprocess.CompletedProcess:
        env = os.environ.copy()
        env["HOME"] = str(home)
        return subprocess.run(
            [sys.executable, str(SCRIPT), *argv, "--client", "claude"],
            cwd=ROOT, env=env, text=True, capture_output=True,
        )

    def test_profile_accepts_several_profiles_and_adds_shared_servers_once(self) -> None:
        # ubuntu has no server of its own and ide adds qualcomm-ide; every profile includes the docs servers.
        spellings = (
            ["--profile", "ubuntu", "ide"],
            ["--profile", "ubuntu,ide"],
            ["--profile", "ubuntu", "--profile", "ide"],
        )
        for argv in spellings:
            with self.subTest(argv=argv), tempfile.TemporaryDirectory() as tmp:
                home = Path(tmp)
                result = self.run_profiles(home, *argv)
                self.assertEqual(result.returncode, 0, result.stderr)
                servers = json.loads((home / ".claude.json").read_text())["mcpServers"]
                self.assertEqual(set(servers), {"dragonwing-docs", "imsdk-docs", "geniex-docs", "qualcomm-ide"})
                installed = [line for line in result.stdout.splitlines() if line.startswith("installed ")]
                self.assertEqual(len(installed), 4, installed)

    def test_repeating_the_profile_flag_adds_to_the_list_instead_of_replacing_it(self) -> None:
        # A profile named in an earlier --profile must not be dropped silently, typos included.
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            result = self.run_profiles(home, "--profile", "nope", "--profile", "ide")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("unknown profile 'nope'", result.stderr)
            self.assertFalse((home / ".claude.json").exists())

    def test_profile_all_adds_the_servers_of_every_profile(self) -> None:
        for argv in (["--profile", "all"], ["--profile", "ide", "all"]):
            with self.subTest(argv=argv), tempfile.TemporaryDirectory() as tmp:
                home = Path(tmp)
                result = self.run_profiles(home, *argv)
                self.assertEqual(result.returncode, 0, result.stderr)
                servers = json.loads((home / ".claude.json").read_text())["mcpServers"]
                self.assertEqual(set(servers), {"dragonwing-docs", "imsdk-docs", "geniex-docs", "qualcomm-ide"})

    def test_profile_base_next_to_another_profile_drops_neither(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            result = self.run_profiles(home, "--profile", "ide", "base")
            self.assertEqual(result.returncode, 0, result.stderr)
            servers = json.loads((home / ".claude.json").read_text())["mcpServers"]
            self.assertEqual(set(servers), {"dragonwing-docs", "imsdk-docs", "geniex-docs", "qualcomm-ide"})
            self.assertNotIn("[warn]", result.stderr)

    def test_unknown_profile_writes_nothing_and_lists_the_valid_ones(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            result = self.run_profiles(home, "--profile", "ubuntu", "nope")
            self.assertNotEqual(result.returncode, 0)
            self.assertIn("Cannot install unknown profile 'nope'.", result.stderr)
            self.assertIn("Available profiles:", result.stderr)
            self.assertIn("ide", result.stderr)
            self.assertFalse((home / ".claude.json").exists())


if __name__ == "__main__":
    unittest.main()
