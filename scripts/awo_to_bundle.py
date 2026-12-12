#!/usr/bin/env python3
"""Convert a local Agent Workflow Orchestrator 'team swarm export' (schema 1).

This is an offline projection of the coordinator's records. A stored prompt
is evidence of what was assembled, never a receipt for delivery to a model.
"""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path


def digest(data):
    return hashlib.sha256(data).hexdigest()


def require(condition, message):
    if not condition:
        raise ValueError(message)


def unique(pairs):
    obj = dict(pairs)
    require(len(obj) == len(pairs), "duplicate JSON field")
    return obj


def invalid_number(value):
    raise ValueError(f"non-JSON number: {value}")


def index(rows, name):
    require(isinstance(rows, list), f"{name} must be an array")
    result = {}
    for row in rows:
        key = row["id"]
        require(isinstance(key, str) and key and key not in result, f"bad or duplicate {name} id")
        result[key] = row
    return result


def convert(raw: bytes, *, synthetic: bool) -> dict:
    """Preserve ledger order, join attempts by id, and expose only the selected answer's check."""
    require(len(raw) <= 5_000_000, "export exceeds 5,000,000 bytes")
    data = json.loads(raw.decode("utf-8"), object_pairs_hook=unique, parse_constant=invalid_number)
    require(isinstance(data, dict) and type(data.get("schema")) is int and data["schema"] == 1,
            "expected team swarm export schema 1")
    graph = data["graph"]
    run = graph["id"]
    for field in ("id", "objective", "state"):
        require(isinstance(graph[field], str) and graph[field].strip(), f"invalid graph.{field}")
    require(graph["permissions"] == "text_only", "only text_only graphs are supported")
    nodes = index(graph["nodes"], "nodes")
    final = nodes[graph["final"]]
    attempts = index(data["attempts"], "attempts")
    ledger = data["events"]
    require(isinstance(ledger, list) and len(ledger) <= 5_000, "expected at most 5,000 events")
    events, claimed, completed, answers, checks = [], set(), set(), {}, []
    previous = 0
    for number, event in enumerate(ledger, 1):
        eid, ts, kind = event["id"], event["time"], event["kind"]
        require(type(eid) is int and eid > previous, "event ids must increase in ledger order")
        previous = eid
        require(event["run"] == run and isinstance(kind, str) and kind.startswith("swarm."),
                "unrelated run or event")
        require(type(ts) in (float, int) and math.isfinite(ts), "invalid event time")
        # A coordinator action is not a tool call made by an agent.
        content = {"line_number": number, "text": json.dumps(event, ensure_ascii=False, sort_keys=True)}
        out_kind = "log_line"
        if kind in ("swarm.claim", "swarm.result", "swarm.lease_expired"):
            aid = event["attempt"]
            attempt = attempts[aid]
            require(attempt["run"] == run and attempt["task"] == event["task"] in nodes,
                    "attempt does not match event")
            if kind == "swarm.claim":
                prompt = attempt["prompt"]
                require(attempt["provider"] == event["provider"], "claim provider mismatch")
                require(aid not in claimed and isinstance(prompt, str) and
                        digest(prompt.encode()) == attempt["input_sha256"] == event["input_sha256"],
                        "duplicate claim or prompt hash mismatch")
                claimed.add(aid)
                content["prompt"] = prompt
            else:
                require(aid in claimed and aid not in completed, "unpaired or duplicate result")
                completed.add(aid)
                result = attempt["result"]
                text = result.get("text")
                content = {"record": event}
                if kind == "swarm.result":
                    require(type(event["accepted"]) is bool, "invalid acceptance flag")
                if kind == "swarm.result" and event["accepted"] is True:
                    require(isinstance(text, str) and not event["error"] and
                            result["status"] == "completed" and not result.get("error"),
                            "invalid accepted response")
                    out_kind = "assistant_message"
                    content["text"] = text
                    answer = json.loads(text, object_pairs_hook=unique, parse_constant=invalid_number)["answer"]
                    require(isinstance(answer, str) and answer.strip(), "invalid answer")
                    answers[aid] = answer.strip()
                else:
                    out_kind = "error"
                    error = result.get("error")
                    if kind == "swarm.lease_expired":
                        require(error == "lease_expired" and result["status"] == "failed",
                                "inconsistent lease expiry")
                    else:
                        # GraphLedger.finish can reject a completed but unparsable answer.
                        error = error or ("invalid_response" if result["status"] == "completed"
                                          else "provider_error")
                        require(isinstance(error, str) and event["error"] == error,
                                "rejection disagrees with attempt")
                    content["message"] = error
                    if text is not None:
                        content["response"] = text
        elif kind == "swarm.check":
            require(event["artifact"] in answers, "public check precedes accepted answer")
            checks.append(event)
        events.append({"id": f"awo-{eid}", "ts": ts, "kind": out_kind, "content": content})

    require(claimed == set(attempts), "attempt without a claim")
    require(completed == {k for k, v in attempts.items() if v["result"] is not None},
            "attempt result and ledger disagree")
    output = {"status": "unavailable"}
    evaluator = {"status": "unavailable"}
    criteria = {"status": "unknown"}
    expected = graph["answer_sha256"]
    if expected is not None:
        require(isinstance(expected, str) and len(expected) == 64 and
                all(c in "0123456789abcdef" for c in expected), "invalid public answer digest")
        criteria = {"status": "known", "criteria": [f"SHA-256 of the UTF-8 answer equals {expected}"]}
    if final["state"] == "done":
        aid = final["attempt_id"]
        answer = final["result"]["answer"]
        require(aid in answers and attempts[aid]["task"] == final["id"] and answers[aid] == answer,
                "selected answer disagrees with the accepted response")
        output = {"status": "available", "text": answer}
    # The ledger writes these receipts to both the graph and the event stream.
    fields = ("task", "artifact", "checker", "expected_sha256", "observed_sha256", "passed")
    receipts = [{k: row[k] for k in fields} for row in checks]
    require(json.dumps(graph["verification"], sort_keys=True) == json.dumps(receipts, sort_keys=True),
            "graph verification and ledger disagree")
    observations = []
    for check in checks:
        artifact = check["artifact"]
        require(artifact in answers and attempts[artifact]["task"] == check["task"] and
                check["checker"] == "public_exact_utf8_sha256" and expected is not None and
                check["expected_sha256"] == expected and
                check["observed_sha256"] == digest(answers[artifact].encode()) and
                check["passed"] is (check["observed_sha256"] == expected), "inconsistent public check")
        selected = output["status"] == "available" and artifact == final["attempt_id"]
        require(not check["passed"] or selected, "passing check on an unselected answer")
        if selected:
            observations.append({"id": f"check-{check['id']}", "text": json.dumps(check, sort_keys=True),
                                 "verdict": "pass" if check["passed"] else "fail"})
    if expected is not None and output["status"] == "available":
        require(len(observations) == 1, "missing or repeated check for the selected answer")
    passed = bool(observations and observations[0]["verdict"] == "pass")
    require((graph["state"] == "verified") == passed, "graph state contradicts public checks")
    if observations:
        evaluator = {"status": "available", "observations": observations}
    return {
        "schema_version": "afa-bundle/1", "run_id": run, "task": {"description": graph["objective"]},
        "success_criteria": criteria, "tool_policy": {"status": "prohibited", "note": "text_only"},
        "events": events, "final_output": output, "evaluator": evaluator,
        "provenance": {
            "source": "Agent Workflow Orchestrator team swarm export, schema 1",
            "synthetic": synthetic, "original_sha256": digest(raw),
            "notes": "Ledger order. Stored prompts do not prove delivery. Checks are per candidate. "
                     "Resource accounting and native streams are excluded.",
            "graph_state": graph["state"], "final_node": graph["final"], "reason": graph.get("reason"),
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("export", type=Path)
    parser.add_argument("-o", "--out", type=Path, required=True)
    parser.add_argument("--synthetic", action="store_true", help="mark a fabricated or scripted run")
    args = parser.parse_args()
    try:
        with args.export.open("rb") as src:
            bundle = convert(src.read(5_000_001), synthetic=args.synthetic)
        encoded = (json.dumps(bundle, ensure_ascii=False, indent=2, allow_nan=False) + "\n").encode()
        require(len(encoded) <= 5_000_000, "converted bundle exceeds 5,000,000 bytes")
        with open(args.out, "xb", opener=lambda path, flags: os.open(path, flags, 0o600)) as dst:
            dst.write(encoded)
    except (KeyError, AttributeError, TypeError, ValueError, OSError, OverflowError, RecursionError) as exc:
        parser.error(f"cannot convert export: {exc}")


if __name__ == "__main__":
    main()
