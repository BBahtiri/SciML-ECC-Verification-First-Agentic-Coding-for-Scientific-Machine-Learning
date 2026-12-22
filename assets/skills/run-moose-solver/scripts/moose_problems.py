"""MOOSE inputs, runs and outputs for the coupled reference problems.

Two problems, with the parameter names of the specs in
audit-multiphysics-coupling/references:

* ``thermoelastic-bilayer``: steady heat conduction and small-strain
  elasticity on a one-dimensional bar of two materials (heat_transfer and
  solid_mechanics modules). Parameters L, a, k1, k2, E1, E2, alpha1, alpha2, s.
* ``terzaghi-consolidation``: Biot consolidation of a laterally confined
  column (porous_flow module, PorousFlowBasicTHM with constant Biot modulus,
  as in MOOSE's own Terzaghi test). Parameters H, Kv, M, alpha, kappa, q, t.
* ``acoustic-elastic-bar``: a pressure pulse in an acoustic fluid column that
  crosses into a laterally confined elastic bar (fsi module: AcousticInertia
  and StructureAcousticInterface, as in MOOSE's 1D_struc_acoustic test;
  solid_mechanics for the bar; Newmark's average acceleration). Parameters a,
  L, rho_s, E_s, nu_s, rho_f, c_f, P, tp, t.
* ``phase-field-bar``: AT2 phase-field fracture of a bar under a prescribed end
  displacement with unloading and reloading (phase_field module: AllenCahn
  and ACInterface for the damage, ComputeLinearElasticPFFractureStress with
  the spectral strain split and the history field, as in MOOSE's
  crack2d_iso_wo_time test). Parameters L, E, Gc, l, lam, t.

``write_input`` returns the input text; ``run`` writes it, runs MOOSE and
parses the CSV output; ``solve`` gives the generate-solver-data backend
interface. Only ``run`` and ``solve`` need MOOSE: set ``MOOSE_EXECUTABLE`` or
put ``moose-opt`` on the PATH (conda package ``moose`` from the INL channel).

Coordinates follow the specs: the bars run along x from 0 to L; the column's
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

PROBLEMS = ("thermoelastic-bilayer", "terzaghi-consolidation", "acoustic-elastic-bar", "phase-field-bar")
REQUIRED = {
    "thermoelastic-bilayer": ("L", "a", "k1", "k2", "E1", "E2", "alpha1", "alpha2", "s"),
    "terzaghi-consolidation": ("H", "Kv", "M", "alpha", "kappa", "q"),
    "acoustic-elastic-bar": ("a", "L", "rho_s", "E_s", "nu_s", "rho_f", "c_f", "P", "tp"),
    "phase-field-bar": ("L", "E", "Gc", "l", "lam"),
}
BASES = {
    "thermoelastic-bilayer": "bilayer",
    "terzaghi-consolidation": "consolidation",
    "acoustic-elastic-bar": "acoustic",
    "phase-field-bar": "phase_field",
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


def samplers(entries: list[tuple[str, str, str, str]]) -> list[str]:
    """VectorPostprocessors (name, type, variables, block) that write one CSV per
    time step, sorted by x. Far cheaper than one PointValue per node."""
    lines = []
    for name, kind, variables, block in entries:
        lines += [
            f"  [{name}]",
            f"    type = {kind}",
            f"    variable = '{variables}'",
            f"    block = {block}",
            "    sort_by = x",
            "    execute_on = 'initial timestep_end'",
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


def p_wave_modulus(p: dict[str, float]) -> float:
    """Modulus of the laterally confined bar, E (1 - nu) / ((1 + nu)(1 - 2 nu)):
    what a one-dimensional MOOSE mesh gives for ComputeIsotropicElasticityTensor."""
    E, nu = float(p["E_s"]), float(p["nu_s"])
    return E * (1 - nu) / ((1 + nu) * (1 - 2 * nu))


def acoustic_grid(p: dict[str, float], per_pulse: int, until: float = 0.0, courant: float = 0.5) -> dict[str, float]:
    """Elements and time step of the acoustic-elastic bar, as in audit-multiphysics-coupling's
    AcousticElasticFE: ``per_pulse`` elements over the distance c tp that each medium's
    wave covers during the pulse, a step of ``courant`` times the shorter element transit
    time, and an end time long enough for two passes through both media."""
    a, L, c_f, tp = float(p["a"]), float(p["L"]), float(p["c_f"]), float(p["tp"])
    M = p_wave_modulus(p)
    c_s = math.sqrt(M / float(p["rho_s"]))
    ns = max(2, math.ceil(a * per_pulse / (c_s * tp)))
    nf = max(2, math.ceil((L - a) * per_pulse / (c_f * tp)))
    hs, hf = a / ns, (L - a) / nf
    dt = courant * min(hs / c_s, hf / c_f)
    horizon = max(until, 2.0 * ((L - a) / c_f + a / c_s) + tp)
    steps = int(math.ceil(horizon / dt))
    return {"ns": ns, "nf": nf, "hs": hs, "hf": hf, "dt": dt, "steps": steps, "M": M, "c_s": c_s}


def acoustic_input(p: dict[str, float], per_pulse: int, until: float = 0.0, file_base: str = "acoustic") -> str:
    a, L = float(p["a"]), float(p["L"])
    grid = acoustic_grid(p, per_pulse, until)
    # Residuals: the bar's in newtons per unit area, of the size of the pulse
    # P; the fluid's, int p_x q_x, of the size P / hf. Scaling by those makes
    # the tolerances below dimensionless.
    load = abs(float(p["P"])) or 1.0
    lines = [
        "# Acoustic fluid column on a <= x <= L, driven by a pressure pulse at x = L,",
        "# against a laterally confined elastic bar on 0 <= x <= a, free at x = 0.",
        "# Fluid: p_tt / c_f^2 - p_xx = 0; bar: rho_s u_tt = (M u_x)_x; at x = a the",
        "# fluid pressure loads the bar and p_x = -rho_f u_tt. Follows MOOSE's",
        "# 1D_struc_acoustic test, in SI units with small strain. Written by sciml-ecc.",
        "",
        "[Mesh]",
        "  [bar_and_column]",
        "    type = CartesianMeshGenerator",
        "    dim = 1",
        f"    dx = '{number(a)} {number(L - a)}'",
        f"    ix = '{grid['ns']} {grid['nf']}'",
        "    subdomain_id = '0 1'",
        "  []",
        "  [interface]",
        "    type = SideSetsBetweenSubdomainsGenerator",
        "    input = bar_and_column",
        "    primary_block = 1",
        "    paired_block = 0",
        "    new_boundary = interface",
        "  []",
        "[]",
        "",
        "[Variables]",
        "  [p]",
        "    block = 1",
        f"    scaling = {number(grid['hf'] / load)}",
        "  []",
        "  [disp_x]",
        "    block = 0",
        f"    scaling = {number(1.0 / load)}",
        "  []",
        "[]",
        "",
        "[AuxVariables]",
        "  [vel_x]",
        "    block = 0",
        "  []",
        "  [stress_xx]",
        "    order = CONSTANT",
        "    family = MONOMIAL",
        "    block = 0",
        "  []",
        "[]",
        "",
        "[Kernels]",
        "  [fluid_stiffness]",
        "    type = Diffusion",
        "    variable = p",
        "    block = 1",
        "  []",
        "  [fluid_inertia]",
        "    type = AcousticInertia",
        "    variable = p",
        "    block = 1",
        "  []",
        "  [bar_stiffness]",
        "    type = StressDivergenceTensors",
        "    variable = disp_x",
        "    component = 0",
        "    displacements = 'disp_x'",
        "    block = 0",
        "  []",
        "  [bar_inertia]",
        "    type = InertialForce",
        "    variable = disp_x",
        "    block = 0",
        "  []",
        "[]",
        "",
        "[AuxKernels]",
        "  [vel_x]",
        "    type = TestNewmarkTI  # the time integrator's velocity",
        "    displacement = disp_x",
        "    variable = vel_x",
        "    block = 0",
        "  []",
        "  [stress_xx]",
        "    type = RankTwoAux",
        "    rank_two_tensor = stress",
        "    variable = stress_xx",
        "    index_i = 0",
        "    index_j = 0",
        "    block = 0",
        "  []",
        "[]",
        "",
        "[InterfaceKernels]",
        "  [fluid_on_bar]",
        "    type = StructureAcousticInterface",
        "    variable = p",
        "    neighbor_var = disp_x",
        "    boundary = interface",
        f"    D = {number(p['rho_f'])}",
        "    component = 0",
        "  []",
        "[]",
        "",
        "[Functions]",
        "  [pulse]",
        "    type = ParsedFunction",
        "    expression = 'if(t < tp, P * sin(pi * t / tp)^2, 0)'",
        "    symbol_names = 'P tp'",
        f"    symbol_values = '{number(p['P'])} {number(p['tp'])}'",
        "  []",
        "[]",
        "",
        "[BCs]",
        "  [inlet_pressure]",
        "    type = FunctionDirichletBC",
        "    variable = p",
        "    boundary = right",
        "    function = pulse",
        "  []",
        "[]",
        "",
        "[Materials]",
        "  [fluid]",
        "    type = GenericConstantMaterial",
        "    prop_names = inv_co_sq",
        f"    prop_values = {number(1.0 / float(p['c_f']) ** 2)}",
        "    block = 1",
        "  []",
        "  [bar_density]",
        "    type = GenericConstantMaterial",
        "    prop_names = density",
        f"    prop_values = {number(p['rho_s'])}",
        "    block = 0",
        "  []",
        "  [elasticity]",
        "    type = ComputeIsotropicElasticityTensor",
        f"    youngs_modulus = {number(p['E_s'])}",
        f"    poissons_ratio = {number(p['nu_s'])}",
        "    block = 0",
        "  []",
        "  [strain]",
        "    type = ComputeSmallStrain",
        "    displacements = 'disp_x'",
        "    block = 0",
        "  []",
        "  [stress]",
        "    type = ComputeLinearElasticStress",
        "    block = 0",
        "  []",
        "[]",
        "",
        "[VectorPostprocessors]",
        *samplers([("bar", "NodalValueSampler", "disp_x vel_x", "0"),
                   ("bar_stress", "ElementValueSampler", "stress_xx", "0"),
                   ("fluid", "NodalValueSampler", "p", "1")]),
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
        "  nl_abs_tol = 1e-12",
        "  start_time = 0",
        f"  end_time = {number(grid['steps'] * grid['dt'])}",
        f"  dt = {number(grid['dt'])}",
        "  [TimeIntegrator]",
        "    type = NewmarkBeta  # beta = 1/4, gamma = 1/2: average acceleration",
        "  []",
        "[]",
        "",
        "[Outputs]",
        f"  file_base = {file_base}",
        "  [csv]",
        "    type = CSV",
        "    time_data = true",
        "  []",
        "[]",
        "",
    ]
    return "\n".join(lines)


def critical_strain(p: dict[str, float]) -> float:
    """Strain at the strength of the homogeneous AT2 bar, sqrt(Gc / (3 E l))."""
    return math.sqrt(float(p["Gc"]) / (3.0 * float(p["E"]) * float(p["l"])))


PF_STEP = 0.0025  # pseudo-time step of the default load path, as in audit-multiphysics-coupling


def load_steps(peak: float, load_history: list[tuple[float, float]]) -> tuple[list[int], list[float]]:
    """MOOSE step numbers at which each entry of a load history is reached, and
    the end displacement there. Each history step is cut into sub-steps that
    change ubar by at most 2 PF_STEP peak, the largest change per step of the
    default path: with larger steps the monolithic Newton solve can jump from
    the homogeneous solution to a localised one (a crack) that the bar's
    strength does not call for. The end displacement is linear between the
    history's entries, so its largest value so far, which the history field
    remembers, is the same at every entry as with one step per entry."""
    largest = 2.0 * PF_STEP * abs(peak)
    markers, previous, count = [], 0.0, 0
    for _, ubar in load_history:
        change = abs(ubar - previous)
        count += max(1, math.ceil(change / largest - 1e-9)) if largest > 0 else 1
        markers.append(count)
        previous = ubar
    return markers, [ubar for _, ubar in load_history]


def pull_blocks(peak: float, dt: float, load_history: list[tuple[float, float]] | None) -> tuple[list[str], list[str]]:
    """The end displacement and the time stepping. By default pseudo-time runs
    from 0 to 2 along the spec's load path in steps dt. A history of (time,
    ubar) pairs is applied as load steps, cut into sub-steps by
    ``load_steps``: MOOSE's time is then the step number."""
    if not load_history:
        function = [
            "  [pull]",
            "    type = ParsedFunction",
            "    expression = 'U * max(min(t, 2 - t), 2 * t - 2.5)'",
            "    symbol_names = 'U'",
            f"    symbol_values = '{number(peak)}'",
            "  []",
        ]
        stepping = ["  start_time = 0", "  end_time = 2", f"  num_steps = {int(round(2.0 / dt))}", f"  dt = {number(dt)}"]
        return function, stepping
    markers, ubars = load_steps(peak, load_history)
    function = [
        "  [pull]",
        "    type = PiecewiseLinear  # x: MOOSE step number",
        f"    x = '0 {' '.join(str(k) for k in markers)}'",
        f"    y = '0 {' '.join(number(ubar) for ubar in ubars)}'",
        "  []",
    ]
    return function, ["  start_time = 0", f"  end_time = {markers[-1]}", f"  num_steps = {markers[-1]}", "  dt = 1"]


