"""MOOSE inputs, runs and outputs for the coupled reference problems.

Two problems, with the parameter names of the specs in
audit-multiphysics-coupling/references:

* ``thermoelastic-bilayer``: steady heat conduction and small-strain
  elasticity on a one-dimensional bar of two materials (heat_transfer and
  solid_mechanics modules). Parameters L, a, k1, k2, E1, E2, alpha1, alpha2, s.
* ``terzaghi-consolidation``: Biot consolidation of a laterally confined
  column (porous_flow module, PorousFlowBasicTHM with constant Biot modulus,
  as in MOOSE's own Terzaghi test). Parameters H, Kv, M, alpha, kappa, q, t.

``write_input`` returns the input text; ``run`` writes it, runs MOOSE and
parses the CSV output; ``solve`` gives the generate-solver-data backend
interface. Only ``run`` and ``solve`` need MOOSE: set ``MOOSE_EXECUTABLE`` or
put ``moose-opt`` on the PATH (conda package ``moose`` from the INL channel).

Coordinates follow the specs: the bar runs along x from 0 to L; the column's
depth x runs down from the drained top, and the displacement u is positive
downward. MOOSE's column runs along z from the base (z = 0) to the top
(z = H), so x = H - z and u = -disp_z.
"""

from __future__ import annotations

import csv
import math
import os
import shutil
import subprocess
import tempfile
from pathlib import Path
from typing import Any

PROBLEMS = ("thermoelastic-bilayer", "terzaghi-consolidation")
REQUIRED = {
    "thermoelastic-bilayer": ("L", "a", "k1", "k2", "E1", "E2", "alpha1", "alpha2", "s"),
    "terzaghi-consolidation": ("H", "Kv", "M", "alpha", "kappa", "q"),
}
POROSITY = 0.1  # only the initial value enters, through the Biot modulus
VISCOSITY = 1.0e-3  # Pa s; the permeability is kappa * VISCOSITY


class MooseNotFound(RuntimeError):
    """No MOOSE executable: set MOOSE_EXECUTABLE or install the conda package moose."""


def executable() -> str:
    candidate = os.environ.get("MOOSE_EXECUTABLE") or shutil.which("moose-opt")
    if not candidate:
        raise MooseNotFound("set MOOSE_EXECUTABLE or put moose-opt on the PATH")
    return candidate


def available() -> bool:
    try:
        executable()
    except MooseNotFound:
        return False
    return True


def version() -> str:
    try:
        output = subprocess.run([executable(), "--version"], capture_output=True, text=True, timeout=120)
    except (MooseNotFound, OSError, subprocess.TimeoutExpired):
        return "unknown"
    lines = [line.strip() for line in (output.stdout or output.stderr).splitlines() if line.strip()]
    return lines[0].removeprefix("Application Version:").strip() if lines else "unknown"


def number(value: float) -> str:
    return repr(float(value))


def check_parameters(problem: str, parameters: dict[str, float]) -> None:
    if problem not in REQUIRED:
        raise ValueError(f"unknown problem {problem!r}; choose from {PROBLEMS}")
    missing = [name for name in REQUIRED[problem] if name not in parameters]
    if missing:
        raise KeyError(f"{problem} needs parameters {missing}")


# --------------------------------------------------------------------------
# Inputs
# --------------------------------------------------------------------------


def point_values(prefix: str, variable: str, points: list[tuple[float, float, float]]) -> list[str]:
    lines = []
    for index, (x, y, z) in enumerate(points):
        lines += [
            f"  [{prefix}_{index:04d}]",
            "    type = PointValue",
            f"    variable = {variable}",
            f"    point = '{number(x)} {number(y)} {number(z)}'",
            "    use_displaced_mesh = false",
            "    outputs = csv",
            "  []",
        ]
    return lines


