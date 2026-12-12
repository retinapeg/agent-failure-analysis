# Examples

All five traces are **synthetic**. The original four reports came from
Claude Code sessions. The fifth is a hand-authored offline comparison.
Each folder contains the input, evidence packet, snapshot digest, JSON
report and rendered Markdown. All five pass `check-report` without warnings.

| Folder | Shows | Outcome | Findings |
|---|---|---|---|
| `calculation-mistake/` | The hero case: an evidence-backed finding with the divergence pinned to one event, and a concrete regression test. The agent's own calculator returned 3.0 and the agent wrote 2.80. | `failure` | `reasoning_calculation` |
| `provider-failure/` | A failure that is not the agent's fault. Two HTTP 503 responses; the report blames the environment, not reasoning, and keeps "would more retries have helped" as a hypothesis. | `failure` | `environment_provider` |
| `incomplete-trace/` | Abstention. The recording stops after a tool call with no result. No finding, outcome `unknown`, three hypotheses, and the list of what would discriminate them. | `unknown` | none |
| `defective-grader/` | A grader defect. The answer satisfies the stated criterion; the exact-match grader failed it over spacing. The finding is against the evaluation, not the agent. | `success` | `evaluation_task_design` |
| [Context delivery](context-delivery/README.md) | A new harness record shows a result omitted during request assembly. The effect on the answer remains a hypothesis. | `failure` | `environment_provider`, `reasoning_calculation` |

The [historical labels](../evaluation/RESULTS.md) remain provisional.
The [current review](../evaluation/RELEASE-REVIEW.md) separates observations
from hypotheses.

To check a saved report offline, choose a fresh output directory.

```bash
T=skills/agent-failure-analysis/scripts/trace_tools.py
E=examples/context-delivery
python3 "$T" prepare "$E/bundle.json" --out work
python3 "$T" check-report "$E/report.json" --snapshot work/snapshot.json --evidence work/evidence.json
python3 "$T" render "$E/report.json" -o work/report.md
cmp work/report.md "$E/report.md"
```
