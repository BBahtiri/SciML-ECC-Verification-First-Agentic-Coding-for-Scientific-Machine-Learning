# Skills

`assets/skills/` is the canonical workflow surface. Skills specify triggers, required inputs, ordered procedures, evidence, and stop conditions.

The catalog covers:

- repository onboarding and research-code refactoring;
- paper-to-implementation traceability;
- PDE, boundary, PINN-loss, VPINN, and neural-operator implementation;
- autodiff, manufactured solutions, references, tangents, thermodynamics, and FEM deployment;
- training and coupled-loss diagnosis;
- path-dependent splits and experiment configuration;
- benchmark reporting and scientific pull-request review.

Commands provide compatibility entry points but must not become independent sources of workflow truth.

Add project-local skills at `.sciml-ecc/skills/<name>/SKILL.md` or distribute validated skills through a declarative pack.
