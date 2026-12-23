---
name: audit-rollout-stability
description: Audit a neural operator, graph network, learned time stepper or any model that feeds its own output back, over long rollouts. Checks error growth, blow-up, drift of conserved quantities, lost or piled-up small scales, and whether the model beats assuming nothing changes. Use before reporting a one-step error or calling a rollout stable.
---

# Audit Rollout Stability

A one-step error says little about step 200. In the reference case the model with the smaller one-step error is the one that blows up, after 176 steps that look fine.

## Required Inputs

The trained stepper, reference trajectories from at least three unseen initial states, the number of steps it was trained over, the number of steps it will be used for, and the quantities the physics conserves or dissipates.

## Procedure

1. Fix the horizon before you run anything: at least ten training horizons, and at least the number of steps needed in use.
2. Roll the model out on its own output from the reference's initial state. Never feed it the reference again on the way.
3. State the invariants: total mass, momentum or charge as `conserved`, energy as `non-increasing` where nothing drives the system. Set each tolerance from the physics.
4. Write the file described in `references/rollout-format.md`, one file per physical field, and run `python scripts/check_rollout.py ROLLOUTS.json`.
5. Read the issues in this order: blow-up, invariants, small scales, error, baselines. A drift or a pile-up at small scales is usually the cause, the error its result.
6. For a chaotic system set `predictability_steps`. The error counts up to there. Invariants and the spectrum count to the end.
7. Look for the cause before you add training epochs. Check whether the model's receptive field covers the distance information travels in one step, whether the training states contain small scales, whether the update conserves what it should, and whether it was trained over several steps.
8. Run `python scripts/reference_case.py` when a check is in doubt. It trains one stable and two unstable steppers in seconds and catches six planted mistakes, all with a one-step error below 1%.

For a learned part inside a host solver, test the coupled run as well: `verify-fem-ml-deployment`. For a stepper on a mesh, use the stability gate of `implement-mesh-graph-surrogate` first.

## Required Evidence

- The checker's report over the full horizon: stable steps, error at several steps, invariants and spectrum per trajectory.
- The mean error of persistence next to the model's, and of a coarse solver where one exists.
- The one-step error only next to these, never alone.

## Stop Conditions

Stop when the reference itself breaks an invariant, when the reference is shorter than the horizon, or when the model loses to persistence. Do not extend a stability claim beyond the number of steps that were run.
