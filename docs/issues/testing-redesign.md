# testing redesign

problem: the owner-approved testing reset
removes all behavioral tests, fixtures, evaluation data, and qualification runners.
the standing replacement remains separately scoped and unimplemented.

impact: `scripts/verify` establishes static and package-build evidence only.
it provides no standing jarvis behavioral regression coverage. native and worker
changes completed their authorized temporary integration/live proof, which
qualifies the recorded artifacts rather than later changes or the whole product.

evidence: the reset removes `tests/`, `eval/`, qualification scripts and helpers,
pytest dependencies, dependency-suite reruns, and ci's disposable postgres service.
