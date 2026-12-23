# Splits File

```json
{
  "strategy": "by-group",
  "scaler": { "kind": "minmax", "offset": [0.0, 20.0], "width": [0.004, 40.0] },
  "samples": [
    {
      "id": "a0",
      "group": "a",
      "time": 0,
      "split": "train",
      "input": [0.0, 20.0]
    },
    {
      "id": "a1",
      "group": "a",
      "time": 1,
      "split": "train",
      "input": [0.002, 20.0]
    },
    {
      "id": "b0",
      "group": "b",
      "time": 0,
      "split": "train",
      "input": [0.0, 60.0]
    },
    {
      "id": "b1",
      "group": "b",
      "time": 1,
      "split": "train",
      "input": [0.004, 60.0]
    },
    {
      "id": "c0",
      "group": "c",
      "time": 0,
      "split": "validation",
      "input": [0.0, 30.0]
    },
    {
      "id": "c1",
      "group": "c",
      "time": 1,
      "split": "validation",
      "input": [0.003, 30.0]
    },
    {
      "id": "d0",
      "group": "d",
      "time": 0,
      "split": "test",
      "input": [0.0, 45.0]
    },
    {
      "id": "d1",
      "group": "d",
      "time": 1,
      "split": "test",
      "input": [0.001, 45.0]
    }
  ]
}
```

| Field      | Meaning                                                                                                                                                                                  |
| ---------- | ---------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| `strategy` | `by-group` when the model will meet new units, `by-time` when it will forecast units it has seen.                                                                                        |
| `gap`      | Optional, for `by-time`: the shortest time allowed between splits, in the units of `time`. Without it the checker estimates the memory of each group.                                    |
| `group`    | The independent unit the sample was cut from, not the window.                                                                                                                            |
| `time`     | Time or load step within the original trajectory. Do not restart it at zero for every window.                                                                                            |
| `split`    | `train`, `validation` or `test`. Leave out samples that fall into a gap.                                                                                                                 |
| `input`    | What the model sees, before scaling. For a window or a field, give a short summary such as its last state or a few reduced coordinates.                                                  |
| `scaler`   | Optional. `standard`: `offset` is the mean, `width` the standard deviation (divided by the number of samples, as in scikit-learn). `minmax`: `offset` is the minimum, `width` the range. |

Run time grows with the number of training samples. For large data, give every tenth step of every group instead of leaving groups out.

## What Is Tested

- **Memory.** The time after which the autocorrelation of the inputs, averaged over the inputs, first falls below 1/e. It is taken from the training part of each group and assumes even steps.
- **Continued groups.** Two groups that join end to start with a normal step, or that agree wherever their times overlap, are pieces of one trajectory.
- **Copies.** For each test group the checker finds the nearest training sample of every sample. It compares the median distance with the usual distance between training groups, and counts how often the nearest sample advances in step. Both must point to a copy. Distances are in units of the training standard deviation.
- **Scaler.** Its numbers are compared with the statistics of the training samples, of training and validation, and of everything.

The test for copies was measured on 12 generated data sets like the reference case. It raised nothing on 120 honest groups, reported every copy with 0.2% noise as an issue and every copy with 2% noise as a warning. Copies with 5% noise mostly go unnoticed. The example `examples/verification-scripts` repeats this measurement.

A system without forcing, such as an oscillator on its limit cycle, can raise the same warning or issue on honest trajectories, because they all end on the same path. The message is still right: such a test trajectory tells you nothing new. Vary the parameters instead.

## Issues and Warnings

| Code                         | Kind    | What to do                                                                                                                             |
| ---------------------------- | ------- | -------------------------------------------------------------------------------------------------------------------------------------- |
| `group-crosses-splits`       | issue   | Split by group, then retrain. The old score measured memory.                                                                           |
| `continues-training-group`   | issue   | Give all windows of one trajectory the same group.                                                                                     |
| `near-duplicates`            | issue   | Move the copy to the split of its original, or drop the test case.                                                                     |
| `times-interleaved`          | issue   | Put validation after training and test after validation in every group.                                                                |
| `gap-too-short`              | issue   | Drop samples between the splits until the gap exceeds the memory.                                                                      |
| `scaler-fitted-on-test-data` | issue   | Fit the scaler on the training samples and retrain.                                                                                    |
| `scaler-unexplained`         | issue   | Find out which data the scaler came from. A sample standard deviation (divided by n - 1) differs too, but only visibly for small data. |
| `duplicate-id`               | issue   | Make the ids unique, then check again: a repeated id often means a repeated sample.                                                    |
| `membership-changed`         | issue   | The split is not the one the stored results belong to. Restore it or run everything again.                                             |
| `close-to-training`          | warning | Look the two groups up in the raw data. Fine when they are separate units, an issue when one was made from the other.                  |
| `no-validation-set`          | warning | Without one, choices tend to be made on the test set.                                                                                  |
| `near-duplicates-not-tested` | warning | One training group is not enough to know how far apart groups usually are.                                                             |
| `gap-not-tested`             | warning | A group is too short or its inputs are constant. Set `gap` from the physics, such as the longest relaxation time.                      |
| `scaler-not-given`           | warning | Add the fitted scaler.                                                                                                                 |

## When the Score Does Not Drop

A leaking split does not always flatter a model much. When the inputs nearly determine the output, a snapshot of a new specimen is almost as easy as a neighbouring one. Over 20 data sets generated like the reference case, random snapshots raised the R² by 0.28 on average. With strains ten to twenty times the yield strain, where the load history hardly matters, they raised it by 0.05, and in one data set by 0.01. A small drop is therefore no evidence that a split was clean.
