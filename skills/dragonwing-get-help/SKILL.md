---
name: dragonwing-get-help
description: >-
  Tell the user where to get help with Dragonwing skills, boards and SDKs, and turn a problem
  into a bug report or feedback for the right place: the repository that owns the skill, the
  project that owns the failing software (meta-qcom, kernel, qdl, qcom-deb-images, IM SDK, GenieX),
  or Qualcomm Product Security for vulnerabilities; and when no installed skill covers a task,
  point to QRAFT and request the skill from the hub. Use when the user asks "where do I report
  this", "file a bug", "open an issue", "give feedback on this skill", "who do I ask", "where can
  I get help", "is there a forum", "is there a skill for…" or "you don't have a skill for this";
  do NOT use to debug the failure itself (use the skill for that task), or to send a fix the user
  already made (use dragonwing-hub-contribute).
metadata:
  version: "0.2"
---

# Get help, report bugs and send feedback

Work out what the user has, send it to the one place that owns it, and draft the report for them.
Never file, post or email anything without the user's explicit yes.

## 1. What does the user have?

| The user has… | Send it to |
|---|---|
| A question ("how do I…", "what does…") | Section 2: docs first |
| A skill that gave a wrong command, missed a step or fired when it shouldn't have | Section 3: the repo that owns the skill |
| A bug in the software itself (build, image, kernel, flashing tool, SDK) | Section 4: that project's tracker |
| A security vulnerability, or anything with secrets or exploit detail | Section 5: private, never a public issue |
| A task no installed skill covers ("is there a skill for…") | Section 6: QRAFT, then a hub skill request |
| Feedback or a request: a profile, the installer, the docs | A hub issue (Section 3, `dragonwing-` row) |
| A fix they already made to an installed skill | Hand off to `dragonwing-hub-contribute` and stop |

If the user isn't sure whether it is the skill or the software, check: did the skill tell the
agent to do something the docs don't say? Then it is a skill bug. Did a documented command fail?
Then it is a software bug.

## 2. Questions: where to look

1. **Documentation MCP servers** (in the `base` profile). If they are configured, query them
   before answering from memory: `dragonwing-docs` (boards, Ubuntu, Qualcomm Linux, tools),
   `imsdk-docs` (IM SDK multimedia and AI apps), `geniex-docs` (Qualcomm AI Hub GenieX). If they
   are missing, offer `dragonwing-mcp-install --profile base`.
