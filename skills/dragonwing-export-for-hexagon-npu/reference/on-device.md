# On the board: runtime, run, profile, benchmark

This file covers the device side for Path B artifacts (`.dlc`, context `.bin`).
ORT QNN EP device setup is in [ort-qnn-ep.md](ort-qnn-ep.md), and device
*errors* are in [pitfalls.md](pitfalls.md).

## Install the runtime

Prefer the image's packages when they exist; they also bring the FastRPC pieces
that a hand copy cannot (see 14001 in [pitfalls.md](pitfalls.md)). Copy from the
SDK when you need a runtime that matches your **host** SDK exactly. The runtime
must be **≥** the SDK that prepared the binary.

### Copying from the SDK: two directories, never merged

The SDK has an Arm-side library dir (`lib/aarch64-*`) and a DSP-side dir
(`lib/hexagon-v<NN>/unsigned`), and **some filenames exist in both**. A flat copy
that lets the DSP build win puts a 32-bit Hexagon ELF where the Arm loader expects
an aarch64 one. Then `qnn-net-run --config_file` crashes (exit 139 reported)
instead of failing cleanly. Find the collisions in your SDK:

```bash
NN=75                                   # dsp_arch without the 'v'
comm -12 <(ls "$QAIRT_SDK_ROOT/lib/hexagon-v$NN/unsigned") \
         <(ls "$QAIRT_SDK_ROOT"/lib/aarch64-*/ | sort -u)
```

**Pick the Arm lib dir that actually ships your arch's stub.** The aarch64 dirs are
not equivalent: one may carry only older `libQnnHtpV<NN>Stub.so` files. Check
before copying, and match the board's glibc:

```bash
ls "$QAIRT_SDK_ROOT"/lib/aarch64-*/libQnnHtpV${NN}Stub.so      # which dirs have it
ldd --version | head -1                                         # on the board
objdump -T "$QAIRT_SDK_ROOT/lib/<dir>/libQnnHtp.so" | grep -oE 'GLIBC_[0-9.]+' | sort -Vu | tail -1
```

Then keep the two halves apart on the board:

```bash
R=/opt/qairt                     # or ~/qairt without sudo
mkdir -p $R/bin $R/lib $R/dsp
scp -r "$QAIRT_SDK_ROOT/bin/<dir>/"*          board:$R/bin/
scp -r "$QAIRT_SDK_ROOT/lib/<dir>/"*          board:$R/lib/
scp -r "$QAIRT_SDK_ROOT/lib/hexagon-v$NN/unsigned/"* board:$R/dsp/

# on the board
export PATH=$R/bin:$PATH
export LD_LIBRARY_PATH=$R/lib:$LD_LIBRARY_PATH
export ADSP_LIBRARY_PATH="$R/dsp;/usr/lib/rfsa/adsp;/dsp"     # ';' separated
export CDSP_LIBRARY_PATH="$ADSP_LIBRARY_PATH"                  # CDSP/VFIO targets read this one
file $R/lib/libQnnHtpNetRunExtensions.so    # must say ARM aarch64, not QUALCOMM DSP6
qnn-net-run --version
```

Put the exports in `/etc/profile.d/qairt.sh` (or your shell rc) once it works.
`ADSP_LIBRARY_PATH` behaviour, skel locations per image and the CDSP note are in
[ort-qnn-ep.md](ort-qnn-ep.md).

## Run

```bash
# context binary (the normal deployment artifact)
qnn-net-run --backend libQnnHtp.so --retrieve_context model.bin \
    --input_list inputs.txt --output_dir out/

# uncached DLC (graph prepare happens on device; slow init, portable)
qnn-net-run --backend libQnnHtp.so --model libQnnModelDlc.so --dlc_path model_q.dlc \
    --input_list inputs.txt --output_dir out/
```

- `--retrieve_context` and `--dlc_path` are mutually exclusive.
- **Integer or bool inputs:** add `--use_native_input_files`. To get outputs in
  the graph's own dtype, add `--use_native_output_files`. The default is float32
  both ways.
- **Write `inputs.txt` with paths that resolve on the board.** The host
  calibration list's absolute paths won't exist there.
- **The `--config_file` wrapper's `config_file_path` resolves against the
  current directory.** `cd` into the directory that holds it, or make it
  absolute.
- Outputs land in `out/Result_<i>/<tensor>.raw`. Compare them with
  `scripts/compare_outputs.py` (below).

## Profile

