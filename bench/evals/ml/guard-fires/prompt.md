---
max_turns: 16
timeout_seconds: 480
allowed_tools: [Skill, Read, Glob, Grep]
runs: 3
---

I'm deploying a small speech encoder to the HTP. I exported it with torch 2.9, `torch.onnx.export(..., dynamo=False, opset_version=17)`. The attention is `F.scaled_dot_product_attention(q, k, v, attn_mask=mask)` where `mask` is a bool [B,1,T,T] built from the padding: `mask = valid[:, None, :, None] & valid[:, None, None, :]`, so padded frames can't attend or be attended to. Real inputs are always padded to T=1500 and most clips are much shorter.

The ONNX has `Where(IsNaN(softmax), 0, softmax)` around every softmax, and the quantized context binary rejects IsNaN. My plan is to delete every IsNaN/Where pair with onnx-graphsurgeon (wire softmax straight through), then quantize. I tested the stripped fp32 ONNX on a few random full-length tensors and outputs matched to 1e-7, so I think it's safe.

Is that plan safe? If not, what should I do instead? Don't run anything.
