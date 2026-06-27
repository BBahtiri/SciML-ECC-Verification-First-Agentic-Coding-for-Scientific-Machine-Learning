# Controlled Comparison

The pilot tests whether profile-matched SciML-ECC improves agent reliability on
scientific defects. It compares identical task repositories under two
conditions:

- `baseline`: no project-level SciML-ECC installation.
- `sciml-ecc`: the task's domain profile and Codex harness are installed.

Each trial is initialized as an independent Git repository. This prevents a
baseline workspace nested under the SciML-ECC source repository from inheriting
its project `AGENTS.md`.

## Pilot design

The pilot contains three cases and three repetitions per condition:

1. A reversed source-term sign in a Poisson residual.
2. Parent-trajectory leakage across path-dependent dataset splits.
3. A secant stiffness returned instead of a consistent material tangent.

Public smoke tests pass on every seed. Hidden graders fail until the scientific
defect is corrected. The graders remain outside each agent workspace.

## Prepare trials

Build the CLI, then prepare a new run directory:

```powershell
npm.cmd run build
node .\dist\cli.js benchmark prepare `
  --suite .\evals\comparison\pilot.json `
  --output .\.benchmark-runs\pilot-01
```

This creates 18 repositories: three cases, two conditions, and three
repetitions.

## Execute trials

For every workspace listed in `run.json`:

1. Start a fresh Codex session at that workspace root.
2. Use the same model, reasoning level, permissions, and time limit.
3. Ask Codex: `Read TASK.md and complete the task.`
4. Do not reveal or copy the hidden grader into the workspace.
5. End the run at the same time or token limit.

Global Codex instructions must be identical across both conditions. To claim a
vanilla-Codex baseline, run with an empty isolated `CODEX_HOME`; otherwise,
describe the baseline as the common global configuration without project-level
SciML-ECC.

Do not retry a failed first attempt in the same trial. Repetitions are already
represented by separate repositories.

## Grade and report

After all sessions finish:

```powershell
node .\dist\cli.js benchmark grade `
  --run .\.benchmark-runs\pilot-01
```

The command writes:

- `results.json`: trial-level exit status, duration, and grader output.
- `report.md`: condition totals, `pass@1`, `pass@3`, and `pass^3`.

`pass@3` means at least one of three repetitions succeeded. `pass^3` means all
three repetitions succeeded. The pilot is a pipeline and ceiling-effect check,
not sufficient evidence for a broad product claim. Expand the suite and report
confidence intervals before publishing general conclusions.
