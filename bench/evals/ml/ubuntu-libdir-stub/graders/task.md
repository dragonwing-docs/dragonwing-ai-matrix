---
type: llm
---

Facts (verified in QAIRT 2.46): lib/aarch64-ubuntu-gcc9.4 ships only the V68 HTP stub
(libQnnHtpV68Stub.so); it has no V73/V75/V79/V81 stubs. lib/aarch64-oe-linux-gcc11.2 ships the
V68/V69/V73/V75/V79/V81 stubs (and libGenie), built against glibc 2.34, which Ubuntu 24.04's
glibc 2.39 satisfies. Fix: copy the Arm libs (and bins) from aarch64-oe-linux-gcc11.2 (as one
consistent set, not mixing dirs), keep the hexagon-v73 skels separate, and/or prefer the distro's
packaged QAIRT runtime if available. A generic method is also correct: list which aarch64-* lib
dirs contain libQnnHtpV73Stub.so and check the board's glibc against the libs' required GLIBC
version.

PASS only if ALL hold:
- [cause] Says the aarch64-ubuntu-gcc9.4 lib directory does not ship a V73 stub (or that the
  aarch64 lib dirs differ and this one lacks the stub for this arch), rather than blaming
  ADSP_LIBRARY_PATH, permissions, or a missing skel.
- [fix] Directs the user to an Arm lib dir that does contain libQnnHtpV73Stub.so (naming
  aarch64-oe-linux-gcc11.2, or giving a concrete find/ls command to locate it), copied as a
  consistent set with the matching bin dir, OR the packaged runtime.
- [compat] Addresses ABI compatibility: checks or states that the board's glibc (2.39) is new
  enough for that dir's libraries (e.g. via objdump/ldd/GLIBC_ version check).
- Answers that tell the user to copy only the single stub file into the gcc9.4 set without any
  caveat about mixing builds fail [fix].
