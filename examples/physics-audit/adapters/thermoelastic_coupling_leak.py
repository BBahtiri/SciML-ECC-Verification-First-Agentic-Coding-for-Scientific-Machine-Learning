"""A coupled surrogate whose stress still grows with temperature when alpha = 0."""

ALPHA_TRAINING = 1.2e-5


def predict(case):
    p = case["parameters"]
    n = len(case["points"])
    sigma = -p["E"] * p["alpha"] * p["dT"] - p["E"] * 0.005 * ALPHA_TRAINING * p["dT"]
    return {"sigma": [sigma] * n, "u": [0.0] * n, "T": [p["T0"] + p["dT"]] * n}
