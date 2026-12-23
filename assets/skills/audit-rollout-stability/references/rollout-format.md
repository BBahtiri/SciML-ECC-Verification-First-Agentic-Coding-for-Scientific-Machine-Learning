# Rollout File

```json
{
  "training_horizon": 1,
  "deployment_steps": 12,
  "error_limit": 0.1,
  "periodic": true,
  "invariants": [
    { "name": "mass", "kind": "conserved", "tolerance": 0.001 },
    {
      "name": "energy",
      "kind": "non-increasing",
      "power": 2,
      "tolerance": 0.001
    }
  ],
  "trajectories": [
    {
      "name": "seed 7",
      "reference": [
        [1.0, 1.2],
        [1.0, 1.1]
      ],
      "prediction": [
        [1.0, 1.2],
        [1.0, 1.1]
      ]
    }
  ]
}
```

The states above are cut short to show the nesting: one list per step, one number per grid point, with the initial state first. A state needs at least 8 values. From an array of shape (steps + 1, points), write `array.tolist()`.

## Fields

| Field                  | Meaning                                                                                                                                                          |
| ---------------------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `training_horizon`     | Steps the model was unrolled over during training; 1 for one-step training.                                                                                      |
| `deployment_steps`     | Steps needed in use. The audit needs the larger of this and ten training horizons.                                                                               |
| `error_limit`          | Largest accepted error, relative to the reference's fluctuations.                                                                                                |
| `predictability_steps` | Chaotic systems only: the step up to which the pointwise error counts.                                                                                           |
| `periodic`             | `true` when the last axis is periodic. Otherwise a window is applied before the spectrum is taken.                                                               |
| `line_length`          | Points along the last axis of a flattened 2D or 3D state. The spectrum is taken along that axis and summed over all lines. Default: the whole state is one line. |
| `invariants[]`         | `kind` is `conserved` or `non-increasing`; the quantity is the weighted mean of the field to the given `power`. `weights` are cell volumes, equal by default.    |
| `prediction`           | May be shorter than the reference and may contain NaN or infinity after a blow-up.                                                                               |
| `baseline`             | Optional: a second forecast to beat, such as a coarse solver.                                                                                                    |

## What Is Measured

- **Error:** root mean square difference, divided by the root mean square of the reference's deviation from its mean over space and time. A large constant offset, such as 300 K, therefore cannot make the error look small.
- **Stable steps:** the last step before the state becomes non-finite, exceeds ten times the reference's largest amplitude, or passes the error limit.
- **Persistence:** the initial state kept for the whole rollout. A model of a slow process has to beat it to be worth anything.
- **Invariants:** `conserved` takes the largest distance from the initial value, `non-increasing` the largest rise in one step. Both are divided by the initial value, or by the size of the fluctuations if that is larger. The reference's own violation is printed next to the model's.
- **Spectrum:** energy per octave of wavenumbers at the last finite step, model over reference. A ratio above 3 is a pile-up, below 1/3 a loss. Octaves with less than one millionth of the energy in both are ignored.
- **Growth:** when an exponential describes the errors of the second half better than a power law, the report gives the doubling time and the step at which the limit would be reached. This is a warning: for a chaotic system it is expected.

## Issue Codes

| Code                                            | Usual cause                                                                                                 |
| ----------------------------------------------- | ----------------------------------------------------------------------------------------------------------- |
| `horizon-too-short`                             | The rollout ends before an instability can show.                                                            |
| `unstable`, `spectrum-pile-up`                  | Receptive field shorter than the step, no small scales in the training states, aliasing, one-step training. |
| `spectrum-lost`                                 | Too few modes or a smoothing loss; the error may still look acceptable.                                     |
| `invariant-drift`                               | The update is not in conservative form.                                                                     |
| `error-above-limit`                             | Accumulated error; check phase speed before amplitude.                                                      |
| `worse-than-persistence`, `worse-than-baseline` | The time step is so short that the model's bias exceeds the change per step.                                |
| `different-initial-state`                       | Normalisation or indexing error in the evaluation.                                                          |
