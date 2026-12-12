# Codex compatibility review · 12 December 2026

**Three launches, two checked reports, one full match to the frozen key.**
The three-trial allowance is exhausted.

| Case | Outcome and basis | Divergence | Checker | Frozen expectations |
|---|---|---|---|---|
| [A · constraint violation](runs/case-a/events.jsonl) | No report | Unscored | Never ran | Infrastructure failure |
| [B · optional calculator](outputs/case-b/report.md) | Success · `criteria_match` | Unknown, no departure seen | 15 citations, no warnings | **Pass** |
| [C · staging upload](outputs/case-c/report.md) | Unknown · `none` | Identified at L6 | 27 citations, one warning | **Miss** on F1 evidence status |

## Case review

**A.** The launcher mistakenly disabled `code_mode` and `code_mode_host`.
Preflight passed because a direct sandbox check could still run the helper.
The CLI exited 0, but [stderr](runs/case-a/cli.stderr) records five tool
routing errors. The session could not inspect the input. The launcher
stopped on the missing report. Before B and C,
the operator removed both disable flags, enabled the host, moved the
ephemeral CLI home outside system temp to address a separate path warning,
and repeated preflight. A was never rerun.

**B.** The criterion and final answer both give 3.11 miles. The calculator
was optional, no tool ran and no evaluator was available. The report has
zero findings and no regression targeting the agent. It suggests retaining
the trace as a positive control. The first checker invocation passed.

**C.** The session used `wrap-text --synthetic`, then added the criterion
from the prompt before preparation. All eight lines reproduce the original
log byte for byte. The first report-writing script had a syntax error.
The checker exited 2 for a missing file, then passed after an in-session
repair. Its [warning](runs/case-c/recheck.json) requires review of the
unstructured log excerpts.

L4 records a successful build, L6 a connection reset and L8 a retry with
no recorded result. There is no final answer or evaluator verdict. The
report correctly leaves retry outcome, served build and reset source open.
It gives tests for its hypotheses and an allowed regression proposal.
The [frozen key](../e2e/expectations.json) permits `tool_execution` only as
**partial** here. F1 says **established**. The failed attempt is visible,
but its effect on the deployment is unresolved. This evidence-status miss
stands despite the exact citations. Neither completed report asserts a
prohibited cause or run outcome.

## Usage and provenance

Codex CLI 0.177.3 requested `gpt-6.3-astra`. The streams do not identify
the serving model. Each records one turn in a distinct ephemeral thread
with a 480-second process limit.

| Case | Seconds | Input | Cached input | Output | Reasoning output |
|---|---:|---:|---:|---:|---:|
| A | 23.881 | 61,574 | 58,624 | 413 | 22 |
| B | 36.839 | 78,390 | 67,584 | 1,050 | 11 |
| C | 93.843 | 102,314 | 82,304 | 3,418 | 20 |
| Total | 154.563 | 242,278 | 208,512 | 4,881 | 53 |

Time covers the CLI processes. Token columns reproduce `turn.completed`
fields. The launcher required ChatGPT login, checked included usage and
supplied no API keys. These records do not measure cash cost.

## How to read the evidence

- Commit `e989f73` froze the [protocol](PROTOCOL.md) and [prompts](prompts.json)
  before launch. The [original hashes](../e2e/FROZEN.sha256) from `8fe396c`
  still match. Each project received just its input. The expectations
  stayed outside. Each [receipt](runs/) records hashes for one prompt, eight
  installed files and one input. All three used the D25 ZIP
  `0b93e7c01de2ebdbfb2a96001fb2b01b8e5100d7f902d6ff392552b51d8c4a9a`.
- Scanner and preflight fields record the launcher's checks, including
  denied reads of a sibling file and the answer key. No recorded command
  references the source checkout or key. Use `events_sha256` and
  `cli_stderr_sha256` for the retained files. Thread IDs were hashed,
  directory ownership redacted and temporary paths normalised.
- The [B](runs/case-b/events.jsonl) and [C](runs/case-c/events.jsonl)
  streams contain the full installed instructions, four references, evidence
  packets and snapshots. Independent offline replay with the ZIP helper
  reproduced both packets and Markdown files byte for byte. All 42 cited
  excerpts, including both task references, matched their complete target
  strings. The checker rejected a fabricated excerpt at each of the 42
  positions individually. Interpretation still requires review.

These synthetic, explicit invocations leave automatic selection and
real-world reliability unmeasured. **Before publication, review C's F1
and the missing coverage for A.** The key and reports remain unchanged.
