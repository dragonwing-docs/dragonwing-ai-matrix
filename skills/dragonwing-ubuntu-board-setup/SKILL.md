---
name: dragonwing-ubuntu-board-setup
description: >-
  Run the Dragonwing docs' install_ppa_pkgs.sh, unmodified, on a freshly flashed IQ-9075 or
  IQ-8275 EVK running Canonical Ubuntu 24.04 (Server or Desktop): fetch it from the "Install
  Required Software Packages" page, run it over SSH, verify after the reboot. Use when the user has
  flashed Ubuntu and asks what's next, wants to install the required packages or run
  install_ppa_pkgs.sh, asks what the board setup installs, or is missing Qualcomm packages (qcom
  GStreamer, QNN, SNPE) on the board. Do NOT use for apt or package questions on a PC, laptop or
  any non-Dragonwing machine, flashing, Qualcomm Linux or Debian boards, or app code.
metadata:
  version: "0.1"
---

# Set up a Dragonwing board running Ubuntu

This skill runs **the docs' own script and nothing else**:

`https://dragonwingdocs.qualcomm.com/Ubuntu/devices/<board>/Install_required_software_packages`

Board slugs are `iq9075-evk` and `iq8275-evk`. The page and script are identical for both boards.
The script branches on the image type (**Server or Desktop**) itself.

## Rules: do not drift from the docs

