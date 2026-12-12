# Agent Workflow Orchestrator adapter

`scripts/awo_to_bundle.py` converts one local **`team swarm export RUN` JSON file**
to `afa-bundle/1`. The release copy is `dist/awo_to_bundle.py`. Both run
offline with Python 3.11+ and the standard library. The adapter stays outside
the skill ZIP so both hosts use the same tested skill.

## Convert a run

Use a private directory and a fresh output name. These commands assume a
project installation under `.agents/skills/`. For Claude Code, use
`.claude/skills/` instead. Replace the adapter path with
`dist/awo_to_bundle.py` when using the standalone copy.

```sh
umask 077
T=.agents/skills/agent-failure-analysis/scripts/trace_tools.py
python3 scripts/awo_to_bundle.py export.json -o bundle.json
python3 "$T" validate bundle.json
python3 "$T" prepare bundle.json --out audit
```

Add `--synthetic` to the conversion command for scripted or fabricated runs.
It defaults to false. To produce a report, give the skill `bundle.json` and
use a fresh working directory. The commands above validate and snapshot the
conversion without invoking a model.

**Privacy.** Treat the export, converted bundle and analysis as sensitive.
The bundle keeps prompts, responses, ledger events including host names,
and errors. It omits the resource table, worker accounting, native capture
metadata and raw streams. It does no general redaction. Inspect it before
giving it to a hosted model. The converter requests mode `0600` on POSIX and
refuses to overwrite existing output.

## What the bundle establishes

The supported format is the **schema 1** `text_only` graph returned by
`GraphLedger.export` in `src/agent_arena/control/swarm.py` at Agent Workflow
Orchestrator commit `9a10da8c2fd8286d1147ec89727b821b966790f9`. A graph
summary, JSON Lines event stream, SQLite file or native provider transcript
is insufficient. The converter limits input and output to 5,000,000 bytes
each and accepts at most 5,000 ledger events. It rejects oversize records
without selecting a subset.

| Source | Projection and interpretation |
|---|---|
| Graph | The objective becomes the task. The tool policy is prohibited. A public answer digest supplies the exact UTF-8 SHA-256 criterion. Absent a digest, criteria are unknown. |
| Events | Each ledger row keeps its timestamp and becomes `awo-<event id>` in ledger order. Coordinator actions are `log_line` events. There are no inferred agent tool calls. |
| `swarm.claim` | The converter checks the stored prompt against both recorded hashes and joins by attempt ID. This shows what the coordinator assembled. Delivery to the worker or model remains unproven. |
| `swarm.result` and `swarm.lease_expired` | Accepted responses are `assistant_message` events with the recorded response text. Rejections and expired leases are errors. An accepted response can still give the wrong answer. |
| `graph.final` | Only a completed selected node whose answer agrees with its accepted attempt supplies `final_output`. A recovered earlier branch may win. A missing final answer remains unavailable. |
| `swarm.check` | Each public receipt must agree with `graph.verification` and the recomputed answer digest. Only the selected attempt's receipt supplies the evaluator verdict. Earlier failed checks stay in the event timeline. A run with no selected receipt has no evaluator verdict. |

Inspect `snapshot.json` for the full claim at `/content/prompt`, the
result's `/content/record`, and any rejected `/content/response`. These
fields are absent from the compact timeline in `evidence.json`. Match
concurrent attempts by ID. Never assume that adjacent events belong together.

Keep the original export for comparison. `provenance.original_sha256`
identifies the original bytes. The report cites the **converted snapshot**
whose SHA-256 is recorded by `prepare`. The projection does not authenticate
the exporter or establish why a model acted as it did.

## Offline replay on 2026-12-12

Four scripted exports in `experiments/desktop-offline/confirmation.zip`
record implementation commit `95acfa780da3d347d11b3f6ef247a51f91105f37`.
The ledger and CLI schema files were unchanged at the checkout above.
The original records remain in the Orchestrator project.

All four conversions passed the packaged 0.1.1 `validate` and `prepare`
commands with zero warnings under Python 3.13.15. Independent checks matched
all 46 events, 12 attempts and 12 public receipts to the source, including
prompt hashes, response text, selected answers and verdicts. Each snapshot
equalled the converted file byte for byte. This tests interoperability with
the scripted coordinator. No provider ran during replay.

