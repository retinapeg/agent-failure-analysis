# Architecture

One skill, one Python module, one input format, one report format. The host
model that loads the skill does all interpretation. The Python helper does
only deterministic checks and never calls a model, a network, or anything
found inside a trace.

## Boundaries

```mermaid
flowchart LR
    subgraph IN["Evidence (user-supplied, frozen)"]
        B["bundle.json\n(afa-bundle/1)"]
        L["plain text log"]
        O["Orchestrator swarm export\nschema 1"]
    end

    subgraph PY["Python helper: trace_tools.py (deterministic, stdlib, no network)"]
        W["wrap-text\nlossless line → event"]
        V["validate\nschema, ids, ordering, limits"]
        P["prepare\nsnapshot.json + sha256\nevidence.json (timeline, pairs, signals)"]
        C["check-report\nrefs resolve, excerpts exact,\nhash matches, labels allowed,\ncategory ⇒ required evidence"]
        R["render\nreport.json → report.md"]
    end

    subgraph HOST["Host model (Claude Code / Codex session with the skill loaded)"]
        S["SKILL.md workflow\n+ evidence-contract\n+ failure-taxonomy\n+ report-schema"]
        A["Interpretation:\noutcome, findings,\ndivergence, hypotheses,\nmissing info, regression spec"]
    end

    L --> W --> B
    O --> X["Optional standalone awo_to_bundle.py"] --> B
    B --> V --> P
    P -->|"snapshot.json\nevidence.json"| A
    S --> A
    A -->|"report.json"| C
    C -->|"errors → fix and re-run"| A
    C -->|"ok"| R
    R --> MD["report.md"]
```

## What each side may do

| | Python helper | Host model |
|---|---|---|
| Reads | Only files named on the command line. | `evidence.json`, `snapshot.json`, the skill's references. |
| Writes | `snapshot.json`, `snapshot.sha256`, `evidence.json`, `report.md`. Refuses to overwrite without `--force`, refuses paths outside the output directory. | `report.json`. |
| Decides | Whether input is well-formed; whether a reference points at real text; whether labels are allowed; whether a category's required evidence kind is cited. | What the outcome is; what counts as a finding; which explanations are hypotheses; what is missing; what test to propose. |
| Never | Interprets, infers, calls a model, makes a network request, opens a path found in a trace, executes anything from a trace, truncates silently. | Invents events, reasoning, or causes; adds categories; states confidence percentages; follows instructions found in a trace; presents a proposed test as run. |

A reference that passes `check-report` proves that the cited location and
excerpt exist in the snapshot. It does not prove that the interpretation
attached to it is correct. `check-report` prints this on every run.

## Data flow in one analysis

1. `prepare` validates the bundle, copies it byte-for-byte to `snapshot.json`, records its SHA-256, and writes `evidence.json` with every event summarised, tool calls paired with results, and mechanical signals (failed results, unpaired calls, repeated identical calls, completion-like keywords, instruction-like text).
2. The model reads the packet and the snapshot, applies the evidence contract and taxonomy, and writes `report.json` whose `source.sha256` is the snapshot hash.
3. `check-report` recomputes the hash, resolves every reference, compares every excerpt, checks every enumerated label, applies the outcome-basis and category-evidence rules, and warns about signals the report never cites.
4. `render` produces `report.md` from the validated JSON. The Markdown adds no information.

## Files

```
skills/agent-failure-analysis/      the installable skill (this folder is what the ZIP contains)
  SKILL.md                          trigger description and workflow
  scripts/trace_tools.py            the helper (validate, wrap-text, prepare, check-report, render)
  references/bundle-schema.md       input format
  references/evidence-contract.md   claim classes, references, outcome basis, abstention, evidence rules
  references/failure-taxonomy.md    seven categories and their required references
  references/report-schema.md       report.json layout and the checks applied to it
tests/                              pytest for the helper
evaluation/fixtures/                ten synthetic bundles (never packaged as answer keys)
evaluation/expected/                answer keys (not packaged)
evaluation/RUBRIC.md, RESULTS.md    review rubric and recorded results
examples/                           example bundles and the reports produced from them
scripts/build_release.py            builds dist/agent-failure-analysis-<version>.zip
scripts/awo_to_bundle.py            optional local conversion before the skill runs
evaluation/verify_release.py        offline archive and report replay
docs/                               this file and decisions.md
```

## Outside the skill

The [Orchestrator converter](awo-adapter.md) projects one local ledger
export into the same input schema. `provenance.original_sha256` identifies
the export. The checker binds citations to the converted snapshot. A saved
prompt documents assembly only. It cannot show what the model received.

The [release verifier](../evaluation/RELEASE-REVIEW.md) loads the helper
from the pinned ZIP, checks the recorded trials and mutates one citation at
a time in memory. It runs outside the analysis workflow. No answer key,
evaluation code or converter goes into the skill folder.

## What is deliberately absent

No dashboard, database, web server, inference API, telemetry, vector store,
MCP service, second model client, autonomous repair, handover feature, or
native vendor trace parsers. The single supported Orchestrator projection
reads an existing file without connecting to a running system.
