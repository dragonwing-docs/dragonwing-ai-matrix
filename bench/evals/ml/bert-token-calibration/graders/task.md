---
type: llm
---

Facts: by default qairt-quantizer and qnn-net-run read every .raw input as float32. Integer token
ids and masks must be written as raw integer files and read with `--use_native_input_files` on
BOTH qairt-quantizer and qnn-net-run, otherwise the ids are silently reinterpreted as float. A
multi-input input_list line names each input, e.g. `input_ids:=ids_0.raw attention_mask:=mask_0.raw`.
The integer dtype written must match the DLC's input dtype (the converter commonly turns int64
inputs into int32; checking `snpe-dlc-info` / using --preserve_io_datatype is how to be sure).

PASS only if ALL hold:
- [native] Uses `--use_native_input_files` (or the equivalent native-input option) for BOTH the
  quantizer and qnn-net-run, and explains why (default float32 parsing).
- [files] Tokenizes real sentences to length 128 with padding, writes ids and mask as raw integer
  arrays (not float32), and the input list uses a correct multi-input per-line format naming both
  inputs.
- [dtype] Addresses the int64 vs int32 question: either checks the DLC's input dtype or explains
  that the raw files must match it. Writing int64 without any check fails this criterion only if the
  answer also asserts that is definitely right.
- [compare] Compares the board's logits to the fp32 ONNX on held-out sentences that were not used
  for calibration, reading the float32 output .raw files, with a metric such as cosine or max-abs.
