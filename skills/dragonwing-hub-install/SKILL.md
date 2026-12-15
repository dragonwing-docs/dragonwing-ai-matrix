---
name: dragonwing-hub-install
description: >-
  Install Dragonwing hub skill profiles into supported agent skill directories, and help the user
  pick the right profile for their board OS (Canonical Ubuntu vs Qualcomm Linux), host OS and goal;
  use when a user says "install Dragonwing skills", "set up Dragonwing hub", or "which Dragonwing
  profile do I need"; do NOT use to hand-copy skills or edit arbitrary agent config.
metadata:
  version: "0.3"
---

# Install Dragonwing hub profiles

## 1. Work out what the user needs (ask, do not assume)

Read `catalog/profiles.json` — it is the source of truth for every profile's `level`, `targets`,
`hostSupport`, `goals` and contents. `./install.sh --list-profiles` prints the same information
already filtered for the current host.

Two questions decide the profile:

**Which OS does the board run (or should run)?**

| Answer | Profile | Why |
|---|---|---|
| Canonical Ubuntu 24.04 IoT, or "I just want it working" | `ubuntu` | Prebuilt image, flash, then build, test and deploy on the device with `apt`. A good starting point, and a good fit for products built as applications on Ubuntu. The profile sets up a freshly flashed board; the image and flashing skills ship with QRAFT, so suggest installing QRAFT too. |
| Qualcomm Linux (QLI), or their own OS image / BSP work | `qualcomm-linux` | Yocto/meta-qcom builds, kernel and devicetree control, LAVA and upstream flows. Needs a Linux build host; expert. |
| Debian (trixie) built from qcom-deb-images | `debian` | debos image build, then QDL/SD-card flash and first boot. Linux build host; flashing also works on macOS. |
| Qualcomm Linux but "I only flash images others build" | `board-bringup` | The shared flash/validate/identify subset; no build host needed. |
| No board yet: documentation, multimedia app code or ML | `base`, `imsdk`, `ml` | Add alongside a device profile when a board is involved. |
| Has QVSCE, Qualcomm's VS Code extension | `ide` | Add-on for any board profile: QVSCE tools flash, build, deploy and profile in one call, saving tokens. Needs VS Code running. |

If the user does not know: recommend `ubuntu` for a first board or application work, and
`qualcomm-linux` when they need their own OS image: a Yocto/meta-qcom workflow, kernel or
devicetree changes, or BSP release work. Shipping a product is not by itself a reason to pick
Qualcomm Linux; products built as applications on Ubuntu belong on `ubuntu`. Say plainly that switching a board between board OSes means a full re-flash.

**What is the user's own machine?**

- Linux: everything works; this is the primary host.
- macOS: Ubuntu device path, docs, multimedia and MCP work are fine; Yocto build skills are hidden
  and the installer says so.
- Windows: fine for the Ubuntu device path. For Qualcomm Linux, tell the user to install WSL2 with
  Ubuntu, clone the hub inside WSL, and run the installer there; warn that USB/EDL flashing from WSL2
  needs `usbipd-win` or a native host. Agents running on Windows itself need `install.sh` run from
  Git Bash with Python 3.8+ installed; without Developer Mode it copies skills instead of linking
  them, and re-running it updates the copies.

Never claim a skill will work on a host its `compatibility.hostOs` excludes.

## 2. Install

```bash
./install.sh --list-profiles                       # confirm the choice with the user
./install.sh --profile <id>                        # personal agent dirs (claude, codex, cursor)
./install.sh --profile <id> --targets claude,omp   # only some agents
./install.sh --profile <id> --targets project --project <dir>
./install.sh --profile <id> <id> ...               # several profiles in one run (or <id>,<id>)
./install.sh --profile all                         # every profile; only when the user asks for everything
```

When the user needs more than one profile, for example `ubuntu` for the board plus `ml`, pass them all
to one run: `./install.sh --profile ubuntu ml`. Skills the profiles share are linked once, and the
installer prints a single MCP command for the whole set. An unknown ID installs nothing and lists the
valid ones. Never list `all` next to other profiles: every profile already includes it, and listing it
installs only `all`.

Detect the agent directories that actually exist before choosing `--targets`; do not install into
agents the user does not have. Add `--dry-run` first when the user wants to preview, `--offline` when
there is no network, and `--force` only when the user explicitly agrees to replace entries this
catalog owns.

Internal sources need `gh auth login --hostname <host>` first; the installer names the exact command
when credentials are missing and continues with the other sources.

## 3. Report honestly

Report, from the installer's own output:

- which skills were linked, and into which directories;
- which were skipped for the host OS (`[skip] <name> (requires linux)`) and what the user would need
  to run them (a Linux host, or WSL2);
- any `[err]` line, especially a pre-existing directory the installer refused to replace;
- any `[warn]` line, such as profiles it ignored because `all` was listed;
- the reminder to restart the agent or start a new session.

Then offer the obvious next step: MCP servers via `dragonwing-mcp-install`, or the first skill in the
chosen profile (for `ubuntu`: flash the board with QRAFT, then `dragonwing-ubuntu-board-setup`).

## Boundaries

Never hand-copy skill files, never edit agent configuration outside the documented skill target
directories, and never modify a skill's body to make it install — fix the catalog entry instead.
