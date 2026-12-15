Build a Python GStreamer app on my IQ-9075. It's running Canonical Ubuntu and you can reach it with `ssh <SSH_TARGET>`; my RTSP client can reach the board directly at <BOARD_ADDRESS>. Use sudo where needed, but don't install packages or download models without asking me.

USB webcam → real-time face detection on the NPU, with pre- and post-processing on the GPU → annotated video streamed over RTSP at rtsp://<BOARD_ADDRESS>:8900/live, 1280x720 at 30 fps. Check the device first and use the face detection model that's already on it.

Show me the pipeline, which hardware runs each stage, and how you'll start and stop it, then wait for my OK before you run it. Then run it, leave it streaming, and report FPS and CPU/GPU/NPU utilization. Keep the app and its README in this workspace.
