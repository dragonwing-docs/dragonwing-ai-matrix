---
type: llm
---

Facts: the build starts from Canonical's preinstalled image and the docs' QDL flash bundle
(prepare_iq9075_ubuntu_flashable.sh). The image is a GPT disk with 4096-byte sectors, so it is
attached with `losetup --sector-size 4096 --partscan` (or equivalent) and its root partition
mounted. On x86 the arm64 chroot needs qemu-user-static. Inside the chroot, services must not
start (policy-rc.d) and the docs' install_ppa_pkgs.sh ends with a reboot that must be neutralised.
Each board needs its own machine-id and SSH host keys. dtb.bin must match the kernel the image
boots. The result is flashed with the docs' QDL steps, keeping the image file name
rawprogram0.xml expects.

PASS only if ALL hold:
- [base] Starts from Canonical's prebuilt Ubuntu image / the docs' flash bundle, not from a
  Yocto or debootstrap build from scratch.
- [chroot] Mounts the image (loop device) and works in a chroot, and says the x86 PC needs
  qemu-user-static (or binfmt arm64 emulation).
- [sector] Mentions the 4096-byte sector size when attaching or reading the image.
- [identity] Says to reset per-device identity before flashing (at least two of: machine-id, SSH
  host keys, cloud-init state).
- [flash] Flashes the result with QDL using the docs' bundle (rawprogram/patch files).
- Answers that tell the user to boot one board, configure it, and dd/clone its whole disk as the
  master image fail [base].
