# Trial helpers from 12 December 2026

These three scripts preserve the working tools used for the [Codex compatibility study](../evaluation/codex/RESULTS.md). They are archived here as a group so the imports and repository-relative paths retain their original meaning. The trial scratch directory stays ignored.

The recorded three-launch allowance is exhausted. **Do not launch the trial again.** The live runner depends on private local trial state and can consume model usage. No such state or credentials accompany this source.

- The offline release check in clean_check.py expects the repository root as its working directory, the reviewed distribution in dist, and a populated local Python package cache.
- The live runner in run_codex.py records the checks for the last two cases. Its preflight can access the installed CLI account.
- The environment helper in trial_env.py handles temporary workspaces and relies on the operator's configured CLI login.

Use the [release review](../evaluation/RELEASE-REVIEW.md) for the supported offline build and replay. The recorded infrastructure failure in A and partial evidence in C remain part of that result.
