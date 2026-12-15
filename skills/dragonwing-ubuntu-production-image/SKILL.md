---
name: dragonwing-ubuntu-production-image
description: >-
  Build a production image (a "golden image") for IQ-9075 or IQ-8275 EVKs on Canonical Ubuntu 24.04:
  start from the docs' QDL flash bundle, loop-mount Canonical's preinstalled image with 4096-byte
  sectors, chroot into it (natively on arm64, qemu on x86), install the docs' required packages
  and the user's app, enable UART/I2C/SPI through device tree overlays, reset per-device identity,
  rebuild dtb.bin, then flash and verify with QDL. Also covers how BSP updates reach Ubuntu boards
  (apt kernel and Qualcomm PPA packages, firmware by reflash) and controlling them in a fleet. Use
  when the user wants to ship or mass-flash their app with the OS, customize, edit or chroot an
  Ubuntu image, enable an interface in an image, or plan Ubuntu BSP updates. Do NOT use for a
  first flash of one board, setting up one board's packages (dragonwing-ubuntu-board-setup),
  Yocto/Qualcomm Linux or Debian images, kernel source builds, or apt questions on a PC.
metadata:
  version: "0.1"
---

# Build a production Ubuntu image for Dragonwing boards

A **production image** is one disk image holding the OS, the Qualcomm packages and your application,
flashed unchanged onto every board. (Ops teams often call this a *golden image*.) This skill builds
one from Canonical's own prebuilt image rather than from source. It covers three things:

| Topic | Where |
|---|---|
| Editing the image: mount, chroot, install, repack, flash (steps 1–9) | this file |
| BSP updates: what they are on Ubuntu, rebuilding vs. updating boards in the field | [references/bsp-updates.md](references/bsp-updates.md) |
| Interfaces: enabling UART/I2C/SPI with device tree overlays, GPIO, cameras | [references/interfaces.md](references/interfaces.md) |

`<skill-dir>` below is this skill's directory. Its scripts must run on the **build machine**; copy
the `scripts/` folder there with `scp -r` when you work over SSH.

## Rules

- **Start from the docs' flash bundle.** Fetch `prepare_<board>_ubuntu_flashable.sh` with
  `scripts/fetch-prepare-script.sh` and run it unmodified. It pins the image, `dtb.bin`,
  `rawprogram0.xml` and the board's boot firmware as one tested release. Never assemble URLs by
  hand or mix files from different releases.
- **Packages come from the docs' `install_ppa_pkgs.sh`, fetched unmodified**, run inside the
  chroot. Never write the package list from memory.
- **Always enter the image through `scripts/production-image.sh mount`.** It sets the guards that keep
  package scripts from starting services, rebooting, or writing to the build machine's own
  disks and EFI variables. Never bind-mount the host's `/run` or `rbind` its `/sys`.
- **Keep the image's file name.** `rawprogram0.xml` writes the whole disk from the file with that
  exact name.
- **Always rebuild `dtb.bin`** (step 7). The stock one matches only the kernel the image shipped
  with.
- **One board first.** Flash and verify a single board (step 9) before flashing many.
- The build commands need root. If `sudo -n true` fails on the build machine, give the user the
  exact commands to run in their own terminal; the agent cannot type a sudo password.

## Questions only

When the user asks how to do this without wanting it run, answer from this file and the
references:

- Base it on Canonical's preinstalled image plus the docs' QDL bundle. Don't build from source.
- Loop-mount the image with 4096-byte sectors (UFS) and chroot in: natively on arm64, or on x86
  with `qemu-user-static`.
- Stop services from starting and stub out `reboot`. Run the docs' `install_ppa_pkgs.sh`, then
  install the app.
- Reset per-device identity: machine-id, SSH host keys, cloud-init state.
- Rebuild `dtb.bin`, keep the file names, and flash with the docs' QDL steps.
- Verify one board before the fleet.

## 1. Confirm scope

Redirect when these don't hold:

- **Board and OS:** an IQ-9075 or IQ-8275 EVK on Canonical Ubuntu 24.04, the images the docs'
  "Flash Ubuntu using QDL" page links (board slugs `iq9075-evk`, `iq8275-evk`). The procedure was
  worked out on the **Server** image. Desktop has the same disk layout, but say it is untested.
- **What ships:** the user can say what goes in: their `.deb` packages or files, systemd units and
  configuration. Developing the app is a different job.
- **Build machine:** Linux with root and about 25 GB free. On arm64, which includes a spare
  Dragonwing board running Ubuntu, the image's programs run natively. On x86_64 they run under
  `qemu-user-static`, which works but makes apt much slower. From macOS or Windows, build over
  SSH on such a machine.
- **Flashing host:** a computer with QDL and a USB cable to the board, set up as the docs' flash
  page describes for Ubuntu, Windows or macOS.

