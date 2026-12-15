#!/usr/bin/env python3
# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
"""Fail when files intended for publication contain private or unfinished material."""
from __future__ import annotations

import ipaddress
import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
TEXT_SUFFIXES = {
    ".c", ".cfg", ".cmake", ".cpp", ".h", ".hpp", ".idl", ".ini", ".js", ".json", ".md", ".ps1",
    ".py", ".sh", ".toml", ".ts", ".txt", ".yaml", ".yml", "",
    ".bb", ".bbappend", ".conf", ".csv", ".diff", ".dts", ".dtsi", ".dtso", ".env", ".html",
    ".inc", ".ld", ".mk", ".patch", ".s", ".svg", ".xml",
}
STATIC_PATTERNS = (
    ("QDH080", re.compile(r"\b(?:" + "REPLACE" + r"-ME|" + "CHANGE" + r"_ME)\b"), "unresolved release placeholder"),
    ("QDH081", re.compile(r"/Users/(?!<)[A-Za-z0-9._-]+(?:/|$)"), "personal macOS home path"),
    ("QDH081", re.compile(r"/home/(?!<)[A-Za-z][A-Za-z0-9._-]+(?:/|$)"), "personal Linux home path"),
    ("QDH081", re.compile(r"/usr2/[A-Za-z0-9._-]+"), "personal network home path"),
    ("QDH081", re.compile(r"\b[A-Za-z]:\\{1,2}Users\\{1,2}(?!<)[A-Za-z0-9._-]+", re.IGNORECASE),
     "personal Windows home path"),
    ("QDH086", re.compile(r"-----BEGIN (?:[A-Z]+ )*PRIVATE" + r" KEY-----"), "private key"),
    ("QDH086", re.compile(r"\b(?:gh[pousr]_[A-Za-z0-9]{36}|github_pat_[A-Za-z0-9_]{22,})\b"),
     "GitHub token"),
    ("QDH086", re.compile(r"\b(?:AKIA|ASIA)[0-9A-Z]{16}\b"), "AWS access key id"),
    ("QDH086", re.compile(r"\bxox[abposr]-[A-Za-z0-9-]{10,}"), "Slack token"),
)
IPV4_RE = re.compile(r"(?<![\d.])(?:\d{1,3}\.){3}\d{1,3}(?![\d.])")
# Four-part version numbers (Hexagon SDK 6.7.0.0, QEMU 14.0.1.0) look like IPv4 addresses. A dotted
# quad counts as a version only when a version keyword comes right before it, separated by nothing
# but spaces or `_ / : = | - ≥`, or by letter-only path segments as in `Hexagon_SDK/Linux/Debian/`.
VERSION_PREFIX_RE = re.compile(
    r"(?<![a-z])(?:v|ver|version|release|sdk|qemu|qurt|qairt|tools)(?:/[a-z]+)*[\s_/:=|\u2265-]*$",
    re.IGNORECASE,
)
# A dotted quad in a private range is flagged even after a version keyword: no SDK or tool version
# in this repository starts with 10., 172.16-31. or 192.168., and `version 10.x.y.z` would
# otherwise hide a lab address.
PRIVATE_NETS = tuple(
    ipaddress.ip_network(net)
    for net in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "169.254.0.0/16", "100.64.0.0/10")
)
DOCUMENTATION_NETS = tuple(
    ipaddress.ip_network(net)
    for net in ("192.0.2.0/24", "198.51.100.0/24", "203.0.113.0/24")
)
INTERNAL_MARKERS = re.compile(
    r"github\.qualcomm\.com|/local/mnt|/prj/|sdcebsp|@qti\.qualcomm|@quicinc",
    re.IGNORECASE,
)
# Qualcomm hosts a public reader can reach. Any other *.qualcomm.com host (qti.qualcomm.com and
# its subdomains included) is treated as internal.
PUBLIC_QUALCOMM_HOSTS = {
    "qualcomm.com", "www.qualcomm.com", "docs.qualcomm.com", "softwarecenter.qualcomm.com",
    "apigwx-aws.qualcomm.com", "dragonwingdocs.qualcomm.com", "imsdkdocs.qualcomm.com",
    "aihub.qualcomm.com", "geniex.aihub.qualcomm.com",
    "mysupport.qualcomm.com",  # Qualcomm developer support forums: readable without an account.
}
QUALCOMM_HOST_RE = re.compile(r"(?<![@A-Za-z0-9.-])((?:[A-Za-z0-9-]+\.)*qualcomm\.com)\b", re.IGNORECASE)
# Personal Qualcomm addresses. The published reporting addresses are allowed by name.
EMAIL_RE = re.compile(
    r"[A-Za-z0-9._%+-]+@(?:[A-Za-z0-9-]+\.)*(?:qualcomm|quicinc)\.com\b", re.IGNORECASE
)
PUBLIC_ADDRESSES = {"product-security@qualcomm.com", "github.coc@qti.qualcomm.com"}
MARKER_DEFINITION_FILES = {
    Path("CODE-OF-CONDUCT.md"),  # Public Qualcomm reporting address from the corporate template.
    Path("tools/check-public.py"),
}
SELF = Path("tools/check-public.py")


