# SciML-ECC

Agentic coding workflows for scientific machine learning.

## What is SciML-ECC?

SciML-ECC is an installable operating layer for coding agents working in scientific machine learning repositories. It provides procedure-oriented agents, skills, persistent rules, commands, profiles, and harness exports.

ECC supplies general agentic coding infrastructure. SciML-ECC specializes that infrastructure for equations, numerical methods, experiments, reproducibility, and scientific verification.

**SciML-ECC is not a solver library. It is an agentic coding layer that works with your existing stack.**

## Foundation and Attribution

SciML-ECC is based on the agent-first workflow concepts established by [Everything Claude Code (ECC)](https://github.com/affaan-m/ECC). It adapts ECC's approach to agents, skills, persistent instructions, quality gates, and verification workflows for the specialized requirements of scientific machine learning.

ECC provides the general coding-agent foundation; SciML-ECC extends the approach with equation-aware workflows, numerical verification, reproducibility controls, scientific failure-mode evaluations, and domain profiles for computational science. ECC is distributed under the MIT License.

## Why SciML-ECC?

A running script is not validation. A decreasing loss is not proof. SciML-ECC makes independent verification part of normal agent workflows, using analytical or manufactured solutions, trusted numerical references, boundary errors, conservation checks, gradient checks, convergence studies, or repeated-seed evidence.

## Controlled Evidence: SciML-ECC Beat the Baseline

In a matched first-attempt trial, baseline Codex and Codex with the SciML-ECC `constitutive-modeling` profile independently implemented the full three-dimensional thermodynamic PIDL architecture from [CMAME 427 (2024) 117038](https://doi.org/10.1016/j.cma.2024.117038). Both received the same paper-derived specification, public tests, model default, prompt, CPU environment, and sandbox. Only the treatment repository contained SciML-ECC.

| Result                   |   Baseline |  SciML-ECC |
| ------------------------ | ---------: | ---------: |
| Public tests             |        6/6 |        6/6 |
| Hidden scientific grader | **Failed** | **Passed** |
| Input tokens             |    228,071 |    281,885 |
| Output tokens            |      6,729 |      7,621 |
| Runtime                  |      169 s |      186 s |

Both agents appeared successful under their own tests. The hidden grader found that the baseline retained energy-network parameters that cancel exactly during reference-state anchoring and therefore receive no gradients. Its stress branch also detached the latent state, blocking stress-loss gradients into the recurrent history model. The SciML-ECC run detected and corrected these graph-level defects, then passed checks for the published architecture, all eight invariants, objectivity, energy anchoring, stress transformation, dissipation, PICNN convexity, and finite gradients.

**Conclusion:** SciML-ECC beat the baseline on scientific correctness in this controlled trial, at the cost of approximately 24% more input tokens and 10% more runtime. This is a reproducible case study with one run per condition, not yet a statistically general result. See the [full result and methodology](evals/paper-comparison/RESULTS.md), [task specification](evals/paper-comparison/fixture/MODEL_SPEC.md), and [deterministic grader](evals/paper-comparison/graders/thermodynamic-pidl.mjs).

## Who is it for?

Researchers, PhD students, scientific software engineers, industry teams, and coding-agent power users working on PINNs, neural operators, inverse problems, differentiable simulators, FEM-ML hybrids, computational mechanics, fluids, climate, biology, molecular simulation, materials, or surrogate models.

## What it helps with

- Mapping unfamiliar SciML repositories.
- Translating papers and PDEs into implementation plans.
- Implementing residuals, boundary conditions, and PINN losses.
- Diagnosing training collapse and autodiff failures.
- Reviewing scientific correctness and reproducibility.
- Designing manufactured-solution and reference-comparison tests.

It is provider- and framework-neutral. Compatible ecosystems include PyTorch, JAX, TensorFlow, NumPy, SciPy, DeepXDE, NVIDIA Modulus, NeuralOperator, FEniCSx, deal.II, Hydra, MLflow, Weights & Biases, and pytest; none is mandatory.

## What it is not

SciML-ECC is not a PINN framework, PDE solver, replacement for established numerical software, notebook collection, or autonomous scientist. It does not treat agent output as scientific evidence.

## Installation

### Requirements

- Node.js 20 or newer
- npm
- Git
- A supported coding-agent harness such as Codex, Claude Code, Cursor, Continue, OpenCode, Windsurf, or Gemini CLI

### Install from source

This path works directly from a Git checkout:

```bash
git clone https://github.com/BBahtiri/SciML-ECC-Verification-First-Agentic-Coding-for-Scientific-Machine-Learning.git sciml-ecc
cd sciml-ecc
npm install
npm run build
```

Run the CLI directly without a global installation:

```bash
node /path/to/sciml-ecc/dist/cli.js --help
```

On Windows PowerShell:

```powershell
git clone https://github.com/BBahtiri/SciML-ECC-Verification-First-Agentic-Coding-for-Scientific-Machine-Learning.git sciml-ecc
cd sciml-ecc
npm.cmd install
npm.cmd run build
node .\dist\cli.js --help
```

To install the source build globally, package it first so npm installs a real copy rather than a development link:

```powershell
npm.cmd pack
npm.cmd install --global .\sciml-ecc-0.3.0.tgz
sciml-ecc.cmd --version
```

PowerShell may block npm-generated `.ps1` launchers. Use `sciml-ecc.cmd` on Windows instead of changing the system execution policy.

### Install from npm

After the package is published to npm:

```bash
npm install --global sciml-ecc
sciml-ecc --version
```

Alternatively, run it without a permanent installation:

```bash
npx sciml-ecc init --profile core --harness codex --yes
```

## Use SciML-ECC in a Project

The CLI is installed once per computer. Each repository is initialized once so it can use the appropriate scientific profile.

From the target repository:

```bash
sciml-ecc list profiles
sciml-ecc init --profile core --harness codex --yes
sciml-ecc doctor --strict
```

Windows PowerShell:

```powershell
cd C:\path\to\your-project
sciml-ecc.cmd list profiles
sciml-ecc.cmd init --profile core --harness codex --yes
sciml-ecc.cmd doctor --strict
```

Replace `core` with a domain profile when appropriate:

```bash
sciml-ecc init --profile pinn --harness codex --yes
sciml-ecc init --profile constitutive-modeling --harness codex --yes
sciml-ecc init --profile neural-operators --harness codex --yes
```

Multiple harnesses may be installed into the same repository:

```bash
sciml-ecc init \
  --profile inverse-problems \
  --harness codex \
  --harness claude \
  --yes
```

Initialization creates:

- `AGENTS.md`: durable repository instructions loaded by Codex and compatible agents;
- `.sciml-ecc/`: selected agents, skills, rules, commands, hooks, and the installation manifest;
- harness-specific files such as `.codex/instructions.md` when requested.

Existing text outside the managed `AGENTS.md` section is preserved. Locally modified managed assets are not silently overwritten; proposed replacements receive a `.new` suffix unless `--force` is explicit.

Restart or open a new coding-agent session in the target repository after initialization so the harness loads the generated instructions.

## Recommended Agent Workflow

Start by asking the coding agent to run the SciML-ECC onboarding workflow:

```text
Use the SciML-ECC onboarding workflow to map this repository, its equations,
data flow, numerical methods, verification signals, and unresolved risks.
```

Then use the installed workflows as needed:

- `/sciml:onboard`: map an unfamiliar scientific repository;
- `/sciml:plan`: produce an equation-aware implementation plan;
- `/sciml:verify`: run independent scientific verification;
- `/sciml:review`: review numerical and scientific correctness;
- `/sciml:implement-paper`: translate a paper into a tested implementation;
- `/sciml:diagnose-training`: investigate optimization or autodiff failures.

These are agent workflow names rather than operating-system shell commands. If a harness does not expose slash commands, request the workflow in natural language.

## Add Profiles and Update

Add another profile to an initialized repository:

```bash
sciml-ecc install-profile fem-ml
sciml-ecc doctor --strict
```

Preview and apply toolkit updates:

```bash
sciml-ecc update --dry-run
sciml-ecc update
sciml-ecc doctor --strict
```

See [`docs/installation.md`](docs/installation.md), [`docs/getting-started.md`](docs/getting-started.md), and [`docs/harness-compatibility.md`](docs/harness-compatibility.md) for additional details.

## Profiles

- `core`: repository architecture, verification, review, and reproducibility.
- `pinn`: PDE residuals, boundary conditions, loss construction, and training diagnosis; includes `core`.
- `vpinn`: weak forms, quadrature, test functions, and boundary terms.
- `neural-operators`: function-space contracts and resolution generalization.
- `fem-ml`, `constitutive-modeling`, and `computational-mechanics`: learned components inside numerical mechanics workflows.
- `inverse-problems`, `multiphysics-fracture`, `hpc`, `paper-reproduction`, `atomistic-multiscale`, and `molecular-graph-modeling`: focused domain workflows.
- `physics-ai-core`: skill routing, physics problem specs with executable contracts fixed before training, method choice, framework mapping, a black-box physics audit and conformal uncertainty.
- `solver-data`: solver sweeps with provenance, and convergence and dataset checks before training.
- `math-tutor`: explainers for FEM, PINN and VPINN, and time integration, each with a symbolic check and a reference case. See [`docs/physics-ai.md`](docs/physics-ai.md).

Use `sciml-ecc list profiles` or add a profile with `sciml-ecc install-profile pinn`.

## Agents

Fourteen agents cover architecture, equations, PINNs, operators, FEM-ML, inverse problems, constitutive response, multiphysics fracture, reproducibility, paper translation, benchmarks, HPC, verification, and scientific review. Each defines inputs, outputs, procedures, failure modes, checks, and escalation criteria.

## Skills

Thirty-eight canonical skills cover onboarding, implementation, numerical verification, experiment design, deployment, benchmarking, review, physics problem specs, checked math explainers, method choice and framework mapping, black-box physics audits, conformal uncertainty, solver-generated data, multiphysics coupling audits and schemes, coupled and mesh graph surrogates, and MOOSE as a reference solver. Commands remain compatibility shims around skill-first workflows.

## Commands

- `/sciml:onboard`
- `/sciml:plan`
- `/sciml:review`
- `/sciml:verify`
- `/sciml:implement-paper`
- `/sciml:diagnose-training`
- `/sciml:add-benchmark`
- `/sciml:refactor-notebook`
- `/sciml:write-docs`
- `/sciml:prepare-release`

These are agent workflows, not shell commands.

## Example Workflows

Inexpensive examples cover generic onboarding, Poisson residuals, VPINN weak forms, FEM-ML tangents, constitutive dissipation, operator split leakage, the physics AI explainers and the physics audit. Twenty-three mutation cases under [`evals/cases`](evals/cases) encode scientific failures agents should detect; fifteen of them come with a runnable defect that the physics audit must catch.

The controlled comparison pilot creates independent Git repositories for baseline and profile-matched SciML-ECC trials. It includes seeded PDE-sign, trajectory-leakage, and constitutive-tangent defects with hidden deterministic graders. See [`docs/benchmarking.md`](docs/benchmarking.md).

## Extending SciML-ECC

Repository-local instructions belong under `.sciml-ecc/`. Declarative packs contribute validated agents, skills, rules, hooks, and custom profiles without executing code. Put persistent project overrides in `.sciml-ecc/local-rules.md`; the installer never overwrites it. See [`docs/packs.md`](docs/packs.md) and [`docs/extending-sciml-ecc.md`](docs/extending-sciml-ecc.md).

## Roadmap

v0.3 includes managed updates, domain profiles, provenance, declarative packs, opt-in hooks, eight harnesses, and evaluation fixtures. See [`docs/roadmap.md`](docs/roadmap.md).

## Contributing

Contributions should be procedure-oriented, provider-neutral, and verification-first. Add focused tests for CLI behavior and validate every referenced asset.

## License

MIT
