"""Reference case for audit-rollout-stability, in pure Python.

Problem: a periodic field that is carried along and slowly diffuses,
u_t + c u_x = nu u_xx on [0, 1), with six sine modes and a nonzero mean.
The exact solution is known, the total is conserved and the energy decays.
In one time step the field travels 1.1 grid cells.

Surrogate: one convolution, u_i <- u_i + sum_j w_j (u_(i+j) - u_i), fitted by
least squares to pairs of exact states and then applied to its own output
200 times. The form keeps the total exactly. Two choices decide whether the
rollout survives, and the one-step error shows neither:

* the kernel must reach well beyond the distance the field travels in a step;
* the training states must contain some energy at every scale of the grid.
  Otherwise nothing fixes what the model does to small scales, and it
  amplifies even rounding errors in every step.

Evidence reported:

* a seven-weight model trained on states with small scales amplifies no
  wavenumber and passes every check over 200 steps;
* the model trained on smooth states only has the lower one-step error of the
  two and still blows up;
* every seeded mistake has a one-step error below 1%, so a one-step test
  passes all of them, and each is caught by its own issue: a kernel that is
  too short, training on smooth states only, a rollout that stops at the
  training horizon, a total that drifts, fine structure that is smoothed
  away, and a model of a slow process that loses against assuming no change.

Usage:
    python reference_case.py

Prints a JSON report and exits 0 only when every check passes.
"""

from __future__ import annotations

import json
import math
import random
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parent))

from check_rollout import check  # noqa: E402

N = 64
MODES = 6
NU = 1e-4
CELLS_PER_STEP = 1.1  # distance travelled in one step, in grid cells
SMALL_SCALES = 1e-3  # amplitude of modes 7 to 31 in the training states
TRAINING_HORIZON = 10
STEPS = 200
ONE_STEP_LIMIT = 0.01

Mode = tuple[float, float]  # amplitude, phase


def draw(rng: random.Random) -> tuple[float, list[Mode]]:
    mean = rng.uniform(0.5, 1.5)
    return mean, [(rng.uniform(0.5, 1.0) / k, rng.uniform(0, 2 * math.pi)) for k in range(1, MODES + 1)]


def exact(field: tuple[float, list[Mode]], step: int, cells: float = CELLS_PER_STEP) -> list[float]:
    """The state after ``step`` time steps; the time step is one grid cell per unit speed."""
    mean, modes = field
    out = []
    for i in range(N):
        x = (i - cells * step) / N
        out.append(mean + sum(a * math.exp(-NU * (2 * math.pi * k) ** 2 * step / N) * math.sin(2 * math.pi * k * x + p)
                              for k, (a, p) in enumerate(modes, start=1)))
    return out


def solve(matrix: list[list[float]], rhs: list[float]) -> list[float]:
    n = len(rhs)
    a = [row[:] + [rhs[i]] for i, row in enumerate(matrix)]
    for col in range(n):
        pivot = max(range(col, n), key=lambda r: abs(a[r][col]))
        a[col], a[pivot] = a[pivot], a[col]
        for r in range(col + 1, n):
            f = a[r][col] / a[col][col]
            for c in range(col, n + 1):
                a[r][c] -= f * a[col][c]
    out = [0.0] * n
    for r in range(n - 1, -1, -1):
        out[r] = (a[r][n] - sum(a[r][c] * out[c] for c in range(r + 1, n))) / a[r][r]
    return out


def apply(kernel: list[float], u: list[float]) -> list[float]:
    reach = len(kernel) // 2
    return [sum(w * u[(i + j) % N] for w, j in zip(kernel, range(-reach, reach + 1))) for i in range(N)]


