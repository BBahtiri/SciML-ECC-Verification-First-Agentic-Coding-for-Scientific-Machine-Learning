# Changelog

## Unreleased

- Add the `physics-ai-core` profile with the `physics-ai-router` and `formulate-physics-problem` skills.
- Add a physics problem spec schema with thirteen kinds of physics contracts, two example specs and a validator.
- Add the `math-tutor` profile with `explain-fem`, `explain-pinn-and-vpinn` and `explain-time-integration`, each with a SymPy derivation check, a pure-Python reference case and seeded mistakes that must be detected.
- Install the `scripts/` and `references/` files a skill ships, and fail the catalog check when a skill cites a file it does not ship.
- Add the `physics-ai-explainers` example, run in CI with SymPy and jsonschema.

## 0.3.0

- Add manifest schema migration and profile composition.
- Add safe update planning, conflict classification, backups, and strict doctor checks.
- Add VPINN, FEM-ML, inverse-problem, computational-mechanics, HPC, paper-reproduction, constitutive, multiphysics, atomistic, molecular-graph, and expanded neural-operator profiles.
- Add neutral research provenance and mutation-based evaluation cases.
- Add declarative content packs and contributed custom profiles.
- Add disabled-by-default instruction hooks.
- Add Continue, OpenCode, Windsurf, and Gemini harness adapters.
- Add four lightweight scientific verification examples.

## 0.1.0

- Initial TypeScript CLI, core/PINN/operator profiles, safe installation, doctor, and generic/Claude/Cursor/Codex exports.