def phase_field_input(p: dict[str, float], cells: int, dt: float = PF_STEP, file_base: str = "phase_field",
                      load_history: list[tuple[float, float]] | None = None) -> str:
    """Pseudo-time 0 to 2 along ubar(t) = lam eps_c L max(min(t, 2 - t), 2 t - 2.5),
    or one load step per entry of ``load_history``."""
    L, E, Gc, ell = float(p["L"]), float(p["E"]), float(p["Gc"]), float(p["l"])
    peak = float(p["lam"]) * critical_strain(p) * L
    function, stepping = pull_blocks(peak, dt, load_history)
    h = L / cells
    # Residuals: the bar's in newtons per unit area, of the size of the
    # strength E eps_c; the damage equation's of the size Gc / l per length.
    force_scale = E * critical_strain(p)
    damage_scale = Gc / ell * h
    lines = [
        "# AT2 phase-field fracture of a bar 0 <= x <= L, fixed at x = 0 and pulled",
        "# at x = L. sigma = g(c) E <eps>+ + E <eps>-, g = (1 - c)^2; damage from",
        "# (Gc / l + 2 H) c - Gc l c'' = 2 H, H the largest tensile energy so far.",
        "# Lame pair (0, E / 2) so that one dimension gives psi+ = E <eps>+^2 / 2.",
        "# Follows MOOSE's crack2d_iso_wo_time test. Written by sciml-ecc.",
        "",
        "[Mesh]",
        "  [bar]",
        "    type = GeneratedMeshGenerator",
        "    dim = 1",
        f"    nx = {cells}",
        "    xmin = 0",
        f"    xmax = {number(L)}",
        "  []",
        "[]",
        "",
        "[GlobalParams]",
        "  displacements = 'disp_x'",
        "[]",
        "",
        "[Variables]",
        "  [disp_x]",
        f"    scaling = {number(1.0 / force_scale)}",
        "  []",
        "  [c]",
        f"    scaling = {number(1.0 / damage_scale)}",
        "  []",
        "[]",
        "",
        "[Physics]",
        "  [SolidMechanics]",
        "    [QuasiStatic]",
        "      [bar]",
        "        strain = SMALL",
        "        generate_output = 'stress_xx'",
        "      []",
        "    []",
        "  []",
        "[]",
        "",
        "[Kernels]",
        "  [damage_on_stress]",
        "    type = PhaseFieldFractureMechanicsOffDiag",
        "    variable = disp_x",
        "    component = 0",
        "    c = c",
        "  []",
        "  [damage_bulk]",
        "    type = AllenCahn",
        "    variable = c",
        "    f_name = F",
        "  []",
        "  [damage_gradient]",
        "    type = ACInterface",
        "    variable = c",
        "    kappa_name = kappa_op",
        "  []",
        "[]",
        "",
        "[Functions]",
        *function,
        "[]",
        "",
        "[BCs]",
        "  [fixed]",
        "    type = DirichletBC",
        "    variable = disp_x",
        "    boundary = left",
        "    value = 0",
        "  []",
        "  [pulled]",
        "    type = FunctionDirichletBC",
        "    variable = disp_x",
        "    boundary = right",
        "    function = pull",
        "  []",
        "[]",
        "",
        "[Materials]",
        "  [fracture]",
        "    type = GenericConstantMaterial",
        "    prop_names = 'gc_prop l L'  # L: the Allen-Cahn mobility, 1 without a time derivative",
        f"    prop_values = '{number(Gc)} {number(ell)} 1'",
        "  []",
        "  [kappa]",
        "    type = ParsedMaterial",
        "    material_property_names = 'gc_prop l'",
        "    property_name = kappa_op",
        "    expression = 'gc_prop * l'",
        "  []",
        "  [elasticity]",
        "    type = ComputeElasticityTensor",
        f"    C_ijkl = '0 {number(E / 2.0)}'",
        "    fill_method = symmetric_isotropic",
        "  []",
        "  [stress]",
        "    type = ComputeLinearElasticPFFractureStress",
        "    c = c",
        "    E_name = elastic_energy",
        "    D_name = degradation",
        "    F_name = local_fracture_energy",
        "    decomposition_type = strain_spectral",
        "    use_current_history_variable = true  # H = max(H_old, psi+ now), as the staggered solve converges to",
        "  []",
        "  [degradation]",
        "    type = DerivativeParsedMaterial",
        "    property_name = degradation",
        "    coupled_variables = c",
        "    expression = '(1.0 - c)^2'",
        "    derivative_order = 2",
        "  []",
        "  [local_fracture_energy]",
        "    type = DerivativeParsedMaterial",
        "    property_name = local_fracture_energy",
        "    coupled_variables = c",
        "    material_property_names = 'gc_prop l'",
        "    expression = 'c^2 * gc_prop / 2 / l'",
        "    derivative_order = 2",
        "  []",
        "  [fracture_driving_energy]",
        "    type = DerivativeSumMaterial",
        "    coupled_variables = c",
        "    sum_materials = 'elastic_energy local_fracture_energy'",
        "    derivative_order = 2",
        "    property_name = F",
        "  []",
        "[]",
        "",
        "[VectorPostprocessors]",
        *samplers([("bar", "NodalValueSampler", "disp_x c", "0"),
                   ("bar_stress", "ElementValueSampler", "stress_xx", "0")]),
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
        "  # The history field max(H_old, psi+) is left out of the Jacobian, so Newton",
        "  # with the assembled Jacobian only converges linearly; Jacobian-free Newton",
        "  # with it as the preconditioner converges in three iterations.",
        "  solve_type = PJFNK",
        "  petsc_options_iname = '-pc_type'",
        "  petsc_options_value = 'lu'",
        "  line_search = none",
        "  nl_rel_tol = 1e-12",
        "  nl_abs_tol = 1e-12",
        "  nl_max_its = 30",
        *stepping,
        "[]",
        "",
        "[Outputs]",
        f"  file_base = {file_base}",
        "  [csv]",
        "    type = CSV",
        "    time_data = true",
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
    if problem == "acoustic-elastic-bar":  # cells: elements per pulse length; runs at least to max(times)
        return acoustic_input(parameters, cells, max(times) if times else 0.0)
    if problem == "phase-field-bar":
        return phase_field_input(parameters, cells, load_history=load_history)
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


def read_samples(folder: Path, base: str, name: str) -> tuple[list[float], list[list[dict[str, float]]]]:
    """A VectorPostprocessor's output: the times, and per time its rows sorted by x."""
    times = [row["time"] for row in read_csv(folder / f"{base}_{name}_time.csv")]
    files = sorted(folder.glob(f"{base}_{name}_[0-9]*.csv"))
    if len(files) != len(times):
        raise RuntimeError(f"{name}: {len(files)} output files for {len(times)} times")
    return times, [read_csv(path) for path in files]


def parse_acoustic(folder: Path, base: str) -> dict[str, Any]:
    times, bar = read_samples(folder, base, "bar")
    _, stress = read_samples(folder, base, "bar_stress")
    _, fluid = read_samples(folder, base, "fluid")
    return {
        "times": times,
        "x_solid": [row["x"] for row in bar[0]],
        "u": [[row["disp_x"] for row in frame] for frame in bar],
        "v": [[row["vel_x"] for row in frame] for frame in bar],
        "x_centres": [row["x"] for row in stress[0]],
        "sigma": [[row["stress_xx"] for row in frame] for frame in stress],
        "x_fluid": [row["x"] for row in fluid[0]],
        "p": [[row["p"] for row in frame] for frame in fluid],
    }


def parse_phase_field(folder: Path, base: str, peak: float, load_history: list[tuple[float, float]] | None) -> dict[str, Any]:
    """Nodal u and d, element stress. With a load history only the states at
    its entries are kept, each with its time."""
    times, bar = read_samples(folder, base, "bar")
    _, stress = read_samples(folder, base, "bar_stress")
    if load_history:
        markers, _ = load_steps(peak, load_history)
        times, bar, stress = [t for t, _ in load_history], [bar[k] for k in markers], [stress[k] for k in markers]
    return {
        "times": times,
        "x": [row["x"] for row in bar[0]],
        "u": [[row["disp_x"] for row in frame] for frame in bar],
        "d": [[row["c"] for row in frame] for frame in bar],
        "x_centres": [row["x"] for row in stress[0]],
        "sigma": [[row["stress_xx"] for row in frame] for frame in stress],
    }


def run(problem: str, parameters: dict[str, float], cells: int, times: list[float] | None = None,
        workdir: Path | None = None, timeout: float = 600.0,
        load_history: list[tuple[float, float]] | None = None) -> dict[str, Any]:
    """Write the input, run MOOSE and return the parsed fields."""
    exe = executable()
    text = write_input(problem, parameters, cells, times, load_history)
    base = BASES[problem]
    with tempfile.TemporaryDirectory(prefix="sciml-moose-") as scratch:
        folder = Path(workdir) if workdir is not None else Path(scratch)
        folder.mkdir(parents=True, exist_ok=True)
        (folder / f"{base}.i").write_text(text)
        completed = subprocess.run([exe, "-i", f"{base}.i", "--color", "off"], cwd=folder,
                                   capture_output=True, text=True, timeout=timeout)
        if completed.returncode != 0:
            tail = "\n".join((completed.stdout + completed.stderr).splitlines()[-30:])
            raise RuntimeError(f"MOOSE failed with code {completed.returncode}:\n{tail}")
        if problem in ("acoustic-elastic-bar", "phase-field-bar") and "Solve Did NOT Converge" in completed.stdout:
            # A cut step would change the time grid these problems are compared on.
            raise RuntimeError(f"MOOSE did not converge in a step of {problem}; pass workdir to keep the input and log")
        if problem == "acoustic-elastic-bar":
            return parse_acoustic(folder, base)
        if problem == "phase-field-bar":
            peak = float(parameters["lam"]) * critical_strain(parameters) * float(parameters["L"])
            return parse_phase_field(folder, base, peak, load_history)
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
