# Did the calculator result reach the model?

This is a synthetic, hand-authored regression example. It adds one harness
record to [fixture 01](../../evaluation/fixtures/01-calculation-mistake.json).
Both traces end with the same wrong total. Neither came from a live trial.

| Evidence | Earliest observed departure | What remains unknown |
|---|---|---|
| [Original report](../calculation-mistake/report.md) | The reply at `e6` states a tax of 2.80 after the calculator returned 3.0 at `e5`. | Whether the harness included that result in the model request. |
| [With the added receipt](report.md) | At `e5a`, the harness reports omitting calculator result `c2` while assembling the request for `e6`. | Whether a later step restored the result and whether its absence affected the answer. |

Removing the receipt reproduces the control after accounting for run ID and
provenance. The [offline tests](../../tests/test_context_delivery.py) show
that the omission finding loses its supporting citation. The successful
calculator result alone cannot support a harness failure.

This comparison varies the available evidence. Measuring a causal effect
would require controlled runs with verified model inputs.
