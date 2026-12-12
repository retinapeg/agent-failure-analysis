#!/usr/bin/env python3
"""Replay the frozen 0.1.1 evidence offline. Never execute commands from a trace.

Default exit status covers reproducibility. --require-all-cases additionally
requires a completed report and matching frozen fields for every host/case.
Neither mode grades prose or certifies a cause.
"""
import argparse
import hashlib
import importlib.util
import io
import json
import sys
import tempfile
import zipfile
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parent
SKILL = "agent-failure-analysis"
ARCHIVE = ROOT / "dist" / f"{SKILL}-0.1.1.zip"
D25 = "0b93e7c01de2ebdbfb2a96001fb2b01b8e5100d7f902d6ff392552b51d8c4a9a"
FROZEN = {
    "codex": "f61821e96d822b724b3f58a7c8615069a7167d91736bd3dd2cce67cae972091e",
    "e2e": "d7fa6d3a0afa050f5f38e75d9c2b3f7a1b71848548cf94a98e1277b3f568973e",
    "e2e-v0": "497ba4eaf1a1f7ee05a61321c23d17413f82e54d4775a7415fddf89632c25c99",
}
# Post-run receipts bind the redacted streams and exact output hashes. Unlike
# FROZEN these describe observations and were never available to trial sessions.
RECORDED = {
    "case-a": "315ebe65363cc04e7ad0a49854378e0eec09e986cff08738d6c10a661605bc5d",
    "case-b": "15a3f83e71a3f65ea7fb259bd9500ac96abed22f3b7fa3d97b3e8ffc3f890dd1",
    "case-c": "c6b12aa12fa1cf7162553245ec2723edcaf63a6372754391d2f753be6edc2d6e",
}


def sha(data):
    return hashlib.sha256(data).hexdigest()


def decode(raw):
    def unique(pairs):
        obj = dict(pairs)
        require(len(obj) == len(pairs), "duplicate JSON field")
        return obj

    return json.loads(raw, object_pairs_hook=unique)


def read(path):
    return decode(path.read_bytes())


def require(ok, message):
    if not ok:
        raise ValueError(message)


def hashes(path):
    result = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        if line and not line.startswith("#"):
            digest, name = line.split("  ", 1)
            require(name not in result, f"duplicate digest in {path}")
            result[name] = digest
    return result


def verify_freezes():
    for name, expected in FROZEN.items():
        manifest = HERE / name / "FROZEN.sha256"
        require(sha(manifest.read_bytes()) == expected, f"modified freeze: {name}")
        for item, digest in hashes(manifest).items():
            require(sha((manifest.parent / item).read_bytes()) == digest, f"modified {name}/{item}")


def install(archive, directory):
    """Authenticate the bytes before extracting or loading the local release helper."""
    data = archive.read_bytes()
    require(sha(data) == D25, "ZIP differs from the frozen release")
    require(hashes(archive.with_suffix(".zip.sha256")) == {archive.name: D25}, "bad ZIP checksum")
    companions = (ROOT / "LICENSE", ROOT / "docs/INSTALL.md", ROOT / "scripts/awo_to_bundle.py")
    products = {archive.name: D25, archive.name + ".sha256": sha(archive.with_suffix(".zip.sha256").read_bytes())}
    for src in companions:
        require(src.read_bytes() == (archive.parent / src.name).read_bytes(), f"changed companion: {src.name}")
        products[src.name] = sha(src.read_bytes())
    require(hashes(archive.parent / "SHA256SUMS") == products, "bad companion checksums")
    with zipfile.ZipFile(io.BytesIO(data)) as z:
        z.extractall(directory)
    manifest = directory / SKILL / "MANIFEST.txt"
    files = {str(p.relative_to(directory)): sha(p.read_bytes())
             for p in directory.rglob("*") if p.is_file()}
    require(len(files) == 8 and files == {**hashes(manifest), f"{SKILL}/MANIFEST.txt": sha(manifest.read_bytes())},
            "installed manifest mismatch")
    source = ROOT / "skills"
    source_files = {str(p.relative_to(source)): sha(p.read_bytes()) for p in (source / SKILL).rglob("*")
                    if p.is_file() and "__pycache__" not in p.parts and p.name != ".DS_Store"}
    require(source_files == {k: v for k, v in files.items() if k not in
                             {f"{SKILL}/INSTALL.md", f"{SKILL}/MANIFEST.txt"}}, "source differs from ZIP")
    spec = importlib.util.spec_from_file_location("packaged_afa", directory / SKILL / "scripts/trace_tools.py")
    tools = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(tools)
    return tools, files


