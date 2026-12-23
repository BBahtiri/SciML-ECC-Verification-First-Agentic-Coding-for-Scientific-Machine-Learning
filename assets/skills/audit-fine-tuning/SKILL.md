---
name: audit-fine-tuning
description: Decide whether fine-tuning a pretrained physics model is worth it for a new problem, and check the result. Compares what the pretraining data cover with what the problem needs (equation, boundary conditions, fields, time step, horizon, resolution), and tests the fine-tuned model against persistence, a small model and the same network trained from scratch with the same budget. Use before and after fine-tuning Poseidon, Walrus, DPOT, MORPH or any other foundation model for simulation, and before saying that pretraining or transfer learning helps.
---

# Audit Fine-Tuning

A pretrained model can fail exactly where the new problem differs from its training data, while the average error looks good. In the reference case a network pretrained on periodic data has an average error of 0.46%, and a small model has 2.8%. On the two test cases with walls it is the other way round: 7.4% against 1.7%.

## Required Inputs

The description of the pretraining data, the range in which the model will be used, test cases from this range, and a budget: training samples, steps, and how many settings you may try.

## Before Training

1. Look up what the pretraining data cover, in the paper and in the dataset itself: equations, boundary conditions, fields, time step, horizon, number of cells. For example, all pretraining data of Poseidon are periodic, two-dimensional and on 128 × 128 points. Do not guess. Write `null` for what nobody knows.
2. Write down the same properties for your problem as `target`.
3. Choose test cases for every boundary condition, field and equation in the target, and for both ends of every range. They must come from a dataset that the model has not seen.
4. Fill in the file described in `references/study-format.md` with `"stage": "plan"` and run `python scripts/check_fine_tuning.py STUDY.json`. It lists what the pretraining does not cover and which test cases are missing.
5. Compute the error of persistence, which predicts that nothing changes, and train a small model that has your boundary conditions built in. Both are cheap and tell you what the large model has to beat.
6. Check that the network can represent the new boundary at all. Circular padding, an attention window that wraps around, or a Fourier layer connects opposite walls. Fine-tuning did not repair this in our tests with networks: with circular padding the error stayed above 25%, with the field mirrored at the walls it was 2%.

A gap in the coverage is a reason to test, not to give up. Poseidon was fine-tuned for the atmosphere of Mars, with new physics and a third dimension, and its loss was 34% lower than without pretraining.

## After Training

1. Train the same network from random weights with the same samples, the same number of steps and as many tried settings. In the reference case a baseline stopped after a tenth of the steps makes pretraining look 11 times better. With equal steps, 1.1 times are left.
2. Repeat all three trained models at least three times, each time with another random start and other training samples. Five runs are better: three cannot show a gain that is smaller than the scatter.
3. Add the errors to the file, set `"stage": "result"` and run the script again.
4. Fix each issue. If the small model is as good, use the small model.
5. Repeat the study with more training samples if you will get more data. The gain from pretraining often shrinks: for shocks and fracture it was at most a factor of two, and smaller with more samples.
6. If the model feeds its output back, run `audit-rollout-stability` over the full horizon too. Fine-tuned foundation models can lead over a short horizon and still fail over a long one.

## Required Evidence

- The checker's report for the plan and for the result.
- Where the coverage of the pretraining data was looked up.
- The errors per boundary condition and field, not only the average.
- Samples, steps and tried settings of every model.

## Stop Conditions

Stop when persistence or the small model wins, when no test data outside the pretraining data exist, or when nobody can say what the model was pretrained on and you cannot test the whole target. A result such as "a small model is enough" is worth reporting.
