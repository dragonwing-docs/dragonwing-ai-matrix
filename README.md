# Dragonwing Skills and MCP servers Matrix

**Agent skills and MCP servers that help your coding agent build, flash and develop on Qualcomm Dragonwing boards, from whatever OS you work on.**

26 skills from 3 repositories · 4 MCP servers · 8 ready-made profiles

Made for developers and small teams building on Qualcomm hardware. Pick a profile for the OS your board runs, and one command links the matching skills into the agent you already use: Claude Code, Codex, Cursor or omp. Skills come straight from the Qualcomm repositories that maintain them, so re-running the installer brings you the latest fixes. It works alongside QVSCE and QRAFT.

## Three ways to equip your agent

| | **[This hub](#quick-start)** | **[QVSCE](docs/qvsce.md)** | **[QRAFT](docs/qraft.md)** |
|---|---|---|---|
| What your agent gets | Curated skills: how to do it | Tools that do it on your board, SDKs and models | A large skills catalog |
| How | `install.sh` links skills into your agent | MCP server in the VS Code extension | MCP server that loads skills on demand |
| Best for | A guided start, grouped by goal | Device work with fewer tokens | Breadth across the platform |
| Get it | [Quick start](#quick-start) below | [Qualcomm Software Center](https://softwarecenter.qualcomm.com/catalog/item/qualcomm_ide_developer_edition) | [Download page](https://docs.qualcomm.com/doc/80-70030-100/topic/mcp-iq-products.html?product=1601111740076074&facet=Develop%20with%20agentic%20AI%20skills%20and%20MCP) |
| Learn more | [Choose a profile](#choose-a-profile) | [`docs/qvsce.md`](docs/qvsce.md) | [`docs/qraft.md`](docs/qraft.md) |

**QVSCE.** Qualcomm's VS Code extension. Its tools flash, build, deploy and profile on your board. One tool call replaces a skill the agent would otherwise read and follow step by step, which saves tokens and turns. The tool definitions cost some tokens too, depending on whether your agent loads them up front or on demand. With VS Code running, add it with `python3 skills/dragonwing-mcp-install/scripts/mcp-install.py --server qualcomm-ide --client claude`.

**QRAFT.** More skills across the whole platform, less curated: the agent finds the right one itself.

> [!TIP]
> **You can use all three together.**

## Quick start

**1. Install the skills for your board's OS.** Not sure? Start with Ubuntu ([why](docs/board-os.md)).

```bash
git clone https://github.com/dragonwing-docs/dragonwing-ai-matrix.git
cd dragonwing-ai-matrix

./install.sh --profile ubuntu          # Canonical Ubuntu: a good starting point
./install.sh --profile qualcomm-linux  # Qualcomm Linux: build your own Yocto image
./install.sh --profile debian          # Debian, image built with debos
./install.sh --list-profiles           # every profile and what it adds on this machine
```

**2. Add the documentation servers.** `install.sh` links skills only. One more command adds the MCP servers in a profile to your agent; `base` holds the documentation servers:

```bash
python3 skills/dragonwing-mcp-install/scripts/mcp-install.py --profile base --client claude
```

Use `--client codex`, `cursor`, `vscode` or `omp` for other agents. Re-running it skips servers you already have.

**3. Restart your agent**, or start a new session. Re-run `install.sh` any time to update. It repairs broken links and never touches skills or settings you added yourself.

On Ubuntu, add [QRAFT](docs/qraft.md) as well: the skills that prepare and flash a Canonical Ubuntu image ship there, and the `ubuntu` profile takes over after flashing to install the board's required packages.

The installer needs bash, git and Python 3.8 or later, which every Linux and macOS machine has or can get. On Windows, run it from Git Bash (part of Git for Windows) with Python from python.org; `python`, `py -3` or a `python3` that is only the Microsoft Store alias are all handled. Where links can't be created, as on Windows without Developer Mode, it copies the skills instead, and re-running it updates those copies unless you've edited them.

## Choose your board OS

Ubuntu, Qualcomm Linux or Debian? Compare them in [`docs/board-os.md`](docs/board-os.md).

## Choose a profile

Every profile includes the `base` profile: 4 skills plus the [documentation servers](#mcp-servers). To combine profiles, list them in one run, for example `./install.sh --profile ubuntu ml` or `--profile ubuntu,ml`; shared skills are linked once. `./install.sh --profile all` installs every profile.

| Profile | What it's for | Board OS | Skills added | Install |
|---|---|---|---:|---|
| [`base`](docs/profiles.md#base) | Baseline in every profile: install and update skills, add MCP servers, get help, report bugs and send fixes upstream | no board required | 4 | `./install.sh --profile base` |
| [`ubuntu`](docs/profiles.md#ubuntu) | Canonical Ubuntu: set the board up after flashing, then build a production image. Add QRAFT for flashing | Canonical Ubuntu 24.04 IoT | 2 | `./install.sh --profile ubuntu` |
| [`qualcomm-linux`](docs/profiles.md#qualcomm-linux) | Build your own image: Yocto/meta-qcom, kernel, flashing, boot checks, CI triage, upstream checks | Qualcomm Linux (QLI) | 12 | `./install.sh --profile qualcomm-linux` |
| [`board-bringup`](docs/profiles.md#board-bringup) | Download a prebuilt Qualcomm Linux image, flash it, confirm it boots | Qualcomm Linux (QLI) | 4 | `./install.sh --profile board-bringup` |
| [`debian`](docs/profiles.md#debian) | Build a Debian image with debos, flash it and boot it | Debian (qcom-deb-images) | 2 | `./install.sh --profile debian` |
| [`imsdk`](docs/profiles.md#imsdk) | Camera, video and AI apps with GStreamer and the Qualcomm IM SDK | Qualcomm Linux (QLI), Canonical Ubuntu 24.04 IoT | 4 | `./install.sh --profile imsdk` |
| [`ml`](docs/profiles.md#ml) | Take models to the board: export, quantize, compile and benchmark on the Hexagon NPU | Qualcomm Linux (QLI), Canonical Ubuntu 24.04 IoT | 1 | `./install.sh --profile ml` |
| [`ide`](docs/profiles.md#ide) | QVSCE tools for your agent: flash, build and deploy in one call each | Qualcomm Linux (QLI), Canonical Ubuntu 24.04 IoT | — | `mcp-install.py --server qualcomm-ide` |

Goals, contents and caveats for each profile: [`docs/profiles.md`](docs/profiles.md).

## Your own machine

The installer detects your OS and skips skills that can't run on it, with a `[skip]` line for each one (`--host-os` overrides the detection).

| Profile | Linux | macOS | Windows |
|---|---|---|---|
| `base` | ✅ primary | ✅ supported | ✅ supported |
| `ubuntu` | ✅ primary | ✅ supported | ✅ supported |
| `qualcomm-linux` | ✅ primary | ⚠️ limited | ⚠️ WSL2 only |
| `board-bringup` | ✅ primary | ⚠️ limited | ⚠️ WSL2 only |
| `debian` | ✅ primary | ⚠️ limited | ⚠️ WSL2 only |
| `imsdk` | ✅ primary | ⚠️ limited | ✅ supported |
| `ml` | ✅ primary | ⚠️ limited | ⚠️ limited |
| `ide` | ✅ primary | ⚠️ limited | ⚠️ WSL2 only |

- **Linux** is the primary host for everything here. Ubuntu 22.04 or 24.04 on x86_64 is the least surprising choice.
- **macOS** covers the documentation, IM SDK deployment, downloading Qualcomm Linux prebuilts and flashing Debian images. Yocto, kernel and the other Qualcomm Linux skills need Linux.
- **Windows** covers the documentation and the IM SDK app skills. For Qualcomm Linux and Debian work, use WSL2 with Ubuntu as your Linux host. WSL2 does not pass USB through by default, so flashing is easier from a native Linux machine.

What the board runs never filters the install, because one machine manages many boards. Details in [`docs/compatibility.md`](docs/compatibility.md).

## Skills catalog

<details>
<summary><strong>dragonwing-ai-matrix (this repo)</strong> (7 skills)</summary>

| Skill | What it does | Host OS | Board OS | Profiles |
|---|---|---|---|---|
| [`dragonwing-export-for-hexagon-npu`](https://github.com/dragonwing-docs/dragonwing-ai-matrix/tree/main/skills/dragonwing-export-for-hexagon-npu) | Export, quantize, compile, run and benchmark a model on the Qualcomm Hexagon NPU (HTP): check an LLM fits the board first, export to static ONNX, compile wit… | Linux, macOS, Windows | Qualcomm Linux / Ubuntu | `ml` |
| [`dragonwing-get-help`](https://github.com/dragonwing-docs/dragonwing-ai-matrix/tree/main/skills/dragonwing-get-help) | Find the right docs or forum, point to QRAFT or request a skill the hub doesn't have, and draft a bug report for the repository, project or security team tha… | Linux, macOS, Windows | agnostic | `base` |
| [`dragonwing-hub-contribute`](https://github.com/dragonwing-docs/dragonwing-ai-matrix/tree/main/skills/dragonwing-hub-contribute) | Turn your fix to an installed skill into a DCO-signed commit for the repository the skill comes from | Linux, macOS, Windows | agnostic | `base` |
| [`dragonwing-hub-install`](https://github.com/dragonwing-docs/dragonwing-ai-matrix/tree/main/skills/dragonwing-hub-install) | Pick the right profile for your board OS, host OS and goal, then install it into the agents you use | Linux, macOS, Windows | agnostic | `base` |
| [`dragonwing-mcp-install`](https://github.com/dragonwing-docs/dragonwing-ai-matrix/tree/main/skills/dragonwing-mcp-install) | Add a cataloged Dragonwing MCP server to Claude, Codex, Cursor, VS Code, omp or a project config | Linux, macOS, Windows | agnostic | `base` |
| [`dragonwing-ubuntu-board-setup`](https://github.com/dragonwing-docs/dragonwing-ai-matrix/tree/main/skills/dragonwing-ubuntu-board-setup) | After flashing Canonical Ubuntu on an IQ-9075 or IQ-8275 EVK, fetch install_ppa_pkgs.sh unmodified from the Dragonwing docs page "Install Required Software P… | Linux, macOS, Windows | Ubuntu | `ubuntu` |
| [`dragonwing-ubuntu-production-image`](https://github.com/dragonwing-docs/dragonwing-ai-matrix/tree/main/skills/dragonwing-ubuntu-production-image) | Going to production on Canonical Ubuntu: customize the docs' prebuilt IQ-9075 or IQ-8275 image in a chroot with the required Qualcomm packages and your appli… | Linux, macOS, Windows | Ubuntu | `ubuntu` |

</details>

<details>
<summary><strong>QIM SDK Agentic Skills</strong> (5 skills)</summary>

| Skill | What it does | Host OS | Board OS | Profiles |
|---|---|---|---|---|
| [`qimsdk-cpp-app-builder`](https://github.com/qualcomm/qimsdk-agentic-skills/tree/main/skills/qimsdk-cpp-app-builder) | Build QIM SDK C++ AI and multimedia applications using documented APIs and self-contained platform guidance. | Linux, Windows | Qualcomm Linux | `imsdk` |
| [`qimsdk-deploy`](https://github.com/qualcomm/qimsdk-agentic-skills/tree/main/skills/qimsdk-deploy) | Deploy, build, run, and retrieve QIM SDK GStreamer C apps, gst-launch pipelines, QIM SDK C++ apps, and Python qimsdk apps on Qualcomm Linux devices, and cros… | Linux, macOS, Windows | Qualcomm Linux / Ubuntu | `imsdk` |
| [`qimsdk-gstreamer-app-builder`](https://github.com/qualcomm/qimsdk-agentic-skills/tree/main/skills/qimsdk-gstreamer-app-builder) | Build, debug, and package QIM SDK GStreamer pipelines and C applications with self-contained upstream QLI guidance. | Linux, Windows | Qualcomm Linux | `imsdk` |
| [`qimsdk-model-onboarding`](https://github.com/qualcomm/qimsdk-agentic-skills/tree/main/skills/qimsdk-model-onboarding) | Onboard an already-acquired AI model to QIM SDK by measuring its real input and output tensor signature and generating custom qtimlvconverter preprocessing a… | Linux, Windows | Qualcomm Linux |  |
| [`qimsdk-python-app-builder`](https://github.com/qualcomm/qimsdk-agentic-skills/tree/main/skills/qimsdk-python-app-builder) | Build QIM SDK Python AI and multimedia applications with self-contained platform guidance. | Linux, Windows | Qualcomm Linux | `imsdk` |

</details>

<details>
<summary><strong>Qualcomm Linux Skills</strong> (14 skills)</summary>

| Skill | What it does | Host OS | Board OS | Profiles |
|---|---|---|---|---|
| [`qcom-boot-validate`](https://github.com/qualcomm-linux/qcom-linux-skills/tree/main/skills/qcom-boot-validate) | Validate that a board boots to a working login shell over the serial console | Linux | Qualcomm Linux | `qualcomm-linux`, `board-bringup` |
| [`qcom-deb-build-image`](https://github.com/qualcomm-linux/qcom-linux-skills/tree/main/skills/qcom-deb-build-image) | Build a Qualcomm Linux Debian (trixie) image from qcom-deb-images with debos | Linux | agnostic | `debian` |
| [`qcom-deb-flash-boot`](https://github.com/qualcomm-linux/qcom-linux-skills/tree/main/skills/qcom-deb-flash-boot) | Flash a Qualcomm Linux Debian image over EDL/QDL, write an SD card, or boot it under QEMU | Linux, macOS | agnostic | `debian` |
| [`qcom-device-info`](https://github.com/qualcomm-linux/qcom-linux-skills/tree/main/skills/qcom-device-info) | Identify a booted Qualcomm Linux target: SoC/board/OS, firmware versions and build provenance | Linux | Qualcomm Linux | `qualcomm-linux`, `board-bringup` |
| [`qcom-flash-qdl`](https://github.com/qualcomm-linux/qcom-linux-skills/tree/main/skills/qcom-flash-qdl) | Flash a board in EDL mode with the QDL tool | Linux | Qualcomm Linux | `qualcomm-linux`, `board-bringup` |
| [`qcom-kernel-platform-backport`](https://github.com/qualcomm-linux/qcom-linux-skills/tree/main/skills/qcom-kernel-platform-backport) | Backport upstream board/platform enablement into the qualcomm-linux LTS kernel branch, with local and hardware validation | Linux | agnostic | `qualcomm-linux` |
| [`qcom-kernel-qcom-next-build`](https://github.com/qualcomm-linux/qcom-linux-skills/tree/main/skills/qcom-kernel-qcom-next-build) | Cross-build the qcom-next kernel standalone (defconfig + qcom.config fragments) | Linux | agnostic | `qualcomm-linux` |
| [`qcom-lava-log`](https://github.com/qualcomm-linux/qcom-linux-skills/tree/main/skills/qcom-lava-log) | Fetch and analyze LAVA test job logs, results, and definitions via the LAVA REST API | Linux | agnostic | `qualcomm-linux` |
| [`qcom-skills-contribute`](https://github.com/qualcomm-linux/qcom-linux-skills/tree/main/skills/qcom-skills-contribute) | Turn local edits to an installed skill from this catalog into a DCO-signed topic-branch commit and, on request, the upstream pull request | Linux | agnostic | `qualcomm-linux` |
| [`qcom-yocto-build-image`](https://github.com/qualcomm-linux/qcom-linux-skills/tree/main/skills/qcom-yocto-build-image) | Build Qualcomm Linux images from meta-qcom with kas-container | Linux | agnostic | `qualcomm-linux` |
| [`qcom-yocto-download-prebuilt`](https://github.com/qualcomm-linux/qcom-linux-skills/tree/main/skills/qcom-yocto-download-prebuilt) | Download prebuilt Qualcomm Linux (QLI) flashable images from the public CodeLinaro archive | Linux, macOS | Qualcomm Linux | `qualcomm-linux`, `board-bringup` |
| [`qcom-yocto-lava-ci-report`](https://github.com/qualcomm-linux/qcom-linux-skills/tree/main/skills/qcom-yocto-lava-ci-report) | Report on CI/CD health for a meta-qcom family layer: sweep a window of LAVA jobs and GitHub Actions runs into an HTML failure report with follow-up suggestio… | Linux | agnostic | `qualcomm-linux` |
| [`qcom-yocto-pre-pr-checks`](https://github.com/qualcomm-linux/qcom-linux-skills/tree/main/skills/qcom-yocto-pre-pr-checks) | Run meta-qcom's CI-parity checks (patchreview, check-layer, oe-selftest) before a PR | Linux | agnostic | `qualcomm-linux` |
| [`qcom-yocto-update-base-lock`](https://github.com/qualcomm-linux/qcom-linux-skills/tree/main/skills/qcom-yocto-update-base-lock) | Refresh the layer commit pins in meta-qcom's ci/base.lock.yml with a changelog-style commit | Linux | agnostic | `qualcomm-linux` |

</details>

## MCP servers

The three documentation servers are the search endpoints that Mintlify, the host of Qualcomm's documentation sites, provides for each site. They let your agent search and read the Dragonwing, IM SDK and GenieX docs. Each also has a `submit_feedback` tool that sends a report about a docs page to the docs team, so your agent can send text to the site when it uses that tool. They are hosted and need no credentials. The QVSCE server is different: it runs on your machine and its tools act on your board.

| Server | What it is | URL | Board OS |
|---|---|---|---|
| `dragonwing-docs` | Dragonwing Documentation | `https://dragonwingdocs.qualcomm.com/mcp` | agnostic |
| `imsdk-docs` | Qualcomm IM SDK Documentation | `https://imsdkdocs.qualcomm.com/mcp` | agnostic |
| `geniex-docs` | Qualcomm AI Hub GenieX Documentation | `https://geniex.aihub.qualcomm.com/mcp` | agnostic |
| `qualcomm-ide` | QVSCE (Qualcomm VS Code extension) | `http://127.0.0.1:3100/mcp` | Qualcomm Linux / Ubuntu |

Add one with `python3 skills/dragonwing-mcp-install/scripts/mcp-install.py --server <id> --client <agent>`, or every server in one or more profiles with `--profile <id> [<id> ...]`. It writes to your user config for `claude` (`~/.claude.json`), `codex` (`~/.codex/config.toml`) and `omp` (`~/.omp/agent/mcp.json`). For `cursor` (`.cursor/mcp.json`), `vscode` (`.vscode/mcp.json`) and `project` (`.mcp.json`) it writes into `--project DIR`, by default the current directory. It backs the file up, merges instead of overwriting, and refuses to replace a server id you already have (`--profile` skips it instead).

- `qualcomm-ide`: Runs inside VS Code: it answers only while VS Code is open with the QVSCE extension and its MCP server enabled (default port 3100). Flash, build and deploy tools need a Linux host or VS Code connected to WSL. Overlay and CamX tools work on Qualcomm Linux boards only.

## Claude Code plugin route

```
/plugin marketplace add dragonwing-docs/dragonwing-ai-matrix
/plugin install <name>@dragonwing-ai-matrix
```

The marketplace lists every skill in the catalog and one plugin per MCP server. Skills from other Qualcomm repositories are installed straight from those repositories.

## What the installer does

- **Fetches skills from where they are maintained.** Each Qualcomm skills repository is cloned to `~/.dragonwing/sources/` and refreshed every time you re-run the installer.
- **Links them into your agents.** Skills are symlinked into `~/.claude/skills`, `~/.codex/skills` and `~/.cursor/skills` by default. Choose other agents with `--targets`, install into one project with `--targets project --project DIR`, or pass `--copy` to get copies instead of links. It copies on its own where links can't be made, and marks each copy so a re-run can refresh it without touching one you've edited.
- **Skips what your machine can't run.** Skills that need another host OS are left out, with a `[skip]` line saying why.
- **Leaves MCP servers to you.** It prints the `mcp-install.py --profile` command that adds the servers of the profiles you picked, so nothing is written to your agent's settings without you running it.
- **Lets you fix what you find.** Edit an installed skill in place. `dragonwing-hub-contribute` then turns your edit into a commit for the repository the skill comes from.

## More

| Guide | What it covers |
|---|---|
| [Choose your board OS](docs/board-os.md) | Ubuntu, Qualcomm Linux and Debian compared |
| [Profile reference](docs/profiles.md) | Each profile's goals, skills, servers and host support |
| [Host and board compatibility](docs/compatibility.md) | What installs on Linux, macOS and Windows, and why the board OS never blocks an install |
| [QVSCE](docs/qvsce.md) | Its MCP tools, how they save tokens, and setup |
| [QRAFT](docs/qraft.md) | Qualcomm's large skills package and how it differs from this hub |
| [Contributing](CONTRIBUTING.md) | Open to the community and Qualcomm teams: fixing a skill, DCO sign-off and where each change goes |
| [Skill sources](docs/routing.md) | Which repository owns each skill |
| [Benchmarks](docs/benchmarking.md) | How the skills are tested and measured |
| [Roadmap](docs/roadmap.md) | What exists today and what is coming |
| [Agent map](AGENTS.md) | This repository, explained for coding agents |

Found a skill that gets something wrong, or missing a workflow you need? Open an issue or a pull request.

Licensed under BSD-3-Clause-Clear. See [`LICENSE.txt`](LICENSE.txt).