def candidate_paths() -> list[Path]:
    cp = subprocess.run(
        ["git", "ls-files", "--cached", "--others", "--exclude-standard"],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=True,
    )
    paths = []
    for rel in sorted(set(cp.stdout.splitlines())):
        path = ROOT / rel
        if path.is_file() and path.suffix.lower() in TEXT_SUFFIXES:
            paths.append(path)
    return paths


def allowed_ip(address: ipaddress.IPv4Address) -> bool:
    return address.is_loopback or address.is_unspecified or any(
        address in network for network in DOCUMENTATION_NETS
    )


def concrete_ipv4s(line: str) -> list[ipaddress.IPv4Address]:
    """Return the IPv4 addresses in line that are neither allowed nor version numbers."""
    found = []
    for match in IPV4_RE.finditer(line):
        try:
            address = ipaddress.ip_address(match.group())
        except ValueError:
            continue
        if allowed_ip(address):
            continue
        if VERSION_PREFIX_RE.search(line[: match.start()]) and not any(
            address in network for network in PRIVATE_NETS
        ):
            continue
        found.append(address)
    return found


def internal_hosts(line: str) -> list[str]:
    """Return the *.qualcomm.com hosts in line that are not known to be public."""
    return [
        host for host in (m.group(1).lower() for m in QUALCOMM_HOST_RE.finditer(line))
        if host not in PUBLIC_QUALCOMM_HOSTS
    ]


def personal_addresses(line: str) -> list[str]:
    """Return the Qualcomm email addresses in line other than the published ones."""
    return [m.group() for m in EMAIL_RE.finditer(line) if m.group().lower() not in PUBLIC_ADDRESSES]


def main() -> int:
    findings: list[str] = []
    for path in candidate_paths():
        rel = path.relative_to(ROOT)
        try:
            lines = path.read_text(encoding="utf-8").splitlines()
        except UnicodeDecodeError:
            continue
        for number, line in enumerate(lines, 1):
            for code, pattern, message in STATIC_PATTERNS:
                if pattern.search(line):
                    findings.append(f"[{code}] {rel}:{number}: {message}")
            if rel == SELF:
                continue  # This file spells out the networks and hosts it looks for.
            for address in concrete_ipv4s(line):
                findings.append(
                    f"[QDH082] {rel}:{number}: concrete non-public IPv4 address {address}"
                )
            if rel not in MARKER_DEFINITION_FILES and INTERNAL_MARKERS.search(line):
                findings.append(f"[QDH083] {rel}:{number}: internal infrastructure marker")
            for host in internal_hosts(line):
                findings.append(f"[QDH083] {rel}:{number}: Qualcomm host not known to be public: {host}")
            for address in personal_addresses(line):
                findings.append(f"[QDH085] {rel}:{number}: personal Qualcomm email address")

    sources = json.loads((ROOT / "catalog/sources.json").read_text(encoding="utf-8"))
    for source in sources["sources"]:
        if source.get("visibility") != "public" or source.get("host") != "github.com":
            findings.append(
                f"[QDH084] catalog/sources.json: source {source['id']} is not public on github.com; "
                "public releases may catalog only public repositories"
            )

    if findings:
        print("\n".join(findings), file=sys.stderr)
        return 1
    print(f"check-public: {len(candidate_paths())} public text files OK")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
