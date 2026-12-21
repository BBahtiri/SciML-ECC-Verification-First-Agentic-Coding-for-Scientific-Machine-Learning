# Solver Data Checklist

## Before the Sweep

- [ ] The solver reproduces a manufactured or analytical solution at the expected rate (`add-manufactured-solution-test`; the FEniCSx backend has `--mms`).
- [ ] One representative case converges under mesh refinement: observed order near the expected order, fine-grid GCI below the accuracy the surrogate needs.
- [ ] The time step, if any, passes the same test in time.
- [ ] Solver tolerances are tighter than the discretisation error.

## After the Sweep

- [ ] `provenance.json` exists, names the backend and its version, and its hash of `cases.jsonl` matches.
- [ ] No group and no parameter set appears in two splits.
- [ ] All cases used the same backend, version and mesh.
- [ ] Every output is finite; the provenance lists no failed cases.
- [ ] Test cases outside the training range are labelled as extrapolation, and a declared extrapolation test lies wholly outside it.

## Reading the Grid Convergence Index

With three solutions on meshes refined by a constant ratio `r`, the observed order is `p = ln((f3 - f2) / (f2 - f1)) / ln(r)`. Richardson extrapolation estimates the mesh-independent value `f1 + (f1 - f2) / (r^p - 1)`, and the fine-grid GCI `1.25 |(f1 - f2) / f1| / (r^p - 1)` is a band on the fine solution's discretisation error. Use it when:

- the differences shrink monotonically (oscillating differences make `p` meaningless; refine further or use a different quantity);
- the observed order is near the theoretical one; a much lower order points to a singularity, a bug or meshes outside the asymptotic range.

Quantities that are exact at the nodes, such as the tip displacement of a one-dimensional bar with linear elements, do not converge at all; pick a quantity that does, such as the strain energy.
