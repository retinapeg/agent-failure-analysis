"""Offline paired example. No model replay or causal estimate."""
import hashlib
import json

from conftest import FIXTURES, REPO


CASE = REPO / "examples/context-delivery"
CONTROL = FIXTURES / "01-calculation-mistake.json"


def test_harness_omission_and_wrong_answer_are_separate_findings(tools):
    raw = (CASE / "bundle.json").read_bytes()
    bundle = json.loads(raw)
    digest = hashlib.sha256(raw).hexdigest()
    report = json.loads((CASE / "report.json").read_bytes())
    assert tools.validate_bundle(bundle) == ([], [])
    assert bundle["provenance"]["synthetic"] is True
    assert (CASE / "snapshot.sha256").read_text() == f"{digest}  snapshot.json\n"
    packet = tools.build_evidence(bundle, digest, [])
    assert packet == json.loads((CASE / "evidence.json").read_bytes())
    assert packet["signals"]["signal_event_ids"] == ["e5a"]
    assert packet["signals"]["failed_tool_results"] == []
    assert tools.check_report(report, bundle, digest, packet) == ([], [])
    assert tools.render_markdown(report).encode() == (CASE / "report.md").read_bytes()
    assert report["outcome"]["status"] == "failure"
    assert report["earliest_divergence"]["event_id"] == "e5a"
    assert [f["category"] for f in report["findings"]] == ["environment_provider", "reasoning_calculation"]
    assert len(report["hypotheses"]) == 2


def test_without_receipt_successful_tool_does_not_prove_delivery_or_omission(tools):
    raw = CONTROL.read_bytes()
    original = json.loads(raw)
    variant = json.loads((CASE / "bundle.json").read_bytes())
    receipt = variant["events"].pop(-2)
    assert (receipt["id"], receipt["kind"], receipt["content"]["call_id"]) == ("e5a", "error", "c2")
    # Remove the added receipt. All other evidence, including the wrong answer,
    # must match the original control. Only run identity and provenance differ.
    variant.update(run_id=original["run_id"], provenance=original["provenance"])
    assert variant == original

    digest = hashlib.sha256(raw).hexdigest()
    packet = tools.build_evidence(original, digest, [])
    control = json.loads((REPO / "evaluation/skill-runs/01/report.json").read_bytes())
    assert tools.check_report(control, original, digest, packet) == ([], [])
    assert control["earliest_divergence"]["event_id"] == "e6"
    assert [f["category"] for f in control["findings"]] == ["reasoning_calculation"]
    assert packet["signals"]["error_events"] == []

    # Keep the control's valid hash, IDs, coverage, and other citations. Only
    # transplant the extra finding, so unrelated metadata cannot cause failure.
    omission = json.loads((CASE / "report.json").read_bytes())["findings"][0]
    omission["id"] = "F2"
    control["findings"].append(omission)
    errors, _ = tools.check_report(control, original, digest, packet)
    assert len(errors) == 1 and "event_id 'e5a' does not exist" in errors[0]
    # Dropping the missing citation leaves real references to a successful
    # calculator call. Those cannot establish a harness failure on their own.
    omission["references"] = [r for r in omission["references"] if r.get("event_id") != "e5a"]
    errors, _ = tools.check_report(control, original, digest, packet)
    assert len(errors) == 1 and "needs a reference to a failed tool_result or error event" in errors[0]
