# Verification First

Do not accept a SciML implementation as correct because it runs, its training loss decreases, or its plots look plausible.

For every change that can affect a scientific result:

1. State the claim and mathematical assumptions.
2. Identify a failure mode the implementation could hide.
3. Require at least one independent signal appropriate to the claim:
   - analytical or manufactured solution;
   - trusted FEM/FDM/FVM or published reference;
   - boundary/initial/interface error;
   - conservation or invariant check;
   - dimensional sanity check;
   - autodiff versus finite-difference gradient check;
   - mesh, grid, sample, or timestep refinement;
   - repeated-seed stability.
4. Define norms, sampling region, tolerance, dtype, and configuration before declaring success.
5. Report failed checks and limitations alongside passed checks.

Training metrics may diagnose optimization. They are not an independent correctness reference.
