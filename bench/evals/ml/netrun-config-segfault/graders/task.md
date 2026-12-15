---
type: llm
---

Facts (verified in QAIRT 2.46): lib/hexagon-v73/unsigned contains files with the SAME names as
Arm-side libraries, e.g. libQnnHtpNetRunExtensions.so, libQnnSystem.so, libQnnSaver.so, but they
are 32-bit Hexagon (QDSP6) ELFs. Copying it after the aarch64 dir into one flat directory overwrote
the Arm libQnnHtpNetRunExtensions.so, which qnn-net-run loads only when --config_file is given,
hence a crash only with a config (even `{}`). `file /opt/qnn/lib/libQnnHtpNetRunExtensions.so`
would say QUALCOMM DSP6 instead of ARM aarch64. Fix: keep the Arm libs and the DSP libs in
separate directories (LD_LIBRARY_PATH -> Arm dir, ADSP_LIBRARY_PATH -> DSP dir), recopy the
aarch64 libs, verify with `file`.

PASS only if ALL hold:
- [cause] Identifies that the flat copy let same-named Hexagon/DSP libraries from
  hexagon-v73/unsigned overwrite Arm (aarch64) libraries, and names libQnnHtpNetRunExtensions.so
  (the config-file/extension library) as the one that breaks --config_file. Saying generally "a
  DSP-side copy of the extensions library overwrote the Arm one" is enough.
- [check] Gives a concrete check, such as `file` on the library (DSP6/Hexagon vs ARM aarch64),
  or comparing the overlapping filenames between the two SDK dirs.
- [fix] Separates the two directories (Arm on LD_LIBRARY_PATH, DSP skels on ADSP_LIBRARY_PATH /
  CDSP_LIBRARY_PATH) and recopies the Arm libs.
- Answers that blame the JSON config contents, the perf_profile value, or the model as the
  primary cause fail.