def train(reach: int, small_scales: float = SMALL_SCALES, cells: float = CELLS_PER_STEP) -> list[float]:
    rng = random.Random(1)
    offsets = [j for j in range(-reach, reach + 1) if j != 0]
    size = len(offsets)
    normal, rhs = [[0.0] * size for _ in range(size)], [0.0] * size
    for _ in range(8):
        mean, modes = draw(rng)
        field = (mean, modes + [(small_scales, rng.uniform(0, 2 * math.pi)) for _ in range(MODES + 1, N // 2)])
        for n in range(TRAINING_HORIZON):
            now, later = exact(field, n, cells), exact(field, n + 1, cells)
            for i in range(N):
                row = [now[(i + j) % N] - now[i] for j in offsets]
                for a in range(size):
                    rhs[a] += row[a] * (later[i] - now[i])
                    for b in range(size):
                        normal[a][b] += row[a] * row[b]
    weights = solve(normal, rhs)
    return weights[:reach] + [1.0 - sum(weights)] + weights[reach:]


def largest_gain(kernel: list[float]) -> float:
    """Largest growth of a sine wave in one step, over all wavenumbers of the grid."""
    reach = len(kernel) // 2
    offsets = range(-reach, reach + 1)
    return max(math.hypot(sum(w * math.cos(2 * math.pi * k * j / N) for w, j in zip(kernel, offsets)),
                          sum(w * math.sin(2 * math.pi * k * j / N) for w, j in zip(kernel, offsets))) for k in range(N // 2 + 1))


def smoothed(kernel: list[float], strength: float) -> list[float]:
    """The kernel followed by a weak three-point average that keeps the total."""
    out = [0.0] * (len(kernel) + 2)
    for i, w in enumerate(kernel):
        out[i] += strength * w
        out[i + 1] += (1 - 2 * strength) * w
        out[i + 2] += strength * w
    return out


def rollouts(kernel: list[float], steps: int = STEPS, cells: float = CELLS_PER_STEP) -> dict[str, Any]:
    rng = random.Random(9)
    trajectories = []
    for index in range(3):
        field = draw(rng)
        prediction = [exact(field, 0, cells)]
        for _ in range(steps):
            prediction.append(apply(kernel, prediction[-1]))
        trajectories.append({"name": f"test {index + 1}", "prediction": prediction,
                             "reference": [exact(field, n, cells) for n in range(steps + 1)]})
    return {
        "training_horizon": TRAINING_HORIZON,
        "deployment_steps": STEPS,
        "error_limit": 0.1,
        "periodic": True,
        "invariants": [
            {"name": "total", "kind": "conserved", "tolerance": 1e-3},
            {"name": "energy", "kind": "non-increasing", "power": 2, "tolerance": 1e-4},
        ],
        "trajectories": trajectories,
    }


def main() -> int:
    good, short, smooth_only = train(3), train(1), train(2, small_scales=0.0)
    slow_cells = 5e-4
    slow = smoothed(train(1, cells=slow_cells), 0.01)
    honest = check(rollouts(good))

    defects = [
        ("kernel-shorter-than-the-step", lambda: rollouts(short), "unstable"),
        ("trained-on-smooth-states-only", lambda: rollouts(smooth_only), "spectrum-pile-up"),
        ("rollout-stops-at-training-horizon", lambda: rollouts(short, TRAINING_HORIZON), "horizon-too-short"),
        ("total-drifts-in-rollout", lambda: rollouts([w * 1.0002 for w in good]), "invariant-drift"),
        ("fine-scales-smoothed-away", lambda: rollouts(smoothed(good, 0.03)), "spectrum-lost"),
        ("loses-to-persistence", lambda: rollouts(slow, cells=slow_cells), "worse-than-persistence"),
    ]
    mutations = []
    for name, build, expected in defects:
        report = check(build())
        codes = sorted({i["code"] for i in report["issues"]})
        mutations.append({"name": name, "one_step_error": report["worst_one_step_error"], "stable_steps": report["stable_steps"],
                          "issues": codes, "detected": expected in codes})

    gains = {"good": largest_gain(good), "short": largest_gain(short), "smooth_only": largest_gain(smooth_only)}
    hidden = next(m for m in mutations if m["name"] == "rollout-stops-at-training-horizon")
    checks = [
        {"name": "good-model-passes", "one_step_error": honest["worst_one_step_error"],
         "final_errors": [t["final_error"] for t in honest["trajectories"]], "issues": honest["issues"], "passed": honest["passed"]},
        {"name": "gain-explains-stability", "largest_gain_per_step": gains,
         "passed": gains["good"] <= 1 + 1e-9 and min(gains["short"], gains["smooth_only"]) > 1.1},
        {"name": "one-step-error-prefers-the-unstable-model",
         "good": honest["worst_one_step_error"], "smooth_only": mutations[1]["one_step_error"],
         "passed": mutations[1]["one_step_error"] < honest["worst_one_step_error"]},
        {"name": "one-step-test-passes-every-mistake", "worst": max(m["one_step_error"] for m in mutations),
         "passed": all(m["one_step_error"] < ONE_STEP_LIMIT for m in mutations)},
        {"name": "short-rollout-looks-fine", "issues": hidden["issues"], "passed": hidden["issues"] == ["horizon-too-short"]},
    ]
    passed = all(c["passed"] for c in checks) and all(m["detected"] for m in mutations)
    print(json.dumps({"skill": "audit-rollout-stability", "kernels": {"good": good, "short": short, "smooth_only": smooth_only},
                      "checks": checks, "mutations": mutations, "passed": passed}, indent=2))
    return 0 if passed else 1


if __name__ == "__main__":
    sys.exit(main())
