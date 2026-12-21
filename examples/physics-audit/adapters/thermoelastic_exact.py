"""Adapter for the clamped, uniformly heated bar: sigma = -E alpha dT, u = 0."""


def predict(case):
    p = case["parameters"]
    n = len(case["points"])
    sigma = -p["E"] * p["alpha"] * p["dT"]
    return {"sigma": [sigma] * n, "u": [0.0] * n, "T": [p["T0"] + p["dT"]] * n}
