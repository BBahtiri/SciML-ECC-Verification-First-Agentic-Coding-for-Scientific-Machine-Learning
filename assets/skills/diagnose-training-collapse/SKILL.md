---
name: diagnose-training-collapse
description: Diagnose failed or unstable SciML training using controlled evidence on losses, gradients, samples, scaling, and optimizer state.
---

# Diagnose Training Collapse

## Required Inputs

Reproducible failing config, logs with per-term losses, model and optimizer code, samplers, dtype/device, checkpoint if available, and observed symptom.

## Procedure

1. Reproduce the symptom with a fixed seed and the smallest representative run.
2. Classify the symptom: NaN/Inf, flat loss, oscillation, one-term domination, boundary failure, poor generalization, or nondeterminism.
3. Check inputs and samples:
   - coordinate/field normalization;
   - interior/boundary separation;
   - density, duplicates, and domain coverage;
   - invalid parameter ranges.
4. Check autodiff:
   - correct `requires_grad`/JAX trace variables;
   - no detachment or host conversion;
   - finite higher derivatives;
   - consistent dtype/device.
5. Log raw/weighted losses and per-term parameter-gradient norms.
6. Inspect activations, outputs, gradients, and optimizer state for non-finite or saturated values.
7. Verify residual and boundary functions on a known field before changing training.
8. Run one-variable interventions in priority order: scaling, sampling, learning rate, precision, architecture, then optimizer schedule.
9. Record expected and observed signal for every intervention.

## Output Contract

Return symptoms, evidence, ranked hypotheses, minimal experiments, expected signals, and a conclusion. Mark unresolved hypotheses explicitly.

## Do Not

Do not launch a broad sweep or increase training time before verifying equations, gradients, data, and loss decomposition.
