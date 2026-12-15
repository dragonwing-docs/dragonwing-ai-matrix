# Roadmap

Honest state of the public catalog. Anything not listed here is not planned yet.

## Available now

- **Baseline (`base`)** — skills to install profiles, add MCP servers and send skill fixes back, plus the
  hosted Dragonwing documentation MCP server. Everything in it is public; you need no Qualcomm
  account or private access.
- **Ubuntu device path (`ubuntu`)** — `dragonwing-ubuntu-board-setup`: after flashing Canonical
  Ubuntu 24.04 IoT on an IQ-9075 or IQ-8275 EVK, install the required Qualcomm packages for the
  Server or Desktop image over SSH, reboot and verify. Preparing and flashing the image ship with
  QRAFT. Runs from Linux, macOS or Windows.
- **Qualcomm Linux path (`qualcomm-linux`, `board-bringup`)** — the `qcom-*` skills maintained in
  `qualcomm-linux/qcom-linux-skills`: Yocto image builds, kernel builds, prebuilt downloads, EDL
  flashing, boot validation, LAVA triage, pre-PR checks, base.lock maintenance and upstream
  contribution.
- **Multimedia / IM SDK (`imsdk`)** — four public `qimsdk-*` application/deployment skills from
  `qualcomm/qimsdk-agentic-skills` (v1.1.0).
- **AI/ML (`ml`)** — `dragonwing-export-for-hexagon-npu`, one skill covering model export,
  quantization, compilation (QAIRT, AI Hub or ORT QNN EP), an LLM fits-the-board gate, on-device
  profiling and accuracy closure, plus the documentation servers.
- **Documentation servers (every profile)** — hosted Dragonwing, IM SDK and GenieX search, added
  with `dragonwing-mcp-install`.
- **MCP registry** — hosted Dragonwing, IM SDK and GenieX documentation servers, plus the local
  QVSCE server. `dragonwing-mcp-install` supports every client advertised by the registry.

## In progress

- **QVSCE discovery** — the current public contract uses the extension's default port 3100.
  Automatic discovery may be added later if QVSCE exposes a stable cross-platform interface.

## Non-goals

- Copying skills from other Qualcomm repositories into this one. The installer fetches them from
  where they are maintained, so you always get the current version.
- Cataloging restricted or personal development repositories in the public release. Public
  profiles must work without private credentials.
- Mirroring the full QRAFT catalog. QRAFT already delivers breadth for anyone who wants it; this hub
  stays small and fast, and every adopted skill is a deliberate, reviewed and benchmarked decision. See
  [`qraft.md`](qraft.md).
- Serving the hub's own skills through an MCP server. Hub skills install natively into the agent;
  the registry lists MCP servers for documentation search and live tool state.
