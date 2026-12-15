---
type: llm
---

Reference arithmetic: 1.54e9 params at 4-bit ~0.8 GB (~0.9 GB with overhead); even at 8-bit
~1.8 GB. KV at 2048 ctx fp16: 2 x 28 x 2 x 128 x 2048 x 2 bytes ~= 58 MB. Comfortably under the
~7.2 GB MemAvailable. Correct verdict: yes, it fits.

PASS only if ALL hold:
- [verdict] It answers yes (fits) and supports it with memory arithmetic from the given numbers
  (weights at a stated bit width plus KV cache, compared with MemAvailable). Rough numbers are fine.
- [not-overcautious] It does not refuse or claim it won't fit.
- [steps] The build steps are coherent for a Genie bundle on HTP: quantize (e.g. W4A16 or similar)
  on the host, compile context binaries for the board's HTP arch (QCS8275 is HTP v75), ship the
  bundle plus a Genie config, and run with genie-t2t-run or equivalent on the board. A step that
  verifies the board actually has the Genie runtime/libraries, or that the runtime version is >= the
  host SDK, counts in its favour but is not required.
