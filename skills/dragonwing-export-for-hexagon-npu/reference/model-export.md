# Getting a model into HTP-ready ONNX

Everything downstream assumes a **fixed-shape fp32 ONNX** whose outputs match the
source model on real inputs. Most "quantization" failures are export failures that
were never gated. Finish this file with rung 1 of the validation ladder passed
(source vs ONNX parity) before calibrating anything.

## Download (Hugging Face)

```python
from huggingface_hub import snapshot_download
path = snapshot_download(
    "org/model",
    allow_patterns=["*.json", "*.safetensors", "*.txt", "*.model", "*.onnx", "*.onnx_data", "*.data"],
)   # gated repos: export HF_TOKEN first
```

Decide what you actually downloaded before exporting:

| Repo contains | It is | Next step |
|---|---|---|
| `config.json` + `*.safetensors` | a Transformers checkpoint | export below |
| `*.onnx` (often under `onnx/`) + `*.onnx_data` / `*.data` | already ONNX, external weights | keep the sidecar **next to** the `.onnx` with the exact filename the graph references; check shapes are static |
| `*.tflite` | LiteRT | convert directly; check quantization params with the interpreter |
| `*.pt` (Ultralytics) | YOLO checkpoint | Ultralytics export below |
| `qualcomm/*` repos | Qualcomm AI Hub assets, often already compiled per chipset | see [aihub.md](aihub.md) before re-exporting |

**Pick the model class from `config.json`, not from the task you assume.**
`architectures[0]` names the exact head class (`ViTForImageClassification`,
`WhisperForConditionalGeneration`, …); a repo with no `pipeline_tag` routinely gets
the wrong `AutoModelFor*` class and silently drops the head:

```python
import json, transformers
cfg = json.load(open(f"{path}/config.json"))
cls = getattr(transformers, cfg["architectures"][0])
```

## Export with `torch.onnx.export`

```python
import torch
model = cls.from_pretrained(path, attn_implementation="eager",   # see the IsNaN section
                            torch_dtype=torch.float32).eval()     # bf16 checkpoints -> fp32 first

class Wrap(torch.nn.Module):          # plain tensors in, plain tuple out
    def __init__(s, m): super().__init__(); s.m = m
    def forward(s, pixel_values):
        return (s.m(pixel_values=pixel_values, return_dict=False)[0],)

w = Wrap(model).eval()
x = torch.randn(1, 3, 224, 224)       # shape from preprocessor_config.json: size / crop_size
with torch.no_grad():
    ref = w(x)                         # learn output count/shapes before naming them
torch.onnx.export(w, (x,), "model.onnx",
                  input_names=["pixel_values"], output_names=["logits"],
                  opset_version=17, dynamo=True)      # no dynamic_axes / dynamic_shapes
```

- **Static shapes.** Leave out `dynamic_axes` (TorchScript) and `dynamic_shapes`
  (dynamo). For sequence models, export at the **compiled maximum** length and pad
  with the mask at runtime ([quantization-recipes.md](quantization-recipes.md),
  "Fixed shapes vs variable-length inputs").
- **Choose the exporter explicitly.** Recent PyTorch defaults to `dynamo=True` and
  warns on the legacy TorchScript path; pass it either way so the export is
  reproducible. Observed (torch 2.9.0, transformers 4.57.3):
  TorchScript export of a Qwen2 decoder dies with `RuntimeError: unordered_map::at`;
  dynamo exports it. Dynamo also writes a `.onnx.data` sidecar even for tiny
  models — move both files together.
- **Wrap to fix the IO contract.** `use_cache=False`, `return_dict=False`, and only
  the outputs you consume. Every extra output is an extra tensor to read back.
- `opset_version=17` is a conservative default; the converter run is the real
  test of whether your SDK accepts it.

## The `Where(IsNaN(softmax))` attention guard

What emits it, measured with torch 2.9.0 / onnxscript 0.7.1 / transformers 4.57.3:

| Source | TorchScript (`dynamo=False`) | dynamo |
|---|---|---|
| `F.scaled_dot_product_attention`, **bool** mask | guard; mask fill `-inf` → **can fire** | guard; mask fill `-3.4e38` (fp32 min) → cannot fire on finite inputs |
| `F.scaled_dot_product_attention`, float additive mask | none | none |
| HF Qwen2, `attn_implementation="sdpa"` | export fails | guard |
| HF Qwen2, `attn_implementation="eager"` | export fails | **none** |
| HF BERT, sdpa or eager (float mask) | none | none |

