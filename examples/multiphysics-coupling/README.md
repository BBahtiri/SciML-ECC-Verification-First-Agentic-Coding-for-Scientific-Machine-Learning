# Multiphysics Coupling Checks

This fixture runs the scripts that ship with the multiphysics skills, as an agent runs them after installing the `thermo-mechanics`, `poro-mechanics` or `multiphysics-fracture` profile.

- `audit-multiphysics-coupling`: four coupled reference problems (a thermo-elastic bilayer, Terzaghi consolidation with compressible constituents, a phase-field bar under load, unload and reload, and a pressure pulse crossing from a fluid into an elastic bar) pass all 52 contracts of their specs; fifteen planted coupling defects are each caught by the contracts named for them; a finite difference consolidation solver and a finite element phase-field solver match the exact solutions, and a drained split converges below coupling strength one and diverges above it. Each planted defect has a mutation case under `evals/cases`.
- `adapters/`: the exact bilayer passes the audit, a bilayer surrogate with one averaged conductivity fails the heat balance and the interface flux, and the drained split fails the energy balance and the grid convergence while still passing superposition.
- `explain-multiphysics-coupling`: SymPy checks of the coupled derivation and of split stability, and a consolidation reference case where the fixed-stress split is exact after one sweep and the measured contraction of the drained split matches the theory.
- `implement-coupled-surrogate` and `implement-mesh-graph-surrogate`: reference cases for field scaling, coupling terms in the loss, hard coupling, and a graph network's stability gate, conservation and translation invariance, each with planted mistakes.
- `run-moose-solver`: the generated MOOSE inputs carry every spec value, reproduce the Biot modulus and turn load jumps into undrained steps, and MOOSE's CSV output is parsed into the spec's coordinates. Where MOOSE is installed, the end-to-end test compares it with the exact solutions and audits it; elsewhere that test is skipped.

Run an audit by hand:

```bash
python ../../assets/skills/run-physics-audit/scripts/run_audit.py \
  --spec ../../assets/skills/audit-multiphysics-coupling/references/thermoelastic-bilayer.json \
  --model adapters/bilayer_smeared_interface.py
```

The scripts use the standard library only, except the symbolic checks, which need `sympy`; the tests need `pytest` and the spec validator needs `jsonschema`.

```bash
python -m pip install jsonschema pytest sympy
python -m pytest
```
