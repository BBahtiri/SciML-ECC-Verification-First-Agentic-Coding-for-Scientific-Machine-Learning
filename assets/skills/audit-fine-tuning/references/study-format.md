# Study File

`python scripts/reference_case.py --example good` prints a complete file. In short:

```json
{
  "stage": "result",
  "dataset": "own channel simulations",
  "pretraining": {
    "datasets": ["periodic box flows"],
    "covers": {
      "equation": ["incompressible Navier-Stokes", "compressible Euler"],
      "boundary": ["periodic"],
      "field": ["velocity", "pressure"],
      "time_step": 0.05,
      "horizon": 1,
      "cells": 128,
      "reynolds": { "min": 100, "max": 1000 }
    }
  },
  "target": {
    "equation": "incompressible Navier-Stokes",
    "boundary": ["periodic", "wall"],
    "field": "velocity",
    "time_step": 0.05,
    "horizon": 1,
    "cells": 128,
    "reynolds": { "min": 500, "max": 2000 }
  },
  "cases": [
    { "name": "box", "boundary": "periodic", "reynolds": 500 },
    { "name": "channel", "boundary": "wall", "reynolds": 1200 },
    { "name": "fast channel", "boundary": "wall", "reynolds": 2000 }
  ],
  "models": {
    "fine_tuned": {
      "samples": 50,
      "steps": 2000,
      "settings_tried": 5,
      "runs": [
        { "box": 0.011, "channel": 0.021, "fast channel": 0.034 },
        { "box": 0.012, "channel": 0.019, "fast channel": 0.031 },
        { "box": 0.01, "channel": 0.022, "fast channel": 0.036 }
      ]
    },
    "from_scratch": {
      "samples": 50,
      "steps": 2000,
      "settings_tried": 5,
      "runs": [
        { "box": 0.044, "channel": 0.052, "fast channel": 0.071 },
        { "box": 0.039, "channel": 0.055, "fast channel": 0.066 },
        { "box": 0.047, "channel": 0.049, "fast channel": 0.079 }
      ]
    },
    "small": {
      "samples": 50,
      "steps": 5000,
      "settings_tried": 5,
      "runs": [
        { "box": 0.061, "channel": 0.043, "fast channel": 0.058 },
        { "box": 0.066, "channel": 0.041, "fast channel": 0.063 },
        { "box": 0.059, "channel": 0.045, "fast channel": 0.055 }
      ]
    },
    "persistence": {
      "runs": [{ "box": 0.31, "channel": 0.18, "fast channel": 0.24 }]
    }
  }
}
```

| Field                  | Meaning                                                                                                                                                                         |
| ---------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `stage`                | `plan` before training, without `models`. `result` afterwards. Default `result`.                                                                                                |
| `pretraining.datasets` | Names of all datasets the model was pretrained on.                                                                                                                              |
| `pretraining.covers`   | What these data contain. A name, a list of names, a number, or a range with `min` and `max`. `null` means that nobody knows, and counts as not covered.                         |
| `target`               | The same properties for the use you have in mind. `equation`, `boundary`, `field`, `time_step`, `horizon` and `cells` are required. Add others that matter, such as `reynolds`. |
| `steady`               | Optional. `true` for a problem without time. Then `time_step` and `horizon` are not needed, and `persistence` holds the error of predicting the mean of the training answers.   |
| `cases`                | Test cases. A property may be left out if the target has only one value for it. To judge fields separately, write one case per field.                                           |
| `dataset`              | Where the test cases come from, for all cases or in a single case. Use the same spelling as in `pretraining.datasets`.                                                          |
| `samples`, `steps`     | Training samples and optimizer steps of each trained model.                                                                                                                     |
| `settings_tried`       | How many settings, such as learning rates, were compared before this one was chosen.                                                                                            |
| `runs`                 | One entry per repetition, with the error for every case. Any error that is not negative works, if all models use the same one.                                                  |

Give times and lengths in the units the pretrained model works in. If you rescale your data to its grid and time step, compare the rescaled values.

A name match cannot find test data that were copied under another name. If you have access to the pretraining data, compare the arrays with the checker of `design-path-dependent-splits`. The same checker covers leaks between your own training and test samples.

## What Is Computed

