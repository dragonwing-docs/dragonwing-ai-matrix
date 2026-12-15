---
max_turns: 16
timeout_seconds: 480
allowed_tools: [Skill, Read, Glob, Grep]
runs: 1
---

I have det.bin, an HTP context binary, and the QAIRT runtime is set up on my IQ-9075 board (qnn-net-run, libQnnHtp.so etc. are on PATH/LD_LIBRARY_PATH). I want a trustworthy latency and throughput number for the NPU, and a comparison of the burst and balanced performance profiles. The input is one float32 tensor, input.raw.

Give me the commands to run on the board and tell me exactly how to read the numbers. Don't run anything.
