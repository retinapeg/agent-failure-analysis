# Install Agent Failure Analysis 0.1.1

This is a review candidate. The installable ZIP is unchanged from the
Claude Code release check. Its internal INSTALL.md predates the Codex
trials. This companion records the tested **project-local** layout for
both hosts. The same ZIP is used for each.

The helper needs Python 3.11 or newer available as `python3`. It uses the
standard library and runs offline. A host model is needed for interpretation.
Use a synthetic or sanitised trace you are comfortable sharing with that host.

## Verify the download

From the source checkout, run `python3 scripts/build_release.py` and
`cd dist`. With the release files already in hand, start in their directory.

```sh
python3 --version
shasum -a 256 -c SHA256SUMS
```

The ZIP SHA-256 must equal
`0b93e7c01de2ebdbfb2a96001fb2b01b8e5100d7f902d6ff392552b51d8c4a9a`.
With just the ZIP and its sidecar, run
`shasum -a 256 -c agent-failure-analysis-0.1.1.zip.sha256`.
On systems with GNU coreutils, use `sha256sum -c` instead.
Keep LICENSE alongside the ZIP when redistributing.

## Choose one project install

From the target project's root, set the absolute path of the verified ZIP.
Use a clean destination. If an installation exists, stop and inspect it
before upgrading so that files from different versions cannot mix.

```sh
ZIP=/absolute/path/to/agent-failure-analysis-0.1.1.zip
```

**Codex** (CLI 0.177.3)

```sh
SKILLS=.agents/skills
mkdir -p "$SKILLS"
test ! -e "$SKILLS/agent-failure-analysis" && unzip -n "$ZIP" -d "$SKILLS"
```

**Claude Code** (2.1.280)

```sh
SKILLS=.claude/skills
mkdir -p "$SKILLS"
test ! -e "$SKILLS/agent-failure-analysis" && unzip -n "$ZIP" -d "$SKILLS"
```

In the same shell, verify the seven installed payload files and version.

```sh
(cd "$SKILLS" && shasum -a 256 -c agent-failure-analysis/MANIFEST.txt)
T="$SKILLS/agent-failure-analysis/scripts/trace_tools.py"
python3 "$T" --version
```

Expect `trace_tools 0.1.1 (afa-bundle/1, afa-report/1)`. Open a new session
in the project. For Codex, include the literal skill name in the prompt.

> Use the installed $agent-failure-analysis skill to investigate input/bundle.json.
> Read the evidence packet and snapshot. Separate observations from hypotheses.
> Check every citation and render the report. Write only under work/.

For Claude Code, ask for the same analysis of the recorded run. Choose a
fresh directory per run. To remove the skill, move just the extracted
`agent-failure-analysis/` folder out of the selected skills directory and
restart the host. The analysis files are separate.

## Optional conversion and checks

For an Agent Workflow Orchestrator text-only `team swarm export` file
(schema 1), use the standalone companion before starting analysis.
Use `--synthetic` for scripted data. Prompts, responses and host names may
be present. Inspect the converted file before giving it to a model.

```sh
mkdir -p input
python3 /absolute/path/to/awo_to_bundle.py export.json -o input/bundle.json
python3 "$T" validate input/bundle.json
```

The output directory must exist. For plain logs, give the host the task and
success criteria and state whether the log is synthetic. After analysis,
independently check the report in the same shell.

```sh
(cd work && shasum -a 256 -c snapshot.sha256)
python3 "$T" check-report work/report.json --snapshot work/snapshot.json --evidence work/evidence.json
```

Read the excerpts and warnings. A retry without a result leaves its outcome
unknown. A successful checker exit verifies references, while a person
must decide whether the interpretation follows. The helper does not run
proposed fixes or tests.

## Validation limits

Claude Code completed all three frozen cases on this exact ZIP. Of three
Codex launches, one stopped before tool access, one fully matched and one
overstated a finding despite correctly abstaining on the overall outcome.
Keep the normal Codex tool host enabled. The tests cover synthetic inputs.
Publication awaits human review.
