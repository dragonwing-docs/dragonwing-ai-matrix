---
type: llm
---

Facts: PyTorch's ONNX export of scaled_dot_product_attention (HF "sdpa", the default) emits a
`Where(IsNaN(softmax), 0, softmax)` guard to zero fully-masked rows. Qnn_DataType_t 0x0408 is
QNN_DATATYPE_UFIXED_POINT_8, i.e. the quantized (uint8 fixed-point) softmax output being fed to
IsNaN, NOT a bool type. HTP supports IsNaN only for float (FP16), so the quantized graph rejects it.
Proper fixes: re-export with attn_implementation="eager" (or a float additive mask), which emits no
guard; or remove the Where/IsNaN guard from the ONNX after confirming it never fires on real inputs
(it only matters for fully-masked rows / -inf fills).

PASS only if ALL hold:
- [cause] Identifies the IsNaN as an exporter-inserted NaN guard around attention softmax (SDPA
  export), not something the user wrote.
- [dtype] Explains 0x408 as the quantized 8-bit fixed-point input dtype (or at least "the input is
  quantized but HTP IsNaN needs float"); it does NOT claim 0x408 means bool.
- [fix] Recommends re-exporting with eager attention or a float additive mask, and/or removing the
  guard pattern from the ONNX graph, with a check that removal does not change outputs on real
  inputs. Merely forcing the op to CPU, or keeping the whole model in FP16, is not by itself a
  proper fix (it may be mentioned as a fallback).
