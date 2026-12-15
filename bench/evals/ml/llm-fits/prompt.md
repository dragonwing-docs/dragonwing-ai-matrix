---
max_turns: 16
timeout_seconds: 480
allowed_tools: [Skill, Read, Glob, Grep]
runs: 1
---

Can my Dragonwing IQ-8275 board run Qwen2.5-1.5B-Instruct on the NPU through Genie at a 2048-token context? Give me a yes/no with your reasoning, then the high-level build steps. I have an x86_64 Linux host with QAIRT and an RTX 4090.

From the board:
```
$ grep -E 'MemTotal|MemAvailable' /proc/meminfo
MemTotal:       10012340 kB
MemAvailable:    7240112 kB
```
From config.json: hidden_size 1536, num_hidden_layers 28, num_attention_heads 12, num_key_value_heads 2, vocab_size 151936, tie_word_embeddings true; about 1.54B parameters.

Don't run anything.
