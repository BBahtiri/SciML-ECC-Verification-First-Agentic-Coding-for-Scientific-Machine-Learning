---
name: paper-to-implementation
description: Convert a SciML paper into an implementation-ready plan with equation traceability, assumptions, validation, and open questions.
---

# Paper to Implementation

## Required Inputs

Paper or complete technical description, target repository, intended reproduction level, and available compute/data.

## Procedure

1. Define the target: conceptual reproduction, metric reproduction, or exact experimental reproduction.
2. Build a symbol table with meaning, shape, units, domain, and code name.
3. Create an equation map containing:
   - paper equation or section;
   - normalized residual/objective form;
   - inputs and outputs;
   - derivative order;
   - planned module/function;
   - planned test.
4. Extract architecture, preprocessing, sampling, initialization, optimizer schedule, stopping rule, and evaluation protocol.
5. Separate explicit paper facts from inferred details. List all missing hyperparameters and ambiguous conventions.
6. Record intentional deviations and their expected effect.
7. Map work to existing repository modules; avoid creating a parallel architecture.
8. Define validation before implementation:
   - local equation tests;
   - exact or manufactured cases;
   - baseline/reference comparison;
   - published metric tolerance;
   - seed and hardware reporting.
9. Break implementation into independently verifiable increments.

## Output Contract

Produce a paper summary, symbol table, equation-to-code matrix, module plan, pseudocode, configuration table, validation plan, deviations, open questions, and ordered tasks.

## Failure Checks

Flag missing train/test split rules, normalization leakage, undocumented boundary conditions, metrics computed differently from the paper, unavailable data, and claims that cannot be reproduced within the stated compute budget.
