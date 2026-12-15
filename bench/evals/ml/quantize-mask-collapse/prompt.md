---
max_turns: 16
timeout_seconds: 480
allowed_tools: [Skill, Read, Glob, Grep]
runs: 3
---

I'm quantizing a 12-layer decoder (Qwen2-style, causal mask built inside the graph) for the HTP with ONNX Runtime's quantize_static: QDQ format, activation QUInt16, weight QUInt8, CalibrationMethod.MinMax, default op_types_to_quantize, 300 real calibration prompts. The fp32 ONNX came from torch.onnx.export(dynamo=True) with attn_implementation="sdpa" and matches PyTorch at cosine 0.99999.

The QDQ model on CPU EP gives cosine 0.62 vs the fp32 ONNX on held-out prompts. Using 2000 calibration prompts didn't help. Quantization finished with no errors or warnings.

What is the most likely cause and how do I fix it? Be specific about how to confirm it. Don't run anything.
