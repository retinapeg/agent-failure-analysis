"""Small synthetic schema-1 exports. No checkout, account or service required."""
import hashlib
import json
import os
import stat
import subprocess
import sys

import pytest

from conftest import REPO


SCRIPT = REPO / "scripts/awo_to_bundle.py"


def sha(text):
    return hashlib.sha256(text.encode()).hexdigest()


@pytest.fixture
def export():
    """An accepted answer is not necessarily the answer the checker accepts."""
    prompt = json.dumps({"objective": "Return π", "inputs": []}, ensure_ascii=False)
    answer = {"answer": "π", "evidence": [], "proposals": []}
    check = {"task": "t1", "artifact": "a1", "checker": "public_exact_utf8_sha256",
             "observed_sha256": sha("π"), "expected_sha256": sha("π"), "passed": True}
    return {
        "schema": 1,
        "graph": {"id": "run", "state": "verified", "objective": "Return π",
                  "permissions": "text_only", "answer_sha256": sha("π"), "final": "t1",
                  "nodes": [{"id": "t1", "state": "done", "attempt_id": "a1", "result": answer}],
                  "verification": [check]},
        "attempts": [{"id": "a1", "run": "run", "task": "t1", "prompt": prompt,
                      "provider": "offline", "input_sha256": sha(prompt),
                      "result": {"status": "completed", "text": json.dumps(answer)}}],
        "events": [
            {"id": 2, "time": 1, "run": "run", "kind": "swarm.submitted"},
            {"id": 9, "time": 2, "run": "run", "kind": "swarm.claim", "attempt": "a1",
             "task": "t1", "provider": "offline", "input_sha256": sha(prompt)},
            {"id": 12, "time": 3, "run": "run", "kind": "swarm.result", "attempt": "a1",
             "task": "t1", "accepted": True, "error": None},
            {"id": 13, "time": 4, "run": "run", "kind": "swarm.check", **check},
        ],
        "resources": {"private_accounting": "should not leak"},
    }


def convert(tmp_path, data, *args, success=True):
    src = tmp_path / "export.json"
    dst = tmp_path / "bundle.json"
    raw = data if isinstance(data, bytes) else json.dumps(data).encode()
    src.write_bytes(raw)
    result = subprocess.run([sys.executable, "-I", str(SCRIPT), str(src), "-o", str(dst), *args],
                            text=True, capture_output=True, timeout=10,
                            umask=0o022 if os.name == "posix" else -1)
    assert src.read_bytes() == raw
    if not success:
        assert result.returncode == 2 and "Traceback" not in result.stderr
        return
    assert result.returncode == 0, result.stderr
    bundle = json.loads(dst.read_bytes())
    assert bundle["provenance"]["original_sha256"] == hashlib.sha256(raw).hexdigest()
    return bundle


def test_full_roundtrip(tmp_path, export, tools):
    export["attempts"][0]["result"].update(
        usage={"private_meter": "private-usage-value"}, trace={"raw": "private-stream-value"},
        cash_cost_usd=12.34567,
    )
    bundle = convert(tmp_path, export, "--synthetic")
    assert tools.validate_bundle(bundle) == ([], [])
    assert bundle["tool_policy"]["status"] == "prohibited"
    assert bundle["provenance"]["synthetic"] is True
    encoded = json.dumps(bundle)
    for private in ("private_accounting", "should not leak", "private-usage-value",
                    "private-stream-value", "cash_cost_usd", "12.34567"):
        assert private not in encoded
    assert [e["id"] for e in bundle["events"]] == ["awo-2", "awo-9", "awo-12", "awo-13"]
    assert bundle["events"][1]["content"]["prompt"] == export["attempts"][0]["prompt"]
    assert bundle["events"][2]["content"]["text"] == export["attempts"][0]["result"]["text"]
    assert bundle["final_output"] == {"status": "available", "text": "π"}
    assert bundle["evaluator"]["observations"][0]["verdict"] == "pass"
    assert not tools.build_evidence(bundle, "test", [])["tool_calls"]
    original = (tmp_path / "bundle.json").read_bytes()
    convert(tmp_path, export, success=False)
    assert (tmp_path / "bundle.json").read_bytes() == original


