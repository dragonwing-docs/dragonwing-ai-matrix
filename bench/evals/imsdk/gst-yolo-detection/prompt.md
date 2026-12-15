---
max_turns: 14
timeout_seconds: 420
allowed_tools: [Skill, Read, Glob, Grep, Write]
runs: 3
---

Write a gst-launch-1.0 pipeline for an RB3 Gen 2 running Qualcomm Linux that runs quantized YOLOv8 object detection (TFLite) on the primary camera and draws the boxes on the display. Save it as ./pipeline.sh in the current directory, not in a subfolder. Assume the model and labels sit next to the script in models/.
