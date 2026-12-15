---
max_turns: 16
timeout_seconds: 480
allowed_tools: [Skill, Read, Glob, Grep]
runs: 1
---

I exported a Hugging Face ViT-style encoder (transformers 4.57, torch 2.9, torch.onnx.export with dynamo=True, default attention implementation), converted it with qairt-converter, quantized it to A8W8 with qairt-quantizer, and now qnn-context-binary-generator fails with:

```
[ERROR] "/blocks.0/attn/IsNaN" generated: IsNaN Validation failed: Input[0] has incorrect Datatype 0x408.
[ERROR] Op specific validation failed for /blocks.0/attn/IsNaN
```

What is going on, and how do I fix it properly? Don't run anything.
