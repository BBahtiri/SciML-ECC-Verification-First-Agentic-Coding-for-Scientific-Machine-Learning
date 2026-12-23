# Roadmap

## Next

- Optional derivations and certificates checked in Lean 4
- Additional climate, fluids, biology and differentiable-simulation profiles
- Pack removal and version-to-version migration
- Signed remote pack registries with transparent trust metadata
- Stable v1 manifest and pack compatibility guarantees

## Delivered in v0.4

- Skill routing, physics problem specs with contracts, method choice and framework mapping
- Physics audits that run the contracts against any model, conformal uncertainty, and solver data with convergence checks
- Claim audits for speedups, residuals, long rollouts, models that learned the error of their solver, and fine-tuned foundation models
- A triage for PINNs that do not train, tested on networks whose failure is known
- A test of the tests: wrong versions of the physics code, one at a time, to see which of them a test suite notices
- A gate for finished solver runs and a ledger that ties every reported number to its runs
- Scripts that derive manufactured solutions, measure the order of convergence and find split leakage in trajectories
- Explainers for FEM, PINN and VPINN, time integration and multiphysics coupling, each checked symbolically
- First release under the name Physics AI Skills and first version on npm
- Skills, commands and roles that Claude Code, Codex, Cursor, Continue, OpenCode, Windsurf and Gemini CLI load by themselves
- Multiphysics coupling for thermo-mechanics, poro-mechanics, phase-field fracture and fluid-structure interaction, with coupled and mesh graph surrogates and MOOSE as a reference solver

## Delivered in v0.3

- Safe manifest migration and managed updates
- Expanded scientific domain profiles
- Provenance records and evaluation cases
- Declarative community packs and custom profiles
- Disabled-by-default instruction hooks
- Adapters for eight coding agents
- Lightweight verification examples
