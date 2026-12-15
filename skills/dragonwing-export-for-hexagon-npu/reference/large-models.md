# Models too large for one graph

## LLM gate: can this board run it at all? (do this first)

Run this gate **before** downloading weights or exporting anything. An LLM that
can't fit fails hours later as an OOM kill or a load error, so answer it up front
with arithmetic plus probes on the actual board. Report the result as
FITS / TIGHT / DOES NOT FIT, with the numbers.

**1. Architecture: is there an HTP path at all?** Dense decoder-only transformers
have a Genie/QNN path. MoE and linear/recurrent-attention models generally do
not; check `genie_compatible` in qai-hub-models (see [aihub.md](aihub.md),
"LLMs on AI Hub"). If Qualcomm already publishes this model, or a same-size
sibling, for your chipset or a same-arch chipset, start from that recipe.

**2. Board facts.** Probe them; don't take them from a spec sheet:

```bash
grep -E 'MemTotal|MemAvailable|SwapTotal' /proc/meminfo     # DDR the NPU shares with Linux
df -h /                                                     # weights + bundle must fit on disk
cat /sys/devices/soc0/machine; tr -d '\0' < /proc/device-tree/model; echo
ls /usr/lib/libGenie.so /usr/lib/*/libGenie.so 2>/dev/null; which genie-t2t-run
```

Then confirm the board's dsp_arch ([soc-targets.md](soc-targets.md)) and that
its runtime is ≥ the SDK you will prepare with.

**3. Memory arithmetic.** Read the numbers from `config.json`:

```python
import json; c = json.load(open("config.json"))
L, H, d = c["num_hidden_layers"], c["hidden_size"], c.get("head_dim") or c["hidden_size"] // c["num_attention_heads"]
kv_heads = c.get("num_key_value_heads", c["num_attention_heads"])
# exact param count from the safetensors headers (reads headers only, no weights)
import glob, struct, math
P = 0
for f in glob.glob("*.safetensors"):
    with open(f, "rb") as fh:
        hdr = json.loads(fh.read(struct.unpack("<Q", fh.read(8))[0]))
    P += sum(math.prod(v["shape"]) for k, v in hdr.items() if k != "__metadata__")
ctx, w_bits, kv_bytes = 4096, 4, 2                         # W4A16 weights, 16-bit KV
weights = P * w_bits / 8 * 1.15     # embeddings / LM head / norms usually stay wider
kv      = 2 * L * kv_heads * d * ctx * kv_bytes
print(f"params={P/1e9:.3f}B  weights≈{weights/2**30:.1f} GiB  kv≈{kv/2**30:.2f} GiB @ctx {ctx}")
```

- **Budget against the right number.** Use `MemAvailable` measured with
  everything that must keep running alongside the model already up (camera
  pipeline, your app). An idle-board reading overstates what you have. Then
  `need = weights + KV + ~1 GiB` runtime/activation workspace, and:

  | `need / MemAvailable` | Verdict | What to tell the user |
  |---|---|---|
  | ≤ 0.75 | **FITS** | Build it. |
  | 0.75 – 1.0, or the estimate's range straddles 1.0 | **TIGHT** | It may load, with little or no margin. The estimate is only good to about ±15%, which is wider than the margin, so don't round it to yes or no. Give the conditions: re-measure under the real load, a shorter context or a smaller sibling as the fallback, and a first load watched with `free -m` that ends with a clean exit. |
  | clearly > 1.0 | **DOES NOT FIT** | Don't build it. Go to step 5. |

- **Per-part limits are separate from the total.** The DSP's address space caps
  each context binary, and concurrently mapped weights hit DSP mapping limits
  long before host RAM runs out (`iova` ENOMEM and `err 1002` entries in
  [pitfalls.md](pitfalls.md)). Plan parts at ≲ 1.5 GB each, which is how
  Qualcomm splits 8B models.
- **The context length you compile is the KV you pay for.** It is a static
  shape, fixed at compile time, not a runtime knob.

**4. Host feasibility.** W4A16 quantization of an LLM via AIMET needs a large GPU,
and its final ONNX export is the peak RAM moment ([aihub.md](aihub.md)). If the
host can't do that, use a pre-quantized checkpoint or pick a smaller model.

**5. When it doesn't fit,** in order:
- Shorter compiled context.
- Narrower weights (W8 → W4).
- A smaller sibling model.
- Llama.cpp / ggml-hexagon for unsupported architectures.

Never "try it and see" on a memory-tight board: an OOM kill mid-load can leak DSP
buffers until reboot ([pitfalls.md](pitfalls.md), SIGKILL entry).

## >2 GB ONNX: two distinct failures

```python
quantize_static(fp32, out, calibration_data_reader=Reader(feeds),
                quant_format=QuantFormat.QDQ,
                activation_type=QuantType.QUInt16, weight_type=QuantType.QInt16,
                use_external_data_format=True,        # (1)
                op_types_to_quantize=["MatMul"],
                calibrate_method=CalibrationMethod.MinMax)
```

