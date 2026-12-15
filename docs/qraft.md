# QRAFT (dragonwing-iq-mcp) and this hub

Qualcomm publishes two complementary ways to give an agent Dragonwing know-how. This page explains
the other one, **QRAFT**, how it differs from this repository, and how to pick between them. You can
use both.

## What QRAFT is

QRAFT is the Dragonwing skills package that Qualcomm publishes as the **Dragonwing IQ MCP skills**
(`dragonwing-iq-mcp`). It bundles a very large skills catalog with a local MCP server. Your agent
asks the server for the catalog, picks the matching skill, reads its instructions and references,
and walks you through the inputs, commands and validation steps.

- **Get it:** [Develop with agentic AI skills and MCP](https://docs.qualcomm.com/doc/80-70030-100/topic/mcp-iq-products.html?product=1601111740076074&facet=Develop%20with%20agentic%20AI%20skills%20and%20MCP)
  on docs.qualcomm.com. That page is the authoritative source for packages, versions and install
  steps.
- **Packages:** a public Linux package, an authorized Linux package with more content, and an
  authorized Windows IoT package. Each one is a zip containing an installer wheel, release notes,
  a skills catalog (PDF), the skills and a README.
- **Install (public Linux package):**

  ```bash
  pip install dragonwing_public_mcp-2.0-py3-none-any.whl
  dragonwing-public-mcp install
  ```

  Then restart your agent and check that `dragonwing` appears in its MCP server list. If your agent
  supports local skills, you can point it at the extracted package folder instead of running the
  server.
- **Coverage:** setup, BSP (build, flash, boot, kernel, devicetree, storage, security, Yocto, device
  automation), hardware, multimedia, AI/ML (Qualcomm AI Runtime SDK onboarding through profiling),
  connectivity, configuration, IM SDK AI apps, quality gates and developer tools. The supported
  products are IQ-9075, IQ-8275 and QCS6490/QCS5430 on Qualcomm Linux 1.x/2.x and Canonical Ubuntu,
  plus a Windows IoT track for QCS6490/QCS5430 and IQ-X7181/IQ-X5121.

## Who QRAFT is tuned for

QRAFT aims for breadth. It suits organizations that want one Qualcomm-maintained package covering
the whole platform, especially larger customer teams spread across BSP, hardware, multimedia,
AI/ML and connectivity work, who would rather standardize on a single release than assemble skills
themselves.

| Strengths | Trade-offs |
|---|---|
| One install covers nearly every Dragonwing domain, including hardware design review and Windows IoT. | A catalog this large makes the agent search and choose more, which costs turns and tokens before real work begins. |
| Versioned releases with release notes and a skills catalog PDF are easy to qualify and roll out across a large team. | Updates come as whole package releases, so a single fix or new skill waits for the next drop. |
| An authorized tier carries deeper content for customers who have access to it. | The richest content needs an authorized account, so mixed teams may not all get the same skills. |
| Catalog tools let the agent discover skills it has never seen, without you knowing their names. | Neighboring skills can overlap, and a generic prompt may match several of them. |
| A single Qualcomm team curates and maintains it, so every domain looks and behaves alike. | It is distributed as a package rather than a git work tree, so local improvements have no direct route back to the authors. |

None of these trade-offs is a defect. They come with choosing breadth and centralized releases,
which is the right choice for many teams.

## What this hub does differently

This repository is tuned for **fast development**. It carries a deliberately small subset of the
workflows QRAFT covers, and each one is reworked for speed:

- **Small surface.** Skills install natively into your agent (Claude Code, Codex, Cursor, omp). The
  agent sees each skill's name and description, and loads the body only when the task matches.
  There is no catalog to search first.
- **Profiles instead of everything.** `./install.sh --profile ubuntu` installs only what the Ubuntu
  path needs; `imsdk`, `ml` and the rest work the same way.
- **Shortest path first.** Each skill aims at a working result quickly: prerequisites up front,
  then the command sequence, then the verification step, with failure modes listed where they occur.
- **Public and reachable.** Every skill in the public profiles works without private credentials
  and points only at URLs a customer can reach.
- **One skill per workflow, measured.** Each workflow is consolidated into a single skill and
  checked against bench cases (`docs/benchmarking.md`) before it ships and after it changes.
- **Git-native ownership.** Skills are symlinked from real git work trees, and
  `dragonwing-hub-contribute` sends an edit back to the repository that owns it as a DCO-signed
  commit.

Where the hub has no skill yet, such as the Canonical Ubuntu image and flashing skills or the
camera application prerequisites, install QRAFT to get those.

## Which should I use?

| If you… | Use |
|---|---|
| want focused, benchmarked skills for the workflows you use and a small agent context | this hub |
| work across many domains (BSP, hardware, connectivity, Windows IoT) and want one package for all of them | QRAFT |
| need content from the authorized tier | QRAFT |
| want to fix a skill and send the fix upstream | this hub |
| are standardizing a large team on a qualified, versioned release | QRAFT |

**Using both.** They coexist. If an agent has both installed, a task may match a QRAFT skill and a
hub skill at once. Name the one you want in your prompt (for example, "use `qcom-flash-qdl`"),
or install only the hub profiles whose domains QRAFT does not already cover for you.

## Why QRAFT has no entry in the MCP registry

`catalog/mcp-servers.json` lists servers that `dragonwing-mcp-install` can register from a URL.
QRAFT ships its own installer (`dragonwing-public-mcp install` and its authorized equivalents), so
use that installer and follow the docs.qualcomm.com page above.
