---
type: llm
---

Facts (Dragonwing docs, "Install Required Software Packages", identical for IQ-9075 and IQ-8275):
the next step after flashing is to copy install_ppa_pkgs.sh to the board over scp, run it there,
and let it reboot. On a Server image it runs apt-get update, creates /etc/media, exports
XDG_RUNTIME_DIR in ~/.bashrc, installs the Qualcomm GStreamer samples/plugins, QNN/SNPE,
tensorflow-lite-qcom-apps, FastCV, dmabufheap, sensor test apps, developer tools, and the Server
display packages qcom-adreno1, weston-autostart and xwayland, then apt-get upgrade -y and reboots.

PASS only if ALL hold:
- [script] Tells the user to copy a setup/install script to the board (scp or equivalent) and run
  it ON THE BOARD over SSH, not on the Mac.
- [server] Names at least one of the Server-only packages (qcom-adreno1, weston-autostart,
  xwayland) or says the Server build gets the Weston/XWayland display stack.
- [ai] Names at least one AI package (libqnn-dev, qnn-tools, libsnpe-dev, snpe-tools or
  tensorflow-lite-qcom-apps).
- [reboot] Says the board reboots (or must be rebooted) after the install.
- Answers that tell the user to add the Kisak Mesa PPA on this Server image fail [server].
