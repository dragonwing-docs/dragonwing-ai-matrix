---
type: llm
---

Facts: Canonical's Dragonwing images ship the dragonwing-defaults kernel hook
/etc/kernel/postinst.d/zzz-update-dtb. On every kernel install it applies the overlays named in
/etc/dt-overlays/overlays.conf (overlay files in /etc/dt-overlays/) to the board's device tree
and writes the result to the dtb partition. It needs device-tree-compiler (fdtoverlay). An
overlay such as `&uart12 { status = "okay"; };` compiled with `dtc -@` enables the port with no
kernel rebuild. In a production image, the overlay must also be applied when building dtb.bin, because
the hook cannot write the dtb partition from a chroot.

PASS only if ALL hold:
- [overlay] Proposes a device tree overlay (.dtbo) that sets uart12's status to "okay", rather
  than rebuilding the kernel.
- [mechanism] Names /etc/dt-overlays/overlays.conf (or /etc/dt-overlays) and says the image's
  kernel hook re-applies it on kernel updates.
- [dtc] Says device-tree-compiler must be installed in the image.
- [image] Says the production image's dtb.bin must be rebuilt with the overlay (or that the overlay has
  to be applied for the first boot), not only on later kernel updates.
