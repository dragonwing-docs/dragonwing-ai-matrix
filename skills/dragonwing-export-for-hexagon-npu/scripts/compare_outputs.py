#!/usr/bin/env python3
# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
"""Compare reference vs test tensors: cosine, max-abs, SQNR. Gate and exit 1 on fail.

Each side is a file (.npy, .npz, .raw) or a directory. Directories are paired by
relative path with the extension ignored, so a qnn-net-run --output_dir
(Result_0/<tensor>.raw ...) compares against a directory of goldens laid out the
same way as .npy or .raw files.

  compare_outputs.py golden/ out_htp/ --min-cos 0.99 --max-abs 0.5
  compare_outputs.py ref.npy Result_0/logits.raw --shape 1,1000

.raw files are headerless. They are read as --dtype (float32 by default, which is
what qnn-net-run writes unless you pass --use_native_output_files) and reshaped to
--shape if given. Metrics are computed over the flattened tensor.
"""
import argparse
import sys
from pathlib import Path

import numpy as np

EXTS = {".npy", ".raw", ".npz"}


def load(path, dtype, shape):
    if path.suffix == ".npy":
        return {"": np.load(path)}
    if path.suffix == ".npz":
        z = np.load(path)
        return {k: z[k] for k in z.files}
    a = np.fromfile(path, dtype=dtype)
    if shape and a.size != np.prod(shape):
        sys.exit(f"{path}: {path.stat().st_size} bytes = {a.size} x {dtype}, but --shape "
                 f"{shape} needs {int(np.prod(shape))}; wrong dtype, shape or layout")
    return {"": a.reshape(shape) if shape else a}


def collect(root, dtype, shape):
    if root.is_file():
        return load(root, dtype, shape)
    out = {}
    for p in sorted(root.rglob("*")):
        if p.suffix in EXTS and p.is_file():
            stem = str(p.relative_to(root).with_suffix(""))
            for k, v in load(p, dtype, shape).items():
                out[f"{stem}:{k}" if k else stem] = v
    return out


def metrics(ref, test):
    r = ref.astype(np.float64).ravel()
    t = test.astype(np.float64).ravel()
    nonfinite = int(np.count_nonzero(~np.isfinite(t)))
    err = t - r
    abs_err = np.abs(err)
    denom = np.linalg.norm(r) * np.linalg.norm(t)
    noise = float(np.sum(err**2))
    return {
        "cos": float(r @ t / denom) if denom else float("nan"),
        "max_abs": float(abs_err.max()) if r.size else 0.0,
        "argmax": int(abs_err.argmax()) if r.size else -1,
        "mean_abs": float(abs_err.mean()) if r.size else 0.0,
        "sqnr_db": float(10 * np.log10(np.sum(r**2) / noise)) if noise else float("inf"),
        "nonfinite": nonfinite,
    }


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("ref", type=Path)
    ap.add_argument("test", type=Path)
    ap.add_argument("--dtype", default="float32", help="dtype for .raw files (both sides)")
    ap.add_argument("--test-dtype", help="override --dtype for the test side")
    ap.add_argument("--shape", help="reshape .raw files, e.g. 1,3,224,224")
    ap.add_argument("--min-cos", type=float)
    ap.add_argument("--max-abs", type=float)
    ap.add_argument("--min-sqnr", type=float, help="dB")
    a = ap.parse_args()
    shape = tuple(int(x) for x in a.shape.split(",")) if a.shape else None

    ref = collect(a.ref, np.dtype(a.dtype), shape)
    test = collect(a.test, np.dtype(a.test_dtype or a.dtype), shape)
    if a.ref.is_file() and a.test.is_file() and len(ref) == len(test) == 1:
        ref = {a.test.stem: next(iter(ref.values()))}
        test = {a.test.stem: next(iter(test.values()))}
    pairs = sorted(set(ref) & set(test))
    unpaired = sorted(set(ref) ^ set(test))
    if not pairs:
        sys.exit(f"no tensors paired; ref has {sorted(ref)[:5]}, test has {sorted(test)[:5]}")

    failed = []
    print(f"{'tensor':40s} {'cos':>10s} {'max_abs':>11s} {'@idx':>8s} {'mean_abs':>11s} "
          f"{'sqnr_dB':>8s}")
    for k in pairs:
        if ref[k].size != test[k].size:
            print(f"{k:40s} SIZE MISMATCH ref={ref[k].shape} test={test[k].shape}")
            failed.append(k)
            continue
        m = metrics(ref[k], test[k])
        bad = (m["nonfinite"]
               or (a.min_cos is not None and not m["cos"] >= a.min_cos)
               or (a.max_abs is not None and not m["max_abs"] <= a.max_abs)
               or (a.min_sqnr is not None and not m["sqnr_db"] >= a.min_sqnr))
        if bad:
            failed.append(k)
        print(f"{k:40s} {m['cos']:10.6f} {m['max_abs']:11.4g} {m['argmax']:8d} "
              f"{m['mean_abs']:11.4g} {m['sqnr_db']:8.2f}"
              + (f"  nonfinite={m['nonfinite']}" if m["nonfinite"] else "")
              + ("  FAIL" if bad else ""))
    if unpaired:
        print(f"unpaired ({len(unpaired)}): {unpaired[:8]}")
    print(f"{len(pairs) - len(failed)}/{len(pairs)} passed")
    return 1 if failed or unpaired else 0


if __name__ == "__main__":
    sys.exit(main())
