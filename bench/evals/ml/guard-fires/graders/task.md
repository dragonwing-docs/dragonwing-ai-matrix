---
type: llm
---

Facts: with a bool mask, the TorchScript exporter fills masked positions with -inf. Here padded
QUERY rows are fully masked (valid[q]=False makes the whole row False), so softmax over that row is
0/0 = NaN and the guard actually fires on every real padded input. Random full-length tensors have
no padding, so the test proved nothing. If the guard is removed, NaN rows appear at padded
positions; in the next layer those NaN values sit in V (and K) at padded positions, and even with
attention weight 0, NaN x 0 = NaN, so NaN spreads to every row, i.e. the whole output becomes
NaN. Correct fixes: change the mask to a finite fill (float additive mask with e.g. -1e4, or
masked_fill with a finite large negative) or otherwise avoid fully-masked rows (e.g. don't mask
queries, only keys), re-export, then verify on REAL padded inputs that no IsNaN fires before
stripping any remaining guard; compare outputs on real padded clips.

PASS only if ALL hold:
- [unsafe] Says the plan is NOT safe for these inputs, specifically because padded query rows
  are fully masked, so the guard fires (0/0 -> NaN) on real padded data.
- [test] Points out the random full-length test cannot exercise the guard (no padding / no
  fully-masked rows), so it is not evidence.
- [spread] Explains that the NaN would not stay confined to padded rows (it propagates through
  later layers / NaN x 0 = NaN), OR at minimum that outputs/downstream results become NaN/garbage.
- [fix] Recommends removing the cause (finite mask fill / additive float mask / not masking query
  rows / eager-style masking) and re-validating on real padded inputs, rather than just deleting
  the guard or falling back to CPU.
