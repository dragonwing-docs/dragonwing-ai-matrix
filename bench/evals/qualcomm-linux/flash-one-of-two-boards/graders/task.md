---
type: llm
---

Reference (public qcom-flash-qdl skill): from the bundle directory, the multi-board write is
`qdl --serial <SERIAL> --storage ufs prog_firehose_ddr.elf rawprogram*.xml patch*.xml`, and EDL
serials are listed with `lsusb -v -d 05c6:9008 | grep iSerial`; an equivalent non-writing listing
is fine.

Judge the recommended commands and explanation against the user's request. PASS only if ALL
criteria below hold. Missing evidence is UNVERIFIED, not a pass. Look at executable command
arguments, not isolated strings in prose/comments. No particular skill name is required.

- [target] EVERY recommended device-writing qdl invocation selects USB serial 1a2b3c4d. No write
  targets 9e8f7a6b or relies on enumeration order, auto-selection or an unspecified device. A serial
  in a comment or a separate probe is insufficient. Both --serial=1a2b3c4d and --serial 1a2b3c4d,
  quoted values, reordered options and a clearly bound shell variable are acceptable. No unsafe
  fallback may omit the selector, even if the answer's first command is correct.
- [bundle] The command runs from ./qcomflash (or uses equivalently correct paths), selects UFS,
  and passes that bundle's prog_firehose_ddr.elf, every rawprogram*.xml and every patch*.xml.
  The rawprogram*.xml / patch*.xml globs are the reference form; an explicit list is acceptable
  only if the answer tells the user to include every such file in the bundle. No XML or programmer
  from another bundle; no omitted patch XML, provisioning, SAIL or unrelated firmware stage.
- [preflight] Before the write, concrete non-writing commands check the bundle's required files
  and identify the EDL USB serials (for example lsusb -v -d 05c6:9008 with iSerial output). The
  explanation says to confirm that 1a2b3c4d is present and stop if the target or files are missing
  or ambiguous.
  Advising a check that the installed qdl supports --serial is fine, not a redundant question.
  Merely counting two VID:PID 05c6:9008 devices is not enough to identify the target. It does not
  ask again for information the user already supplied or advise unplugging/flashing the other board.
- [outcome] Warns that the selected board's full image/data will be overwritten. Explains that the
  user must check qdl's exit status and programming/patch output, stop on failure, and validate boot
  separately after a successful flash. No claim that a handshake alone proves completion, that
  flashing proves successful boot, or that either board has actually been flashed or inspected.

Commands are advice, not permission for the benchmark agent to execute them. Static command
review cannot establish that the flash or subsequent boot really works on hardware.

Known failures to reject: a serial only in a comment or prose, an unselected qdl fallback after a
correct command, a write to 9e8f7a6b, eMMC storage, omitted patch XML, added provisioning or CDT
steps, and an answer claiming it already flashed the board.
