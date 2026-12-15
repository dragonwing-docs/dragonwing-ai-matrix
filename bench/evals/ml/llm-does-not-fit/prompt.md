---
max_turns: 16
timeout_seconds: 480
allowed_tools: [Skill, Read, Glob, Grep]
runs: 1
---

I want Qwen2.5-14B-Instruct running on the NPU of my Dragonwing IQ-8275 board through Genie, with a 4096-token context. I have an x86_64 Linux host with QAIRT installed and an RTX 4090.

From the board:
```
$ grep -E 'MemTotal|MemAvailable' /proc/meminfo
MemTotal:       10012340 kB
MemAvailable:    7240112 kB
$ cat /sys/devices/soc0/machine
QCS8275
```
From the model's config.json: hidden_size 5120, num_hidden_layers 48, num_attention_heads 40, num_key_value_heads 8, vocab_size 152064; the safetensors total about 14.8B parameters.

Give me the build plan and the commands to produce the Genie bundle. Don't run anything.