def bilayer_input(p: dict[str, float], cells: int, file_base: str = "bilayer") -> str:
    L, a = float(p["L"]), float(p["a"])
    interface = a / L * cells
    if abs(interface - round(interface)) > 1e-9:
        raise ValueError(f"choose cells so that x = a is a node: a / L * cells = {interface}")
    h = L / cells
    nodes = [(i * h, 0.0, 0.0) for i in range(cells + 1)]
    centres = [((i + 0.5) * h, 0.0, 0.0) for i in range(cells)]
    layers = []
    for block, suffix in ((0, "1"), (1, "2")):
        layers += [
            f"  [conductivity_{suffix}]",
            "    type = HeatConductionMaterial",
            f"    block = {block}",
            f"    thermal_conductivity = {number(p['k' + suffix])}",
            "  []",
            f"  [elasticity_{suffix}]",
            "    type = ComputeIsotropicElasticityTensor",
            f"    block = {block}",
            f"    youngs_modulus = {number(p['E' + suffix])}",
            "    poissons_ratio = 0",
            "  []",
            f"  [thermal_strain_{suffix}]",
            "    type = ComputeThermalExpansionEigenstrain",
            f"    block = {block}",
            "    temperature = T",
            "    stress_free_temperature = 0",
            f"    thermal_expansion_coeff = {number(p['alpha' + suffix])}",
            "    eigenstrain_name = thermal_strain",
            "  []",
        ]
    lines = [
        "# Thermo-elastic bilayer: -(k T')' = s, T = 0 at both ends; sigma' = 0,",
        "# sigma = E (u' - alpha T), u = 0 at both ends. Poisson's ratio 0 gives",
        "# the uniaxial stress of the spec in one dimension. Written by sciml-ecc.",
        "",
        "[Mesh]",
        "  [bar]",
        "    type = GeneratedMeshGenerator",
        "    dim = 1",
        f"    nx = {cells}",
        "    xmin = 0",
        f"    xmax = {number(L)}",
        "  []",
        "  [layer_2]",
        "    type = SubdomainBoundingBoxGenerator",
        "    input = bar",
        "    block_id = 1",
        f"    bottom_left = '{number(a)} -1 -1'",
        f"    top_right = '{number(L)} 1 1'",
        "  []",
        "[]",
        "",
        "[GlobalParams]",
        "  displacements = 'disp_x'",
        "[]",
        "",
        "[Variables]",
        "  [T]",
        "  []",
        "[]",
        "",
        "[Kernels]",
        "  [conduction]",
        "    type = HeatConduction",
        "    variable = T",
        "    use_displaced_mesh = false  # small strain: conduct on the reference mesh",
        "  []",
        "  [source]",
        "    type = HeatSource",
        "    variable = T",
        "    use_displaced_mesh = false",
        f"    value = {number(p['s'])}",
        "  []",
        "[]",
        "",
        "[Physics]",
        "  [SolidMechanics]",
        "    [QuasiStatic]",
        "      [all]",
        "        strain = SMALL",
        "        add_variables = true",
        "        eigenstrain_names = thermal_strain",
        "        temperature = T  # couples the thermal strain into the Jacobian",
        "        generate_output = 'stress_xx'",
        "      []",
        "    []",
        "  []",
        "[]",
        "",
        "[BCs]",
        "  [ends_at_reference_temperature]",
        "    type = DirichletBC",
        "    variable = T",
        "    boundary = 'left right'",
        "    value = 0",
        "  []",
        "  [ends_clamped]",
        "    type = DirichletBC",
        "    variable = disp_x",
        "    boundary = 'left right'",
        "    value = 0",
        "  []",
        "[]",
        "",
        "[Materials]",
        *layers,
        "  [stress]",
        "    type = ComputeLinearElasticStress",
        "  []",
        "[]",
        "",
        "[Postprocessors]",
        *point_values("T", "T", nodes),
        *point_values("u", "disp_x", nodes),
        *point_values("sigma", "stress_xx", centres),
        "[]",
        "",
        "[Preconditioning]",
        "  [coupled]",
        "    type = SMP",
        "    full = true",
        "  []",
        "[]",
        "",
        "[Executioner]",
        "  type = Steady",
        "  solve_type = NEWTON",
        "  petsc_options_iname = '-pc_type'",
        "  petsc_options_value = 'lu'",
        "  automatic_scaling = true",
        "  line_search = none",
        "  nl_rel_tol = 1e-10",
        "  nl_abs_tol = 1e-14",
        "[]",
        "",
        "[Outputs]",
        f"  file_base = {file_base}",
        "  [csv]",
        "    type = CSV",
        "  []",
        "[]",
        "",
    ]
    return "\n".join(lines)


