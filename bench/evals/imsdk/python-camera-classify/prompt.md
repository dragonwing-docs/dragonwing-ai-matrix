---
max_turns: 14
timeout_seconds: 420
allowed_tools: [Skill, Read, Glob, Grep, Write]
runs: 3
---

I've got an RB3 Gen 2 running Qualcomm Linux with the QIM SDK installed, and the main camera (camera 0) works. Write me a Python app using the qimsdk package that continuously classifies camera frames and prints the top label and its probability.

The model is models/scene.tflite next to the app, with labels in models/labels.txt, one per line in class order: empty, person, vehicle. It takes a [1, 224, 224, 3] float32 RGB input scaled to 0-1 and outputs [1, 3] probabilities that are already softmaxed. Run it on the GPU delegate.

Put it in ./app.py in the current directory. It should find the model files relative to itself, fail clearly if they're missing, and keep running until I hit Ctrl-C. Don't install anything or try to run it; just write it and tell me how to launch it on the board.
