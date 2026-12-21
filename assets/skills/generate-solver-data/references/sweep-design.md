# Sweep Design

## Choose the Design

| Design   | Use when                                                               | Notes                                                |
| -------- | ---------------------------------------------------------------------- | ---------------------------------------------------- |
| `lhs`    | Default for 2 to 10 parameters and a fixed budget                      | Every parameter is stratified; reshuffle with `seed` |
| `halton` | You may extend the sweep later and want earlier samples to stay useful | Deterministic; avoid above about 10 parameters       |
| `grid`   | 1 to 3 parameters, or a study that must hit exact values               | Cost grows as `levels ** parameters`                 |

Sample a parameter on a `log` scale when it spans more than one order of magnitude (stiffness, conductivity, permeability, Reynolds number).

## Split Before Solving

Assign splits in the design, so no solver output can influence them.

- `random` for interpolation: validation and test cases come from the same ranges as training.
- `extrapolation` with `parameter`: the top `test` fraction of that parameter's range becomes the test set. Use it when the surrogate will be asked about loads, sizes or rates beyond the data.
- For trajectories, load paths and other histories, give every window of one history the same `group`, and split by group (see `design-path-dependent-splits`).

## Budget

Start with about 10 cases per parameter for smooth responses, and add cases where the audit or the uncertainty bands show trouble. Solve one case at three mesh sizes first and run `verify-solver-data` on it before paying for the whole sweep.

## Provenance

`run_sweep.py` writes `provenance.json` beside the data: command, backend and version, Python and platform, git commit, hash of the design, and SHA-256 of `cases.jsonl`. Commit the sweep file and the provenance; regenerate rather than edit the data.

## FEniCSx

The `fenicsx-heat-2d` backend needs dolfinx with PETSc, which installs from conda-forge:

```bash
micromamba create -n fenicsx -c conda-forge python=3.12 fenics-dolfinx mpich
micromamba run -n fenicsx python scripts/run_sweep.py --cases cases.json --backend fenicsx-heat-2d --elements 32 --out data
```

It was tested with dolfinx 0.11. The dolfinx API changes between minor versions; the backend records the installed version in every case, and `verify-solver-data` rejects datasets that mix versions. To add a problem, copy `scripts/backend_fenicsx.py`, keep its `NAME`, `REQUIRED` and `solve(parameters, elements, ...)` interface, add an MMS mode, and register it in `BACKENDS` in `scripts/run_sweep.py`.
