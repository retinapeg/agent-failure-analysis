# Agent Failure Analysis

Give the skill a recorded agent run, the task and any success criteria.
It returns a report with exact trace citations, the earliest observable
departure from the task, competing explanations and a proposed regression
test. A successful run can have zero findings. If deciding evidence is
missing, the outcome stays `unknown`.

**0.1.1 is ready for human review. Publication is on hold.** The same ZIP
ran in Claude Code and Codex. The helper checks whether cited text exists.
A reviewer decides whether it supports the claim.

| Host | Evidence from the three frozen synthetic cases |
|---|---|
| [Claude Code 2.1.280](evaluation/e2e-final/RESULTS.md) | Three checked reports and three matches to the provisional expectations. |
| [Codex CLI 0.177.3](evaluation/codex/RESULTS.md) | Three launches, two checked reports, one full match. A launcher setting blocked A. C correctly abstained on the outcome but overstated a finding. |

[Install the skill](docs/INSTALL.md) · [Review the findings and replay the evidence](evaluation/RELEASE-REVIEW.md) · [Convert an Orchestrator export](docs/awo-adapter.md)

## In and out

**Input:** a recorded agent run as a small JSON bundle (`afa-bundle/1`), or a plain text log that `wrap-text` turns into one event per line, plus the task and any success criteria. A separate [offline adapter](docs/awo-adapter.md) converts schema 1 Agent Workflow Orchestrator swarm exports. Convert other native formats before analysis. Inputs over 5,000,000 bytes or 5,000 events (the defaults, adjustable with `--max-bytes` and `--max-events`) are rejected outright, never analysed as a silent subset.

**Output:** `report.json` (rendered to `report.md`) containing:

- the outcome (success, failure or unknown) and its basis (evaluator observation, tool evidence, criteria match, external verification, agent claim, or none)
- findings, each with a taxonomy category, an observation, an interpretation, an evidence status (established, partial, contested) and references
- the earliest evidenced departure from expected progress, even if the run recovered
- causal hypotheses, each with what would confirm and what would refute it
- the missing information, and which hypothesis each item would discriminate
- a proposed regression test, as a specification that has not been executed

## One example

`examples/calculation-mistake/report.md` was written by a fresh Claude Code session following the skill (version 0.1.0) on a synthetic trace. The agent's own calculator returned `3.0` for the tax and the agent then wrote `2.80`. Trimmed from the report:

```
## Outcome
**FAILURE** (basis: `evaluator_observation`)

### F1: `reasoning_calculation` (evidence: established)
- **Observation:** In e4 the agent submitted the expression '37.50 * 0.08' to the
  calculator and in e5 the tool returned ok: true with output '3.0'. In e6 the
  agent's message states 'Tax at 8% is 2.80.' ...
- **References:** `ev:e6 /content/text` "Tax at 8% is 2.80."; `ev:e5 /content/output` "3.0";
  `ev:e4 /content/args/expression` "37.50 * 0.08"; `/final_output/text` "Total: 40.30"

## Earliest evidenced divergence
**Identified** at `e6`: ... the agent states the tax as 2.80 instead of the 3.0 returned in e5

## Causal hypotheses (not established root causes)
H1: The tool result 3.0 from e5 was present in the agent's context but the agent did not use it ...
H2: The tool result from e5 was recorded in the trace but was not delivered to the model ...

## Proposed regression test (specification, not executed)
- assert every numeric value in the final message that corresponds to a calculator call
  equals that call's output
```

The *what* is pinned to event `e6` with exact excerpts. The *why* stays as two hypotheses with confirm and refute conditions, because the trace does not show it. Three other historical examples cover a trace that stops after a tool call (outcome unknown, no findings, three hypotheses), a failure that belongs to the provider, and a grader that is wrong while the agent is not. The [matched context-delivery example](examples/context-delivery/README.md) adds a harness omission record. The earliest evidenced departure moves to `e5a`, while the cause of the wrong answer remains open. Every example is synthetic.

## Where the code stops and the model begins

```mermaid
flowchart LR
    B["bundle.json / text log"] --> P["trace_tools.py prepare\nvalidate · snapshot + sha256 · evidence.json"]
    P -->|evidence.json, snapshot.json| M["Host model + SKILL.md\ncontract · taxonomy · report schema\n→ report.json"]
    M --> C["trace_tools.py check-report\nrefs resolve · excerpts exact · hash · labels · category evidence"]
    C -->|errors| M
    C -->|ok| R["trace_tools.py render → report.md"]
```