| Arm | Attempts | Events | Checks | Graph state | Selected verdict |
|---|---:|---:|---:|---|---|
| one-no-repair | 2 | 8 | 2 | failed | fail |
| two-no-repair | 3 | 11 | 3 | failed | fail |
| one-repair | 3 | 12 | 3 | verified | pass |
| two-repair | 4 | 15 | 4 | verified | pass |

SHA-256 values below identify the uncompressed inputs.

```text
49e0dbd2c9ef3886249ae8c7f94c369eea25522f19d7c2465e8d9068c20c8ce3  one-no-repair/export.json
6110c448cdd484ebba1a938fb57d4ab6c13303f079d992dbcc13669b94504808  two-no-repair/export.json
ba0eb5b2ab8a9e63a5e2a86ea4bd817bc3593a7ffd6865c7a825efe0d90800a6  one-repair/export.json
b6dc9bd7cf1a2eeb91aa04518ebd7c0eb9b29e0b370883acdd270a323ed31516  two-repair/export.json
```

### Reproduce with a local Orchestrator checkout

Run this from the Agent Failure Analysis repository after building the ZIP.
Adjust the first path if the other checkout is elsewhere. The replay uses
temporary directories and prints only the arm, counts, verdict and input hash.

```sh
python3 - <<'PY'
from hashlib import sha256
import json, subprocess, sys
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile

source = Path("../agent-workflow-orchestrator/experiments/desktop-offline/confirmation.zip")
package = Path("dist/agent-failure-analysis-0.1.1.zip")
adapter = Path("scripts/awo_to_bundle.py")
assert sha256(source.read_bytes()).hexdigest() == "5f2e6070eb4f008d563fb68c678ec633f89cc6b2525f5c67fb681938dd4d844f"
assert sha256(package.read_bytes()).hexdigest() == "0b93e7c01de2ebdbfb2a96001fb2b01b8e5100d7f902d6ff392552b51d8c4a9a"

def run(*args):
    return subprocess.check_output([sys.executable, "-I", *args])

with TemporaryDirectory() as tmp, ZipFile(source) as cases, ZipFile(package) as skill:
    skill.extractall(tmp)
    helper = Path(tmp) / "agent-failure-analysis/scripts/trace_tools.py"
    for arm in ("one-no-repair", "two-no-repair", "one-repair", "two-repair"):
        folder = Path(tmp) / arm
        folder.mkdir()
        raw = cases.read(arm + "/export.json")
        original = json.loads(raw)
        graph = original["graph"]
        src, dst, work = folder / "export.json", folder / "bundle.json", folder / "work"
        src.write_bytes(raw)
        run(adapter, src, "--synthetic", "-o", dst)
        valid = json.loads(run(helper, "validate", dst))
        ready = json.loads(run(helper, "prepare", dst, "--out", work))
        assert valid["ok"] and ready["ok"] and not valid["warnings"] and not ready["warnings"]
        assert (work / "snapshot.json").read_bytes() == dst.read_bytes()
        assert valid["sha256"] == ready["sha256"] == sha256(dst.read_bytes()).hexdigest()
        bundle = json.loads(dst.read_bytes())
        digest = sha256(raw).hexdigest()
        assert bundle["provenance"]["original_sha256"] == digest
        assert [e["id"] for e in bundle["events"]] == [f"awo-{e['id']}" for e in original["events"]]
        final = next(n for n in graph["nodes"] if n["id"] == graph["final"])
        answer = final["result"]["answer"]
        assert bundle["final_output"]["text"] == answer
        obs, = bundle["evaluator"]["observations"]
        assert json.loads(obs["text"])["artifact"] == final["attempt_id"]
        passed = sha256(answer.encode()).hexdigest() == graph["answer_sha256"]
        assert obs["verdict"] == ("pass" if passed else "fail")
        print(arm, len(original["attempts"]), valid["event_count"],
              len(graph["verification"]), obs["verdict"], digest)
PY
```
