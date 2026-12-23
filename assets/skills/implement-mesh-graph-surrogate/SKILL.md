---
name: implement-mesh-graph-surrogate
description: Implement a graph network surrogate on finite element meshes, with mesh-to-graph conversion, relative-position features, conservative messages, a stability gate before every rollout and rollout checks for drift, conservation and energy.
---

# Implement Mesh Graph Surrogate

Use when a learned simulator steps a field forward on an unstructured mesh, such as a MeshGraphNet-style model, and the meshes differ between training and use.

## Procedure

1. Write the spec with `formulate-physics-problem`: fields, units, boundary conditions, conserved quantities and the energy or dissipation law.
2. Build the graph from the mesh: nodes with their dual volumes, one edge per element side in each direction, boundary nodes marked by type. Keep the conversion in one tested function.
3. Use relative geometry only (edge offsets and lengths, never absolute coordinates), so the model is translation invariant. Add rotation-invariant features or augmentation for rotations.
4. Write the update in flux form: an antisymmetric message per edge, divided by the receiving node's volume. Then the conserved total holds exactly, not only on average.
5. Make the time step an input or fix it per mesh, and gate every rollout on stability: estimate the stiffest mode of the learned step (power iteration on the linearised step) and keep its amplification below one. Refined meshes shrink the stable step.
6. Evaluate rollouts, not only single steps: error over the horizon, conserved-quantity drift, energy growth, on the training mesh, on unseen meshes and on a refined mesh. `audit-rollout-stability` checks recorded rollouts against persistence, invariants and the spectrum.
7. Audit the rollout with `run-physics-audit` and its conservation, causality and bound contracts.
8. Run `python scripts/reference_case.py` when a feature or update choice is in doubt; it shows each failure on a one-dimensional heat equation in seconds.

## Required Evidence

- The mesh-to-graph conversion with its features, and a translation test showing no change when the mesh moves.
- The stability gate on each evaluation mesh: largest stable time step and the time step used.
- Rollout error, conserved-quantity drift and energy history over the full horizon, per mesh.

## Stop Conditions

Stop when a feature uses absolute coordinates without a stated reason, when the update is not in flux form for a conserved quantity, or when a rollout mesh fails the stability gate.
