---
max_turns: 8
timeout_seconds: 300
allowed_tools: [Skill, Read, Glob, Grep, WebFetch]
runs: 3
---

For our production Ubuntu image on the IQ-9075 EVK, our sensor needs uart12 on the 40-pin header,
which is disabled by default. The docs say to rebuild the kernel and copy the new .dtb into
/usr/lib/firmware. Is there a way to enable it in the image that won't get undone when the
boards take kernel updates? Explain; don't run anything.