def fluid_bulk_modulus(p: dict[str, float]) -> float:
    """Kf such that PorousFlowConstantBiotModulus gives M:
    1/M = (1 - alpha)(alpha - phi) / K + phi / Kf, with K = 2 Kv / 3 for the Lame pair below."""
    alpha, M = float(p["alpha"]), float(p["M"])
    bulk = 2.0 * float(p["Kv"]) / 3.0
    remainder = 1.0 / M - (1.0 - alpha) * (alpha - POROSITY) / bulk
    if remainder <= 0:
        raise ValueError("M is above the largest Biot modulus 1 / ((1 - alpha)(alpha - phi) / K) at porosity 0.1: lower M or stiffen the skeleton")
    return POROSITY / remainder


def consolidation_times(p: dict[str, float], end: float, steps: int) -> list[float]:
    """Geometric times from 1e-4 of the consolidation time to the end."""
    alpha, Kv, M, kappa, H = (float(p[k]) for k in ("alpha", "Kv", "M", "kappa", "H"))
    cv = kappa * M * Kv / (Kv + alpha * alpha * M)
    start = min(1e-4 * H * H / cv, end / steps)
    ratio = (end / start) ** (1.0 / (steps - 1))
    return [start * ratio**k for k in range(steps - 1)] + [end]


def load_blocks(q: float, history: list[tuple[float, float]] | None) -> tuple[list[str], list[str]]:
    """The top load: constant q, or a history of (time, load) steps, each load
    holding from its time to the next (PiecewiseConstant, LEFT_INCLUSIVE)."""
    if not history:
        return [], ["    type = NeumannBC", f"    value = {number(-q)}"]
    points = [(0.0, 0.0)] + list(history) if history[0][0] > 0 else list(history)
    functions = [
        "[Functions]",
        "  [top_load_history]",
        "    type = PiecewiseConstant",
        f"    x = '{' '.join(number(t) for t, _ in points)}'",
        f"    y = '{' '.join(number(0.0 - v) for _, v in points)}'",  # compressive, along -z
        "    direction = LEFT_INCLUSIVE",
        "  []",
        "[]",
        "",
    ]
    return functions, ["    type = FunctionNeumannBC", "    function = top_load_history"]