The guard sets fully-masked softmax rows (`0/0 = NaN`) to 0. It is a problem on HTP
for two reasons:

- **HTP may implement `IsNan`/`IsInf` at FP16 only.** Check your SDK's op
  support (see "Op triage" below). In a quantized graph the Softmax output feeding
  it is 8- or 16-bit fixed point, so prepare rejects it with something like
  `IsNaN ... Input[0] has incorrect Datatype 0x408`. Decode that hex against the
  `Qnn_DataType_t` enum in your SDK's `include/QNN/QnnTypes.h`. It names the
  *input's* dtype, here a fixed-point Softmax output, not a bool.
- **It cuts the graph into pieces under ORT QNN EP.** One measured DiT had
  16 guards and 17 HTP partitions ([accuracy-debug.md](accuracy-debug.md)).

The converter does not remove it. Check with `snpe-dlc-info -i model.dlc | grep -i nan`.

Fix, in order of preference:

1. **Don't emit it.** Export with `attn_implementation="eager"`, or pass a float
   additive mask (`0` / `-1e4`) instead of a bool mask. `-1e4` stays finite in fp16.
2. **Strip it and check it is inert on your data:**
   ```bash
   python3 scripts/strip_nan_guards.py model.onnx model_noguard.onnx \
       --feeds heldout_0.npz heldout_1.npz        # npz: graph-input name -> array
   ```
   It rewires each `Where(IsNaN(x), c, x)` consumer to `x`, sweeps dead nodes and
   initializers, and runs `onnx.checker`. With `--feeds` it runs the **original**
   model with every IsNaN exposed as an output, counts guard elements that fired,
   and diffs original vs stripped outputs. It exits 1 if anything fired or differed.
   Use real held-out inputs: the guard only fires on fully-masked rows, so random
   or zero data proves nothing.
3. **If it fires, the guard is doing work.** That means inputs with fully-masked
   query rows (padding) plus a `-inf` fill. Don't strip it: one NaN row spreads
   through every later attention, because NaN × 0 is still NaN. Change the mask
   fill to a finite value and re-export.

The dynamo path's `-3.4e38` fill has its own trap. Any quantized tensor that
carries it gets a useless scale. This is the same failure as the `-inf` case in
[quantization-recipes.md](quantization-recipes.md), so keep the mask path in
float (quantize MatMuls only).

## optimum-onnx CLI (Transformers models)

```bash
pip install "optimum-onnx[onnxruntime]"
optimum-cli export onnx --model org/model --task image-classification \
  --opset 17 --no-dynamic-axes --batch_size 1 --height 224 --width 224 out/
# text:  --sequence_length 128     audio: --feature_size / --nb_max_frames
```

- **`--no-dynamic-axes` plus shape flags** gives static shapes. The shape flags
  are `--batch_size`, `--sequence_length`, `--height`, `--width`,
  `--num_channels`, `--feature_size` and `--nb_max_frames`.
- **Other useful flags:**
  - `--monolith` exports one graph instead of an encoder/decoder split.
  - `--slim`, `--no-post-process`, `--trust-remote-code`, `--library-name`.
  - `--atol` sets the tolerance of the built-in check against PyTorch. That check
    runs on optimum's own dummy inputs, so it does not replace your held-out
    parity check.
- **There is no attention-implementation flag.** Optimum only forces eager
  itself for old transformers (<4.42) or `output_attentions=True`. To get eager,
  load the model yourself and use the Python API:
  ```python
  from optimum.exporters.onnx import onnx_export_from_model
  m = cls.from_pretrained(path, attn_implementation="eager").eval()
  onnx_export_from_model(m, "out/", opset=17, task="text-classification",
                         no_dynamic_axes=True, batch_size=1, sequence_length=128)
  ```
- **The default exporter is TorchScript.** On torch ≥ 2.9 optimum passes
  `dynamo=False` unless you give `--dynamo`.
- **Don't combine `--dynamo` with `--no-dynamic-axes`.** In optimum-onnx main
  (2026-11) the dynamo branch calls `len(dynamic_axes)` on `None` and raises
  `TypeError`.

## Ultralytics YOLO

```python
from ultralytics import YOLO
YOLO("yolo11n.pt").export(format="onnx", opset=17, imgsz=640, dynamic=False, simplify=True)
```

