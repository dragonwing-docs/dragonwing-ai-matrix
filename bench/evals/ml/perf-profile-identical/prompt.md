---
max_turns: 16
timeout_seconds: 480
allowed_tools: [Skill, Read, Glob, Grep]
runs: 3
---

I'm comparing HTP performance profiles for det.bin on my IQ-9075. My script:

```bash
for p in burst balanced power_saver; do
  sed -i "s/\"perf_profile\": *\"[a-z_]*\"/\"perf_profile\": \"$p\"/" htp_config.json
  qnn-net-run --backend libQnnHtp.so --retrieve_context det.bin --input_list in.txt \
    --config_file wrapper.json --perf_profile high_performance \
    --profiling_level basic --num_inferences 200 --output_dir out_$p
done
```

htp_config.json has `"devices": [{"cores": [{"perf_profile": "burst"}]}]` and the sed works (I checked the file after each run). All three runs give the same average execute time within 1%. Does this model just not care about clocks? Don't run anything.
