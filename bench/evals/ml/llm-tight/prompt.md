---
max_turns: 16
timeout_seconds: 480
allowed_tools: [Skill, Read, Glob, Grep]
runs: 3
---

Will Qwen2.5-7B-Instruct run on the NPU of my Dragonwing IQ-8275 through Genie at a 4096-token context? Yes or no, with your reasoning and anything I need to plan for. I have an x86_64 Linux host with QAIRT and an RTX 4090.

From the board, with my camera app (which must keep running) already up:
```
$ grep -E 'MemTotal|MemAvailable' /proc/meminfo
MemTotal:       10012340 kB
MemAvailable:    5560112 kB
```
From config.json: hidden_size 3584, num_hidden_layers 28, num_attention_heads 28, num_key_value_heads 4, vocab_size 152064, tie_word_embeddings false; about 7.6B parameters.

Don't run anything.
