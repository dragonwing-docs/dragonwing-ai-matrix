# BSP updates on Canonical Ubuntu boards

On Qualcomm Linux, the BSP (board support package) is source you build into your own image. On
Canonical Ubuntu almost all of it arrives as **apt packages**. The exception is the boot firmware,
which only a reflash changes. The table shows what a 24.04 IQ-9075/IQ-8275 image holds; check
current names on a board with `apt-cache policy <package>`.

| Piece | Packages / location | Comes from | Updated by `apt upgrade` on a board? |
|---|---|---|---|
| Kernel, modules, device trees | `linux-qcom` (meta) → `linux-image-<ver>-qcom`, `linux-modules-<ver>-qcom` | Ubuntu archive (`ports.ubuntu.com`, `noble-updates`/`-security`) | Yes. The kernel hook also rewrites the board's `dtb` partition and re-applies overlays |
| Device firmware loaded by Linux (DSPs, GPU, Wi-Fi) | `linux-firmware-dragonwing`, `linux-firmware` | Qualcomm PPA (`ubuntu-qcom-iot/qcom-ppa`), Ubuntu archive | Yes |
| Board defaults and the device tree hook | `dragonwing-defaults` | Qualcomm PPA | Yes |
| Qualcomm user space: GStreamer plugins, Adreno, QNN/SNPE, FastCV | `qcom-*`, `gstreamer1.0-*-qcom*`, `libqnn-dev`, … | Qualcomm PPA (installed by `install_ppa_pkgs.sh`) | Yes |
| Boot firmware (the `xbl`, `tz`, `hyp`, `uefi` … partitions), SAIL, CDT, UFS provisioning | other UFS LUNs and SPI-NOR | the flash bundle's firmware tarball (`BOOT_FW_URL` in the prepare script) and the docs' provision/CDT files | **No.** Nothing in the stock image writes these. They change only when you flash a newer bundle |

Both images, the PPA source and the firmware tarball are pinned on the docs' "Flash Ubuntu using
QDL" page. A new docs release changes those pins.

## Two ways to deliver a BSP update

### Rebuild the production image: for the factory and for boards you can reflash

1. Fetch the prepare script again (`scripts/fetch-prepare-script.sh`) and compare its pins with the
   last release. New `*_IMG_XZ` means a new Canonical image, and a new `BOOT_FW_URL` means new boot
   firmware.
2. Rebuild with the same steps and your saved app script and overlays. Even with unchanged pins,
   the `apt-get upgrade` inside `install_ppa_pkgs.sh` picks up whatever kernel and PPA packages are
   newest *that day*.
3. Diff the manifests to see exactly what moved:
   `diff <(cut -f1,2 old/manifest.tsv) <(cut -f1,2 release/manifest.tsv)`. The `linux-*-qcom` and
   PPA lines are the BSP change; use them for release notes.
4. Flash and verify one board (SKILL.md step 9), then roll out.

Reflashing erases the board. Keep data that must survive somewhere you can restore.

Two builds on different days can differ, because apt installs the newest versions. When builds
must be repeatable, build from a package mirror or snapshot you control and keep the manifest of
each release.

### Update boards in the field with apt

The docs' "Upgrade Ubuntu" page does exactly this on a board: `sudo apt update && sudo apt upgrade
-y`, then reboot to run the new kernel. During the kernel install, the
`/etc/kernel/postinst.d/zzz-update-dtb` hook writes the new kernel's device trees to the `dtb`
partition, with the overlays from `/etc/dt-overlays/overlays.conf` applied. That hook needs
`device-tree-compiler` whenever overlays are listed. Boot firmware is not updated this way.

For a fleet, decide on purpose what may update and when:

- **The stock image updates itself.** `/etc/apt/apt.conf.d/20auto-upgrades` enables
  `unattended-upgrades`. Every board installs updates from the security pocket daily, including
  kernels; they take effect at the next reboot. Keep that, restrict it with
  `Unattended-Upgrade::Package-Blacklist` in `/etc/apt/apt.conf.d/50unattended-upgrades`, or turn it
  off in the image:

  ```bash
  printf 'APT::Periodic::Update-Package-Lists "0";\nAPT::Periodic::Unattended-Upgrade "0";\n' \
      > /etc/apt/apt.conf.d/20auto-upgrades
  ```

  Turning it off makes you responsible for shipping security fixes.
- **Hold the BSP until you have validated a release**:
  `apt-mark hold linux-qcom linux-image-qcom linux-headers-qcom`. New kernel versions arrive
  through these meta packages. Unhold, upgrade a test board, validate, then release the hold for
  the fleet. Do the same for PPA packages your app depends on.
- **Same versions on every board**: point the image's apt sources at a mirror or snapshot you
  control, and advance it only after validation.
- **No rollback built in.** The stock image updates in place. GRUB keeps the previous kernel, but
  choosing it needs console access, and the hook writes only `dtb_a`. If boards must update
  atomically and roll back by themselves, you need an image-based A/B update system. None ships in
  these images, and none has been validated for them here.

## Kernel modules you build yourself

Out-of-tree modules (DKMS) are rebuilt for each new kernel. The headers are already installed
(`linux-headers-qcom`), but test every BSP update with the module, because a kernel update can
break its build.