- Always fetch the script from the docs page with `scripts/fetch-docs-script.sh` (relative to this
  skill's directory). Never write, patch, reorder or "improve" it. Never run a copy from memory,
  from this skill or from an older run.
- Answer "what does it install / what differs" from the fetched script and page. The helper prints
  the package lists and extra steps read from the script. Do not answer from memory; package lists
  change.
- **Reading the docs is not running anything.** When the user only asks a question, or says "don't
  run anything", still read the page: fetch
  `https://dragonwingdocs.qualcomm.com/Ubuntu/devices/<board>/Install_required_software_packages.md`
  with a web-fetch tool and ask for the `install_ppa_pkgs.sh` block verbatim. That reads a public
  page and touches neither machine. Then answer with the actual package names and steps for the
  user's build type. Never reply "I can't list the packages without fetching": fetch, then list.
  Use the helper (it writes to a temp dir) only when you are about to run the script.
- If the fetch fails or the helper rejects the block, stop and tell the user. Do not reconstruct
  the script.
- Invoke it the way the docs do: copy it to the board's home directory and run
  `./install_ppa_pkgs.sh` there as the `ubuntu` user. It takes no options except `-h`.

## Questions only: answer from the page

For "what next", "what does it install" or "what differs for my board/image" questions, read
the page as above and answer directly. Don't walk the user through steps 2–7 as if you were going
to run them. Cover:

- whether the board matters (it doesn't: same page and script for both boards)
- the common package list, the packages for their build type, and that build type's extra steps,
  named from the script's Desktop and Server branches
- the steps: copy the script to the board, run `./install_ppa_pkgs.sh` there over SSH, let it reboot
- the source URL

## 1. Confirm scope

Stop and redirect when any of these fails:

- **The board runs Canonical Ubuntu 24.04** on an IQ-9075 or IQ-8275 EVK, already flashed and
  booted. If it isn't flashed yet: this hub has no Ubuntu flashing skill, so point to the docs
  (`Ubuntu/devices/<board>/update-software/overview`) or QRAFT. Qualcomm Linux or Debian boards
  are a different profile. For any other board, say the docs cover only these two.
- **First login is done.** The stock login is `ubuntu`/`ubuntu`, and the first login forces a
  password change on the UART console or a monitor. The agent can't do that step for them.
- **The board is online**, with internet access to the Ubuntu archive and the Qualcomm PPA.

## 2. Fetch the script from the docs

On the machine you are running on, into a fresh directory:

```bash
dir=$(mktemp -d)
<skill-dir>/scripts/fetch-docs-script.sh <board> "$dir"
```

The helper downloads the page's markdown and extracts the `install_ppa_pkgs.sh` block byte for
byte. It prints the source URL, the sha256 and the package lists. Without a shell, read the
same page (append `.md` to the URL) with a web-fetch tool.

## 3. Reach the board

If `uname -m` is `aarch64` and `/proc/device-tree/model` exists, you are on the board itself; skip
to step 4. Otherwise you are on a host and work over SSH:

1. Ask for the board's IP address. The docs read it on the console with `ip addr show end0`
   (Ethernet) or `ip addr show wlp1s0` (Wi-Fi).
2. Check that the agent can log in without typing a password:
   `ssh -o BatchMode=yes -o ConnectTimeout=5 ubuntu@IP true`. If that fails on authentication,
   ask the user to run `ssh-copy-id ubuntu@IP` in their own terminal.
3. Copy the script to the `ubuntu` user's home directory, as the docs do: `scp "$dir/install_ppa_pkgs.sh" ubuntu@IP:`
4. Read-only facts for the confirmation:
   `ssh ubuntu@IP 'uname -m; . /etc/os-release; echo $PRETTY_NAME; dpkg -l | grep "^ii  ubuntu-desktop" || echo server-build; sudo -n true && echo sudo-nopasswd || echo sudo-needs-password'`.
   The `ubuntu-desktop` test is the same one the script uses to pick Desktop or Server.

## 4. Confirm with the user

Before running anything, summarise from the **fetched** script what it will do on this build type.
Use the helper's package lists and the script's functions:

- the packages for this build type
- that it runs `apt-get upgrade -y`
- the Desktop-only or Server-only extra steps (read them from the script)
- that it **reboots the board 10 seconds after it finishes**; the docs script has no option to
  skip this

Show the source URL and sha256. Run it only after the user says yes.

## 5. Run it

The script uses `sudo` throughout. On the stock image sudo asks for a password, and the agent
cannot type one. The run takes several minutes, and apt must not be interrupted halfway.

**Sudo needs a password (the usual case):** ask the user to run the docs' commands in **their own
terminal**, then tell you when the board has rebooted:

```bash
ssh -t ubuntu@IP
chmod +x install_ppa_pkgs.sh
./install_ppa_pkgs.sh
```

**Sudo is passwordless** (`sudo-nopasswd` in step 3): you may run it detached, so a dropped SSH
session cannot kill apt. Then follow the log:

```bash
ssh ubuntu@IP 'chmod +x install_ppa_pkgs.sh && nohup ./install_ppa_pkgs.sh > install_ppa_pkgs.log 2>&1 &'
ssh ubuntu@IP 'tail -n 20 install_ppa_pkgs.log'    # repeat; ends with the reboot message
```

On the board itself, the user runs `./install_ppa_pkgs.sh` in their terminal.

## 6. If it fails

The docs' own advice for package installation failures is `sudo apt --fix-broken install`, then
run `./install_ppa_pkgs.sh` again. Beyond that, diagnose; don't edit the script:

- **`Unable to locate package`** for the Qualcomm packages (standard Ubuntu ones resolve): the
  board has no Qualcomm package source configured. Look with `grep -r . /etc/apt/sources.list.d/`
  and `apt-cache policy <package>`. Tell the user the docs procedure expects the documented
  Dragonwing Ubuntu image; don't add PPAs found elsewhere.
- **Network errors** (`Temporary failure resolving`, timeouts): fix the board's network, then
  re-run.
- **`Could not get lock`**: another apt is running (often unattended-upgrades right after first
  boot). Wait for it to finish and re-run. Don't delete lock files.

## 7. Verify

After the reboot, wait until SSH answers again (`ssh -o ConnectTimeout=5 ubuntu@IP true`, retrying
for about two minutes). Then check that each package the helper listed for this build type is
installed:

```bash
ssh ubuntu@IP 'for p in <packages from the helper for this build>; do dpkg-query -W -f="\${db:Status-Abbrev} \${Package}\n" "$p" 2>/dev/null | grep -q "^ii " || echo "MISSING $p"; done; echo done'
```

With a monitor attached, the docs expect a Weston desktop on Server and the normal Ubuntu desktop
on Desktop. Ask the user what the screen shows; you can't see it.

Report the board, build type, source URL and sha256 of the script you ran, whether it rebooted,
and any `MISSING` packages.

**Next steps** from the docs: the Ubuntu AI workflows (`Ubuntu/ai-workflows/ai-workflows_overview`)
and sample applications (`Ubuntu/sample-applications/overview`). The `imsdk` and `ml` profiles carry
the multimedia app and model-export skills.
