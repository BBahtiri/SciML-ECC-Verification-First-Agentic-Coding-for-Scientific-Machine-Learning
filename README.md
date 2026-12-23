# Physics AI Skills

Skills that teach coding agents to build, check and explain physics AI models: PINNs, neural operators, mesh graph networks, FEM-ML hybrids and multiphysics surrogates.

A running script is not validation, and a falling loss is not proof. These skills make the agent write down the physics first, choose a method for stated reasons, and test the result against conservation laws, boundary conditions, exact solutions and convergence studies before it claims anything.

They work with Claude Code, Codex, Cursor, Continue, OpenCode, Windsurf, Gemini CLI and any agent that reads `AGENTS.md`, and with the framework you already use. This is not a solver or a PINN library.

## What Is Inside

| You want to                 | Skills                                                                                                                                                                                                                                                                                |
| --------------------------- | ------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Start a physics AI task     | `physics-ai-router`, `formulate-physics-problem`, `write-physics-contracts`, `choose-physics-ai-method`, `map-to-framework`                                                                                                                                                           |
| Audit and verify a model    | `run-physics-audit`, `audit-multiphysics-coupling`, `quantify-uncertainty`, `audit-autodiff-gradients`, `add-manufactured-solution-test`, `audit-test-suite`, `add-reference-comparison`, `verify-consistent-tangent`, `verify-thermodynamic-consistency`, `verify-fem-ml-deployment` |
| Check a claim               | `audit-speedup-claim`, `audit-residual-claim`, `audit-rollout-stability`, `audit-scheme-dependence`, `audit-fine-tuning`, `keep-claim-ledger`                                                                                                                                         |
| Get training data           | `generate-solver-data`, `verify-solver-data`, `verify-solver-run`, `run-moose-solver`                                                                                                                                                                                                 |
| Build a model               | `implement-pde-residual`, `implement-boundary-conditions`, `implement-pinn-loss`, `implement-vpinn-weak-form`, `implement-neural-operator`, `implement-coupled-surrogate`, `implement-mesh-graph-surrogate`, `design-path-dependent-splits`                                           |
| Understand the math         | `explain-fem`, `explain-pinn-and-vpinn`, `explain-time-integration`, `explain-multiphysics-coupling`                                                                                                                                                                                  |
| Find out why training fails | `diagnose-training-collapse`, `diagnose-coupled-loss-scaling`                                                                                                                                                                                                                         |
| Work on research code       | `sciml-repo-onboarding`, `paper-to-implementation`, `refactor-research-code`, `package-notebook-as-library`, `add-experiment-configs`, `review-sciml-pr`, `write-benchmark-report`                                                                                                    |

[`docs/skills.md`](docs/skills.md) says what each skill does. The library also has [agent roles](docs/agents.md), [rules](docs/rules.md), [commands](docs/commands.md) and opt-in [hooks](docs/hooks.md).

The newer skills ship runnable scripts. For example, the physics audit runs a model as a black box against the contracts in its problem spec. Its self-test plants 15 defects that all keep the validation error below 1%, so an ordinary error check passes them, and the audit catches every one.

## Install

You need Node.js 20 or newer. The package is not on npm yet, so build it from source. The command-line tool is called `sciml-ecc`:

```bash
git clone https://github.com/BBahtiri/physics-ai-skills.git
cd physics-ai-skills
npm install
npm pack
npm install --global ./sciml-ecc-0.3.0.tgz
```

On Windows PowerShell, type `npm.cmd` and `sciml-ecc.cmd` if the execution policy blocks the plain names. [`docs/installation.md`](docs/installation.md) has more options.

## Use It in Your Project

Run this once in the repository you want to work on:

```bash
sciml-ecc init --profile physics-ai-core --harness claude --yes
sciml-ecc doctor --strict
```

This writes `AGENTS.md`, a `.sciml-ecc/` folder with the skills, and the files your agent reads, such as `CLAUDE.md`. Text you already have in `AGENTS.md` is kept, and files you edited are not overwritten.

Open a new agent session and ask for what you need in plain words:

```text
Use the physics-ai-router skill. I have 200 FEM runs of a clamped beam and need
a fast surrogate for the tip displacement. Which method fits, and how do we check it?
```

Commands such as `/sciml:onboard`, `/sciml:plan` and `/sciml:verify` start the common workflows. Some agents don't show slash commands; ask for the workflow by name there.

## Profiles

A profile is a set of skills for one kind of work. Install as many as you need with `sciml-ecc install-profile <name>`.

| Area               | Profiles                                                                         |
| ------------------ | -------------------------------------------------------------------------------- |
| Start here         | `core`, `physics-ai-core`, `math-tutor`, `solver-data`                           |
| Check claims       | `claim-audit`                                                                    |
| Multiphysics       | `thermo-mechanics`, `poro-mechanics`, `fluid-structure`, `multiphysics-fracture` |
| Methods            | `pinn`, `vpinn`, `neural-operators`, `fem-ml`, `inverse-problems`                |
| Mechanics          | `computational-mechanics`, `constitutive-modeling`                               |
| Molecules          | `atomistic-multiscale`, `molecular-graph-modeling`                               |
| Research and speed | `paper-reproduction`, `hpc`                                                      |

[`docs/profiles.md`](docs/profiles.md) describes each one.

## Documentation

- [Getting started](docs/getting-started.md) and [updating](docs/update.md)
- [How the physics AI skills fit together](docs/physics-ai.md)
- [Verification philosophy](docs/verification-philosophy.md) and [research foundations](docs/research-foundations.md)
- [Supported agents](docs/harness-compatibility.md)
- [Adding your own skills](docs/extending.md) and [sharing them as packs](docs/packs.md)
- [Roadmap](docs/roadmap.md) and [changelog](CHANGELOG.md)

## Contributing

Issues and pull requests are welcome. [`AGENTS.md`](AGENTS.md) has the layout, the checks to run and the rules for new skills.

## Credits and License

The agent, skill, rule and command structure follows [Everything Claude Code (ECC)](https://github.com/affaan-m/ECC), which is where the `sciml-ecc` name comes from. Both projects use the MIT License; see [`LICENSE`](LICENSE).
