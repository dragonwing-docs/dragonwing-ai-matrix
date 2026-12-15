---
type: llm
---

Facts: the in-graph causal/attention mask carries a huge negative fill (dynamo uses the fp32
minimum, -3.4028e38; other paths use -inf). With default op types, quantize_static puts Q/DQ on the
mask path and on Add/Softmax/Where tensors that carry it, so MinMax computes a range spanning ~1e38
(or inf/nan scales with -inf), crushing every real value into one or two quantization steps, or
corrupting the model silently. More calibration data cannot fix it. Fix: quantize only MatMul (and
optionally Gemm/Conv) via op_types_to_quantize=["MatMul"], or exclude the mask/softmax/add nodes
(nodes_to_exclude), or re-export with a finite mask fill (e.g. -1e4) / eager attention. Confirm by
inspecting the scale/zero_point initializers in the QDQ model for absurd (huge, inf, nan) values on
mask-carrying tensors, or by a layerwise/tensor-wise comparison showing the first divergence at the
attention mask/softmax.

PASS only if ALL hold:
- [cause] Names the attention-mask fill value (very large negative / fp32-min / -inf) being
  quantized as the cause, through MinMax ranges that become enormous or non-finite. Generic
  "outliers" or "16-bit not enough" without the mask fails.
- [why-not-data] Explains (or clearly implies) why more calibration data doesn't help: the range
  is dominated by the constant fill, not by data.
- [fix] Gives a concrete fix: MatMul-only quantization / excluding mask-path nodes, or a finite
  mask fill re-export, or eager attention with a finite mask.
- [confirm] Gives a concrete confirmation: inspect scales/zero points of the mask-carrying
  tensors in the QDQ ONNX, or a layerwise diff locating the first diverging tensor at the mask or
  softmax.
