# `/sciml:verify`

Design, implement, or run independent verification for a SciML claim.

## Workflow

1. State the exact claim, problem definition, domain, and configuration.
2. Inventory current evidence and identify what is not independent.
3. Use the Numerical Verification Engineer to choose analytical, manufactured, trusted numerical, conservation, gradient, refinement, or seed-repeat checks.
4. Define metrics, sampling regions, tolerances, dtype, and expected behavior.
5. Implement the smallest useful automated check when requested.
6. Run affordable checks and preserve raw evidence. Use `audit-test-suite` to see which mistakes the automated checks would miss.
7. Classify the result and document limitations.

## Output

Current verification status, missing artifacts, test design, reference source, metrics, thresholds, observed evidence, implementation tasks, and pass/conditional/block status.
