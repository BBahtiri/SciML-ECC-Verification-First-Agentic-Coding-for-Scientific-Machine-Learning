---
name: audit-autodiff-gradients
description: Audit first and higher automatic derivatives for graph continuity, variables, shapes, precision, and numerical agreement.
---

# Audit Autodiff Gradients

## Procedure

1. Identify every differentiated input, output channel, axis, and derivative order.
2. Trace graph construction and locate detach, conversion, mutation, or host-transfer boundaries.
3. Check dtype, device, batching, and mixed-partial shapes.
4. Evaluate analytical derivatives for a known function.
5. Compare representative values with scale-aware central finite differences.
6. Perturb coordinate ordering and channels to ensure tests detect mistakes.
7. Check non-finite values and unused gradients explicitly.

## Required Evidence

Report derivative formula, points, finite-difference step study, norm, tolerance, and known precision limitations.