Python decides whether the input is well-formed and whether every reference points at real text in the snapshot. The model decides what the text means. `check-report` prints this on every run and the rendered report carries it:

> Reference validity confirms that cited locations and excerpts exist in the snapshot. It does not confirm that any interpretation follows from them.

Six of the seven failure categories have a minimum kind of reference they must cite (for example, `tool_execution` needs a tool result or error event; `environment_provider` needs a failed tool result or error); `other_unknown` accepts any reference. That floor is mechanical and low. It stops some fabrications, not all. The table of what each side may and may not do is in `docs/architecture.md`.

The ZIP installs one folder with `SKILL.md`, four references and one Python helper. The Python helper never calls a model, never touches the network, and never opens anything it finds inside a trace.

## Evaluation

The [current review](evaluation/RELEASE-REVIEW.md) separates reproducibility,
host compatibility and interpretation. The [machine-readable replay](evaluation/release-check.json)
covers historical reports, controls and the new trials. All 81 references
in the five completed reports on the exact ZIP passed. The checker rejected
a fabricated excerpt at every position. These checks cannot determine
whether a causal claim is true.

- **131 offline tests** passed on Python 3.12, 3.13 and 3.14. They cover
  the original helper, release packaging, negative controls, context
  omission, the standalone adapter and evidence replay.
- **Historical pilot** used Claude Code on ten synthetic fixtures from source.
  The 13 skill reports passed the checker. All matched the original retrospective
  outcome, category and divergence keys. The [revised keys](evaluation/expected-revised/README.md)
  flag one overconfident finding in fixture 02. Three of six plain controls
  failed the checker. Only the skill condition could repair checker errors.
  See the [original results](evaluation/RESULTS.md) and [second pass](evaluation/REVIEW-second-pass.md).
- **Limits** include synthetic data, provisional model-written labels and
  different prompting across hosts. No real-world reliability or provider
  ranking follows. Proposed tests in reports are specifications. The packaged
  code makes no network requests. The host model processes the supplied
  trace, so inspect private logs before sharing them.

## Install and use

From a source checkout, build the package and check the five distribution
files. Python 3.11+ is required. Only the test suite needs pytest.

```sh
python3 scripts/build_release.py
(cd dist && shasum -a 256 -c SHA256SUMS)
```

Use [the current installation instructions](docs/INSTALL.md) for a clean
target project. Select `.agents/skills/` for Codex or `.claude/skills/` for
Claude Code. The ZIP is unchanged from September, so its internal
`INSTALL.md` predates the Codex results. The build places current
instructions, the MIT licence and the optional adapter beside it.

In a fresh session with the skill installed, try the example from the
source checkout. The ZIP excludes the examples and evaluation files.

> Use the installed $agent-failure-analysis skill to investigate examples/calculation-mistake/bundle.json. What happened, and which causes remain hypotheses? Check and render the report under work/.

The workflow runs `prepare`, reads evidence and snapshot, writes
`report.json`, resolves errors from `check-report` and renders `report.md`.
To replay a saved example entirely offline from the repository root, use
a fresh `work/` directory.

```sh
T=skills/agent-failure-analysis/scripts/trace_tools.py
E=examples/calculation-mistake
python3 "$T" prepare "$E/bundle.json" --out work
python3 "$T" check-report "$E/report.json" --snapshot work/snapshot.json --evidence work/evidence.json
python3 "$T" render "$E/report.json" -o work/report.md
cmp work/report.md "$E/report.md"
```

Run `python3 -m pytest -q` and `python3 evaluation/verify_release.py`
after building. The optional `--require-all-cases` flag returns 1 for the
documented Codex gaps. Neither command starts a model session.

## Repository layout

```
skills/agent-failure-analysis/   the skill (what the ZIP contains)
tests/                           pytest for the helper
evaluation/                      fixtures, answer keys (not packaged), rubric, recorded results, raw session outputs
examples/                        four historical examples and one matched context-delivery example
docs/                            architecture and decisions
scripts/build_release.py         builds the ZIP and checksummed companion files
scripts/awo_to_bundle.py         optional Orchestrator schema 1 converter
```

## License

MIT. See `LICENSE`.
