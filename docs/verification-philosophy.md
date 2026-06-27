# Verification Philosophy

## No Scientific Claim Without Verification

Code execution establishes only that one path executed. Training loss measures an optimization objective, not necessarily physical or predictive error. Smooth plots can hide sign, shape, sampling, scaling, and boundary mistakes.

SciML-ECC distinguishes:

- **code verification:** was the mathematical model implemented correctly?
- **solution verification:** was the numerical problem solved accurately?
- **validation:** does the model represent the physical system for its intended use?

Evidence should be independent of the implementation under test. Appropriate signals include exact or manufactured solutions, trusted numerical references, conservation laws, boundary errors, derivative checks, refinement studies, and repeated seeds.

Every check needs a defined problem, metric, sampling region, tolerance, configuration, and limitation. A failed or unavailable check is part of the result, not something to omit from the report.
