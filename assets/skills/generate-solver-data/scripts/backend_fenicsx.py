"""FEniCSx backend: steady heat conduction on a square plate, with dolfinx.

-div(k grad T) = s on (0, L) x (0, L), T = 0 on the boundary, solved with
Lagrange elements on a uniform triangle mesh and a direct solver. With
``mms=True`` the source is manufactured from T = A sin(pi x / L) sin(pi y / L),
where A is the parameter ``s`` read as an amplitude in K, and the L2 error is
reported, so the same backend verifies itself.

Needs dolfinx (tested with 0.11, conda-forge package fenics-dolfinx), mpi4py
and petsc4py. Serial only: the plate is meant to be small.

Outputs: the temperature sampled on a probe grid, its maximum and mean, and
in MMS mode the L2 error.
"""

from __future__ import annotations

from typing import Any

NAME = "fenicsx-heat-2d"
REQUIRED = ("L", "k", "s")


def version() -> str:
    import dolfinx

    return dolfinx.__version__


def solve(parameters: dict[str, float], elements: int, degree: int = 1, mms: bool = False, probes: int = 11) -> dict[str, Any]:
    import numpy as np
    import ufl
    from dolfinx import default_scalar_type, fem, geometry, mesh
    from dolfinx.fem.petsc import LinearProblem
    from mpi4py import MPI

    missing = [name for name in REQUIRED if name not in parameters]
    if missing:
        raise KeyError(f"{NAME} needs parameters {missing}")
    L, k, s = (float(parameters[name]) for name in REQUIRED)

    domain = mesh.create_rectangle(
        MPI.COMM_SELF, [np.array([0.0, 0.0]), np.array([L, L])], [elements, elements], mesh.CellType.triangle
    )
    space = fem.functionspace(domain, ("Lagrange", degree))
    tdim = domain.topology.dim
    domain.topology.create_connectivity(tdim - 1, tdim)
    boundary_dofs = fem.locate_dofs_topological(space, tdim - 1, mesh.exterior_facet_indices(domain.topology))
    bc = fem.dirichletbc(default_scalar_type(0.0), boundary_dofs, space)

    trial, test = ufl.TrialFunction(space), ufl.TestFunction(space)
    x = ufl.SpatialCoordinate(domain)
    conductivity = fem.Constant(domain, default_scalar_type(k))
    if mms:
        exact = s * ufl.sin(ufl.pi * x[0] / L) * ufl.sin(ufl.pi * x[1] / L)
        source = 2.0 * (ufl.pi / L) ** 2 * conductivity * exact
    else:
        source = fem.Constant(domain, default_scalar_type(s))
    bilinear = conductivity * ufl.dot(ufl.grad(trial), ufl.grad(test)) * ufl.dx
    linear = source * test * ufl.dx
    problem = LinearProblem(
        bilinear,
        linear,
        bcs=[bc],
        petsc_options={"ksp_type": "preonly", "pc_type": "lu"},
        petsc_options_prefix="sciml_heat_",
    )
    temperature = problem.solve()

    grid = [L * i / (probes - 1) for i in range(probes)]
    points = np.array([[gx, gy, 0.0] for gy in grid for gx in grid])
    tree = geometry.bb_tree(domain, tdim)
    colliding = geometry.compute_colliding_cells(domain, geometry.compute_collisions_points(tree, points), points)
    cells = np.array([colliding.links(i)[0] for i in range(len(points))], dtype=np.int32)
    sampled = temperature.eval(points, cells).ravel()

    mean = fem.assemble_scalar(fem.form(temperature * ufl.dx)) / (L * L)
    result: dict[str, Any] = {
        "probe_points": [[float(p[0]), float(p[1])] for p in points],
        "T": [float(value) for value in sampled],
        "max_temperature": float(temperature.x.array.max()),
        "mean_temperature": float(mean),
        "dofs": int(space.dofmap.index_map.size_global),
    }
    if mms:
        error = fem.assemble_scalar(fem.form((temperature - exact) ** 2 * ufl.dx))
        result["l2_error"] = float(np.sqrt(error))
    return result
