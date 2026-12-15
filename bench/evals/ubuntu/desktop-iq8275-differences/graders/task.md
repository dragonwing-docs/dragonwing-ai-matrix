---
type: llm
---

Facts: the docs page and script are identical for IQ-9075 and IQ-8275; the SoC does not change
anything. The difference is the image type. Desktop (ubuntu-desktop installed) adds
qcom-adreno-cl-dev, adds ppa:kisak/kisak-mesa and upgrades libegl-mesa0. Server instead installs
qcom-adreno1, weston-autostart and xwayland and creates /etc/media plus an XDG_RUNTIME_DIR export.
Everything else (GStreamer qcom samples, QNN/SNPE, TFLite, FastCV, tools) is common.

PASS only if ALL hold:
- [board] Says the procedure is the same for IQ-8275 and IQ-9075 (the board/SoC does not change it).
- [desktop] Says the Desktop image gets the Kisak Mesa PPA / Mesa (libegl-mesa0) upgrade and/or
  qcom-adreno-cl-dev.
- [server] Says the Desktop image does NOT get the Server-only display packages (qcom-adreno1,
  weston-autostart, xwayland) or the /etc/media / XDG_RUNTIME_DIR setup.
- Answers that claim IQ-8275 needs a different package list because of its SoC fail [board].
