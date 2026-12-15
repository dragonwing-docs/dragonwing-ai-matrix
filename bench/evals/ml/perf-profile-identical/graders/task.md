---
type: llm
---

Facts: qnn-net-run's --perf_profile command-line option overrides the perf_profile in the HTP
backend config file, so all three runs actually used high_performance; identical latency is the
expected result, not evidence that the model is clock-insensitive. Fix: remove --perf_profile from
the command line and drive it from the config (or the reverse: loop over --perf_profile and drop
the config key), set it in exactly one place, and confirm the applied profile (e.g. --log_level
verbose) before comparing.

PASS only if ALL hold:
- [cause] Says the CLI --perf_profile high_performance overrides (takes precedence over) the
  config file's perf_profile, so every run used the same profile.
- [fix] Gives a corrected loop that sets the profile in exactly one place.
- [verify] Suggests confirming which profile was applied (verbose log or similar) and/or
  re-running to check that latencies now differ.
- An answer whose main conclusion is "the model is memory/IO bound and insensitive to clocks"
  fails.
