# `/sciml:review`

Review a diff, pull request, module, or implementation for SciML correctness.

## Workflow

1. Establish the intended behavior and governing scientific invariants.
2. Invoke the relevant domain agent plus the Scientific Code Reviewer.
3. Inspect equations, units, tensor semantics, gradients, data splits, loss reductions, metrics, and reproducibility.
4. Determine whether tests detect plausible scientific errors.
5. Check independent verification evidence.
6. Run narrow, relevant checks where available.

## Output

- blocking issues;
- scientific correctness issues;
- numerical risks;
- software/security risks;
- missing tests and documentation;
- suggested corrections;
- approve, conditional, or block recommendation.

Every finding must include evidence and consequence. Keep unrelated cleanup out of scope.
