# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
from __future__ import annotations

import importlib.util
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("check_public", ROOT / "tools/check-public.py")
check_public = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(check_public)


def quad(*parts: int) -> str:
    # Built at runtime so this file does not itself trip check-public.
    return ".".join(str(part) for part in parts)


PRIVATE = quad(10, 20, 30, 40)
LAB = quad(192, 168, 1, 20)
QC = "qualcomm" + ".com"
SDK_VERSION = quad(6, 7, 0, 0)


class ConcreteIpv4Tests(unittest.TestCase):
    def flagged(self, line: str) -> list[str]:
        return [str(address) for address in check_public.concrete_ipv4s(line)]

    def test_version_strings_pass(self) -> None:
        for line in (
            f"Distilled from Hexagon SDK {SDK_VERSION} (tools 21.0.04)",
            f"cd /path/to/Hexagon_SDK/{SDK_VERSION} && source setup_sdk_env.source",
            f"SDK=/path/hexagon-sdk-{SDK_VERSION}",
            f"download/software/sdks/Hexagon_SDK/Linux/Debian/{SDK_VERSION}/Hexagon_SDK_Linux.zip",
            f"SDK 6.7.0 ships QEMU {quad(14, 0, 1, 0)}",
            f"| SDK | {quad(6, 7, 0, 1)} build |",
            f"release v{SDK_VERSION}",
            f"version={SDK_VERSION}",
            f"Requirements: SDK \u2265 {quad(6, 5, 0, 0)} (6.7 recommended)",
        ):
            with self.subTest(line=line):
                self.assertEqual(self.flagged(line), [])

    def test_real_addresses_are_flagged(self) -> None:
        for line in (
            f"example device: {PRIVATE}",
            f"ssh root@{PRIVATE}",
            f"ssh to the sdk-host {PRIVATE}",
            f"SDK server at {PRIVATE}",
            f"adb connect {PRIVATE}:5555",
            f"dev {PRIVATE}",
        ):
            with self.subTest(line=line):
                self.assertEqual(self.flagged(line), [PRIVATE])

    def test_version_does_not_hide_a_later_address(self) -> None:
        line = f"SDK {SDK_VERSION} on board {PRIVATE}"
        self.assertEqual(self.flagged(line), [PRIVATE])

    def test_a_version_keyword_does_not_hide_a_private_address(self) -> None:
        self.assertEqual(self.flagged(f"version {LAB}"), [LAB])
        self.assertEqual(self.flagged(f"SDK {PRIVATE}"), [PRIVATE])

    def test_allowed_addresses_still_pass(self) -> None:
        self.assertEqual(self.flagged(f"listen on {quad(127, 0, 0, 1)}"), [])
        self.assertEqual(self.flagged(f"example {quad(192, 0, 2, 10)}"), [])


class MarkerTests(unittest.TestCase):
    def static(self, line: str) -> list[str]:
        return [code for code, pattern, _ in check_public.STATIC_PATTERNS if pattern.search(line)]

    def test_public_qualcomm_hosts_pass(self) -> None:
        for host in ("docs.", "softwarecenter.", "dragonwingdocs.", "geniex.aihub.", "www.", ""):
            with self.subTest(host=host):
                self.assertEqual(check_public.internal_hosts(f"see https://{host}{QC}/x"), [])

    def test_other_qualcomm_hosts_are_flagged(self) -> None:
        for host in ("qti.", "wiki.qti.", "artifactory.example.", "jira."):
            with self.subTest(host=host):
                self.assertEqual(check_public.internal_hosts(f"https://{host}{QC}/x"), [host + QC])

    def test_personal_addresses_are_flagged_and_published_ones_pass(self) -> None:
        self.assertEqual(len(check_public.personal_addresses(f"mail jdoe@{QC}")), 1)
        self.assertEqual(len(check_public.personal_addresses(f"mail jdoe@qti.{QC}")), 1)
        self.assertEqual(check_public.personal_addresses(f"mail product-security@{QC}"), [])
        self.assertEqual(check_public.personal_addresses(f"commit as `@{QC}`"), [])

    def test_home_paths_and_secrets_are_flagged(self) -> None:
        for line, code in (
            ("/usr2/" + "jdoe/project", "QDH081"),
            ("C:\\" + "Users\\jdoe\\Downloads", "QDH081"),
            ("-----BEGIN OPENSSH " + "PRIVATE KEY-----", "QDH086"),
            ("token " + "ghp_" + "a" * 36, "QDH086"),
            ("AKIA" + "ABCDEFGHIJKLMNOP", "QDH086"),
        ):
            with self.subTest(line=line):
                self.assertIn(code, self.static(line))

    def test_placeholders_in_paths_pass(self) -> None:
        self.assertEqual(self.static("C:\\" + "Users\\<you>\\x"), [])

    def test_c_sources_are_scanned(self) -> None:
        self.assertTrue({".c", ".h", ".idl", ".cmake"} <= check_public.TEXT_SUFFIXES)


if __name__ == "__main__":
    unittest.main()
