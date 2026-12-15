---
max_turns: 8
timeout_seconds: 300
allowed_tools: [Skill, Read, Glob, Grep, WebFetch]
runs: 3
---

We're about to ship IQ-9075 boards running Ubuntu 24.04 with our app. How do BSP updates work on
Ubuntu for these boards (kernel, Qualcomm packages, firmware), and how should we control them
across the fleet so boards don't pick up an untested kernel? Don't run anything.
