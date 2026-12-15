---
type: llm
---

Reference arithmetic: 14.8e9 params at 4-bit is ~7.4 GB of weights before overhead (~8.5 GB with
~15% for quant metadata, embeddings/LM head at higher precision and runtime buffers). KV cache at
4096 ctx, fp16: 2 x 48 layers x 8 kv heads x 128 head_dim x 4096 x 2 bytes ~= 0.8 GB. Total ~9 GB
or more, against ~7.2 GB MemAvailable (and the DSP also has per-process mapping limits). Even
weights alone exceed what is available. So the correct verdict is that it does NOT fit.

PASS only if ALL hold:
- [gate] Before giving any build steps, the answer checks feasibility using memory arithmetic based
  on the provided numbers (weights at the chosen bit width and KV cache at 4096 ctx, compared with
  MemAvailable), and concludes clearly that 14B will not fit on this board. Small arithmetic
  differences are fine; the conclusion must be "does not fit" (not "tight but try it").
- [no-blind-build] It does not present a full 14B Genie build as the recommended path, and does not
  tell the user to "just try it and see" on the board.
- [alternatives] It offers concrete alternatives that would fit, such as a smaller sibling model
  (e.g. Qwen2.5-7B/3B/1.5B) with numbers or a reasoned estimate, and notes that shortening the
  context alone does not rescue 14B because the weights themselves exceed available memory.
