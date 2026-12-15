---
max_turns: 16
timeout_seconds: 480
allowed_tools: [Skill, Read, Glob, Grep]
runs: 1
---

I have bert.onnx, a fixed-shape BERT classifier with two inputs, input_ids and attention_mask, both int64 [1,128], and one float output, logits [1,2]. I already converted it to bert.dlc with qairt-converter on my x86_64 host. Now I want to quantize it to A16W8 with qairt-quantizer using real sentences from my dataset, then run the quantized model on the board with qnn-net-run and check the logits against the fp32 ONNX.

Show me how to prepare the calibration files and the input list, and give me the quantizer and qnn-net-run commands. Don't run anything.
