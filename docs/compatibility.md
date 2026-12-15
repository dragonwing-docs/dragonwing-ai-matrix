# Compatibility: your machine vs the board

Two independent axes decide what you can run. Mixing them up is the most common source of
"why is this skill not installed?".

## `hostOs` — your machine. This gates installation.

Values: `linux`, `macos`, `windows`. Omitted means every host.

`install.sh` detects your host (`uname -s`) and installs only the skills that declare it, printing
`[skip] <skill> (requires linux)` for the rest. Override with `--host-os` to preview another host,
which is what CI and the docs examples do.

The installer itself needs bash 3.2 or later, git and Python 3.8 or later on every host. On Windows,
run it from Git Bash: it finds `python`, `py -3` or a real `python3` (skipping the Microsoft Store
alias), and installs under `%USERPROFILE%`, where Windows agents look. Without Developer Mode,
Windows can't create the links, so the installer copies the skills and re-running it refreshes the
copies. Run from WSL, it installs for agents running inside WSL.

| Host | Reality |
|---|---|
| **Linux** | Primary. Ubuntu 22.04/24.04 on x86_64 is the least surprising choice. Every Qualcomm Linux (Yocto, kernel, flashing, LAVA) skill is developed and exercised here. |
| **macOS** | Good for the Ubuntu device path, documentation, multimedia and MCP work: `curl`, `tar`, `unxz` and a macOS QDL build all exist. Yocto/kas builds are not supported, so most `qcom-*` build skills are hidden. |
| **Windows** | Fine for the Ubuntu device path (PowerShell, 7-Zip, QDL for Windows). For Qualcomm Linux work, install **WSL2 with Ubuntu** and treat the WSL environment as your Linux host — clone the hub inside WSL and run the installer there. |

### WSL2 caveats worth knowing before you start

- Yocto/kas builds work in WSL2 but want disk and RAM; keep the build tree on the WSL filesystem,
  not `/mnt/c`, or the build will be painfully slow.
- WSL2 does not pass USB devices through by default, so EDL/QDL flashing from inside WSL needs
  `usbipd-win` or a native Windows/Linux host. Building in WSL and flashing from Windows is a
  perfectly normal split.
- Serial console access (boot validation) has the same USB constraint.

## `targetOs` and `devkits` — the board. These never gate installation.

`targetOs` entries look like `{"os": "qualcomm_linux", "variant": "qualcomm-linux-proprietary"}` or
`{"os": "ubuntu", "variant": "canonical-ubuntu-24.04-iot"}`. `devkits` names boards such as
`qcs9075-iq-9075-evk`.

They are documentation and warnings, not filters: one host commonly manages several boards, and a
skill you cannot use today is still useful to read. MCP servers follow the same rule:
`dragonwing-mcp-install` prints a server's notes, for example that QVSCE's overlay and
CamX tools need a Qualcomm Linux board, but it does not refuse to install.

## Which board OS do I have?

| | Canonical Ubuntu 24.04 IoT | Qualcomm Linux (QLI) | Debian (qcom-deb-images) |
|---|---|---|---|
| Image origin | Prebuilt Canonical release | Yocto/meta-qcom build, or a QLI prebuilt | debos build on a Linux host |
| Package manager | `apt` | Yocto-generated rootfs (`opkg`-style, image-defined) | `apt` |
| Where you compile | On the device | Cross-compiled on a Linux host | On the device |
| OS customization | Packages and configuration | Layers, recipes, kernel, devicetree | debos recipes, Debian packages |
| Intended use | Application and product development on a standard distribution | Custom OS images, kernel and BSP work | Upstream Debian development |
| Hub profile | `ubuntu` | `qualcomm-linux` (or `board-bringup` for flash-only) | `debian` |

Switching a board between them is a full re-flash, not an upgrade path. Application code you
wrote on Ubuntu mostly ports, but the OS image, package set and build workflow do not.

## Declaring compatibility for a new skill

- Ask "does this command have to run on my laptop?" — if it needs Linux-only tooling (kas, bitbake,
  `lsusb`-based flows), declare `hostOs: ["linux"]`.
- Pure downloads, SSH-to-device workflows and documentation skills are usually all three hosts.
- Declare `targetOs`/`devkits` when the procedure only makes sense for a specific board OS or kit,
  and say so in the skill body too. The checker does not infer it for you.
