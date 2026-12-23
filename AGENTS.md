# Working on This Repository

This repository holds a library of agent skills for physics AI and the `sciml-ecc` command-line tool that installs them.

## Layout

- `assets/`: the library. `skills/` is the source of truth; `agents/`, `rules/`, `commands/`, `hooks/` and `profiles/` build on it.
- `src/`: the TypeScript CLI. `tests/`: its tests.
- `examples/`: small Python projects whose tests run the scripts that the skills ship.
- `evals/cases/`: mutation cases, each one a scientific mistake an agent should catch.
- `docs/`: user documentation.

## Checks

```bash
npm ci
npm run check
```

`npm run check` runs formatting, lint, build, catalog validation and the CLI tests. The example tests need Python 3.12 with `pytest`, `sympy` and `jsonschema`; run `python -m pytest` inside each `examples/` directory that you affect.

## Release

1. Set the new version in `package.json`, `package-lock.json`, `src/core/version.ts` and `docs/installation.md`, and give the changes a version heading in `CHANGELOG.md`. A test checks that they agree.
2. Merge, then publish a GitHub release with the tag `v<version>`. The `publish` workflow puts it on npm.

## Rules

- A running script, a falling loss or a plausible plot is not evidence. Back every scientific claim with an independent check: an exact or manufactured solution, a trusted reference, a conservation law, a gradient check or a convergence study.
- A skill that ships a script also ships a planted mistake that the script must catch.
- Every new skill goes into at least one profile and into `docs/skills.md`; every new profile goes into `docs/profiles.md`. The tests check both lists.
- Keep skills independent of any one AI provider, solver or framework.
- Record user-visible changes in `CHANGELOG.md`.
