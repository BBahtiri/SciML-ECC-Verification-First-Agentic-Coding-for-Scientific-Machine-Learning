# `/sciml:plan`

Produce an implementation-ready plan for a SciML feature, fix, or refactor.

## Workflow

1. Restate the scientific goal and measurable acceptance criteria.
2. Identify affected equations, datasets, interfaces, configs, and artifacts.
3. Inspect the existing implementation and list constraints.
4. Present alternatives only when they materially change correctness, maintainability, or cost.
5. Select the smallest coherent approach.
6. Pair every implementation step with a focused software test and scientific verification check.
7. Identify risks, open questions, and expensive runs requiring approval.

## Output

Goal, assumptions, affected files, design options, recommendation, ordered steps, tests, verification plan, risks, and unresolved decisions.
