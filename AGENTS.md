# dragonwing-ai-matrix agent map

## What this repo is

A catalog-driven hub that federates Qualcomm Dragonwing agent skills and MCP servers from several
team-owned repositories. It carries metadata plus its own first-party skills; upstream skills are
fetched at install time, never vendored.

## Source of truth

`catalog/` is authoritative:

| File | Contents |
|---|---|
| `catalog/sources.json` | One entry per upstream repository (id, host, repo, visibility, contribute skill) |
| `catalog/catalog.json` | One entry per advertised skill, hub-owned or upstream |
| `catalog/mcp-servers.json` | MCP registry (QRAFT / `dragonwing-iq-mcp` has its own installer, so it has no entry) |
| `catalog/profiles.json` | Goal-oriented bundles: level, board targets, host support, goals, contents |
| `catalog/schema/*.json` | JSON Schema for each of the above |

## Generated — never hand-edit

`README.md`, `docs/profiles.md`, `docs/routing.md`, `.claude-plugin/marketplace.json` come from
`tools/gen-readme.py`. `STATUS.md` comes from `tools/pr-status.py`. Editing them by hand fails CI
(`QDH020`, `QDH030`, `QDH031`).

After changing anything in `catalog/`:

```bash
python3 tools/gen-readme.py && python3 tools/check-catalog.py
```

## Upstream sync

`tools/sync-upstream.py` (daily, `.github/workflows/upstream-sync.yml`) reads each public source's
`catalogFile` (falling back to `SKILL.md` frontmatter) and opens one `bot/upstream-sync` PR.

| Fields | Owner | Sync |
|---|---|---|
| `displayName`, `path`, `docPath`, `description`, `compatibility`, `version`, `triggers` | owning repo | overwritten |
| `profiles`, `tags`, `audience`, `category` | hub | never touched (seeded once for new rows) |

New upstream skills land with `profiles: []` (`QDH051`); skills gone upstream get
`status: removed-upstream` (`QDH056`). Both block the PR until a person resolves them. Fix upstream
metadata problems in the owning repo, not by hand-editing upstream-owned fields here: the next sync
would revert them.

## Benchmarks

`tools/bench.py` packs a suite's skills and the cases in `bench/evals/<suite>/` into a throwaway
plugin and runs `claude plugin eval` on it (see [`docs/benchmarking.md`](docs/benchmarking.md)).
LLM runs are local only, so never add them to CI. Always keep `--no-publish`. When you change a
skill's trigger text, re-run its suite with `--runs 1`. `tests/test_bench.py` lints every case.

## Rules that the checker enforces

- Hub-owned skill names match `^dragonwing-[a-z0-9]+(-[a-z0-9]+)*$`. `qcom-*` names belong to
  `qualcomm-linux/qcom-linux-skills`; never create one here.
- Every folder under `skills/` has a hub row in `catalog/catalog.json` whose `path` is
  `skills/<name>` (`QDH007`). A folder without a row is never installed or linted.
- Skill frontmatter is `name`, then `description`, plus optional `metadata` (quoted `version`) and
  `allowed-tools`. Nothing else.
- Scripts are executable; `.sh` carries a shebang, `set -euo pipefail` and the SPDX header; `.py`
  carries the SPDX header.
- Every profile declares `displayName`, `summary`, `level`, `targets`, `hostSupport` (all three
  hosts) and `goals` — the landing page is generated from those fields.
- Every non-placeholder catalog skill is reachable from at least one profile.
- Every profile includes the `base` baseline (`QDH058`); `all` is not a profile ID, it means every
  profile on the install command line (`QDH059`).
- A skill or MCP server row's `profiles` matches its membership in `catalog/profiles.json` (`QDH057`).

## Two axes, do not conflate them

`compatibility.hostOs` is the user's machine and gates installation. `targetOs`/`devkits` describe
the board and never filter installs. See `docs/compatibility.md`.

## QRAFT and this hub

QRAFT (`dragonwing-iq-mcp`) is Qualcomm's large, centrally released skills package. This hub
consolidates each workflow into one skill and measures it with the bench harness
(`docs/benchmarking.md`) before it ships. A hub skill may cover ground QRAFT also covers when that
holds up on the bench; where the hub has no skill yet, point users to QRAFT. Describe QRAFT
neutrally: it is a different trade-off, not a deprecated product, and public text never ranks the
two. See `docs/qraft.md`.

## Maintainer procedure

Public user-facing docs live in the root and `docs/`. Maintainer-only procedure must stay outside
this public repository; `internal/` is ignored so local/private notes do not get committed. Do not
add confidential procedure, internal URLs, lab hostnames, usernames or private repo details to the
public surface.

## Contribution routing

Skill body changes go to the repository that owns the skill (`docs/routing.md` maps this). Catalog
rows, profiles, installer and tools belong to this hub. `dragonwing-hub-contribute` performs the
mapping and hands off to the owning repository's contribution skill.
