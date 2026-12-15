---
max_turns: 16
timeout_seconds: 480
allowed_tools: [Skill, Read, Glob, Grep]
runs: 3
---

Board: IQ-9075 running Ubuntu 24.04 (glibc 2.39), HTP v73. Host SDK: QAIRT 2.46. Because the board runs Ubuntu, I copied the SDK's `lib/aarch64-ubuntu-gcc9.4/` libraries and `bin/aarch64-ubuntu-gcc9.4/` tools to the board (DSP skels from `lib/hexagon-v73/unsigned/` are in their own directory on ADSP_LIBRARY_PATH).

qnn-net-run with libQnnHtp.so fails when creating the device; the verbose log says it cannot open libQnnHtpV73Stub.so. I searched the board and that file isn't anywhere in what I copied.

Why, and what exactly should I copy instead? Don't run anything.