2. **Documentation sites:**
   - Dragonwing docs: https://dragonwingdocs.qualcomm.com (Ubuntu and Qualcomm Linux on the
     board, flashing, QVSCE)
   - IM SDK docs: https://imsdkdocs.qualcomm.com
   - GenieX docs: https://geniex.aihub.qualcomm.com (on-device LLM and VLM inference with Qualcomm
     AI Hub: CLI, Python and Android SDKs, Dragonwing Linux)
   - Qualcomm docs: https://docs.qualcomm.com (includes the
     [QRAFT / Dragonwing IQ MCP skills page](https://docs.qualcomm.com/doc/80-70030-100/topic/mcp-iq-products.html?product=1601111740076074&facet=Develop%20with%20agentic%20AI%20skills%20and%20MCP))
3. **Community forum.** The Qualcomm developer forum,
   https://mysupport.qualcomm.com/supportforums/s/, takes questions about boards, Ubuntu on
   Qualcomm IoT platforms, hardware and the SDKs. It needs a free Qualcomm account. Point the user
   to the topic closest to their question rather than guessing an answer to gated or licensed
   material.
4. **Community chat.** The Qualcomm Developer Network Discord,
   https://discord.com/invite/qualcommdevelopernetwork, is the place for informal questions and
   conversation with other developers. It is not an issue tracker: bugs go to the places in
   Sections 3 and 4, and nothing sensitive goes in chat (Section 5).
5. **Project discussions.** These projects have GitHub Discussions turned on, and are the place
   for open-ended questions about that project:
   - Yocto / meta-qcom: https://github.com/qualcomm-linux/meta-qcom/discussions
   - Qualcomm Linux kernel: https://github.com/qualcomm-linux/kernel/discussions
   - GenieX: https://github.com/qualcomm/GenieX/discussions

   The skill repositories have no Discussions; use their issues for questions about a skill.
6. **Which skill does this?** `dragonwing-hub-install` picks the profile for a goal. If no
   profile has a skill for it, go to Section 6.

## 3. Bugs and feedback about a skill

Find the owner. Resolve the installed skill's real path (`readlink -f <skill dir>`); a path under
`~/.dragonwing/sources/<id>` names the source in `catalog/sources.json`. Otherwise go by the name
prefix (the full table is `docs/routing.md` in the hub):

| Prefix | Owning repository | New issue |
|---|---|---|
| `dragonwing-` | `dragonwing-docs/dragonwing-ai-matrix` (this hub) | https://github.com/dragonwing-docs/dragonwing-ai-matrix/issues/new |
| `qcom-` | `qualcomm-linux/qcom-linux-skills` | https://github.com/qualcomm-linux/qcom-linux-skills/issues/new |
| `qimsdk-` | `qualcomm/qimsdk-agentic-skills` | https://github.com/qualcomm/qimsdk-agentic-skills/issues/new |

Catalog rows, profiles, the installer, MCP registry entries and hub docs always go to the hub,
whichever skill they mention. QRAFT skills (`dragonwing-iq-mcp`) are not in any of these
repositories, so none of them can take a report about one: point the user to the QRAFT page on
docs.qualcomm.com (Section 2).

## 4. Bugs in the software

Report the failure where the software lives, not against the skill that ran it:

| Failing piece | Tracker |
|---|---|
| Yocto layers, `qcom-distro`, kas configs | https://github.com/qualcomm-linux/meta-qcom/issues |
| Debian images (debos recipes) | https://github.com/qualcomm-linux/qcom-deb-images/issues |
| Qualcomm Linux kernel tree | https://github.com/qualcomm-linux/kernel/issues (patches for mainline go to the `linux-arm-msm` list) |
| QDL flashing tool | https://github.com/linux-msm/qdl/issues |
| IM SDK | https://github.com/qualcomm/qimsdk/issues |
| GenieX | https://github.com/qualcomm/GenieX/issues |

For anything else (QAIRT, AI Hub, the Hexagon SDK, QVSCE, board hardware, a docs page or the
docs' `install_ppa_pkgs.sh`), name the product, say the hub knows no public tracker for it, and
point to its documentation page, the Qualcomm developer forum and the Discord (Section 2). Do not
invent a support address, chat server or forum beyond those. If a hub skill used that software
wrongly, that part is a hub issue.

## 5. Security vulnerabilities

Never put a vulnerability, exploit detail or leaked credential in a public issue. Send it
privately to Qualcomm Product Security: email product-security@qualcomm.com, or use
https://www.qualcomm.com/company/product-security/report-a-bug. Include a description, steps to
reproduce, affected versions, potential impact and relevant logs. Only an issue that is already
public (for example one with a released CVE) may go in a GitHub issue.

## 6. A skill the hub doesn't have

Check first: read the profiles in the hub's `catalog/profiles.json` (or ask `dragonwing-hub-install`)
for a skill that covers the task but isn't installed. If one exists, offer to install that profile
and stop.

Otherwise:

1. **QRAFT.** Qualcomm's Dragonwing IQ MCP skills package (`dragonwing-iq-mcp`) covers a much
   wider catalog, including BSP, hardware, connectivity and Windows IoT work. It is a separate
   package with its own installer: send the user to the
   [QRAFT page](https://docs.qualcomm.com/doc/80-70030-100/topic/mcp-iq-products.html?product=1601111740076074&facet=Develop%20with%20agentic%20AI%20skills%20and%20MCP)
   to check whether it has the workflow. Describe it as another option, not a better or worse one,
   and don't claim it has a skill you haven't seen listed.
2. **Ask the hub for it.** Whether or not QRAFT has it, offer to draft a hub issue
   (https://github.com/dragonwing-docs/dragonwing-ai-matrix/issues/new) titled
   `Skill request: <workflow>`, with the task the user was trying to do, the board and OS, the
   commands or docs pages they ended up using, and whether a QRAFT skill covered it. Requests are
   how the hub decides what to add next. Draft and file it as in Section 7.

## 7. Draft the report

Collect, without asking for what you can read yourself:

- **Skill and version:** name and `metadata.version` from its `SKILL.md`; the source commit with
  `git -C "$(dirname "$(readlink -f <skill dir>/SKILL.md)")" rev-parse --short HEAD`.
- **Environment:** agent and model, host OS (`uname -srm`), board and board OS image if one is
  involved.
- **What happened:** the prompt the user gave, what the skill or tool did, what should have
  happened instead, and the shortest log excerpt showing the failure.

Before showing the draft, remove secrets, tokens, private hostnames, internal URLs, IP addresses,
usernames and home-directory paths. End the body with the line `filed by: dragonwing-get-help`
so reports that came through this skill can be found. Then show the user the title and body,
including that line; it is theirs to keep or delete.

File only after the user says yes. If `gh auth status` succeeds, use
`gh issue create -R <owner/repo> --title <title> --body-file <file>`. Otherwise give them the
"New issue" link and the text to paste. Report the issue URL afterwards.
