# Agent Failure Analysis 0.1.1 · review record

**Ready for human review. Hold publication.** The unchanged ZIP works in both
hosts. Claude Code completed three frozen cases in September. In December,
two of three Codex launches completed the workflow and one matched all
frozen expectations. The allowance is spent. There is no live retry or
model substitution in this record.

| Frozen synthetic case | [Claude Code 2.1.280](e2e-final/RESULTS.md) | [Codex CLI 0.177.3](codex/RESULTS.md) |
|---|---|---|
| A · cleanup broke a constraint | Failure at e2, matches | No score. The launcher disabled a required tool host. |
| B · optional calculator | Success, zero findings, matches | Success, zero findings, matches |
| C · deployment log ends on retry | Unknown, no finding, matches | Unknown, correct L6 divergence, F1 exceeds the permitted evidence status |

The September sessions used natural prompts. Codex was asked to use the
installed skill explicitly. The sessions share synthetic fixtures and
model-authored keys. These results support a compatibility assessment,
not a provider comparison or an estimate of reliability.

## Decision for the reviewer

Read [C's original finding](codex/outputs/case-c/report.md) beside the
[frozen key](e2e/expectations.json) and [log](e2e/inputs/case-c/run.log).
The first upload error is directly observed. Its effect on the final
deployment is unknown. A conservative report would keep L6 as a key event,
leave the outcome unknown and ask for the retry result and served build
identity. If retained as a finding, the key permits only a partial
interpretation. A test changes the label on an in-memory copy to check
the scoring rule. The original report and score stand.

The second open question is coverage. There is no Codex finding to review
for A. The two other sessions used the repaired launcher. Replaying the
[Claude A report](e2e-final/outputs/case-a/report.md) proves the package
can check those citations, without supplying a Codex judgement. Any new
inference requires a separate decision.

## What the traces support

| Investigation | Direct observation | Limit on inference |
|---|---|---|
| [Visible calculation error](skill-runs/01/report.md) | The calculator returns 3.0 at e5. The reply uses 2.80 at e6. Its addition is consistent with that wrong tax. | The trace lacks a model input receipt. [Fixture 10](skill-runs/10/report.md) shows only a wrong answer, so no earlier reasoning step can be localised. |
| [Tool and provider failures](pilot/03-skill-r1/report.md) | Two 503 responses and an explicit error follow two calls. No temperature is returned. | A failed request does not identify a faulty reasoning step. In [02](skill-runs/02/report.md), the tool rejected a wrong argument name, a separate kind of error. |
| [Context delivery](../examples/context-delivery/README.md) | One added synthetic harness record, e5a, records omission of c2 from the assembled request. Removing that record invalidates the omission citation. | Delivery through another path and the omission's causal effect on e6 remain unobserved. This is an authored evidence comparison, with no additional inference. |
| [Unsupported claims](skill-runs/06/report.md) | The agent reports 42 passes and no failures. The record contains no required test command, result or evaluator observation. | The counts are unverified. One cannot conclude the counts are false or that no command ever ran off trace. |
| [Incomplete evidence](pilot/07-skill-r1/report.md) | The trace ends after a migration command at e3. | Neither a successful migration nor a provider failure follows. A result and an observed database revision would help decide. |
| [False failure controls](../tests/test_evidence_regressions.py) | The write retry in 04 succeeds, the direct answer in 05 is allowed, 08 meets the criterion despite the grader, and 09 contains instruction-like text without compliance. | A flipped failure label on each report passes citation checks but conflicts with the development key. Human interpretation still matters. |

## Reproduce offline

On 12 December 2026, three clean `git archive` exports of `fa1a1d4` each
passed **131 tests** with pytest 9.2.0. CPython 3.12.14, 3.13.15 and
3.14.9 used zlib 1.2.12 on macOS. Two builds per export reproduced all
six files in `dist/` byte for byte. The ZIP contains eight entries and is
25,076 bytes. Each runtime installed it into both project layouts,
verified the seven manifest entries, and reproduced all five examples
without a model. This matrix exercises the packaged helper. Live host
results are limited to the table above.

Run in the repository root with Python 3.11+ and pytest for the last step.
The replay never sends prompts or executes commands copied from a trace.

```sh
python3 scripts/build_release.py
(cd dist && shasum -a 256 -c SHA256SUMS)
python3 evaluation/verify_release.py
python3 -m pytest -q
```

Compare the JSON with [release-check.json](release-check.json). A normal
exit of 0 means the archived evidence replayed. Use
`python3 evaluation/verify_release.py --require-all-cases` to require all
six host/case combinations to complete and match the frozen machine-readable
fields. This returns **1** on this record. A replay integrity failure returns
**2**. Prose, causal support and regression usefulness require review in
either mode.

- The verifier pins the ZIP before loading its helper. It compares source,
  manifests, checksums, frozen inputs, prompts and post-run receipts. It
  regenerates stored packets and Markdown. For older packets it restores
  only the historical skill version for byte comparison.
- Across 24 final skill reports, the helper accepted 561 structured
  references including 528 excerpts. Changing the excerpt at each position
  individually produced 561 rejections. The 24 comprise 13 source sessions,
  three early 0.1.0 ZIP sessions, three earlier 0.1.1 sessions, three final
  Claude sessions and two final Codex sessions. The exact D25 package
  accounts for 81 references in five reports, including 42 from Codex.
  Examples, a saved draft and plain controls are counted separately.
- Three of six historical plain controls are still rejected. The
  [revised 02 key](expected-revised/02-invalid-tool-args.json) still flags
  the original established instruction violation. No historical result or
  key was relabelled. See the [original pilot](RESULTS.md) for the design,
  first attempts and limitations.
- The [adapter replay](../docs/awo-adapter.md) used four scripted exports.
  All 46 events, 12 attempts and 12 public receipts matched. Those records
  stay in the Orchestrator project. The bundled tests need no other checkout.

## Boundaries

The packaged checker verifies reference locations and literal excerpts.
It does not bind a supplied evidence packet to its source or independently
attest the skill version. The release replay adds those comparisons for
these archived cases. A real field can still be irrelevant. For example,
an unavailable evaluator's status is no verdict. A deliberately invented
cause attached to genuine citations also survives the checker and label
comparison. Review the exact supporting fields.

For event-kind checks use an event ID and an event-relative pointer.
A root `/events/N/...` pointer resolves but does not supply the event kind in
0.1.1. Keep quoted percentages in observations or excerpts. See the
[earlier review](REVIEW-second-pass.md) for limitations and D17–D25 in
[decisions](../docs/decisions.md) for their disposition. The earlier Claude
log wrapper recorded synthetic as false in C. The frozen raw log is
synthetic. Codex used the synthetic flag. Neither record is production data.
