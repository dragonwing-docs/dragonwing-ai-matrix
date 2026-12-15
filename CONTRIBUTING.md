# Contributing

Contributions are welcome from everyone, whether you are a developer in the community or work at
Qualcomm. Everyone uses the same public pull requests, the same review and the same rules. They
match the other Dragonwing catalogs, so what you learn here also applies to
`qualcomm-linux/qcom-linux-skills`.

Good first contributions: fix a skill that gave you a wrong command, add a benchmark case for a
prompt a skill handled badly, correct a doc, or propose a public skills repository to list. Found a
problem but have no fix? [Open an issue](https://github.com/dragonwing-docs/dragonwing-ai-matrix/issues/new).

## Community contributors

All you need is a GitHub account. Fork the repository, push your branch to the fork and open a pull
request against `main`. `dragonwing-hub-contribute` prepares the commit for you. Without push access
to this repository, run it without `--pr`, then push the branch to your fork.

## Contributors at Qualcomm

- Use the same public flow as everyone else: a pull request here, or in the repository that owns
  the skill.
- If your team maintains skills, list your repository as a source instead of copying skills in. See
  [Skills from another team's repository](#skills-from-another-teams-repository).
- A GitHub rule on this repository rejects commits whose author or committer email ends in
  `@qualcomm.com`. Commit and sign off with your real name and the company email address that
  OSDO requires for Qualcomm open-source contributions (not the `@qualcomm.com` form).
- This repository is public. Keep internal URLs, hostnames, usernames and private repository
  details out of it; `tools/check-public.py` catches the common cases.

## Commit conventions

- Sign off every commit: `git commit -s` (DCO).
- One atomic change per commit.
- Subject: `component: summary` — e.g. `skills/dragonwing-hub-install: clarify profile choice`,
  `catalog: add imsdk profile`.
- Body: why first, wrapped near 72 columns.
- Trailers: `Assisted-by: AGENT_NAME:MODEL_VERSION` (if an agent helped) **before**
  `Signed-off-by:`.
- PRs target `main`.

## Where does my change go?

| Change | Repository to PR against | Driver skill |
|---|---|---|
| Body of an upstream skill (e.g. `qcom-*`) | The owning repo from `catalog/sources.json` | That source's `contributeSkill` (e.g. `qcom-skills-contribute`) |
| Body of a hub-owned skill (`dragonwing-*`) | `dragonwing-docs/dragonwing-ai-matrix` | `dragonwing-hub-contribute` |
| Catalog row, profile, installer, tool, docs | `dragonwing-docs/dragonwing-ai-matrix` | `dragonwing-hub-contribute` |
| Listing another public skills repository | `dragonwing-docs/dragonwing-ai-matrix` | Hub PR: a `sources.json` entry plus catalog rows |

`dragonwing-hub-contribute` resolves an installed skill through its symlink, maps it back to the
owning source, and hands off rather than committing in the wrong repo. Never copy skill files into
the hub. It links to the skill's repository, which keeps review of the skill there.

## Adding a skill to the catalog

1. Add the row to `catalog/catalog.json`: `name`, `displayName`, `source`, `path`, `docPath`,
   `description`, `category`, `tags`, `profiles`, `compatibility`, `version`.
2. Set `compatibility.hostOs` honestly — it decides whether the skill installs at all. Add
   `targetOs`/`devkits` when the procedure is board-specific.
3. Put it in at least one profile (`QDH051` fails otherwise).
4. Hub-owned skills must be named `dragonwing-*` and carry frontmatter of exactly `name`,
   `description`, optional `metadata` (quoted `version`) and optional `allowed-tools`.
5. Regenerate and check:

```bash
python3 tools/gen-readme.py && python3 tools/check-catalog.py
```

Note the deliberate split: a skill's **frontmatter** `description` is trigger text aimed at an agent
("use when… do NOT use for…"), while the **catalog** `description` is the one-line summary rendered in
the README tables.

### Skills from another team's repository

You don't maintain those rows by hand. `tools/sync-upstream.py` runs daily and opens a
`catalog: sync upstream skills` PR that copies the owning repository's description, version, paths
and compatibility from its `skills.json` (or `SKILL.md` frontmatter when there is no manifest). The
hub only decides `profiles`, `tags`, `audience` and `category`. A new upstream skill arrives with no
profile and fails `QDH051` until you add it to `catalog/profiles.json` and to the row's `profiles`.
A skill removed upstream is marked `removed-upstream` and fails `QDH056` until its row is deleted.

Upstream teams: publishing a `skills.json` (the format `qcom-linux-skills` uses) is the best way to
control how your skills appear here.

## Adding or changing a profile

Profiles are the front door of this repo, so their metadata is mandatory and validated:

| Field | Meaning |
|---|---|
| `displayName` | Human name shown in tables |
| `summary` | Two or three sentences: who it is for and what it gets them |
| `level` | `beginner`, `intermediate`, `expert`, `any` |
| `targets` | `ubuntu-24.04-iot`, `qualcomm-linux`, `host-only` |
| `hostSupport` | All three of `linux`, `macos`, `windows` → `primary`, `supported`, `limited`, `wsl2`, `unsupported` |
| `goals` | Concrete "I want to…" phrases; each becomes a row in the README goal router |
| `notFor` | The honest boundary, pointing at the profile that does fit |
| `include` | Inherited profiles (no cycles); every profile includes `base` (`QDH058`). `all` is reserved for installing every profile (`QDH059`) |
| `skills` / `mcpServers` | What this profile adds on top of what it inherits |

Express overlap between teams as shared membership, not copy-paste: a narrower audience gets its own
profile that includes the same skills (`board-bringup` is the worked example). There is no `exclude`.

## Generated files

`README.md`, `docs/profiles.md`, `docs/routing.md`, `.claude-plugin/marketplace.json` and `STATUS.md`
are generated. Edit the catalog or the generator, never the output — CI compares a fresh render
(`QDH020`, `QDH030`, `QDH031`).

## Workflows that QRAFT also covers

A hub skill may cover a workflow that QRAFT (`dragonwing-iq-mcp`) also ships. Make it one
consolidated skill rather than several small ones, and add bench cases for it (`bench/evals/`)
so the review can see it work. Describe QRAFT factually.
See [`docs/qraft.md`](docs/qraft.md).

## Local checks before you push

```bash
python3 tools/check-catalog.py       # catalog, frontmatter, scripts, profiles, generated sync
python3 tools/gen-readme.py --check  # no drift in generated files
python3 tools/check-public.py        # no private addresses, paths, repos or release placeholders
python3 tools/sync-upstream.py --check  # upstream-owned rows match the owning repos (needs network)
bash -n install.sh                   # or shellcheck install.sh, which CI runs
python3 -m compileall tools skills tests
python3 -m unittest discover -s tests -p 'test_*.py'
tests/check-public.sh
tests/install-update.sh
tests/contribute-routing.sh
```

If you change what a skill triggers on or what it answers, benchmark it before and after. This
calls your configured model backend:

```bash
python3 tools/bench.py context                    # always-loaded token cost per profile
python3 tools/bench.py run <suite> --runs 1       # with vs without the skills
python3 tools/bench.py report
```

See [`docs/benchmarking.md`](docs/benchmarking.md).

## Enable the publish guard

Run this once in each clone:

```bash
git config core.hooksPath hooks
```

The pre-push hook runs `tools/check-publish.py`. It refuses to push maintainer-only content
(anything under `internal/`) to a remote that is not access-restricted. While `internal/` is
absent, the hook has nothing to protect and passes. Bypass it only for a reviewed, deliberate
publication with `git push --no-verify`.