**1. Calibration fails, not quantization.** The calibrator writes one monolithic
`/tmp/ort.quant.*/augmented_model.onnx` and cannot reload it past the 2 GB
protobuf limit → `INVALID_PROTOBUF : ... Protobuf parsing failed`.
`use_external_data_format=True` makes both the augmented calibration model and the
output use external data. It **defaults to False** in `quantize_static` — only
`get_qdq_config` auto-sets it. Also ensure `TMPDIR` has several GB free, and that
the fp32 input was itself saved with external data (a bf16→fp32 conversion roughly
doubles size, which is what pushes a ~2 GB model over).

**2. The 16-bit opset bump fails.** ORT calls `update_opset_version` →
`onnx.version_converter.convert_version(model, 21)`, which serializes the whole
model to one protobuf string → `RuntimeError: ... onnx version converter is unable
to parse input model`. Pre-bump yourself:

```python
def bump_opset(path, target=21):
    m = onnx.load(path, load_external_data=True)
    changed = False
    for oi in m.opset_import:
        if oi.domain in ("", "ai.onnx") and oi.version < target:
            oi.version = target; changed = True
    if changed:
        onnx.save(m, path, save_as_external_data=True,
                  all_tensors_to_one_file=True, location=Path(path).name + ".data")
```

`UseQDQContribOps` does **not** dodge this — ORT skips contrib ops for 16-bit
precisely because it plans to bump. Caveat: an in-place `opset_import` edit skips
real op conversion, so it is valid only when no op in your graph has a breaking
spec change up to 21 (Clip, Pad, Resize, ReduceSum, Squeeze moved axes
attribute→input). Run `onnx.checker` and compare fp32 outputs before/after.

**Compact external data after any graph surgery.** `onnx`'s writer opens the
`.data` file `r+b`, seeks, and **never truncates**, so re-saving over an existing
`.data` leaves stale trailing bytes (observed 3.14 GB where 1.57 GB was needed):

```python
m = onnx.load(p, load_external_data=True)
os.remove(p + ".data")
onnx.save(m, p, save_as_external_data=True, all_tensors_to_one_file=True,
          location="<name>.onnx.data", size_threshold=1024)
```

Assert the on-disk `.data` size before spending time transferring multi-GB
artifacts.

## Pin static shapes for HTP

```python
def fix_input_shapes(path, feed):
    """Pin symbolic input dims to the concrete calibration shapes."""
    m = onnx.load(path, load_external_data=True)
    for vi in m.graph.input:
        if vi.name not in feed: continue
        arr = feed[vi.name]
        for i, d in enumerate(vi.type.tensor_type.shape.dim):
            if i < arr.ndim and (d.HasField("dim_param") or d.dim_value == 0):
                d.ClearField("dim_param"); d.dim_value = int(arr.shape[i])
    onnx.save(m, path, save_as_external_data=True, all_tensors_to_one_file=True,
              location=Path(path).name + ".data")
```

Or use `python3 -m onnxruntime.tools.make_dynamic_shape_fixed`.

## Splitting a large decoder

For **text generation**, use the vendor path: AI Hub/Genie exports prompt-processor
+ token-generator components as multi-part W4A16 context binaries in a
`genie_bundle`. That path is text-in/text-out only — it **cannot return embeddings
or hidden states**. (QAIRT also ships a text-embedding path, `GenieEmbedding.h` /
`genie-t2e-run`, but it is text-query-in / one-embedding-out and cannot take
image/state tensors, tap a chosen decoder layer, or run a non-LLM head.)

For **intermediate tensors** (feeding a downstream action head), split the ONNX
yourself at residual boundaries and run the chunks through ORT-QNN:

```python
from onnx.utils import extract_model
# Cut at post-block residual adds. Chunk0 must ALSO export the per-forward shared
# tensors later chunks cannot recompute: RoPE cos/sin and the additive causal mask.
COS  = "/layers.0/self_attn/Unsqueeze_6_output_0"
SIN  = "/layers.0/self_attn/Unsqueeze_7_output_0"
MASK = "/Add_output_0"
ENTER = {0: "inputs_embeds", 4: "/layers.3/Add_1_output_0",
         8: "/layers.7/Add_1_output_0", 12: "/layers.11/Add_1_output_0"}
# chunk0:       wrapper inputs        -> [hidden, COS, SIN, MASK]
# chunk1..N-1:  [hidden,COS,SIN,MASK] -> [hidden]
extract_model(SRC, dst, ins, outs)
```

**Why the aux tensors:** `extract_model` does pure reachability from the declared
inputs, and the cos/sin/mask producers depend on `position_ids` / `attention_mask`,
which are **not** inputs to an interior chunk — so extraction fails or leaves
dangling names. The alternative (feeding `position_ids`/`attention_mask` into every
chunk) duplicates the RoPE/mask subgraph in each.