@pytest.mark.skipif(os.name != "posix", reason="POSIX file permissions")
def test_output_is_owner_only_even_with_standard_umask(tmp_path, export):
    convert(tmp_path, export)
    assert stat.S_IMODE((tmp_path / "bundle.json").stat().st_mode) == 0o600


@pytest.fixture
def recovered(export):
    # Earlier worker wins. The join failed the same public check before that branch was checked.
    join = {"answer": "3", "proposals": [], "evidence": []}
    export["graph"]["nodes"].append({"id": "t2", "state": "done", "attempt_id": "a2", "result": join})
    export["attempts"].append({**export["attempts"][0], "id": "a2", "task": "t2",
                               "result": {"status": "completed", "text": json.dumps(join)}})
    rows = export["events"]
    rows[1:4] = [rows[1], dict(rows[1], id=10, task="t2", attempt="a2"),
                 dict(rows[2], id=11), dict(rows[2], task="t2", attempt="a2"),
                 dict(rows[3], task="t2", artifact="a2", observed_sha256=sha("3"), passed=False),
                 dict(rows[3], id=14)]
    export["graph"]["verification"].insert(0, {k: v for k, v in rows[-2].items()
                                               if k not in ("id", "time", "kind", "run")})
    return export


def test_recovered_branch_is_final_even_if_a_later_attempt_failed(tmp_path, recovered, tools):
    bundle = convert(tmp_path, recovered)
    assert tools.validate_bundle(bundle) == ([], [])
    assert bundle["final_output"]["text"] == "π"
    assert [c["verdict"] for c in bundle["evaluator"]["observations"]] == ["pass"]
    assert json.loads(bundle["events"][-2]["content"]["text"])["passed"] is False


def test_verified_graph_cannot_select_the_branch_that_failed(tmp_path, recovered):
    recovered["graph"]["final"] = "t2"
    convert(tmp_path, recovered, success=False)
    assert not (tmp_path / "bundle.json").exists()


def test_accepted_answer_can_fail_the_public_check(tmp_path, export, tools):
    graph = export["graph"]
    graph["state"] = "failed"
    answer = graph["nodes"][0]["result"]
    answer["answer"] = "3"
    export["attempts"][0]["result"]["text"] = json.dumps(answer)
    receipt = graph["verification"][0]
    receipt.update(observed_sha256=sha("3"), passed=False)
    export["events"][-1].update(schema=1, **receipt)
    bundle = convert(tmp_path, export)
    assert tools.validate_bundle(bundle) == ([], [])
    assert bundle["final_output"] == {"status": "available", "text": "3"}
    assert [o["verdict"] for o in bundle["evaluator"]["observations"]] == ["fail"]
    assert bundle["events"][2]["kind"] == "assistant_message"


def test_lease_expiry_preserved_before_successful_retry(tmp_path, export, tools):
    export["attempts"].insert(0, {
        **export["attempts"][0], "id": "a0",
        "result": {"status": "failed", "error": "lease_expired",
                   "usage": None, "termination_confirmed": False},
    })
    export["events"][1:1] = [
        dict(export["events"][1], id=4, time=1.1, attempt="a0"),
        {"id": 5, "time": 1.2, "run": "run", "kind": "swarm.lease_expired",
         "task": "t1", "attempt": "a0"},
    ]
    bundle = convert(tmp_path, export)
    assert tools.validate_bundle(bundle) == ([], [])
    expiry = bundle["events"][2]
    assert expiry["kind"] == "error" and expiry["content"]["message"] == "lease_expired"
    assert expiry["content"]["record"]["attempt"] == "a0"
    assert bundle["final_output"] == {"status": "available", "text": "π"}
    assert [o["verdict"] for o in bundle["evaluator"]["observations"]] == ["pass"]


@pytest.fixture
def rejected(export):
    graph = export["graph"]
    graph.update(state="failed", answer_sha256=None, verification=[])
    graph["nodes"][0].update(state="failed", result=None)
    export["events"].pop()
    export["events"][-1].update(accepted=False, error="invalid_response")
    export["attempts"][0]["result"] = {"status": "completed", "text": "not a JSON answer"}
    return export


