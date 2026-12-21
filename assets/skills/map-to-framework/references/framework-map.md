# Framework Map

Which library to use for each method from `choose-physics-ai-method`, with the entry points that exist in the version listed. The data lives in `references/frameworks.json`; `scripts/check_environment.py` reads it. Versions and entry points were checked on 2026-12-21 against the published packages. Check again with the package's changelog when the installed major version differs.

## Versions

| Framework         | Distribution         | Import            | Checked version | Python       |
| ----------------- | -------------------- | ----------------- | --------------- | ------------ |
| FEniCSx           | `fenics-dolfinx`     | `dolfinx`         | 0.11.0          | conda-forge  |
| PhysicsNeMo       | `nvidia-physicsnemo` | `physicsnemo`     | 2.3.0           | ≥3.11, <3.15 |
| neuraloperator    | `neuraloperator`     | `neuralop`        | 2.0.0           | ≥3.9         |
| DeepXDE           | `deepxde`            | `deepxde`         | 1.15.1          | ≥3.9         |
| PyTorch           | `torch`              | `torch`           | 2.16.0          | ≥3.11        |
| JAX               | `jax`                | `jax`             | 0.12.2          | ≥3.12        |
| PyTorch Geometric | `torch-geometric`    | `torch_geometric` | 2.8.1           | ≥3.10        |
| scikit-learn      | `scikit-learn`       | `sklearn`         | 1.10.0          | ≥3.12        |
| pyMOR             | `pymor`              | `pymor`           | 2026.2.0        | ≥3.12        |
| NumPy             | `numpy`              | `numpy`           | 2.5.5           | ≥3.12        |

## Methods

| Method               | First choice                                                  | Alternatives                                                                              |
| -------------------- | ------------------------------------------------------------- | ----------------------------------------------------------------------------------------- |
| Solve directly       | FEniCSx `dolfinx.fem.petsc.LinearProblem`, `NonlinearProblem` |                                                                                           |
| Reduced-order model  | pyMOR `pymor.algorithms.pod.pod`                              | NumPy `numpy.linalg.svd` with a regression on the coefficients                            |
| Regression surrogate | scikit-learn `GaussianProcessRegressor`                       | A small PyTorch network                                                                   |
| PINN                 | DeepXDE `deepxde.data.PDE`, `TimePDE`, `nn.FNN`, `Model`      | PhysicsNeMo `physicsnemo.models.mlp.FullyConnected`; PyTorch or JAX by hand               |
| VPINN                | PyTorch or JAX by hand                                        | None of the mapped libraries ships a VPINN model                                          |
| Neural operator      | neuraloperator `neuralop.models.FNO`, `TFNO`                  | PhysicsNeMo `physicsnemo.models.fno.FNO`, `afno.AFNO`; DeepXDE `nn.DeepONetCartesianProd` |
| Mesh graph network   | PhysicsNeMo `physicsnemo.models.meshgraphnet.MeshGraphNet`    | PyTorch Geometric `torch_geometric.nn.MessagePassing`                                     |
| FEM-ML hybrid        | FEniCSx `NonlinearProblem` as host                            | Learned law in PyTorch (`torch.func.jacrev` for the tangent) or JAX (`jax.jacfwd`)        |

## Entry Points Worth Knowing

- FEniCSx 0.11: `LinearProblem(a, L, bcs=..., petsc_options_prefix="...")` requires the prefix, and `solve()` returns the solution `Function`. Boundary facets come from `dolfinx.mesh.exterior_facet_indices`; point evaluation uses `dolfinx.geometry.bb_tree` and `compute_colliding_cells`. `generate-solver-data` ships a working backend.
- DeepXDE: the backend is chosen with the `DDE_BACKEND` environment variable or `python -m deepxde.backend.set_default_backend BACKEND`; backends are `tensorflow.compat.v1`, `tensorflow`, `pytorch`, `jax` and `paddle`. Not every network exists for every backend.
- neuraloperator: `FNO(n_modes=(16, 16), in_channels=..., out_channels=..., hidden_channels=...)`; the number of entries in `n_modes` sets the dimension.
- PhysicsNeMo: `FNO(in_channels, out_channels, dimension=2, num_fno_modes=16)`; `MeshGraphNet(input_dim_nodes, input_dim_edges, output_dim)`; `FullyConnected(in_features, layer_size, out_features, num_layers)`.

## Hand-over to NVIDIA Skills

When PhysicsNeMo is chosen, hand over to NVIDIA's own agent skills for library detail and keep the verification here. Install them with `npx skills add nvidia/skills`, or in Claude Code with `/plugin marketplace add NVIDIA/skills`.

| NVIDIA skill               | Use for                                           |
| -------------------------- | ------------------------------------------------- |
| `physicsnemo-discover`     | Finding the PhysicsNeMo model, example and recipe |
| `physicsnemo-shard-tensor` | Domain-parallel training of large meshes or grids |
| `warp-debug-gradients`     | Gradients through NVIDIA Warp kernels             |
| `newton-usage`             | Rigid and soft body simulation with Newton        |

The contracts, audit, uncertainty and data checks from this pack apply unchanged to a model built with any of these libraries: `run-physics-audit` needs only the adapter in its `references/adapter.md`.
