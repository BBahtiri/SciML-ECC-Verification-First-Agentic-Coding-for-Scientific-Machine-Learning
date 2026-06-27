---
name: sciml-repo-onboarding
description: Map an unfamiliar SciML repository, its scientific workflow, reproducibility state, and highest-risk gaps before making changes.
---

# SciML Repository Onboarding

## Required Inputs

Repository root and the user goal. Ask for missing papers or external datasets only when they are necessary to interpret the code.

## Procedure

1. Inspect package metadata, dependency locks, configs, entry points, tests, examples, and CI.
2. Identify languages and frameworks without assuming one framework owns the workflow.
3. Trace one representative execution path:
   - input data or sampling;
   - preprocessing and normalization;
   - model construction;
   - governing equations or learned operator;
   - loss/objective assembly;
   - optimization;
   - checkpointing;
   - evaluation and reports.
4. Map scientific concepts to files and functions. Record equations, fields, coordinates, units, and tensor shapes where visible.
5. Find reproducibility controls: seeds, deterministic options, configs, environment capture, run IDs, and artifact layout.
6. Find verification evidence: analytical/manufactured solutions, numerical references, conservation checks, gradient checks, error norms, refinement, and seed repeats.
7. Run only documented, low-cost checks unless the user authorizes expensive work.
8. Rank gaps by likelihood of producing a scientifically wrong result, not by cosmetic code quality.

## Output Contract

Return:

- repository map;
- stack and entry points;
- end-to-end training/evaluation flow;
- existing tests and verification;
- reproducibility status;
- prioritized scientific, numerical, and software risks;
- three to seven concrete next tasks.

## Stop Conditions

Do not modify code during onboarding unless explicitly asked. Escalate when equations, datasets, reference conventions, or expected units cannot be established from repository evidence.
