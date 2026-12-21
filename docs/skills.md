# Skills

`assets/skills/` is the canonical workflow surface. Skills specify triggers, required inputs, ordered procedures, evidence, and stop conditions.

The catalog covers:

- repository onboarding and research-code refactoring;
- paper-to-implementation traceability;
- PDE, boundary, PINN-loss, VPINN, and neural-operator implementation;
- autodiff, manufactured solutions, references, tangents, thermodynamics, and FEM deployment;
- training and coupled-loss diagnosis;
- path-dependent splits and experiment configuration;
- benchmark reporting and scientific pull-request review;
- skill routing, physics problem specs with contracts, and explainers for FEM, PINN and VPINN, and time integration (see [`physics-ai.md`](physics-ai.md)).
- method choice, framework mapping, executable physics contracts and black-box audits, conformal uncertainty, and solver sweeps with convergence and dataset checks (see [`physics-ai.md`](physics-ai.md));
- multiphysics coupling audits including fluid-structure interaction, a coupling-scheme explainer with the added-mass effect, coupled and mesh graph surrogates, and MOOSE as a reference solver for four coupled problems (see [`physics-ai.md`](physics-ai.md)).

A skill may ship `scripts/` and `references/` next to `SKILL.md`. The installer copies them, and the catalog check fails when a `SKILL.md` cites a file in inline code that the skill does not ship.

Commands provide compatibility entry points but must not become independent sources of workflow truth.

Add project-local skills at `.sciml-ecc/skills/<name>/SKILL.md` or distribute validated skills through a declarative pack.