Not this skill: the first flash of a single development board (docs flash page, or QRAFT), package
setup on one board (`dragonwing-ubuntu-board-setup`), building an OS from source (the
`qualcomm-linux` profile), and kernel configuration or driver changes that need a kernel rebuild.
Device tree changes do not need one; see [references/interfaces.md](references/interfaces.md).

## 2. Get the stock flash bundle

On the build machine:

```bash
work=$(mktemp -d -p "$HOME" prodimg.XXXX); cd "$work"
<skill-dir>/scripts/fetch-prepare-script.sh <board> prepare
cd prepare && ./prepare_<board-number>_ubuntu_flashable.sh --server && cd ..
```

The helper prints the source URL, the script's sha256 and the release it pins. The prepare
script downloads and assembles the flashable folder, `prepare/<board>_flash_prep_work/<BOARD>_ubuntu_images`
(it prints the path). It holds:
- the image, `<name>.img`;
- `dtb.bin` and `rawprogram*.xml`/`patch*.xml`;
- the boot firmware and `sail_nor/`.

Call that folder `<stock>`. Make the release bundle a copy of it, and keep `<stock>` untouched:

```bash
cp -a --sparse=always <stock> release
```

## 3. Check the build machine and make room

```bash
sudo <skill-dir>/scripts/production-image.sh check
sudo <skill-dir>/scripts/production-image.sh grow release/<name>.img 6G
```

The stock root filesystem has only about 1.3 GB free, and the docs' packages plus an upgrade need
more. `grow` enlarges the file, moves the backup partition table to the new end, grows the root
partition and its filesystem. Size it for your app. A larger image takes longer to flash, and each
board grows its root filesystem to fill its storage on first boot anyway.

## 4. Mount the image and prepare the chroot

```bash
sudo <skill-dir>/scripts/production-image.sh mount release/<name>.img /mnt/image
sudo <skill-dir>/scripts/production-image.sh add-user /mnt/image
```

In plain terms, `mount`:

- attaches the image as a disk with 4096-byte sectors, the sector size of the boards' UFS storage.
  Read with 512-byte sectors, the partition table looks empty;
- mounts its three partitions where the image's `fstab` puts them;
- gives the chroot its own `/proc`, a read-only `/sys` and a private `/run`, plus `/dev` with
  `/dev/disk` hidden. On a Dragonwing build machine, the image's kernel hook would otherwise
  overwrite the *build machine's* device tree partition;
- points DNS at the build machine's resolver;
- installs the guards: `policy-rc.d` (no service starts during apt) and no-op `reboot`,
  `poweroff`, `halt`, `shutdown`.

`add-user` creates the `ubuntu` user now, with the groups from the image's cloud-init seed. The
stock image only creates that user on first boot, but the docs' script writes to `~ubuntu` and
`chown`s files to it. The password stays locked. At first boot cloud-init finds the user, then
still sets the seed's password (`ubuntu`, expired, so the first login must change it) and the sudo
rule. Step 9 checks that.

## 5. Install the required Qualcomm packages

Fetch `install_ppa_pkgs.sh` unmodified. With the `ubuntu` profile installed, use the board-setup
skill's helper. Otherwise extract the `install_ppa_pkgs.sh` block byte for byte from
`https://dragonwingdocs.qualcomm.com/Ubuntu/devices/<board>/Install_required_software_packages.md`.

```bash
<dragonwing-ubuntu-board-setup-dir>/scripts/fetch-docs-script.sh <board> ppa
```

Show the user its source URL, sha256 and package list, and run it only after they agree:

```bash
sudo <skill-dir>/scripts/production-image.sh run /mnt/image ppa/install_ppa_pkgs.sh 2>&1 | tee release/ppa.log
```

- It picks its Server or Desktop branch itself, from the image's packages.
- Its `sudo` calls work because the chroot runs as root.
- Its closing `sudo reboot` prints `reboot ignored`.
- It runs `apt-get upgrade -y`, which may install a newer kernel than the image shipped with. That
  is expected; step 7 builds `dtb.bin` for whatever kernel the image now boots.

## 6. Install the application

Write a small script on the build machine and run it in the image the same way. Copy files the
image needs under `/mnt/image` first. For example:

```bash
sudo cp myapp_1.0_arm64.deb /mnt/image/root/
cat > app-install.sh <<'EOF'
#!/bin/bash
set -euo pipefail
apt-get install -y /root/myapp_1.0_arm64.deb
rm /root/myapp_1.0_arm64.deb
systemctl enable myapp.service
EOF
sudo <skill-dir>/scripts/production-image.sh run /mnt/image app-install.sh
```

- `systemctl enable` works in the chroot: it only creates links, and the service first starts on
  the board.
- Package the app as a `.deb` where you can. Then the image's package manifest records it and
  `apt` can update it later.
- Keep **per-device secrets** out of the image (keys, tokens, certificates). Every board gets
  identical files. Provision those per board after flashing.
- **Interfaces:** if the app needs a UART, I2C or SPI port that is off by default, add an overlay
  now ([references/interfaces.md](references/interfaces.md)).
