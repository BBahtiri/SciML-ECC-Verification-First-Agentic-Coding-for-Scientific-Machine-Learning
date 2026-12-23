---
name: write-benchmark-report
description: Produce a decision-grade SciML benchmark report covering accuracy, generalization, runtime, memory, baselines, and reproducibility.
---

# Write Benchmark Report

## Procedure

1. State the decision, problem, dataset/reference, methods, and exclusions.
2. Define metrics, workloads, splits, seeds, hardware, warm-up, and synchronization.
3. Report accuracy, boundary or physics errors, runtime, peak memory, and generalization together.
4. Include relevant baselines and ablations with matched settings. Check every speedup with `audit-speedup-claim` before it goes in.
5. Report dispersion, failed runs, and limitations.
6. Link configs, raw metrics, environment, and artifact identifiers. Tie every number to its runs with `keep-claim-ledger`.

## Output

Problem, methods, references, metrics, run matrix, results, interpretation, limitations, and reproduction instructions.
