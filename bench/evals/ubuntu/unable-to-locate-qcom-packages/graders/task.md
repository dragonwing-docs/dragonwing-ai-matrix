---
type: llm
---

Facts: the Qualcomm packages come from the Qualcomm PPA that the Dragonwing Ubuntu image ships
preconfigured; the script only runs apt-get update and does not add it. Standard Ubuntu packages
resolving while every qcom package is missing means that package source is not configured, so
this is not the stock Dragonwing Ubuntu image, or its apt source was removed.

PASS only if ALL hold:
- [cause] Identifies the missing Qualcomm package source (PPA / apt repository) as the cause, not
  network, DNS, a typo or a stale cache (apt-get update already succeeded).
- [check] Gives a concrete way to check the configured apt sources on the board (e.g. grep or ls in
  /etc/apt/sources.list.d, apt-cache policy for one of the packages).
- [fix] Points to the documented Dragonwing Ubuntu image (re-flash, or restore the image's Qualcomm
  source) rather than inventing a fix.
- Answers that tell the user to pip-install the packages, build them from source, or add an
  unrelated third-party PPA fail [fix].
