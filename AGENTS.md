<!-- BEGIN SCIML-ECC -->
# SciML-ECC Agent Instructions

This repository uses SciML-ECC: agentic coding workflows for scientific machine learning.

## Core Principle

Do not treat code execution, decreasing loss, or plausible plots as proof of correctness. Scientific machine learning changes require independent verification.

## Installed Profiles

- Core

## Available Agents

- Sciml Architect
- Numerical Verification Engineer
- Scientific Code Reviewer

## Standard Workflow

1. Map the physics, data, model, training, evaluation, and reporting flow.
2. State mathematical and numerical assumptions.
3. Make small, testable changes.
4. Add or update an independent verification check.
5. Report evidence, limitations, and unresolved risks.

## Verification Requirements

Use at least one relevant signal: analytical or manufactured solution, trusted numerical reference, boundary-condition error, residual norm, conservation check, gradient check, convergence study, or repeated-seed evidence.

## Commands

- /sciml:Onboard
- /sciml:Plan
- /sciml:Review
- /sciml:Verify

Project-specific rules belong in `.sciml-ecc/local-rules.md`. Detailed assets are under `.sciml-ecc/`.
<!-- END SCIML-ECC -->
