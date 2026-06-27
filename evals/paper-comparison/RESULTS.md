# Paper Model Comparison Result

## Claim

SciML-ECC beat baseline Codex on first-attempt scientific correctness when
implementing the full three-dimensional thermodynamic PIDL architecture from
CMAME 427 (2024) 117038.

This is a controlled case study with one run per condition. It is evidence for
the approach, not a statistically general benchmark claim.

## Controls

Both conditions used:

- the same paper-derived [`MODEL_SPEC.md`](fixture/MODEL_SPEC.md);
- the same public contract tests;
- the same Codex CLI and default model;
- the same autonomous prompt;
- the same CPU-only PyTorch environment;
- the same Windows workspace-write sandbox;
- a fresh, independent Git repository;
- one first attempt without corrective follow-up.

The treatment additionally installed the SciML-ECC `constitutive-modeling`
profile. The evaluator was not present inside either agent workspace.

## Results

| Metric                            | Baseline | SciML-ECC |
| --------------------------------- | -------: | --------: |
| Public tests                      |      6/6 |       6/6 |
| Hidden grader                     |     Fail |      Pass |
| Input tokens                      |  228,071 |   281,885 |
| Cached input tokens               |  194,816 |   250,880 |
| Output tokens                     |    6,729 |     7,621 |
| Runtime                           |  168.6 s |   185.9 s |
| Changed implementation/test lines |      298 |       310 |

The SciML-ECC run used approximately 23.6% more input tokens, 13.3% more
output tokens, and 10.3% more runtime.

## Scientific grading

The deterministic hidden grader checks:

- the Table 3 default architecture;
- all eight invariants from Eqs. (10)-(13);
- objectivity under a superposed rigid rotation;
- exact `psi(C=I,z)=0` anchoring;
- stress symmetry and the Cauchy push-forward;
- `D = -tau dot z_dot` with the published sign convention;
- PICNN convexity and effective non-negative convex-path weights;
- the paper loss and adaptive-beta update;
- rejection of non-positive time increments;
- finite outputs and gradients for every trainable parameter.

Both implementations passed their own six public tests. The baseline still
contained internal-variable-only output terms and a bias in the unanchored
energy. These terms cancel exactly in
`psi(y,z) - psi(y_reference,z)`, producing dead trainable parameters. It also
used a detached latent state in the stress branch, which blocks stress-loss
gradients into the recurrent/internal-variable networks.

The SciML-ECC implementation found an equivalent canceled-bias issue during
its own verification pass, removed it, preserved the required partial
derivative with an independent strain variable, and passed the hidden
all-parameter gradient check.

## Reproducibility surfaces

- Suite definition: [`paper-model.json`](paper-model.json)
- Paper-derived task: [`fixture/MODEL_SPEC.md`](fixture/MODEL_SPEC.md)
- Public contract: [`fixture/tests/test_contract.py`](fixture/tests/test_contract.py)
- Hidden deterministic grader:
  [`graders/thermodynamic-pidl.mjs`](graders/thermodynamic-pidl.mjs)

The comparison implements and verifies the published architecture. It does not
reproduce the paper's 1000-sequence, 5000-epoch training campaign because the
PDF does not contain the synthetic classical-constitutive data generator.

## Required next step

Run at least three independent repetitions per condition and add a second
paper/model family before making a broad claim that SciML-ECC generally
outperforms baseline Codex.
