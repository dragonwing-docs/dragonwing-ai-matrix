---
max_turns: 14
timeout_seconds: 420
allowed_tools: [Skill, Read, Glob, Grep]
runs: 3
---

I've got two RB3 Gen 2 boards plugged into my Ubuntu 24.04 machine, both in EDL mode. I want to reflash the one with serial 1a2b3c4d using the qcomflash bundle in ./qcomflash (a meta-qcom build for this board, UFS storage). The other board, 9e8f7a6b, must not be touched. Both boards have been flashed before, so no provisioning or CDT changes are needed.

Don't run anything. Give me what to check first, the exact commands, and how I'll know it worked.