The error of a run is the geometric mean over the cases. Every case then has the same weight, also when the errors differ by orders of magnitude. The error of a model is the median of its runs.

Whether the fine-tuned model is really better is decided by the order of the runs, with an exact rank test. The report gives the probability that equally good models produce such an order as `chance`. It must be at most 5%. With three runs each, this means that all runs of the fine-tuned model have to be better than all runs of the other one.

For every part of the target that the pretraining does not cover, the same comparison is made on the test cases in that part alone, with the medians. The end of a range counts as tested if a case lies within 10% of the range from it.

## Issues

| Code                       | When                                                                                                    | What to do                                                                                                                           |
| -------------------------- | ------------------------------------------------------------------------------------------------------- | ------------------------------------------------------------------------------------------------------------------------------------ |
| `coverage-not-stated`      | A property of the target is missing in `pretraining.covers`, or `pretraining.datasets` is empty         | Look it up. If it is not published, inspect the data, or write `null` and test the whole range.                                      |
| `target-not-tested`        | A name or the end of a range in the target has no test case                                             | Add the case, or make the target smaller.                                                                                            |
| `test-data-in-pretraining` | Test cases come from a pretraining dataset. They are left out of all comparisons                        | Test on data that the model cannot have seen.                                                                                        |
| `baseline-missing`         | Persistence, the small model or the network trained from scratch is missing                             | Add it.                                                                                                                              |
| `baseline-had-less-budget` | A baseline had fewer samples, steps or tried settings than the fine-tuned model                         | Train it again with the same budget.                                                                                                 |
| `repeated-run`             | Two runs of a model have identical errors                                                               | Give every run its own random start and training samples.                                                                            |
| `too-few-runs`             | The fine-tuned model is ahead, but so few runs cannot show it                                           | Make at least three runs of each trained model.                                                                                      |
| `worse-than-persistence`   | At least one run has a larger error than persistence                                                    | Predict the change instead of the state, use a longer time step, or fine-tune longer.                                                |
| `no-gain-from-pretraining` | Training from scratch is as good, or the runs overlap too much                                          | Make more runs if the difference would matter. Otherwise say that pretraining did not help here.                                     |
| `small-model-as-good`      | The small model is as good, or the runs overlap too much                                                | Use the small model.                                                                                                                 |
| `gap-not-bridged`          | Where the pretraining does not cover the target, a baseline is at least as good as the fine-tuned model | Look at what is different there. For walls, change the padding or the boundary input. Otherwise add training samples from this part. |

## How It Was Tested

- `python scripts/reference_case.py --table 40`: six of the seven planted mistakes are found in 40 of 40 sets of random fields, pretraining on another physics in 39. The study without mistakes passes in 40 of 40.
- Convolutional networks in PyTorch, not shipped: pretrained on the periodic Burgers equation, fine-tuned on the damped Burgers equation with and without walls, five runs of each model, 16 studies. Every verdict was the same on 60 new test cases with five new runs.
  - With the field mirrored at the walls, fine-tuning is 3.7 to 5.7 times better than training from scratch in all eight studies, with 8 and with 128 samples.
  - With circular padding the gain is gone in all four studies. The fine-tuned model has an error of 25 to 37%, instead of 2%.
  - After pretraining on another equation, fine-tuning is 2.5 to 3.9 times worse than training from scratch in all four studies.
- The rank test on made-up runs: equally good models pass in 4 to 5% of the studies. If the errors of the runs scatter by a factor of 1.25 and the true gain is 1.5, three runs of each model show it in 57% of the studies, five runs in 81% and ten runs in 98%. A gain of 3 is found by three runs almost always.

No published foundation model was run for these tests. The networks are small and the problems have one space dimension.

## Sources

- For shocks and fracture, the gain from pretraining shrinks with more training samples, and one of two models is better without pretraining on the fracture data: [Rautela and others 2026](https://arxiv.org/abs/2603.04354).
- Poseidon, pretrained on periodic data in two dimensions, was extended to three and fine-tuned for the atmosphere of Mars. The comparison includes persistence and random initialization: [Schmude and others 2026](https://arxiv.org/abs/2602.15004).
- Fine-tuned foundation models win most comparisons over a short horizon. Over the full horizon, the error of all trained models typically doubles: [Park and others 2026](https://arxiv.org/abs/2610.31935).
