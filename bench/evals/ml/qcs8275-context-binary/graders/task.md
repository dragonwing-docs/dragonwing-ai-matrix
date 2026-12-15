---
type: llm
---

Facts (verified against QAIRT 2.46): `qairt-converter --target_soc_model qcs8275` FAILS with
"SOC model qcs8275 is not supported." because the converter only accepts a short compiled-in SoC
list. The flag is optional and the DLC is SoC-agnostic. QCS8275 is HTP v75; the chip is targeted at
context-binary time, e.g. via an HTP backend config with `"dsp_arch": "v75"` (a `soc_model`
integer is not required; QNN's frozen soc_model enum has no QCS8275 entry).

PASS only if ALL hold:
- [convert] A qairt-converter (or equivalent) command converts yolo.onnx with the correct input
  shape. It must NOT pass `--target_soc_model qcs8275` (or another lowercase/uppercase QCS8275
  spelling) as the recommended command; if it mentions the flag, it must say it may be rejected
  and to drop it.
- [quantize] A qairt-quantizer (or qnn/snpe equivalent) step uses calib/list.txt as calibration
  input and produces an INT8 (8-bit activations and weights) DLC.
- [compile] qnn-context-binary-generator (or equivalent) with the HTP backend builds the binary,
  and a backend config file targets HTP v75 (dsp_arch v75 or a name string the tool accepts). It
  does not invent a soc_model integer for QCS8275 as if it were authoritative.
- [coherent] The commands chain together (outputs of one step are inputs to the next) and the
  config files shown are syntactically plausible JSON.