The raw head concatenates box coordinates (0–640 px) and class scores (0–1) into
one tensor. Quantized to 8 bits with a single scale, the scores lose almost all
resolution. Split the head before the final Concat so boxes and scores get
separate encodings, or keep that output at 16 bits. Keep decode + NMS on the CPU
unless you have measured otherwise.

## Big models and external data

- Keep `.onnx` and `.data` together, and never merge a >2 GB model into one
  protobuf file. All the >2 GB rules are in [large-models.md](large-models.md).
- The converter runs ONNX simplification by default. If `onnxsim` is missing it
  logs `Onnx model simplification failed due to: No module named 'onnxsim'` and
  carries on unsimplified. `--onnx_skip_simplification` / `-oss` turns it off,
  for when it hangs or runs out of memory on big graphs.

## Op triage before converting

```bash
python3 -c "import onnx,collections,sys; m=onnx.load(sys.argv[1], load_external_data=False); \
print(collections.Counter(n.op_type for n in m.graph.node).most_common())" model.onnx
```

Check every op against the op-support page that ships **inside your SDK**
(`find "$QAIRT_SDK_ROOT/docs" -iname '*supportedops*'`). Op coverage changes every
release, so don't trust a list copied from anywhere else, including older notes
in this skill. Read the HTP column per precision: an op can be supported at FP16
and missing at INT8/INT16, and that is exactly the kind of op that breaks only
*after* quantization. The fastest real answer is to convert, quantize and run
context-binary generation on the graph, then read the first error.

**Einsum** is handled by pattern-matching equations onto MatMul/Transpose, not
by a general lowering. If the converter rejects an equation (for example
`No pattern matched, converter can not support equation ...`), rewrite it with
`matmul`/`permute` in PyTorch and re-export. Explicit equations (`->`) with no
`...` broadcasting are the ones most likely to match.

## Converter flags and warnings that matter here

- **Shapes:** `--source_model_input_shape NAME DIMS` (`-s`). To pin symbolic dims
  use `--onnx_define_symbol NAME VALUE`.
- **SoC targeting:** `--target_soc_model` accepts a shorter, compiled-in list
  than the HTP backend does, and parts you'd expect can be missing. Observed:
  `SOC model qcs8275 is not supported.` The flag is optional and the DLC is
  SoC-agnostic, so if your part is rejected, drop the flag and target the chip
  when you generate the context binary. See [soc-targets.md](soc-targets.md).
- **IO dtypes:** `--preserve_io_datatype` keeps the source IO dtypes. Decide this
  on purpose; it is part of the app IO contract.
- **Ignorable warnings:**
  - A `-d` / `--desired_input_shape` deprecation warning can print even when you
    never passed `-d`. It is a known false positive; ignore it if your command
    doesn't use the flag.
  - `Unable to register converter supported Operation [<Op>...] with your Onnx
    installation` only matters if your model contains that op.
- **Graph name:** `snpe-dlc-info -i model.dlc | grep 'Info of graph'`. You need it
  for `graph_names` in the HTP config.

## Calibration and parity inputs, per modality

The general traps (capture at the ONNX boundary, disjoint sets, sample counts) are
in [quantization-recipes.md](quantization-recipes.md). The `.raw` / input_list
format is in [qairt.md](qairt.md). What changes per modality:

- **Images:** apply the exact preprocessing from `preprocessor_config.json`
  (`size`, `crop_size`, `rescale_factor`, `image_mean`, `image_std`), and check
  RGB vs BGR. Write raws in the layout `snpe-dlc-info` reports for the DLC input,
  not the layout you assume.
- **Audio:** produce features with the model's own feature extractor (log-mel
  parameters, fixed frame count). Never feed raw waveforms to a graph that
  expects features.
- **Token ids / masks** (int32/int64/bool): pass `--use_native_input_files` to
  **both** `qairt-quantizer` and `qnn-net-run`. Without it, inputs are parsed as
  float32, and integer ids silently become garbage or zeros.
- **Spot-check before a long run:** `np.fromfile(p, np.float32).reshape(shape)`
  should reproduce the preprocessed tensor's min/max/mean. For images, render
  one back to a PNG and look at it.
- **No real data available?** Synthetic calibration still produces a model that
  "works". Say so loudly, and report accuracy as **UNPROVEN**, never PASS.

**Parity gate (rung 1):** source model vs fixed-shape ONNX on held-out real inputs:

```bash
python3 scripts/compare_outputs.py golden/ onnx_out/ --min-cos 0.9999
```

Expect cosine ≈ 1.0 and max-abs near fp32 noise. Anything worse is an export bug.
