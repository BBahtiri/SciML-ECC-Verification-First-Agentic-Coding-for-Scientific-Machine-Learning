---
name: formulate-physics-problem
description: Turn a physics request into a validated problem spec with fields, units, equations, boundary and initial conditions, coupling and physics contracts, before any method is chosen or model is trained.
---

# Formulate Physics Problem

Write down what the physics is before deciding how to solve or learn it. The spec is the contract between the person, the method, the data and the audit: every later skill reads it instead of asking again.

## Procedure

1. Restate the request in one paragraph: the physical system, what is known, what must be predicted and why.
2. Copy the closest example as a starting point: `references/example-axial-bar.json` for a single field, `references/example-thermoelastic-bar.json` for coupled fields.
3. Fill every required section of `references/problem-spec.schema.json`:
   - physics families, spatial dimension, domain and a characteristic length with its unit;
   - steady, quasi-static or transient time, with start and end for transient problems;
   - every field with its kind and SI unit, and every parameter with value, unit and, where it varies, its range;
   - governing equations in strong form, constitutive relations with their validity limits;
   - boundary conditions by region, and initial conditions for every transient field;
   - for coupled physics, the coupled fields, one-way or two-way direction, the scheme if known, and the interface conditions.
4. Derive the dimensionless groups that control the response, and record their values.
5. Write the physics contracts now, before training, as `contracts` entries. Each states the requirement, the fields it applies to, how it is checked, the metric and tolerance, whether it needs a reference solution, and a deliberately broken model it must reject. Include at least one contract that needs no reference solution, and prefer boundary-condition, zero-input, superposition, symmetry, causality, conservation and admissibility checks that can be tested on predicted fields alone.
6. Record every assumption you could not confirm as an `openQuestions` entry instead of guessing.
7. Validate the spec: `python scripts/validate_spec.py SPEC.json`. A single contract can be checked with `python scripts/validate_spec.py --contract CONTRACT.json`. Fix every reported error.
8. Hand the spec to the next skill: a math explainer, method choice, data generation or the physics audit.

## Required Evidence

- A spec file that passes `scripts/validate_spec.py` with no errors.
- Units on every field, parameter and quantity; `1` for dimensionless values.
- A contract list fixed before any model is fitted, with a broken model named for each contract.
- Open questions listed explicitly, not hidden in defaults.

## Stop Conditions

Stop and ask when the governing equations, the boundary condition on any region, the units of a parameter or the direction of a coupling cannot be determined from the request or the repository.
