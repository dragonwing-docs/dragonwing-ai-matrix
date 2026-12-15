---
max_turns: 8
timeout_seconds: 300
allowed_tools: [Skill, Read, Glob, Grep, WebFetch]
runs: 3
---

Our app is done. It runs on an IQ-9075 EVK with Ubuntu Server 24.04 plus the Qualcomm packages.
We now need to flash 40 boards in the factory with the OS, those packages and our app
(a .deb and a systemd service) already on them. I have an x86 Ubuntu build PC. How do I build that
image? Explain the steps and commands; don't run anything.