- **Updates:** the stock image installs security updates by itself every day, kernels included.
  Decide the policy now and bake it in ([references/bsp-updates.md](references/bsp-updates.md)).
- **Hostname:** every board boots as `ubuntu`. Set a unique name per board when provisioning
  (`hostnamectl set-hostname`).
- To look around inside the image: `sudo <skill-dir>/scripts/production-image.sh shell /mnt/image`.

## 7. Finalize, rebuild dtb.bin, unmount

```bash
sudo <skill-dir>/scripts/production-image.sh finalize /mnt/image release/manifest.tsv
sudo <skill-dir>/scripts/production-image.sh dtb /mnt/image <stock>/dtb.bin release/dtb.bin.new
sudo <skill-dir>/scripts/production-image.sh umount /mnt/image
mv release/dtb.bin.new release/dtb.bin
```

`finalize`:
- removes the guards and the apt cache;
- empties `/etc/machine-id` and deletes the SSH host keys and cloud-init state, so each board
  creates its own on first boot;
- warns about baked-in `authorized_keys`;
- checks that `grub.cfg` still boots the image's own root filesystem;
- writes the package manifest, the exact versions this image ships. Keep it: it is the BSP record
  for this release.

Pass `--model` to `dtb` when overlays are configured
([references/interfaces.md](references/interfaces.md)).

`dtb` is required. The bootloader takes its device tree from the board's `dtb` partition, which QDL
fills from `dtb.bin`. Canonical's `dtb.bin` holds the device trees of the kernel the image shipped
with. On a running board, a kernel update rewrites that partition through the image's
`/etc/kernel/postinst.d/zzz-update-dtb` hook. In a chroot the hook can't, so `dtb` does the same
job: it takes `combined-dtb.dtb` from the kernel `grub.cfg` boots, applies the image's overlays,
and writes it into a copy of the stock `dtb.bin`.

## 8. Record the release

`release/` is now the stock bundle with exactly two files replaced: `<name>.img` (same name) and
`dtb.bin`. Leave the `rawprogram`/`patch` files and the firmware alone. Record:

- `sha256sum release/<name>.img release/dtb.bin`;
- `release/manifest.tsv`;
- the sha256s of the prepare script and of `install_ppa_pkgs.sh`;
- your app and overlay files.

Keep the build scripts in version control so the next BSP release is a rebuild, not a rediscovery.
To ship the bundle, compress it (`tar -C release -cf - . | xz -T0 > release.tar.xz`). `finalize`
trimmed the free space, so it compresses well.

## 9. Flash one board, verify, then the fleet

Flash `release/` with the docs' QDL procedure from the board's "Flash Ubuntu using QDL" page:
provision UFS (new boards, or boards switching from Qualcomm Linux), flash CDT and SAIL, then the
main flash. Use that page's provisioning file and CDT for this board; they differ between IQ-9075
and IQ-8275. Run the commands inside `release/`.

On the first board (serial console, then SSH):

- Log in as `ubuntu`/`ubuntu`. You must be forced to set a new password.
- `cloud-init status --long` reports `done` with no errors. `id ubuntu` shows the seed's groups,
  and `sudo -l` works.
- `uname -r` is the boot kernel `finalize` printed, and `df -h /` shows the root filesystem filled
  the storage.
- The installed versions match the manifest:
  `dpkg-query -W -f='${Package}\t${Version}\n' | sort | diff release/manifest.tsv -`
  (copy the manifest over first).
- The app's service is active, and any overlay-enabled interfaces exist
  ([references/interfaces.md](references/interfaces.md)).

Flash a second board and compare: `cat /etc/machine-id` and
`ssh-keygen -lf /etc/ssh/ssh_host_ed25519_key.pub` must differ between the two. Then flash the
rest.

## If it fails

- **`exec format error`** in the chroot: the x86 machine can't run arm64 programs. Install
  `qemu-user-static` and run `check`.
- **`Temporary failure resolving`**: the build machine's own DNS is broken. `mount` copies its
  resolver settings.
- **`not a Canonical Dragonwing image`**: wrong file, or the image layout changed. Stop; don't force
  it.
- **`grub.cfg does not boot root UUID`**: don't flash it. Look in `release/ppa.log` for
  `update-grub` errors.
- **`no device tree with model`**: read the exact string with `cat /proc/device-tree/model` on a
  booted board in the product's configuration. A mezzanine changes it.
- **`umount` busy**: `umount` stops leftover processes inside the image. If that is not enough,
  `sudo fuser -vm /mnt/image` shows the culprit.
- **The board hangs before Linux starts after flashing**: suspect `dtb.bin`. Rebuild it from the
  image (step 7) rather than reusing an old one.

## Report

Tell the user:
- the board, the image and release pins, and the boot kernel;
- the sha256s from step 8 and where the manifest is;
- what was installed and which overlays were applied;
- the result of each step-9 check and anything not yet verified.

Then point them to [references/bsp-updates.md](references/bsp-updates.md) for the next release.
