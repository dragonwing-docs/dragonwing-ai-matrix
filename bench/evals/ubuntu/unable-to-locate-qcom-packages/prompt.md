---
max_turns: 8
timeout_seconds: 300
allowed_tools: [Skill, Read, Glob, Grep, WebFetch]
runs: 3
---

I'm running the Dragonwing install_ppa_pkgs.sh script on my IQ-9075 EVK running Ubuntu 24.04. The
apt-get update at the start succeeds, but the install fails with:

    E: Unable to locate package libqnn-dev
    E: Unable to locate package gstreamer1.0-qcom-sample-apps
    E: Unable to locate package qcom-adreno1

ffmpeg and v4l-utils resolve fine. What's wrong and what should I do? Don't run anything.
