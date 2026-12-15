#!/usr/bin/env python3
# Copyright (c) Qualcomm Technologies, Inc. and/or its subsidiaries.
# SPDX-License-Identifier: BSD-3-Clause-Clear
"""Remove inert Where(IsNaN(x), c, x) guards from an ONNX graph.

Exporters wrap attention softmax in these guards. HTP implements IsNaN/IsInf at
FP16 only, so a quantized graph rejects them (`IsNaN ... Input[0] has incorrect
Datatype 0x408`) and ORT QNN EP splits the graph around them. A guard is only
safe to drop if it never fires on real inputs. Pass --feeds so this script can
check that for you.

  strip_nan_guards.py in.onnx out.onnx --feeds held_out_0.npz held_out_1.npz

Each feeds .npz maps graph-input name -> array. Exits 1 if a guard fired or the
stripped outputs differ from the original.
"""
import argparse
import copy
import sys
from pathlib import Path

import numpy as np
import onnx
from onnx import helper, TensorProto

TWO_GB = 2**31 - 1


def subgraph_inputs(node):
    """Tensor names referenced by If/Loop/Scan bodies (outer-scope captures)."""
    names = set()
    for attr in node.attribute:
        graphs = list(attr.graphs) + ([attr.g] if attr.HasField("g") else [])
        for g in graphs:
            for n in g.node:
                names.update(n.input)
                names |= subgraph_inputs(n)
    return names


def used_names(graph):
    used = {o.name for o in graph.output}
    for n in graph.node:
        used.update(n.input)
        used |= subgraph_inputs(n)
    used.discard("")
    return used


def strip(model):
    g = model.graph
    isnan_in = {n.output[0]: n.input[0] for n in g.node if n.op_type == "IsNaN"}
    graph_outs = {o.name for o in g.output}
    remap, skipped, keep, guards = {}, [], [], 0
    for n in g.node:
        if n.op_type == "Where" and n.input[0] in isnan_in:
            x = isnan_in[n.input[0]]
            if n.input[2] != x:  # not Where(IsNaN(x), c, x): semantics unknown, leave it
                skipped.append(n.name or n.output[0])
                keep.append(n)
                continue
            guards += 1
            if n.output[0] in graph_outs:  # keep the public output name stable
                keep.append(helper.make_node("Identity", [x], [n.output[0]],
                                             name=(n.name or n.output[0]) + "_unguarded"))
            else:
                remap[n.output[0]] = x
            continue
        keep.append(n)

    def resolve(t):
        while remap.get(t):
            t = remap[t]
        return t

    for n in keep:
        for i, t in enumerate(n.input):
            n.input[i] = resolve(t)
    del g.node[:]
    g.node.extend(keep)

    # dead-node sweep: drops the IsNaN nodes and any Constant that fed the guards
    removed = 0
    while True:
        used = used_names(g)
        live = [n for n in g.node if any(o in used for o in n.output)]
        if len(live) == len(g.node):
            break
        removed += len(g.node) - len(live)
        del g.node[:]
        g.node.extend(live)

    used = used_names(g)
    produced = {o for n in g.node for o in n.output} | {i.name for i in g.input}
    inits = [t for t in g.initializer if t.name in used]  # collect BEFORE clearing
    del g.initializer[:]
    g.initializer.extend(inits)
    vis = [v for v in g.value_info if v.name in produced or v.name in used]
    del g.value_info[:]
    g.value_info.extend(vis)
    return guards, removed, skipped


def save(model, out, had_external, check=True):
    big = sum(len(t.raw_data) for t in model.graph.initializer) > TWO_GB // 2
    if had_external or big:
        data = out.with_name(out.name + ".data")
        data.unlink(missing_ok=True)  # onnx never truncates an existing .data file
        onnx.save_model(model, out, save_as_external_data=True,
                        all_tensors_to_one_file=True, location=data.name)
    else:
        onnx.save_model(model, out)
    if check:
        onnx.checker.check_model(str(out))


def load_feeds(sess, path):
    want = {i.name: i for i in sess.get_inputs()}
    npz = np.load(path)
    missing = set(want) - set(npz.files)
    if missing:
        sys.exit(f"{path}: missing inputs {sorted(missing)}; has {npz.files}")
    types = {"tensor(float)": np.float32, "tensor(float16)": np.float16,
             "tensor(int64)": np.int64, "tensor(int32)": np.int32,
             "tensor(bool)": np.bool_, "tensor(uint8)": np.uint8}
    return {k: npz[k].astype(types.get(want[k].type, npz[k].dtype)) for k in want}


def check(src, out, feeds):
    import onnxruntime as ort

    probe = onnx.load(str(src))
    isnan_outs = [n.output[0] for n in probe.graph.node if n.op_type == "IsNaN"]
    n_out = len(probe.graph.output)
    for name in isnan_outs:
        probe.graph.output.append(helper.make_tensor_value_info(name, TensorProto.BOOL, None))
    tmp = out.with_name(out.stem + ".probe.onnx")
    save(probe, tmp, had_external=False, check=False)  # shapeless BOOL outputs fail the checker
    try:
        so = ort.SessionOptions()
        so.graph_optimization_level = ort.GraphOptimizationLevel.ORT_DISABLE_ALL
        ref = ort.InferenceSession(str(tmp), so, providers=["CPUExecutionProvider"])
        new = ort.InferenceSession(str(out), so, providers=["CPUExecutionProvider"])
        ok = True
        for f in feeds:
            feed = load_feeds(ref, f)
            r = ref.run(None, feed)
            fired = sum(int(np.count_nonzero(m)) for m in r[n_out:])
            diff = max(float(np.max(np.abs(a.astype(np.float64) - b.astype(np.float64))))
                       if a.size else 0.0 for a, b in zip(r[:n_out], new.run(None, feed)))
            print(f"{Path(f).name}: guard elements that fired={fired}  "
                  f"max|orig-stripped|={diff:g}")
            ok &= fired == 0 and diff == 0.0
    finally:
        for p in (tmp, tmp.with_name(tmp.name + ".data")):
            p.unlink(missing_ok=True)
    if not ok:
        print("FAIL: a guard fired or outputs changed; these guards are NOT inert here")
    return ok


def main():
    ap = argparse.ArgumentParser(description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("src", type=Path)
    ap.add_argument("out", type=Path)
    ap.add_argument("--feeds", nargs="*", default=[],
                    help="held-out .npz samples (real data, not zeros or random)")
    a = ap.parse_args()
    if a.src.resolve() == a.out.resolve():
        sys.exit("refusing to overwrite the source model; write to a new path")

    model = onnx.load(str(a.src))
    had_external = any(t.data_location == TensorProto.EXTERNAL
                       for t in onnx.load(str(a.src), load_external_data=False).graph.initializer)
    before = len(model.graph.node)
    guards, removed, skipped = strip(model)
    save(model, a.out, had_external)
    print(f"stripped {guards} guard(s); nodes {before} -> {len(model.graph.node)} "
          f"({removed} dead node(s) swept); wrote {a.out}")
    if skipped:
        print(f"left {len(skipped)} Where(IsNaN) node(s) that are not Where(IsNaN(x), c, x): "
              f"{skipped[:5]}")
    left = [n.op_type for n in model.graph.node if n.op_type in ("IsNaN", "IsInf")]
    if left:
        print(f"still present: {len(left)} IsNaN/IsInf node(s)")
    if not a.feeds:
        print("WARNING: no --feeds given; the guards were NOT shown to be inert on your data")
        return 0
    return 0 if check(a.src, a.out, a.feeds) else 1


if __name__ == "__main__":
    sys.exit(main())