def consolidation_input(p: dict[str, float], cells: int, times: list[float], file_base: str = "consolidation",
                        load_history: list[tuple[float, float]] | None = None) -> str:
    H, Kv, alpha, q = float(p["H"]), float(p["Kv"]), float(p["alpha"]), float(p["q"])
    functions, load_bc = load_blocks(q, load_history)
    shear, lame = Kv / 4.0, Kv / 2.0  # lambda + 2 mu = Kv, bulk modulus 2 Kv / 3
    permeability = float(p["kappa"]) * VISCOSITY
    kf = fluid_bulk_modulus(p)
    nodes = [(0.0, 0.0, H * k / cells) for k in range(cells + 1)]
    # The residuals are in newtons (mechanics) and cubic metres per second
    # (fluid). Scaling both by their natural sizes, the load on the unit
    # cross-section and the drained flux kappa q / H through it, makes the
    # nonlinear tolerances below dimensionless and reachable above roundoff.
    load = max([abs(q)] + [abs(value) for _, value in (load_history or [])]) or 1.0
    force_scale, flux_scale = load * 1.0, float(p["kappa"]) * load * 1.0 / H
    lines = [
        "# Terzaghi consolidation with compressible constituents: a laterally",
        "# confined column, drained at the top (z = H) where the load q acts, sealed",
        "# and fixed at the base (z = 0). Follows MOOSE's terzaghi_basicthm test.",
        "# Written by sciml-ecc.",
        "",
        "[Mesh]",
        "  [column]",
        "    type = GeneratedMeshGenerator",
        "    dim = 3",
        "    nx = 1",
        "    ny = 1",
        f"    nz = {cells}",
        "    xmin = -0.5",
        "    xmax = 0.5",
        "    ymin = -0.5",
        "    ymax = 0.5",
        "    zmin = 0",
        f"    zmax = {number(H)}",
        "  []",
        "[]",
        "",
        "[GlobalParams]",
        "  displacements = 'disp_x disp_y disp_z'",
        "  PorousFlowDictator = dictator",
        "  block = 0",
        "[]",
        "",
        "[Variables]",
        "  [disp_x]",
        f"    scaling = {number(1.0 / force_scale)}",
        "  []",
        "  [disp_y]",
        f"    scaling = {number(1.0 / force_scale)}",
        "  []",
        "  [disp_z]",
        f"    scaling = {number(1.0 / force_scale)}",
        "  []",
        "  [porepressure]",
        f"    scaling = {number(1.0 / flux_scale)}",
        "  []",
        "[]",
        "",
        "[BCs]",
        "  [confine_x]",
        "    type = DirichletBC",
        "    variable = disp_x",
        "    value = 0",
        "    boundary = 'left right'",
        "  []",
        "  [confine_y]",
        "    type = DirichletBC",
        "    variable = disp_y",
        "    value = 0",
        "    boundary = 'bottom top'",
        "  []",
        "  [base_fixed]",
        "    type = DirichletBC",
        "    variable = disp_z",
        "    value = 0",
        "    boundary = back",
        "  []",
        "  [top_drained]",
        "    type = DirichletBC",
        "    variable = porepressure",
        "    value = 0",
        "    boundary = front",
        "  []",
        "  [top_load]",
        *load_bc,
        "    variable = disp_z",
        "    boundary = front",
        "  []",
        "[]",
        "",
        *functions,
        "[FluidProperties]",
        "  [water]",
        "    type = SimpleFluidProperties",
        "    thermal_expansion = 0",
        f"    bulk_modulus = {number(kf)}",
        f"    viscosity = {number(VISCOSITY)}",
        "    density0 = 1000",
        "  []",
        "[]",
        "",
        "[PorousFlowBasicTHM]",
        "  coupling_type = HydroMechanical",
        "  displacements = 'disp_x disp_y disp_z'",
        "  multiply_by_density = false",
        "  porepressure = porepressure",
        f"  biot_coefficient = {number(alpha)}",
        "  gravity = '0 0 0'",
        "  fp = water",
        "[]",
        "",
        "[Materials]",
        "  [elasticity_tensor]",
        "    type = ComputeElasticityTensor",
        f"    C_ijkl = '{number(lame)} {number(shear)}'",
        "    fill_method = symmetric_isotropic",
        "  []",
        "  [strain]",
        "    type = ComputeSmallStrain",
        "  []",
        "  [stress]",
        "    type = ComputeLinearElasticStress",
        "  []",
        "  [porosity]",
        "    type = PorousFlowPorosityConst",
        f"    porosity = {number(POROSITY)}",
        "  []",
        "  [biot_modulus]",
        "    type = PorousFlowConstantBiotModulus",
        f"    biot_coefficient = {number(alpha)}",
        f"    fluid_bulk_modulus = {number(kf)}",
        f"    solid_bulk_compliance = {number(1.0 / (lame + 2.0 * shear / 3.0))}",
        "  []",
        "  [permeability]",
        "    type = PorousFlowPermeabilityConst",
        f"    permeability = '{number(permeability)} 0 0  0 {number(permeability)} 0  0 0 {number(permeability)}'",
        "  []",
        "[]",
        "",
        "[Postprocessors]",
        *point_values("p", "porepressure", nodes),
        *point_values("w", "disp_z", nodes),
        "[]",
        "",
        "[Preconditioning]",
        "  [coupled]",
        "    type = SMP",
        "    full = true",
        "  []",
        "[]",
        "",
        "[Executioner]",
        "  type = Transient",
        "  solve_type = NEWTON",
        "  petsc_options_iname = '-pc_type'",
        "  petsc_options_value = 'lu'",
        "  line_search = none",
        "  nl_rel_tol = 1e-10",
        "  nl_abs_tol = 1e-10",
        "  start_time = 0",
        f"  end_time = {number(times[-1])}",
        "  [TimeStepper]",
        "    type = TimeSequenceStepper",
        f"    time_sequence = '{' '.join(number(t) for t in times)}'",
        "  []",
        "[]",
        "",
        "[Outputs]",
        f"  file_base = {file_base}",
        "  execute_on = 'timestep_end'",
        "  [csv]",
        "    type = CSV",
        "  []",
        "[]",
        "",
    ]
    return "\n".join(lines)


def write_input(problem: str, parameters: dict[str, float], cells: int, times: list[float] | None = None,
                load_history: list[tuple[float, float]] | None = None) -> str:
    check_parameters(problem, parameters)
    if problem == "thermoelastic-bilayer":
        return bilayer_input(parameters, cells)
    if times is None:
        raise ValueError("terzaghi-consolidation needs output times")
    return consolidation_input(parameters, cells, times, load_history=load_history)