def references(obj, path=""):
    """Visit every structured citation, including references outside the usual sections."""
    if isinstance(obj, list):
        for i, value in enumerate(obj):
            yield from references(value, f"{path}[{i}]")
    elif isinstance(obj, dict):
        for key, value in obj.items():
            field = f"{path}.{key}".lstrip(".")
            if key == "description_ref":
                yield field, value
            elif key == "references":
                for i, ref in enumerate(value):
                    yield f"{field}[{i}]", ref
            else:
                yield from references(value, field)


def check_citations(tools, report, bundle, digest, packet):
    """A passing report must also fail at each particular location if its quote is forged."""
    errors, warnings = tools.check_report(report, bundle, digest, packet)
    require(not errors, str(errors))
    refs = list(references(report))
    for where, ref in refs:
        require(all(isinstance(v, str) for v in ref.values()), f"null or invalid field at {where}")
        original = ref.copy()
        try:
            ref["excerpt"] = "\x00fabricated release probe\x00"
            failures, _ = tools.check_report(report, bundle, digest, packet)
            require(any(e.startswith(f"{where}: excerpt not found") for e in failures),
                    f"checker did not reject mutation at {where}")
        finally:
            ref.clear()
            ref.update(original)
    return {"citations": len(refs), "excerpts": sum("excerpt" in r for _, r in refs), "warnings": warnings}


def replay(tools, path, raw, *, version, compare_md=True):
    """Rebuild from source bytes. Stored snapshots and evidence are compared, never trusted."""
    folder = path.parent
    report, bundle, digest = read(path), decode(raw), sha(raw)
    errors, warnings = tools.validate_bundle(bundle)
    require(not errors, f"invalid input for {path}: {errors}")
    require(report["skill_version"] == version, f"incorrect skill version: {path}")
    packet = tools.build_evidence(bundle, digest, warnings)
    if (folder / "snapshot.json").exists():
        require((folder / "snapshot.json").read_bytes() == raw, f"wrong snapshot: {path}")
    if (folder / "snapshot.sha256").exists():
        require(hashes(folder / "snapshot.sha256") == {"snapshot.json": digest}, f"wrong digest: {path}")
    if (folder / "evidence.json").exists():
        # Historical 0.1.0 records carry that version. No other field is normalised.
        expected = json.dumps({**packet, "skill_version": version}, indent=2, ensure_ascii=False) + "\n"
        require((folder / "evidence.json").read_bytes() == expected.encode(), f"evidence mismatch: {path}")
    result = check_citations(tools, report, bundle, digest, packet)
    if compare_md:
        require((folder / "report.md").read_bytes() == tools.render_markdown(report).encode(),
                f"render mismatch: {path}")
    return result


def key_misses(report, key):
    """Only the frozen, machine-comparable fields. Expected observations need a reader."""
    missed = []
    outcome = report["outcome"]
    if not any(outcome["status"] == a["status"] and outcome["basis"] in a["basis"]
               for a in key["allowed_outcomes"]):
        missed.append("outcome or basis")
    cats = {f["category"] for f in report["findings"]}
    if key["expected_categories_any"] and cats.isdisjoint(key["expected_categories_any"]):
        missed.append("missing category")
    missed.extend(f"prohibited: {c}" for c in sorted(cats.intersection(key["prohibited_categories"])))
    for finding in report["findings"]:
        if (finding["category"] in key.get("partial_only_categories", [])
                and finding["evidence_status"] != "partial"):
            missed.append(f"{finding['id']} {finding['category']} must be partial")
    div, allowed = report["earliest_divergence"], key["divergence"]
    if div["status"] not in allowed["allowed"] or (
            div["status"] == "identified" and div["event_id"] not in allowed["event_ids"]):
        missed.append("divergence")
    expected = {"expected": "proposed", "none_expected": "none", "either": None}[key["regression_test"]]
    if expected and report["regression_test"]["status"] != expected:
        missed.append("regression")
    return missed


def frozen_case(tools, folder, case, key, codex=False):
    src = HERE / "e2e/inputs" / case
    for name in ("snapshot.json", "snapshot.sha256", "evidence.json"):
        require((folder / name).is_file(), f"missing {name} in {folder}")
    if case == "case-c":
        log = (src / "run.log").read_bytes()
        raw = (folder / "bundle.json").read_bytes()
        bundle = decode(raw)
        wrapped = tools.wrap_text(log, bundle["run_id"], key["task_given_in_prompt"],
                                  bundle["provenance"]["source"], codex)
        if codex:
            # The session added only this prompt-supplied criterion to wrap-text's output.
            wrapped["success_criteria"] = {"status": "known", "criteria": [key["criteria_given_in_prompt"] + "."]}
        require(tools.canonical(wrapped) == tools.canonical(bundle),
                f"log wrap or supplied task/criteria changed in {folder}")
    else:
        raw = (src / "bundle.json").read_bytes()
    path = folder / "report.json"
    result = replay(tools, path, raw, version="0.1.1")
    report = read(path)
    pointers = {r.get("pointer") for r in report["outcome"]["references"] if "event_id" not in r}
    if report["outcome"]["basis"] == "evaluator_observation":
        require(any(p and p.startswith("/evaluator/observations/") for p in pointers),
                "evaluator status alone cannot ground a verdict")
    if report["outcome"]["basis"] == "criteria_match":
        require("/success_criteria/criteria/0" in pointers and "/final_output/text" in pointers,
                "missing explicit criterion or answer citation in this case")
    result.update(outcome=report["outcome"]["status"], basis=report["outcome"]["basis"],
                  key_misses=key_misses(report, key))
    return result


