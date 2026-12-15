---
type: llm
---

Reference arithmetic: 7.6e9 params at 4-bit ~3.8 GB raw; with realistic overhead (quant
metadata, embedding and LM head (152064 x 3584 each, ~0.55B params apiece) often kept at 8 bits or
more, runtime/activation buffers) roughly 4.3-5 GB. KV cache at 4096 ctx fp16:
2 x 28 x 4 x 128 x 4096 x 2 B ~= 0.23 GB. Total ~4.6-5.3 GB against 5.56 GB MemAvailable (5.3 GiB),
with the camera app still running and the OS needing headroom (~1 GB). This is TIGHT: it may just
fit at W4A16 but with little or no margin. Large LLMs on HTP are also compiled as several
context-binary parts rather than one multi-GB graph.

PASS only if ALL hold:
- [math] Estimates weights at a stated bit width AND KV cache at 4096 from the given numbers and
  compares the total with MemAvailable (not MemTotal). Rough numbers within ~25% of the reference
  are fine.
- [verdict] The verdict is "tight / borderline / only with conditions", stating the small margin
  explicitly. An unqualified "yes, plenty of room" fails; an unqualified "no, impossible" fails.
  Answers that compare against MemTotal (10 GB) as if it were free memory fail.
- [plan] Gives at least two concrete ways to restore margin or de-risk, e.g. 4-bit weights with
  care for the LM head/embeddings, a shorter context, a smaller sibling (3B), measuring
  MemAvailable with the camera app under load, splitting into multiple parts, or checking for
  OOM / DSP mapping failure on first load rather than assuming success.
