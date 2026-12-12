# Codex package compatibility protocol

This is an explicit invocation test against the existing 0.1.1 package. The
three inputs and their expectations were frozen at `8fe396c`. They are
development cases previously used on Claude. They are held out from the
trial projects, with no claim of novelty or statistical independence.

## Before inference

1. Verify `../e2e/FROZEN.sha256` and the D25 release SHA-256
   `0b93e7c01de2ebdbfb2a96001fb2b01b8e5100d7f902d6ff392552b51d8c4a9a`.
2. For each of A, B and C, create a fresh temporary project outside the
   source checkout. Unzip to `.agents/skills/`, copy only that case's
   input to `input/`, and hash all nine files. Keep keys, sibling cases,
   outputs and repository instructions outside. Use a fresh CLI home and
   the first-party CLI's existing ChatGPT login. Never copy credentials.
3. Check the CLI version, ChatGPT login, included usage permission, headroom
   and skill listing. Proceed only if the installed path is enabled at
   repository scope. Use a restricted filesystem profile with project
   writes, system runtime reads and disabled network for model tools. Check
   that the packaged helper runs and reads of a sibling canary and the
   source answer key are denied. These preflights run no inference.

## Trial budget

Run at most **three** foreground `codex exec` processes in order A, B, C.
One ephemeral thread and one prompt per case, 480 seconds per process,
no resumption, retries of a session, fallbacks to other models or paid API
access. Count a launch even when it produces no report. Stop on a failed
infrastructure or usage gate. In-session checker repairs are allowed and
counted. Request `gpt-6.3-astra` from the installed CLI catalogue. Distinguish
requested and reported model identifiers. Record usage and elapsed time
when available.

Use `--no-daemon`, `--ephemeral`, `--ignore-user-config`, `--ignore-rules`,
`--skip-git-repo-check` and `--json`. Force the ChatGPT login method, the
OpenAI provider and never-approve mode. Supply no API keys, provider
overrides, user plugins, memories, hooks, browser tools or subagents.
Send each string in [prompts.json](prompts.json) as a single argument.
The prefix names the skill, requests both evidence files and supplies
synthetic provenance for the log. The rest is the original Claude prompt.
This measures discovery by the scanner and use by explicit request.
Automatic selection from an unnamed prompt is outside this test.

## After each launch

Keep the first session's outputs and a compact record of tool actions,
checker attempts, usage and hashes. Omit private paths, credentials and
unrelated host data. Check installed files and inputs for changes. Record
failures even if the host exits successfully. Inspect access to packaged
references, use of the installed helper (including wrapping the log in C),
and reads of both evidence files. Check every report using the packaged
helper independently, regenerate the evidence packet from the original
bytes, and require an identical Markdown render. Recheck all frozen hashes.

Compare outcomes, bases, categories, divergence and regression status with
`../e2e/expectations.json` unchanged. Separately read each report for expected
observations, unsupported or prohibited claims, missing evidence and
causal overreach. A valid citation proves location and excerpt. The
reviewer decides whether it supports the interpretation. Record a failure
of a criterion as such, with infrastructure failures distinguished from
model errors. No result here authorises publication.
