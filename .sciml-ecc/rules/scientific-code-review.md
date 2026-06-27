# Scientific Code Review

Review scientific changes across five dimensions:

1. **Mathematics:** equations, signs, units, coordinate systems, boundary/initial conditions, assumptions, and source traceability.
2. **Numerics:** shapes, scaling, conditioning, discretization, stability, convergence, gradients, dtype, and device.
3. **Data and experiments:** split integrity, normalization leakage, seeds, configs, baselines, metrics, hardware, and artifacts.
4. **Software:** focused interfaces, explicit errors, tests, compatibility, performance evidence, and maintainability.
5. **Verification:** an independent reference, defined norms and tolerances, and evidence that plausible mistakes fail.

Classify findings as blocking, high, medium, or low. Include file/line evidence, consequence, and a concrete remedy. Do not block on unrelated refactors or subjective style.