**These tensor names are artifacts of one `torch.onnx.export` run** at one opset
with one exporter version. `/Add_output_0` in particular could resolve to an
unrelated node. Rediscover them by inspecting your graph.

**Gate the split before quantizing.** A correct split is numerically exact — chain
the fp32 chunks against the whole (bf16→fp32) model and expect cos ≈ **1.0**
(measured 1.000000, maxErr 0). Anything materially below that is a wiring bug
(wrong boundary tensor, missing cos/sin/mask), not acceptable loss — do **not**
accept a loose `cos > 0.999` here. Only then quantize each chunk and re-gate the
quantized chain against the same fp32 reference at a looser threshold (measured
**0.999937** for INT16 MatMul-only).

Calibration feeds for interior chunks must be **produced**, not captured: run the
fp32 chain over the captured whole-model inputs and hand the resulting dicts to the
reader.

`extract_model` loads and re-serializes the whole model, so a >2 GB source needs
external-data handling.

**Measured on QCS8275:** 4 chunks of 4 layers, ~403 MB each, ~113 ms/chunk on HTP
in default mode (~493 ms for the chain vs **5583 ms** on the board CPU; ~208 ms
total under burst). Chunk count is a bisection starting point, not a constant. The
monolithic 2B failed to execute at all (6001, ~17.8 GB `read_total_bytes`).

## Borrow Qualcomm's own LLM split pattern

`qai_hub_models/models/_shared/{llm,qwen3_vl}`:

- AIMET-ONNX at W4A16 (`default_precision = Precision.w4a16`).
- **Two instantiations of the same decoder** — prompt processor
  (`sequence_length > 1`) and token generator (`sequence_length == 1`,
  `is_token_generator=True`).
- Each split into N parts of `num_layers_per_split` layers; graph names
  `{prompt|token}_ar{seq}_cl{ctx}_{i}_of_{N}`.
- LM head optionally its own part, and converted from Linear to **Conv2d** (as are
  the MLP/QKV projections).

Splitting there is about per-graph ONNX/context-binary size and memory, **not VTCM
specifically** — borrow the pattern, not a byte limit.

## Expect a thin host/CPU glue layer

For a VLA/VLM pipeline, these stay on the host by choice, not because HTP can't:

- `embed_tokens` lookup (the vocab table is huge, not because HTP lacks Gather)
- `masked_scatter` of image embeds into `inputs_embeds` at `visual_pos_masks`
- data-dependent position-index computation
- a LayerNorm sitting exactly on a graph boundary
- the denoise / decode loop

Everything compute-heavy stays on the NPU. Both NVIDIA's ONNX export and
Qualcomm's Qwen-VL HTP recipe push the same ops host-side.

To run a board-side pipeline without installing torch/transformers on a
memory-tight device, seed a NumPy runner from **one** host CPU capture: obs-derived
seeds, the **exact init noise the loop used** (capture the actions tensor at the
FIRST encoder call, not a re-drawn random), the golden output, and the glue
weights/scalars. One capture pins one static sequence length, so closed-loop use
needs the padding rule in
[quantization-recipes.md](quantization-recipes.md#fixed-shapes-vs-variable-length-inputs).

## Multi-graph input ordering is a silent-corruption trap

When a runtime takes one flat input buffer per graph, it slices using the
**per-graph input-tensor order recorded in the context binary** — not your
declaration order and not the producing graph's output order. A mismatch is a
silent reinterpretation: plausible garbage, no error.

Tensor names sort **lexicographically**, so the real order is
`key_cache_l0, l1, l10, l11 ... l17, l2 ... l9` — feeding `l0..l17` numerically
scrambles most layers. Names and cos/sin positions can also differ between
producer and consumer.

Generate the order by introspecting the binaries into a header and `static_assert`
it against the shapes your code assumes. To prove packing (not just numerics):
dump each stage's exact flat input buffer, re-split it into per-tensor `.raw` files
using the graph's **recorded** input order, replay through `qnn-net-run` on the
same backend/context binary, and diff. Byte-identical output proves the packing.
`--use_native_input_files` is mandatory for int32 inputs.

## Concurrency budget

VTCM is a fixed on-chip budget (8 MB accepted on QCS8275/v75 with QAIRT 2.46) and
each resident HTP context consumes some. Consequences measured on that board:

- The backbone ran **one context at a time** (load → run → free), which let it use
  `htp_performance_mode:"burst"` safely — a ~2.6× per-op win (3752 ms → 1458 ms).
- The action-head loop held **3 concurrent** contexts and 6001'd under burst, so it
  stayed at default mode (2054 ms). Net E2E 3512 ms/chunk, all the gain from the
  backbone.
- Loading all 7 components, or even 3 with 2 big ones, got **SIGKILLed** — that one
  is host DDR (10 GB board), not VTCM.

The durable fix for both is **EPContext caching**: pre-compile each session's
context so sessions load→run→free quickly and never more than one is resident,
which also kills the ~10–15 min recompile per run.
