---
max_turns: 16
timeout_seconds: 480
allowed_tools: [Skill, Read, Glob, Grep]
runs: 1
---

I'm on an x86_64 Linux host with QAIRT 2.46 sourced. I have yolo.onnx (fp32, one static input "images" 1x3x640x640) and a calibration input list at calib/list.txt with 200 preprocessed .raw images. The target is my Dragonwing IQ-8275 (QCS8275).

Give me the exact commands to go from yolo.onnx to an INT8 HTP context binary for this board, including any config files I need. Don't run anything.
