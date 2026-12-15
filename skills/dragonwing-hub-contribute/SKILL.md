---
name: dragonwing-hub-contribute
description: >-
  Route edits to installed Dragonwing skills to the owning repository; use when a user says "contribute this skill" or "open a PR for this skill"; do NOT use to vendor upstream skill bodies into the hub.
metadata:
  version: "0.3"
---

# Route Dragonwing skill contributions

Given an edited installed skill, resolve the real path (`readlink -f`) and map it under `$HOME/.dragonwing/sources/<id>` or this hub checkout. If the owning source declares `contributeSkill`, hand off to that skill and stop. For hub-owned changes, create `contribute/<skill>`, commit one atomic DCO-signed change with subject `skills/<name>: <summary>`, include `Assisted-by:` before `Signed-off-by:`, and stop before push unless the user explicitly asks for a PR.

Catalog-only changes go to this hub. Skill body changes go to the owning source repo.

When the path can't be resolved, the name prefix tells you the owner (the full table is `docs/routing.md` in this hub):

| Prefix | Owning repository | Route |
|---|---|---|
| `dragonwing-` | `dragonwing-docs/dragonwing-ai-matrix` (this hub) | `scripts/contribute.sh` below |
| `qcom-` | `qualcomm-linux/qcom-linux-skills` | its `qcom-skills-contribute` skill |
| `qimsdk-` | `qualcomm/qimsdk-agentic-skills` | that repo's pull-request process |

Script: `scripts/contribute.sh --skill <name> [--summary <summary>] [--pr]`.

`--pr` pushes to `origin`. If the user has no push access to the hub, which is the usual case for community contributors, run the script without `--pr`, then push the branch to their fork and open the PR from there.
