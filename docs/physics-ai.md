# Physics AI Layer

The physics AI layer adds three things to SciML-ECC: a router that picks the few skills a physics task needs, a problem spec that fixes equations, units and physics contracts before any model is trained, and explainer skills that teach the math behind the methods with every step checked.

## Install

```bash
sciml-ecc init --profile math-tutor --harness codex --yes
# or, for routing and problem specs only
sciml-ecc install-profile physics-ai-core
```

`math-tutor` extends `physics-ai-core`, which extends `core`.

## Skills

| Skill                       | What it does                                                                                       | Ships                                                                 |
| --------------------------- | -------------------------------------------------------------------------------------------------- | --------------------------------------------------------------------- |
| `physics-ai-router`         | Decides yes or no for each installed skill and loads at most three                                 | Routing table of task signals, skills and profiles                    |
| `formulate-physics-problem` | Writes a problem spec with fields, units, boundary conditions, coupling and contracts              | JSON Schema, two example specs, `validate_spec.py`                    |
| `explain-fem`               | Strong form to weak form, shape functions, element matrices, assembly, convergence                 | Explainer, SymPy derivation check, pure-Python bar reference case     |
| `explain-pinn-and-vpinn`    | Strong and weak residual losses, boundary handling, test functions and quadrature                  | Explainer, SymPy derivation check, pure-Python Poisson reference case |
| `explain-time-integration`  | Newmark and central difference, amplification matrices, stability limits, energy and period errors | Explainer, SymPy derivation check, pure-Python oscillator case        |

Skills can now ship `scripts/` and `references/` next to `SKILL.md`. The installer copies them into `.sciml-ecc/skills/<name>/`, and the catalog check fails when a `SKILL.md` cites a file that is not shipped.

## Problem Spec and Contracts

A problem spec (`references/problem-spec.schema.json` in `formulate-physics-problem`) records the physics family, dimension, domain, time dependence, fields with units, parameters, governing equations, boundary and initial conditions, coupling, dimensionless groups, data sources and quantities of interest.

Each physics contract states one property the model must satisfy, how it is checked, the metric and tolerance, and whether it needs a reference solution. Contracts are fixed before training or candidate search, and each names a broken model that should fail it, so the check is shown to bite. Contract kinds:

- boundary-condition, governing-equation, conservation, superposition, zero-input;
- symmetry, frame-invariance, causality, thermodynamic-admissibility, physical-bound;
- unit-consistency, coupling-consistency, resolution-convergence.

```bash
python .sciml-ecc/skills/formulate-physics-problem/scripts/validate_spec.py spec.json
```

## Explainer Structure

Every explainer follows the same eight parts: strong form with units and validity limits, derivation, symbolic check, algorithm, assumptions and limits, worked reference case, map to the person's code, and common mistakes linked to the check that catches each one. Each part can be given at three depths: intuition, engineer and researcher.

```bash
python .sciml-ecc/skills/explain-fem/scripts/check_derivation.py
python .sciml-ecc/skills/explain-fem/scripts/reference_case.py --spec spec.json
```

The symbolic checks need SymPy; the spec validator needs `jsonschema`; the reference cases use the Python standard library only. Each script prints a JSON report and exits non-zero when a check fails or a seeded mistake goes undetected. `examples/physics-ai-explainers` runs all of them in CI.

## Next Phases

1. Foundations: router, problem spec, contracts and three explainers (this release).
2. Physics audit skills and solver-generated reference data.
3. Multiphysics: thermo-mechanics, poro-mechanics, phase-field fracture and fluid-structure coupling.
4. A paired benchmark of agents with and without the skills.
5. Release and paper.
6. Optional: derivations and certificates checked in Lean 4.