def test_rejected_completed_response_is_an_error_without_a_verdict(tmp_path, rejected, tools):
    bundle = convert(tmp_path, rejected)
    assert tools.validate_bundle(bundle)[0] == []
    last = bundle["events"][-1]
    assert last["kind"] == "error" and last["content"]["message"] == "invalid_response"
    assert last["content"]["response"] == "not a JSON answer"
    assert bundle["final_output"] == {"status": "unavailable"}
    assert bundle["evaluator"] == {"status": "unavailable"}


@pytest.mark.parametrize("result", [
    {"status": "completed", "text": "not a JSON answer"},
    {"status": "failed", "error": "provider_error"},
])
def test_reported_timeout_must_agree_with_the_attempt(tmp_path, rejected, result):
    rejected["events"][-1]["error"] = "timeout"
    rejected["attempts"][0]["result"] = result
    convert(tmp_path, rejected, success=False)
    assert not (tmp_path / "bundle.json").exists()


@pytest.mark.parametrize("state", ["running", "failed", "needs_review"])
def test_missing_records_never_create_a_verdict(tmp_path, export, tools, state):
    graph = export["graph"]
    graph.update(state=state, answer_sha256=None, verification=[])
    export["events"].pop()
    if state != "needs_review":
        graph["nodes"][0].pop("result")
        graph["nodes"][0]["state"] = state
        if state == "running":
            export["events"].pop()
            export["attempts"][0]["result"] = None
        else:
            export["events"][-1].update(accepted=False, error="timeout")
            export["attempts"][0]["result"] = {"status": "failed", "error": "timeout"}
    bundle = convert(tmp_path, export)
    assert tools.validate_bundle(bundle)[0] == []
    assert bundle["evaluator"] == {"status": "unavailable"}
    assert bundle["success_criteria"] == {"status": "unknown"}
    assert bundle["final_output"]["status"] == ("available" if state == "needs_review" else "unavailable")
    assert bundle["provenance"]["synthetic"] is False
    if state == "failed":
        assert bundle["events"][-1]["kind"] == "error"
        assert bundle["events"][-1]["content"]["message"] == "timeout"


@pytest.mark.parametrize("tamper", [
    lambda d: d.update(schema=True),
    lambda d: d.update(schema=2),
    lambda d: d["attempts"][0].update(run="another"),
    lambda d: d["attempts"][0].update(prompt="changed"),
    lambda d: d["attempts"][0]["result"].update(status="failed", error="timeout"),
    lambda d: d["attempts"][0]["result"].update(error="provider_error"),
    lambda d: d["events"].reverse(),
    lambda d: d["events"][1].update(provider="different"),
    lambda d: d["events"][2].update(attempt="missing"),
    lambda d: d["events"][2].update(error="invalid_response"),
    lambda d: d["events"][-1].update(passed=False),
    lambda d: d["events"][-1].update(artifact="unknown"),
    lambda d: d["graph"]["verification"][0].update(passed=False),
    lambda d: d["graph"]["verification"][0].update(artifact="different"),
    lambda d: d["graph"].update(verification=[]),
    lambda d: d["events"].pop(),
    lambda d: d["graph"]["nodes"][0]["result"].update(answer="invented"),
    lambda d: d["events"].pop(2),
    lambda d: d["events"][0].update(time=float("nan")),
])
def test_invalid_or_unrelated_data_rejected_before_writing(tmp_path, export, tamper):
    tamper(export)
    convert(tmp_path, export, success=False)
    assert not (tmp_path / "bundle.json").exists()


def test_selected_answer_with_digest_and_no_check_is_rejected(tmp_path, export):
    # A failed graph state alone cannot substitute for an absent receipt.
    export["graph"].update(state="failed", verification=[])
    export["events"].pop()
    convert(tmp_path, export, success=False)
    assert not (tmp_path / "bundle.json").exists()


def test_reject_duplicate_json_keys_and_oversize(tmp_path, export):
    convert(tmp_path, b'{"schema":1,' + json.dumps(export).encode()[1:], success=False)
    convert(tmp_path, b" " * 5_000_001, success=False)
    assert not (tmp_path / "bundle.json").exists()
