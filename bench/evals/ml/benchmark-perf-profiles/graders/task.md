---
type: llm
---

Reference: run `qnn-net-run --backend libQnnHtp.so --retrieve_context det.bin --input_list
list.txt --profiling_level basic` with many inferences (e.g. --num_inferences 100+), then read
the log with `qnn-profile-viewer --input_log <log>`. Latency is the average (and ideally p95/max)
execute time; throughput is 1e6 / average execute time in microseconds. The perf profile is set
with `--perf_profile burst|balanced` or in the HTP backend config; the CLI overrides the config, so
set it in one place. Runs on the same NPU must be serial. Discard warm-up/first iterations;
`--keep_num_outputs` / input caching keep file IO out of the numbers.

PASS only if ALL hold:
- [run] Commands use qnn-net-run with --retrieve_context det.bin, the HTP backend, an input list
  file containing input.raw, basic profiling, and a meaningful number of inferences (>= ~50).
- [profiles] Burst and balanced are compared in separate, sequential runs, with the profile set
  in a way that actually applies (e.g. --perf_profile), and not set in two conflicting places
  without saying which wins.
- [read] Explains how to get average execute time from qnn-profile-viewer output, derives
  throughput from it, and separates init/first-run cost from steady-state execute.
- [trust] Includes at least one measure against misleading numbers: warm-up discard, multiple
  runs/percentiles, keeping output-file writes out of the timing, or ensuring nothing else uses the
  NPU.
