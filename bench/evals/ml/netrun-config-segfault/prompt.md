---
max_turns: 16
timeout_seconds: 480
allowed_tools: [Skill, Read, Glob, Grep]
runs: 3
---

On my IQ-9075 (Ubuntu, HTP v73) I set up the QAIRT 2.46 runtime by hand:

```
mkdir -p /opt/qnn/bin /opt/qnn/lib
cp $SDK/bin/aarch64-oe-linux-gcc11.2/*   /opt/qnn/bin/
cp $SDK/lib/aarch64-oe-linux-gcc11.2/*   /opt/qnn/lib/
cp $SDK/lib/hexagon-v73/unsigned/*        /opt/qnn/lib/
export PATH=/opt/qnn/bin:$PATH LD_LIBRARY_PATH=/opt/qnn/lib ADSP_LIBRARY_PATH=/opt/qnn/lib
```

`qnn-net-run --backend libQnnHtp.so --retrieve_context m.bin --input_list in.txt` works fine. But as soon as I add `--config_file wrapper.json` (wrapper points at an htp_config.json that only sets the graph name and perf_profile) it dies with "Segmentation fault (core dumped)", exit 139, no other output. I've already tried an empty `{}` htp config: same segfault.

What's wrong and how do I fix it? Don't run anything.