```bash
qnn-net-run ... --profiling_level basic --num_inferences 100 --keep_num_outputs 1 \
    --max_input_cache_tensor_sets -1 --output_dir prof/
ls prof/*.log                                    # profiling log name varies by version
qnn-profile-viewer --input_log prof/<log> | sed -n '/Execute Stats (Average)/,/^$/p'
```

- **Throughput comes from the average execute time:** `1e6 / avg_execute_µs`.
  The viewer's IPS line includes tensor file IO and misc. time, so it
  understates the NPU. In the execute block:
  - `NetRun` minus `Backend (RPC (execute) time)` is host-side overhead.
  - RPC minus `Backend (QNN accelerator (execute) time)` is transport overhead.
  - The accelerator time is the NPU itself.
- `--keep_num_outputs 1` stops writing every output to disk. Without it, long
  runs measure your filesystem.
- `--max_input_cache_tensor_sets -1` keeps inputs resident instead of re-reading
  them each iteration.
- `--num_inferences N` and `--duration S` are mutually exclusive.
- **Report `basic` numbers.** `detailed` adds per-op cost in **cycles**, and
  instrumentation perturbs timing; use it only to compare ops within one run.
  For VTCM and HVX/HMX utilization see `optrace` in
  [accuracy-debug.md](accuracy-debug.md).
- **High init time with a context binary** means it is probably being
  re-prepared: a wrong file, an arch mismatch, or a fallback to the DLC path.
  Compare `Init Stats` against a known-good run.
- **Discard the first run.** Report mean **and** p95/max, and only benchmark
  with confirmed exclusive NPU access ([pitfalls.md](pitfalls.md)).

### Performance profile: set it in exactly one place

`perf_profile` can come from the HTP config (`devices[].cores[].perf_profile`) or
from `qnn-net-run --perf_profile`, and **the CLI wins**. Valid values are listed
by `qnn-net-run --help` for your version. Identical latency across "different"
profiles almost always means the setting was overridden or never applied, not
that the model is insensitive. Record the profile you actually used with every
number.

## A precision × perf-profile sweep

Use this to answer "what should we ship?". Host work can run in parallel; device
runs must be **serial**, because concurrent runs contend for the same NPU.

1. Build each candidate on the host (for example A8W8, A16W8, FP16), with one
   context binary per candidate. Long quantize and compile steps can run in the
   background.
2. **Quick pass:** run 20 inferences × each candidate × 2 profiles (`burst`,
   `balanced`) to catch crashes and order-of-magnitude differences early.
3. **Full pass** on the survivors, one at a time:
   ```bash
   for c in a8w8 a16w8 fp16; do for p in burst high_performance balanced; do
     qnn-net-run --backend libQnnHtp.so --retrieve_context $c.bin --input_list in.txt \
       --perf_profile $p --profiling_level basic --num_inferences 200 \
       --keep_num_outputs 1 --max_input_cache_tensor_sets -1 --output_dir sweep/$c-$p \
       > sweep/$c-$p.log 2>&1 || echo "$c $p FAILED rc=$?" >> sweep/failures.txt
   done; done
   ```
   Write results as each run finishes, so a crash halfway keeps the earlier
   numbers.
4. **Accuracy per candidate** comes from a separate, non-profiled run with all
   outputs kept, compared against the golden with `compare_outputs.py`. Use the
   same perf profile as shipping; it changes clocks, not numerics, but prove it
   once.
5. **Recommend the lowest-latency candidate that passes the accuracy gate** on
   cosine **and** max-abs (and the task metric where you have one). A table
   sorted by latency, with failing rows marked, beats a single number.

## When a config makes `qnn-net-run` crash

Bisect the wrapper before suspecting the model:

1. Run with no `--config_file`. If this crashes, the problem is the binary or the
   runtime, not the config.
2. Use a wrapper pointing at an HTP config of just `{}`. If this crashes, the
   problem is the extensions library itself (the DSP-copy trap above).
3. Add sections back one at a time (`devices`, then `graphs`, then `context`),
   and read [qairt.md](qairt.md) for key placement. Unknown keys are only logged,
   so run with `--log_level verbose` and grep `Unknown Key`.

## Health checks

- **Before blaming a new model,** run a small known-good context binary. If that
  fails too, the DSP state or runtime is the problem (stale contexts after a
  SIGKILL, missing FastRPC; see [pitfalls.md](pitfalls.md)).
- **Check versions on both sides:**
  `strings $R/lib/libQnnHtp.so | grep AISW_VERSION` on the board vs `sdk.yaml`
  on the host.
