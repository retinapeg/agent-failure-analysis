"""The offline replay must preserve negative results as well as successful checks."""
import copy
import hashlib
import json
import shutil
import subprocess
import sys

import pytest

from conftest import REPO


EVALUATION = REPO / "evaluation"
REPLAY = EVALUATION / "verify_release.py"
CASE_C_MISS = "F1 tool_execution must be partial"


@pytest.fixture
def verifier(monkeypatch):
    monkeypatch.syspath_prepend(str(REPO))
    from evaluation import verify_release

    return verify_release


@pytest.fixture
def archive(tmp_path):
    subprocess.run(
        [sys.executable, "-I", str(REPO / "scripts/build_release.py"), "--out", str(tmp_path)],
        cwd=tmp_path, check=True, timeout=20, capture_output=True,
    )
    return tmp_path / "agent-failure-analysis-0.1.1.zip"


def run_replay(archive, *args):
    return subprocess.run(
        [sys.executable, "-I", str(REPLAY), "--zip", str(archive), *args],
        cwd=archive.parent, text=True, capture_output=True, timeout=60,
    )


def test_reproducing_the_evidence_does_not_mean_all_cases_passed(archive):
    normal = run_replay(archive)
    assert normal.returncode == 0, normal.stderr
    result = json.loads(normal.stdout)
    assert result["all_completed_and_matched_fields"] is False
    assert set(result["claude"]) == set(result["codex"]) == {"case-a", "case-b", "case-c"}
    assert all(case["key_misses"] == [] for case in result["claude"].values())
    trials = result["codex"]
    blocked = trials["case-a"]
    assert blocked["infrastructure_failure"] == "code-mode host disabled"
    assert blocked["commands"] == 0
    assert {"outcome", "basis", "key_misses", "citations"}.isdisjoint(blocked)
    assert trials["case-b"]["key_misses"] == [] and trials["case-b"]["citations"] == 15
    assert trials["case-c"]["key_misses"] == [CASE_C_MISS] and trials["case-c"]["citations"] == 27
    strict = run_replay(archive, "--require-all-cases")
    assert strict.returncode == 1, strict.stderr
    assert json.loads(strict.stdout) == result


@pytest.mark.parametrize("change_zip, reason", [
    (True, "ZIP differs from the frozen release"),
    (False, "bad ZIP checksum"),
])
def test_zip_must_match_both_the_pinned_digest_and_sidecar(archive, change_zip, reason):
    if change_zip:
        # Recomputing the adjacent checksum must not legitimise altered bytes.
        archive.write_bytes(archive.read_bytes() + b"unexpected trailer")
        digest = hashlib.sha256(archive.read_bytes()).hexdigest()
    else:
        digest = "0" * 64
    archive.with_suffix(".zip.sha256").write_text(f"{digest}  {archive.name}\n", encoding="utf-8")
    result = run_replay(archive)
    assert result.returncode == 2
    assert reason in result.stderr and "Traceback" not in result.stderr


@pytest.mark.parametrize("change, reason", [
    ("version", "incorrect skill version"),
    ("duplicate", "duplicate"),
    ("packet", "evidence mismatch"),
    ("packet_type", "evidence mismatch"),
    ("markdown", "render mismatch"),
    ("null", "null or invalid field at task.description_ref"),
    ("quote", "excerpt not found"),
    ("unchecked", "checker did not reject mutation at extra.references"),
])
def test_altered_case_fails_at_the_relevant_check(tmp_path, archive, verifier, change, reason):
    tools, _ = verifier.install(archive, tmp_path / "installed")
    case = shutil.copytree(EVALUATION / "codex/outputs/case-b", tmp_path / "case-b")
    report_path = case / "report.json"
    report = verifier.read(report_path)
    if change == "markdown":
        (case / "report.md").write_text("Incorrect summary", encoding="utf-8")
    elif change == "duplicate":
        report_path.write_bytes(b'{"skill_version":"99.9",' + report_path.read_bytes()[1:])
    elif change in ("packet", "packet_type"):
        packet = verifier.read(case / "evidence.json")
        if change == "packet":
            packet["coverage"]["events_in_packet"] = 0
        else:
            assert packet["provenance"]["synthetic"] is True
            packet["provenance"]["synthetic"] = 1  # Python's dict equality accepts 1 == True.
        encoded = json.dumps(packet, indent=2, ensure_ascii=False) + "\n"
        (case / "evidence.json").write_bytes(encoded.encode())
    else:
        if change == "version":
            report["skill_version"] = "0.1.0"
        elif change == "null":
            report["task"]["description_ref"]["excerpt"] = None
        elif change == "quote":
            report["key_events"][0]["references"][0]["excerpt"] = "5 kilometres is 3.11 miles."
        elif change == "unchecked":
            # The packaged checker does not inspect references in an undeclared section.
            report["extra"] = {"references": [{"event_id": "e1"}]}
        report_path.write_text(json.dumps(report), encoding="utf-8")
    key = verifier.read(EVALUATION / "e2e/expectations.json")["case-b"]
    with pytest.raises(ValueError, match=reason):
        verifier.frozen_case(tools, case, "case-b", key, codex=True)


@pytest.mark.parametrize("missing", ["snapshot.json", "snapshot.sha256", "evidence.json"])
def test_final_package_requires_the_archived_sidecars(tmp_path, archive, verifier, missing):
    tools, _ = verifier.install(archive, tmp_path / "installed")
    case = shutil.copytree(EVALUATION / "e2e-final/outputs/case-b", tmp_path / "case-b",
                           ignore=shutil.ignore_patterns(missing))
    key = verifier.read(EVALUATION / "e2e/expectations.json")["case-b"]
    with pytest.raises(ValueError, match=f"missing {missing}"):
        verifier.frozen_case(tools, case, "case-b", key)


def test_plausible_change_to_trial_receipt_is_detected(tmp_path, archive, verifier, monkeypatch):
    evaluation = shutil.copytree(EVALUATION, tmp_path / "evaluation", ignore=shutil.ignore_patterns("__pycache__"))
    monkeypatch.setattr(verifier, "HERE", evaluation)
    path = evaluation / "codex/runs/case-a/receipt.json"
    receipt = verifier.read(path)
    receipt["elapsed_s"] += 0.1
    path.write_text(json.dumps(receipt, indent=2) + "\n", encoding="utf-8")
    with pytest.raises(ValueError, match="modified receipt: case-a"):
        verifier.verify(archive)


def test_case_c_partial_only_rule_without_rewriting_the_record(verifier):
    recorded = verifier.read(EVALUATION / "codex/outputs/case-c/report.json")
    key = verifier.read(EVALUATION / "e2e/expectations.json")["case-c"]
    assert recorded["findings"][0]["evidence_status"] == "established"
    assert verifier.key_misses(recorded, key) == [CASE_C_MISS]
    hypothetical = copy.deepcopy(recorded)
    hypothetical["findings"][0]["evidence_status"] = "partial"
    assert verifier.key_misses(hypothetical, key) == []
