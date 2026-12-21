---
name: quantify-uncertainty
description: Put error bands with a coverage guarantee on surrogate predictions using split or normalised conformal prediction, check the coverage per regime, and flag inputs outside the training data.
---

# Quantify Uncertainty

Use before reporting surrogate predictions as numbers someone will act on, and whenever a result card claims an accuracy.

## Procedure

1. Split the data into training, calibration and test sets by independent unit (trajectory, geometry, parameter set). Never calibrate on data used for training or model selection.
2. Choose the method from `references/methods.md`: split conformal by default, normalised conformal when an ensemble or another spread estimate exists.
3. Write predictions and targets for calibration and test as JSON, with `spread` and `inputs` where available, and run `python scripts/uncertainty.py --calibration CAL.json --test TEST.json --training TRAIN.json`.
4. Check the test coverage against `1 - alpha`, then compute coverage per regime. If any regime falls short, report it and consider normalised intervals or more data there.
5. Flag test and deployment inputs outside the training data with the training-domain check, and give no interval for them.
6. Run `python scripts/reference_case.py` when the method or its use is in doubt; it shows each method working and three common mistakes failing.
7. Put the method, `alpha`, calibration size, marginal and per-regime coverage, and the flagged share in the result card.

## Required Evidence

- The uncertainty report: half-width or factor, marginal test coverage and the flagged share.
- Coverage per regime.
- The split rule that keeps calibration data out of training.

## Stop Conditions

Stop when calibration and training data overlap, when the calibration set is too small for the requested `alpha`, or when deployment inputs lie mostly outside the training data.
