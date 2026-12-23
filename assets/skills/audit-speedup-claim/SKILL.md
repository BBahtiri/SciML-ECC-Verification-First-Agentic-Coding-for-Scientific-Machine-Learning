---
name: audit-speedup-claim
description: Audit any claim that a surrogate, PINN, neural operator or hybrid model is faster than a solver. Compares at matched accuracy against a strong baseline on the same hardware, counts data and training cost, and limits the gain by the replaced part's share of the runtime. Use before writing a speedup number anywhere.
---

# Audit Speedup Claim

Use whenever a result says "faster than", "speedup", "real time" or "1000x", including when that number is your own. In a review of machine learning papers on fluid-related equations that claim to beat a standard solver, 79% compared against a weak baseline.

## Required Inputs

The claim in one sentence, the surrogate, a way to run at least one solver at several resolutions, one shared error metric and reference, and the hardware both run on.

## Procedure

1. Write down the scope of the claim: `per-query`, `amortised` over a stated number of queries, or `end-to-end` for a surrogate inside a larger simulation.
2. Choose the baselines. Take the method a practitioner would use for this problem at this accuracy, not the solver that made the training data. Say why in `justification`.
3. Run each baseline at three or more resolutions, coarse enough that at least one run is less accurate than the surrogate and one is more accurate. Measure every error against the same reference.
4. Time both sides on the same hardware, three or more times each, after warm-up. On a GPU, wait for the device to finish before you stop the clock. Include transfers, setup and post-processing that a user would pay for.
5. Record the seconds spent on data generation, training and tuning, and the number of queries the surrogate will answer.
6. For a surrogate inside a simulation, profile the original run: total time, time in the replaced part, number of calls. Then time the coupled run with its gate and its fallbacks.
7. Fill in the file described in `references/claim-format.md` and run `python scripts/check_speedup.py CLAIM.json`.
8. Fix each issue by measuring what is missing. Then replace the claim with `supported_statement`, which names the baseline, the error, the hardware and the break-even count.
9. Run `python scripts/reference_case.py` when a rule is in doubt. It shows an 827x headline shrink to 2.2x once the solver is better and the accuracy matched, and five planted mistakes caught.

## Required Evidence

- The checker's report with no issues, next to the claim.
- Error against time for the surrogate and every baseline, as a table or a log-log plot.
- The break-even number of queries, and for a coupled run the measured time of the whole simulation.

## Stop Conditions

Stop and withdraw the number when no baseline reaches the surrogate's accuracy, when the two sides cannot run on the same hardware, or when the claim is above the supported speedup. A surrogate that is slower at matched accuracy is a result; report it.

## Limits

The checker cannot know every good solver. It flags a deciding baseline that turns time into accuracy more slowly than a second-order method with linear cost; choosing a strong one stays your job.
