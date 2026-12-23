---
name: review-sciml-pr
description: Review a SciML change for scientific correctness, numerical risk, reproducibility, software quality, tests, and documentation.
---

# Review SciML Pull Request

## Required Inputs

Change request, complete diff, relevant equations or paper, test output, configs, and verification artifacts.

## Procedure

1. State the intended scientific behavior and invariants.
2. Trace each changed equation, metric, transform, dataset split, and constraint to its source.
3. Inspect neighboring call paths needed to understand shapes, units, dtype/device, and control flow.
4. Check:
   - derivative variables and graph continuity;
   - coordinate and channel ordering;
   - signs, normals, sources, and scaling;
   - data leakage and normalization;
   - loss reductions and metric definitions;
   - seed/config/artifact reproducibility;
   - checkpoint and public-interface compatibility.
5. Evaluate tests by asking which plausible scientific mistakes they would catch. For changed solvers, residuals and losses, let `audit-test-suite` answer it.
6. Require independent verification for changed scientific behavior.
7. Run the narrowest applicable checks and distinguish observed output from inference.
8. Report findings by severity with file/line evidence and a concrete correction.

## Output Contract

Return:

- blocking issues;
- scientific correctness issues;
- numerical risks;
- software and security risks;
- missing tests;
- missing documentation;
- approval, conditional approval, or block recommendation.

## Review Discipline

Do not report unrelated pre-existing style issues as findings. Do not approve because CI is green. Do not claim a defect without a reproducible path or coherent technical argument.