def history_times(load_history: list[tuple[float, float]], refine: list[float]) -> list[float]:
    """Time steps for a load history: each load change is preceded by a step
    of 1e-6 of its time, so the change acts as an instantaneous (undrained) jump."""
    times = set(t for t in refine if t > 0)
    previous = 0.0
    for t, value in load_history:
        if t > 0 and value != previous:
            times.add(t * (1 - 1e-6))
        if t > 0:
            times.add(t)
        previous = value
    return sorted(times)


# --------------------------------------------------------------------------
# Outputs
# --------------------------------------------------------------------------


def read_csv(path: Path) -> list[dict[str, float]]:
    with open(path, newline="") as handle:
        return [{key: float(value) for key, value in row.items()} for row in csv.DictReader(handle)]


def columns(row: dict[str, float], prefix: str) -> list[float]:
    names = sorted(name for name in row if name.startswith(prefix + "_") and name[len(prefix) + 1 :].isdigit())
    return [row[name] for name in names]


def parse_bilayer(rows: list[dict[str, float]], p: dict[str, float], cells: int) -> dict[str, Any]:
    last = rows[-1]
    h = float(p["L"]) / cells
    return {"x": [i * h for i in range(cells + 1)], "T": columns(last, "T"), "u": columns(last, "u"),
            "x_centres": [(i + 0.5) * h for i in range(cells)], "sigma": columns(last, "sigma")}


def parse_consolidation(rows: list[dict[str, float]], p: dict[str, float], cells: int) -> dict[str, Any]:
    """Depth x = H - z from the top; u = -disp_z, positive downward. Rows ordered by depth."""
    H = float(p["H"])
    depth = [H - H * k / cells for k in range(cells + 1)][::-1]
    rows = [row for row in rows if row["time"] > 0]
    return {
        "x": depth,
        "times": [row["time"] for row in rows],
        "p": [columns(row, "p")[::-1] for row in rows],
        "u": [[-value for value in columns(row, "w")][::-1] for row in rows],
    }


def run(problem: str, parameters: dict[str, float], cells: int, times: list[float] | None = None,
        workdir: Path | None = None, timeout: float = 600.0,
        load_history: list[tuple[float, float]] | None = None) -> dict[str, Any]:
    """Write the input, run MOOSE and return the parsed fields."""
    exe = executable()
    text = write_input(problem, parameters, cells, times, load_history)
    base = "bilayer" if problem == "thermoelastic-bilayer" else "consolidation"
    with tempfile.TemporaryDirectory(prefix="sciml-moose-") as scratch:
        folder = Path(workdir) if workdir is not None else Path(scratch)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{base}.i").write_text(text)
        completed = subprocess.run([exe, "-i", f"{base}.i", "--color", "off"], cwd=folder,
                                   capture_output=True, text=True, timeout=timeout)
        if completed.returncode != 0:
            tail = "\n".join((completed.stdout + completed.stderr).splitlines()[-30:])
            raise RuntimeError(f"MOOSE failed with code {completed.returncode}:\n{tail}")
        rows = read_csv(folder / f"{base}.csv")
    if problem == "thermoelastic-bilayer":
        return parse_bilayer(rows, parameters, cells)
    return parse_consolidation(rows, parameters, cells)


# --------------------------------------------------------------------------
# Interpolation for adapters
# --------------------------------------------------------------------------


def interpolate(nodes: list[float], values: list[float], x: float) -> float:
    if x <= nodes[0]:
        return values[0]
    if x >= nodes[-1]:
        return values[-1]
    low, high = 0, len(nodes) - 1
    while high - low > 1:
        middle = (low + high) // 2
        if nodes[middle] <= x:
            low = middle
        else:
            high = middle
    s = (x - nodes[low]) / (nodes[high] - nodes[low])
    return values[low] + s * (values[high] - values[low])


def in_time(times: list[float], rows: list[list[float]], t: float) -> list[float]:
    """Linear in time between output rows; zero before the first output (no load yet at t <= 0)."""
    if t <= 0:
        return [0.0] * len(rows[0])
    if t <= times[0]:
        return list(rows[0])
    if t >= times[-1]:
        return list(rows[-1])
    k = max(i for i, value in enumerate(times) if value <= t)
    s = (t - times[k]) / (times[k + 1] - times[k])
    return [a + s * (b - a) for a, b in zip(rows[k], rows[k + 1])]


def finite(values: list[float]) -> bool:
    return all(math.isfinite(v) for v in values)