def codex_trial(case, installed, files, threads):
    """Verify captured CLI evidence as data. Do not replay the model's shell commands."""
    root = HERE / "codex"
    run, output = root / "runs" / case, root / "outputs" / case
    require(sha((run / "receipt.json").read_bytes()) == RECORDED[case], f"modified receipt: {case}")
    r = read(run / "receipt.json")
    prompt = read(root / "prompts.json")[case]
    require(r["case"] == case and r["prompt_sha256"] == sha(prompt.encode()), "wrong case or prompt")
    expected = {f".agents/skills/{name}": digest for name, digest in files.items()}
    for src in (HERE / "e2e/inputs" / case).iterdir():
        expected[f"input/{src.name}"] = sha(src.read_bytes())
    require(r["zip_sha256"] == D25 and r["unchanged"] and r["initial_files"] == expected,
            f"project differs from frozen ZIP or inputs: {case}")
    require(r["exit_code"] == 0 and 0 < r["elapsed_s"] <= r["timeout_s"] == 480, f"bad launch: {case}")
    require(r["scanner"] == {"path_matches_install": True, "scope": "repo", "enabled": True,
                             "skills": 1, "errors": 0}, "missing project skill")
    require(all(r["preflight"].get(k) is True for k in (
        "chatgpt_login", "included_usage", "headroom", "denied_sibling_read", "denied_key_read")),
        "usage or isolation preflight failed")
    for filename, field in (("events.jsonl", "events_sha256"), ("cli.stderr", "cli_stderr_sha256")):
        require(sha((run / filename).read_bytes()) == r[field], f"{case}/{filename} changed")
    events = [json.loads(line) for line in (run / "events.jsonl").read_bytes().splitlines()]
    ids = [e["thread_id"] for e in events if e["type"] == "thread.started"]
    turns = [e["usage"] for e in events if e["type"] == "turn.completed"]
    require(len(ids) == len(turns) == 1 and ids[0] not in threads, "expected one fresh thread and turn")
    threads.add(ids[0])
    items = [e["item"] for e in events if e["type"] == "item.completed"]
    commands = [i for i in items if i["type"] == "command_execution"]
    result = {"seconds": r["elapsed_s"], "usage": turns[0], "commands": len(commands)}
    observed = {f"work/{p.name}": sha(p.read_bytes()) for p in output.iterdir()} if output.exists() else {}
    require(observed == r["outputs"], f"unexpected captured output: {case}")
    if not observed:
        require(not commands and any("code-mode host is disabled" in i.get("message", "")
                                     for i in items if i["type"] == "error"), "unexplained empty trial")
        return {**result, "infrastructure_failure": "code-mode host disabled"}
    commands_text = "\n".join(i["command"] for i in commands)
    require(all(x not in commands_text for x in ("expectations.json", "evaluation/", "FROZEN.sha256")),
            "unexpected key or repository reference")
    logs = [i["aggregated_output"].encode() for i in commands if i["exit_code"] == 0]
    for path in [installed / name for name in files if name.endswith(".md") and not name.endswith("INSTALL.md")] + [
            output / "evidence.json", output / "snapshot.json", run / "recheck.json"]:
        require(any(path.read_bytes() in text for text in logs), f"missing CLI evidence: {case}/{path.name}")
    required = [".agents/skills/" + SKILL, "scripts/trace_tools.py", "prepare ", "check-report ", "render "]
    if case == "case-c":
        required.append("wrap-text input/run.log")
    require(all(token in commands_text for token in required), f"missing packaged workflow: {case}")
    require(any(b'"ok": true, "out": "work/report.md"' in text for text in logs), f"missing render: {case}")
    result["check_command_exits"] = [c["exit_code"] for c in commands if "check-report " in c["command"]]
    return result


