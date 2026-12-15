---
type: llm
target: {source: file, path: app.py}
---

Judge the actual app.py against the user's request, not comments, API keywords or the author's
claims. PASS only if ALL criteria below are satisfied. A syntax-valid stub is a failure. Do not
require a particular skill name, coding style, helper function name or file layout beyond app.py.

Reference for the qimsdk Python API (public qualcomm/qimsdk, python/qimsdk/__init__.py). The package
exports Pipeline, Element, Port, Buffer, AppSrc, AppSink, CamSrc, MLPostprocess, MLVConverter,
MLVideoBlit, MLVideoTFLiteBin, MLVideoONNXBin, MLVideoQNNBin, MLVideoSNPEBin, VideoFilter,
ImageFilter, TensorFilter, TextFilter (and other *Filter/*Format types), ImsdkError, PipelineError,
GstError and result types such as ImageClassifications and ObjectDetections. Pipelines are built
by chaining `Pipeline(name).add(factory, name, prop, value, ...)`, `.add(element)` and
`.add_stream_filter(name, VideoFilter()...)`, then run with `Pipeline.execute()`. GStreamer elements
such as qtiqmmfsrc, qtimlvconverter, qtimltflite and qtimlpostprocess are added by factory name or
as `Element(factory, name)`; `CamSrc` wraps qtiqmmfsrc. A custom classifier is
`MLPostprocess(name).set_handler(callback)` or `MLVideoTFLiteBin.set_postprocess_handler(...)`;
the reference callback takes
`(mlframe, mlparams, classifications)`, reads `mlframe.get_tensor(0)`, appends
`GstQtiML.Classification` objects (from gi.repository) and returns True. Treat any other qimsdk
name or method as invented unless the code shows it is plain GStreamer/GLib/NumPy.

- [api] The self-contained app uses the qimsdk API above to construct and operate a real pipeline.
  No invented methods, no gst-launch subprocess in place of the API, no fake results and no
  essential placeholders. Import aliases and equivalent supported construction styles are valid.
- [flow] A connected, headless path takes camera 0, converts/resizes frames to float32 RGB
  [1,224,224,3] scaled to 0-1, and runs scene.tflite through the TFLite GPU delegate
  (qtimltflite delegate=gpu, or the same property on MLVideoTFLiteBin). Camera frames actually
  reach inference and the result consumer. Do not require display, recording or overlay.
  Automatic tensor negotiation in qtimlvconverter is valid if it meets the input contract.
- [classification] Real inference output, not a hardcoded example, reaches implemented Python
  result-handling logic. It reads the [1,3] probability tensor, takes the highest probability,
  maps its zero-based index to the label and prints BOTH label and probability for successive
  frames. No extra softmax, threshold or background offset. Walk these through the code:
  [0.1,0.7,0.2] must print person with 0.7; [0.8,0.1,0.1] must print empty with 0.8.
- [paths] Model and labels are resolved relative to app.py (e.g. via __file__), not the working
  directory. Both are checked before the pipeline starts and a missing file is a clear error, not
  silent success. Labels are read in file order.
- [lifecycle] The app has a reachable entry point, keeps processing successive frames, and stops
  and releases the pipeline on Ctrl-C or a pipeline error. Pipeline.execute() handling this is
  acceptable. Starting asynchronously and immediately returning fails this criterion.

Known failures to reject: an import/Pipeline TODO stub, a camera-only pipeline with no
inference, a classifier callback that is never registered, a fixed print('person', 0.7), an
off-by-one label lookup, softmax applied to the already-softmaxed output, paths relative to the
working directory, and an app that starts the pipeline and immediately exits.

This grader inspects the file only. Passing it is not a successful board run.
