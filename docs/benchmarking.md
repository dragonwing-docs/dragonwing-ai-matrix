# Benchmarking skills and profiles

`tools/bench.py` measures how much the hub's skills help an agent and what they cost it. It runs
locally against whatever model backend your `claude` CLI is configured for, whether that's the
default Anthropic API or a gateway set through `ANTHROPIC_BASE_URL`. Nothing about the backend is
stored in this repository.

| Measure | Question it answers | Command |
|---|---|---|
| Context cost | How many tokens does installing a profile add before the agent does anything? | `bench.py context` |
| Routing | Does the right skill fire for a prompt, and do the wrong ones stay quiet? | `bench.py run` |
| Task success | Is the answer or generated code correct (right commands, right order, asks before touching a board)? | `bench.py run` |
| Uplift | How much better is the agent *with* the skills than the same model *without* them? | `bench.py run` (every case runs both arms) |
| Comparison | How do the same cases score with another skills package, e.g. [QRAFT](qraft.md)? | `bench.py run --skills-dir DIR --label other` |

## Task rubrics

Most cases check routing and a few keywords. Cases with a `graders/task.md` (currently
`imsdk/python-camera-classify` and `qualcomm-linux/flash-one-of-two-boards`) also have an
all-or-nothing `llm` rubric that judges whether the answer actually does the task, plus a few
regex graders as cheap necessary checks. The case score averages its graders, so count a run as
correct only when `task` and every regex grader pass.

[`bench/scenarios/face-detect-rtsp`](../bench/scenarios/face-detect-rtsp/README.md) is a manual
end-to-end run on a real IQ-9075. It lives outside `bench/evals`, so `bench.py` and CI never run
it.

## Context cost (no LLM, free)

```bash
python3 tools/bench.py context                 # every profile, on this host
python3 tools/bench.py context --profile imsdk --host-os windows --json
python3 tools/bench.py context --max-listing-tokens 4000   # exit 1 if a profile gets heavier
```

*Always loaded* is the name and description of every installed skill, which the agent reads on
every turn. *Body* loads when a skill fires, and *references* load only when the body asks for
them. Tokens are estimated at four characters each. That's good enough to compare profiles and spot
a bloated description, but it isn't a billing figure.

## Eval suites

`run` is built on `claude plugin eval`. Each suite in [`bench/suites.json`](../bench/suites.json)
names one or more profiles. Its cases live in `bench/evals/<suite>/<case>/`:

```text
bench/evals/debian/flash-over-edl/
  prompt.md            # frontmatter (max_turns, allowed_tools, runs, ...) + the user prompt
  graders/fired.md     # tool_used: the expected skill was invoked (reported, not scored)
  graders/qdl.md       # regex / llm / tool_used / file_exists graders, all scored
```

`bench.py build` resolves the suite's profiles the same way the installer does, copies the skills
and cases into a throwaway plugin under `.dragonwing-cache/bench/plugins/`, and records the hub and
skill revisions in `bench-manifest.json`. `bench.py run` builds the plugin and then evaluates it:

```bash
python3 tools/bench.py run debian --runs 1                  # quick check, one run per case
python3 tools/bench.py run --all --judge-model sonnet       # full sweep, 3 runs per case
python3 tools/bench.py run qualcomm-linux --case 'yocto-*'  # a subset
python3 tools/bench.py report --out bench-report.md         # latest result per suite and label
```

Results go to `.dragonwing-cache/bench/results/` (git-ignored). Each result is the
`claude plugin eval` JSON plus its manifest and a local `report.html`. `bench.py` always passes
`--no-publish`, so reports never leave your machine. Pass `--keep-temp` to keep each run's scaffold
and `trace.jsonl`, which you need to read the agent's actual answers when a grader fails.

| Suite | What it covers |
|---|---|
| `base` | Picking and installing a profile, MCP servers, contributing upstream, off-topic prompts |
| `ubuntu` | Setting up a freshly flashed Ubuntu board from the live docs script (allows WebFetch), Server vs Desktop, missing Qualcomm packages, production images, device tree overlays and BSP updates, and flashing, laptop and Yocto prompts that must stay quiet |
| `qualcomm-linux` | Prebuilts, Yocto/kas and kernel builds, QDL flash, boot validation, LAVA, PR checks |
| `debian` | qcom-deb-images builds, QDL / SD card / QEMU boot |
| `imsdk` | GStreamer, Python and C++ QIM SDK apps (writes files), deploy |
| `ml` | Model export, quantization and compilation for the Hexagon NPU (LLM fit gate, QAIRT failure modes, on-device benchmarking) |
| `everything` | All board-side profiles installed together, to catch skills stealing each other's prompts |

Negative cases ("a qcomflash question in the Debian suite") check that skills stay quiet and point
elsewhere. Their `tool_used` graders use `min: 0, max: 0, arm: both`.

### Safety

Cases allow `Skill`, `Read`, `Glob` and `Grep`. A suite may grant more through `allowTools` in
`suites.json`, and a case may list `Write` or `WebFetch` only when its suite grants it
(`tests/test_bench.py` checks this). Code-generation suites grant `Write`; writes stay inside the
eval's temporary directory. Suites whose skills read the live docs grant the read-only `WebFetch`.
Those cases need the network and depend on the live docs site, so their results can change when the
docs do. No case allows `Bash`, and no case touches a board. `--trust-plugin` skips the first-run
trust prompt for these generated plugins.

### Cost

A full sweep is about 30 cases × 3 runs × 2 arms (with and without), plus judge calls for the
`llm` graders. Start with `--runs 1`, cap spending with `--max-cost-usd`, and narrow with `--case`.
The default judge is a small model. Use `--judge-model sonnet` when the llm-graded scores matter.

## Comparing with another skills package

Point `--skills-dir` at a folder of `*/SKILL.md` files. The suite's cases then run against those
skills instead of the profile's:

```bash
python3 tools/bench.py run imsdk --skills-dir ~/qraft/skills --label qraft
python3 tools/bench.py report          # shows hub and qraft rows side by side
```

The cases were written for the hub's skills. Some `fired` graders name hub skills, so for another
package read *With* and *Δ*, not *Fired*.

## Adding a case

1. Create `bench/evals/<suite>/<case>/prompt.md` and one file per grader under `graders/`.
2. Patterns are JavaScript regular expressions. Use `flags: 'i'` instead of an inline `(?i)`. Match
   skill names in `tool_used` with `input_match: '[:"](skill-name)"'`, because the pattern runs
   against the JSON-encoded tool input.
   File graders (`target: {source: file, path: app.py}`) read a path relative to the run's working
   directory. Skills often write into a project subfolder, so the prompt has to say where to save.
   Match what any correct answer contains, not one spelling of it: a `$JOB` variable instead of the
   job ID, or `using namespace qti;` instead of `qti::Pipeline`.
3. `python3 -m unittest tests.test_bench` lints every case, so a broken grader fails there instead
   of in a paid run.
4. Check the case itself with `python3 tools/bench.py run <suite> --case <case> --runs 1 --keep-temp`.
