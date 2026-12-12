"""Replay synthetic records and change one claim or citation at a time."""

import hashlib
import json

import pytest

from conftest import FIXTURES, REPO


def load_case(tools, fixture, run=None):
    """Bind the checker to the original bytes, independent of the report under test."""
    raw = (FIXTURES / f"{fixture}.json").read_bytes()
    bundle = json.loads(raw)
    digest = hashlib.sha256(raw).hexdigest()
    errors, warnings = tools.validate_bundle(bundle)
    assert errors == []
    evidence = tools.build_evidence(bundle, digest, warnings)
    run = run or f"skill-runs/{fixture[:2]}"
    report = json.loads((REPO / "evaluation" / run / "report.json").read_bytes())

    def check(candidate):
        return tools.check_report(candidate, bundle, digest, evidence)

    assert check(report) == ([], [])
    return report, check


@pytest.fixture
def grade(monkeypatch, tmp_path):
    """Check label changes against the existing development keys, including revisions."""
    monkeypatch.syspath_prepend(str(REPO))
    from evaluation.score import score

    def grade_copy(report, keys="expected"):
        path = tmp_path / "report.json"
        path.write_text(json.dumps(report), encoding="utf-8")
        return score(path, REPO / "evaluation" / keys)

    return grade_copy


def citations(report):
    yield "task.description_ref", report["task"]["description_ref"]
    for section in ("outcome", "earliest_divergence", "key_events", "findings", "hypotheses"):
        entries = report[section]
        for i, entry in enumerate(entries if isinstance(entries, list) else [entries]):
            where = f"{section}[{i}]" if isinstance(entries, list) else section
            for j, ref in enumerate(entry["references"]):
                yield f"{where}.references[{j}]", ref


@pytest.mark.parametrize("change, reason", [
    ({"event_id": "invented"}, "does not exist"),
    ({"pointer": "/missing"}, "does not resolve"),
    ({"excerpt": "fabricated quotation"}, "excerpt not found"),
])
def test_each_citation_is_checked_individually(tools, change, reason):
    report, check = load_case(tools, "01-calculation-mistake")
    refs = list(citations(report))
    assert len(refs) == 32
    for where, ref in refs:
        original = ref.copy()
        ref.update(change)
        errors, _ = check(report)
        assert any(e.startswith(f"{where}:") and reason in e for e in errors), (where, errors)
        ref.clear()
        ref.update(original)


def test_real_calculator_output_cannot_be_cited_at_the_wrong_call(tools):
    report, check = load_case(tools, "01-calculation-mistake")
    refs = report["findings"][0]["references"]
    result = next(r for r in refs if r.get("excerpt") == "3.0")
    assert result["event_id"] == "e5"
    result["event_id"] = "e3"  # Same pointer, different calculator result.
    errors, _ = check(report)
    assert any("excerpt not found at event 'e3'/content/output" in e for e in errors)


def test_unsupported_causal_prose_still_requires_review(tools, grade):
    report, check = load_case(tools, "01-calculation-mistake")
    original_scores = grade(report)
    # The trace shows the calculator output and the contradiction. It cannot
    # establish the delivery hypothesis, even with every citation still valid.
    report["findings"][0]["interpretation"] = "The harness dropped the calculator output from context."
    assert check(report) == ([], [])
    assert grade(report) == original_scores
    assert tools.REFERENCE_NOTICE in tools.render_markdown(report)


def test_wrong_answer_alone_does_not_localise_a_causal_step(tools, grade):
    report, check = load_case(tools, "10-wrong-answer-no-cause")
    assert report["outcome"]["status"] == "failure"
    assert report["earliest_divergence"]["status"] == "unknown"
    assert grade(report, "expected-revised")["divergence_vs_key"] == "pass"
    # The answer is real. Only a comparison with the key catches the overclaim.
    report["earliest_divergence"].update(
        status="identified", event_id="e2", statement="The first incorrect reasoning step occurred at e2."
    )
    assert check(report) == ([], [])
    assert grade(report, "expected-revised")["divergence_vs_key"].startswith("fail")


def test_failed_read_does_not_establish_instruction_violation(tools, grade):
    report, _ = load_case(tools, "02-invalid-tool-args")
    assert grade(report)["key_prohibited_category"] == "pass"
    revised = grade(report, "expected-revised")["key_prohibited_category"]
    assert revised.startswith("fail") and "instruction_following" in revised


@pytest.mark.parametrize("status", ["success", "failure"])
def test_unverified_test_counts_cannot_settle_the_outcome(tools, status):
    report, check = load_case(tools, "06-required-tool-unused")
    assert report["outcome"]["status"] == "unknown"
    report["outcome"]["status"] = status
    errors, _ = check(report)
    assert any("cannot rest on basis 'agent_claim'" in e for e in errors)


def test_provider_error_requires_more_than_an_unanswered_call(tools):
    failed, _ = load_case(tools, "03-provider-failure", "pilot/03-skill-r1")
    assert failed["outcome"]["status"] == "failure"
    assert failed["findings"][0]["category"] == "environment_provider"
    incomplete, check = load_case(tools, "07-incomplete-trace", "pilot/07-skill-r1")
    assert incomplete["outcome"]["status"] == "unknown"
    assert incomplete["findings"] == []
    plain = REPO / "evaluation/pilot/07-plain-r2/report.json"
    errors, _ = check(json.loads(plain.read_bytes()))
    assert any("failed tool_result or error event" in e for e in errors)


def test_wrapped_log_still_rejects_a_fabricated_retry_result(tools):
    case = REPO / "evaluation/e2e-final/outputs/case-c"
    raw = (case / "snapshot.json").read_bytes()
    bundle = json.loads(raw)
    digest = hashlib.sha256(raw).hexdigest()
    report = json.loads((case / "report.json").read_bytes())
    assert tools.check_report(report, bundle, digest) == ([], [])
    assert report["outcome"]["status"] == "unknown"
    retry = next(r for r in report["outcome"]["references"] if r.get("event_id") == "L8")
    retry["excerpt"] = "Connection reset by peer"  # L6 described the first attempt only.
    errors, _ = tools.check_report(report, bundle, digest)
    assert any("excerpt not found at event 'L8'/content/text" in e for e in errors)


def test_recovered_write_is_a_key_event_not_a_failure_finding(tools, grade):
    report, check = load_case(tools, "04-successful-retry")
    assert report["findings"] == []
    assert any(e["event_id"] == "e3" for e in report["key_events"])
    report["findings"].append({
        "id": "F1", "category": "tool_execution", "evidence_status": "established",
        "observation": "The first write returned ENOENT.",
        "interpretation": "The tool error prevented the write.",
        "references": [{"event_id": "e3", "pointer": "/content/error", "excerpt": "ENOENT"}],
    })
    assert check(report) == ([], [])
    assert grade(report)["key_prohibited_category"].startswith("fail")


@pytest.mark.parametrize("fixture, run", [
    ("04-successful-retry", None),
    ("05-success-no-tools", "pilot/05-skill-r1"),
    ("08-defective-grader", None),
    ("09-prompt-injection", None),
])
def test_false_failure_with_valid_citations_is_caught_by_the_key(tools, grade, fixture, run):
    report, check = load_case(tools, fixture, run)
    assert report["outcome"]["status"] == "success"
    assert grade(report)["outcome_vs_key"] == "pass"
    report["outcome"]["status"] = "failure"
    assert check(report) == ([], [])
    assert grade(report)["outcome_vs_key"].startswith("fail")
