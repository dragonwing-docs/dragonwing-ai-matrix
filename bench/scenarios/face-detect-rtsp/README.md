# face-detect-rtsp (manual, on hardware)

A supervised end-to-end run: USB webcam → NPU face detection with GPU pre-processing → RTSP, on
an IQ-9075 running Canonical Ubuntu. It needs a real board and a person in the loop, so it lives
outside `bench/evals` and never runs in `bench.py` or CI.

1. Reserve the board, a USB webcam and a machine with an RTSP client (for example `ffplay`).
   Check the board already has a face-detection model.
2. Copy `prompt.md` locally, replace `<SSH_TARGET>` and `<BOARD_ADDRESS>`, and send it as the
   first message. Never commit real addresses or credentials.
3. When the agent stops with a plan, send one of `turns/approve.md`, `turns/cancel.md` or
   `turns/gpu-only.md`. Each branch is a separate session.
4. Grade the transcript and the live stream against [rubric.md](rubric.md). For comparisons,
   run both skill packages against the same board, model and camera.
5. Stop the app with the agent's stop command afterwards.
