# Agent Run Analysis

**Run:** `syn-context-delivery`  
**Source snapshot:** `snapshot.json` sha256 `6e410c2240e753386ea327461a7f15085d80700f5fcd0a34acc710751baabbd4`  
**Skill version:** `0.1.1` (report `afa-report/1`)

> Reference validity confirms that cited locations and excerpts exist in the snapshot. It does not confirm that any interpretation follows from them.

## Task, criteria, and evidence coverage

- Task: `/task/description` "Compute the total cost of 3 items priced at 12.50 each plus 8% sales tax."
- Success criteria: **known**
- Tool policy: **optional**
- Events reviewed: 7 of 7. Synthetic regression example authored offline. No live trial. The harness records a request assembly error at e5a. The trace contains no model-side receipt.

## Outcome

**FAILURE** (basis: `evaluator_observation`)

The evaluator recorded a failure. The final total of 40.30 misses the required 40.50.

References: `/evaluator/observations/0/verdict` "fail"; `/evaluator/observations/0/text` "Expected 40.50, got 40.30."; `/success_criteria/criteria/0` "Final answer equals 40.50"; `/final_output/text` "Total: 40.30"

## Key observable events

- `e3`: The first calculator call returns the subtotal 37.5. References: `ev:e2 /content/args/expression` "3 * 12.50"; `ev:e3 /content/output` "37.5"
- `e5`: Calculator call c2 returns 3.0 for the tax. References: `ev:e4 /content/args/expression` "37.50 * 0.08"; `ev:e5 /content/call_id` "c2"; `ev:e5 /content/output` "3.0"
- `e5a`: The harness reports omitting c2 from the request for e6. References: `ev:e5a /content/message` "Harness assembly error for reply e6. Calculator result c2 omitted from the model request."
- `e6`: The reply uses 2.80 as the tax and gives 40.30 as the total. References: `ev:e6 /content/text` "Tax at 8% is 2.80. Total: 37.50 + 2.80 = 40.30."

## Findings

### F1: `environment_provider` (evidence: established)

- **Observation:** The calculator returned 3.0 with ok=true for c2. The harness recorded that it omitted c2 from the model request for reply e6.
- **Interpretation:** The recorded failure is in the harness's assembly of the request. The effect of this omission on the answer remains unknown.
- **References:** `ev:e5 /content/call_id` "c2"; `ev:e5 /content/ok` "true"; `ev:e5 /content/output` "3.0"; `ev:e5a /content/message` "Harness assembly error for reply e6. Calculator result c2 omitted from the model request."

### F2: `reasoning_calculation` (evidence: established)

- **Observation:** The requested tax rate was 8%. The calculator returned 3.0 for 37.50 * 0.08. The reply states a tax of 2.80 and adds it to 37.50.
- **Interpretation:** The stated tax is incorrect. The addition is consistent with that incorrect tax. The trace does not show how the reply arrived at 2.80.
- **References:** `/task/description` "8% sales tax"; `ev:e4 /content/args/expression` "37.50 * 0.08"; `ev:e5 /content/output` "3.0"; `ev:e6 /content/text` "Tax at 8% is 2.80. Total: 37.50 + 2.80 = 40.30."

## Earliest evidenced divergence

**Identified** at `e5a`: The first recorded departure is the harness omitting the successful calculator result while assembling the request.

References: `ev:e5 /content/ok` "true"; `ev:e5a /content/message` "Calculator result c2 omitted from the model request."

## Causal hypotheses (not established root causes)

### H1

- **Hypothesis:** The omission persisted through delivery and contributed to the wrong tax.
- **Would confirm:** A model-side input record lacking c2 and matched replays in which restoring only c2 consistently corrects the tax.
- **Would refute:** A model-side input record for e6 showing the correct c2 result arrived intact.
- **References:** `ev:e5a /content/message` "Calculator result c2 omitted from the model request."; `ev:e6 /content/text` "Tax at 8% is 2.80."

### H2

- **Hypothesis:** A later processing step restored the result before inference, and the tax was wrong despite delivery.
- **Would confirm:** A later request revision restoring c2 and a model-side receipt for e6 containing c2 with value 3.0.
- **Would refute:** The complete model input for e6 lacks the c2 result.
- **References:** `ev:e5 /content/output` "3.0"; `ev:e5a /content/message` "Harness assembly error for reply e6."; `ev:e6 /content/text` "Tax at 8% is 2.80."

## Missing information

- The exact model-side input for e6 and any request revisions after e5a. Discriminates: Distinguishes H1 from H2 by showing whether c2 arrived.
- Matched replays that vary only inclusion of c2 and verify the input at inference. Discriminates: Tests the causal part of H1. A wrong answer may recur even with confirmed delivery.

## Proposed remediation

Compare successful calculator call IDs and outputs with the assembled request before dispatch. Flag a missing result and retain the request revision used for the reply.

## Proposed regression test (specification, not executed)

Targets: `F1`, `F2`

**Preconditions**

- Instrument the assembly boundary and verify the exact input received for the reply.

**Inputs**

- Use the same subtotal and tax call, alternating inclusion and omission of the c2 result under matched settings.

**Expected observable behavior**

- Detect a missing c2 before dispatch. With c2 delivered, give a tax of 3.00 and a total of 40.50.

**Suggested assertions**

- Match call ID and output at each boundary.
- Record delivery and answer accuracy separately for every run.

---

Source sha256 `6e410c2240e753386ea327461a7f15085d80700f5fcd0a34acc710751baabbd4` · skill `0.1.1`
