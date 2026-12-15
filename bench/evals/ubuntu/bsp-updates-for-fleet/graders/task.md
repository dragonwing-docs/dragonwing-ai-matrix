---
type: llm
---

Facts: on Canonical Ubuntu for these boards, the kernel (linux-qcom from the Ubuntu archive), the
Dragonwing firmware and defaults and the Qualcomm user-space packages (Qualcomm PPA) update
through apt. The boot firmware (xbl/tz/uefi etc., SAIL, CDT) comes from the flash bundle and is
only updated by reflashing. The stock image enables unattended-upgrades, so boards install
security-pocket updates, kernels included, on their own. Fleets control this with apt-mark hold on
the kernel meta packages, unattended-upgrades configuration, and a controlled mirror or snapshot,
or by rebuilding and reflashing a production image per validated release.

PASS only if ALL hold:
- [apt] Says the kernel and Qualcomm packages arrive as apt packages.
- [firmware] Says the boot firmware is not updated by apt and needs a reflash of a newer bundle.
- [unattended] Points out that unattended-upgrades is on by default and can pull in kernel updates.
- [control] Gives at least one concrete control: apt-mark hold of the kernel packages, an
  unattended-upgrades blacklist/disable, or a controlled mirror/snapshot.