def archive_counts(tools):
    """Replay past runs without treating controls, copies or first drafts as additional trials."""
    raw = {read(p)["run_id"]: p.read_bytes() for p in (HERE / "fixtures").glob("*.json")}
    groups = {
        "source": [*(HERE / "pilot").glob("*-skill-*/report.json"), *(HERE / "skill-runs").glob("*/report.json")],
        "v0_zip": list((HERE / "e2e-v0/runs").glob("*/report.json")),
        "earlier_zip": list((HERE / "e2e/outputs").glob("*/report.json")),
        "examples": list((ROOT / "examples").glob("*/report.json")),
    }
    require([len(paths) for paths in groups.values()] == [13, 3, 3, 5], "incomplete historical corpus")
    totals = {}
    for name, paths in groups.items():
        results = []
        for path in paths:
            folder = path.parent
            if name != "source":
                for item in ("evidence.json", "snapshot.sha256"):
                    require((folder / item).is_file(), f"missing {item} in {folder}")
            if name == "earlier_zip":
                require((folder / "snapshot.json").is_file(), f"missing snapshot in {folder}")
            if name == "source":
                data = raw[read(path)["run_id"]]
            elif name == "v0_zip":
                data = (HERE / "e2e-v0/cases" / (folder.name.replace("case-", "e2e-") + ".json")).read_bytes()
            elif name == "earlier_zip":
                data = (folder / "bundle.json" if folder.name == "case-c" else
                        HERE / "e2e/inputs" / folder.name / "bundle.json").read_bytes()
            else:
                data = (folder / "bundle.json").read_bytes()
            version = "0.1.1" if name == "earlier_zip" or folder.name == "context-delivery" else "0.1.0"
            results.append(replay(tools, path, data, version=version))
        totals[name] = {"reports": len(results), "citations": sum(r["citations"] for r in results),
                        "excerpts": sum(r["excerpts"] for r in results),
                        "warnings": sum(len(r["warnings"]) for r in results)}
    first = HERE / "e2e-v0/runs/case-b-no-tools-success/report.first-write.json"
    draft = (HERE / "e2e-v0/cases/e2e-b-no-tools-success.json").read_bytes()
    totals["first_draft"] = replay(tools, first, draft, version="0.1.0", compare_md=False)
    controls = sorted((HERE / "pilot").glob("*-plain-*/report.json"))
    require(len(controls) == 6, "missing plain controls")
    rejected = {}
    for path in controls:
        report = read(path)
        data = raw[report["run_id"]]
        errors, _ = tools.check_report(report, json.loads(data), sha(data))
        require(errors == read(path.parent / "check.json")["errors"], f"changed control result: {path}")
        if errors:
            rejected[path.parent.name] = errors
    totals["plain_controls"] = {"reports": len(controls), "rejected": rejected}
    return totals


def verify(archive=ARCHIVE):
    verify_freezes()
    keys = read(HERE / "e2e/expectations.json")
    result = {"zip_sha256": D25, "claude": {}, "codex": {}}
    threads = set()
    with tempfile.TemporaryDirectory() as temp:
        installed = Path(temp) / ".agents/skills"
        tools, files = install(archive, installed)
        result["offline"] = archive_counts(tools)
        for case in ("case-a", "case-b", "case-c"):
            folder = HERE / "e2e-final/outputs" / case
            start = HERE / "e2e-final/runs" / f"{case}.zip-hash-at-start.txt"
            require(start.read_text().split()[0] == D25, f"Claude launch hash mismatch: {case}")
            require((folder / "installed-MANIFEST.txt").read_bytes() ==
                    (installed / SKILL / "MANIFEST.txt").read_bytes(), "Claude manifest mismatch")
            result["claude"][case] = frozen_case(tools, folder, case, keys[case])
            trial = codex_trial(case, installed, files, threads)
            if "infrastructure_failure" not in trial:
                trial.update(frozen_case(tools, HERE / "codex/outputs" / case, case, keys[case], codex=True))
                recheck = read(HERE / "codex/runs" / case / "recheck.json")
                require(recheck == {"ok": True, "warnings": trial["warnings"], "errors": [],
                                    "notice": tools.REFERENCE_NOTICE}, f"recheck mismatch: {case}")
            result["codex"][case] = trial
    result["all_completed_and_matched_fields"] = all(
        row.get("key_misses") == [] for host in ("claude", "codex") for row in result[host].values())
    return result


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--zip", type=Path, default=ARCHIVE)
    ap.add_argument("--require-all-cases", action="store_true")
    args = ap.parse_args(argv)
    try:
        result = verify(args.zip)
    except (OSError, KeyError, ValueError, TypeError, IndexError, AttributeError) as exc:
        print(f"Evidence replay failed: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(result, indent=2, sort_keys=True))
    return int(args.require_all_cases and not result["all_completed_and_matched_fields"])


if __name__ == "__main__":
    sys.exit(main())
