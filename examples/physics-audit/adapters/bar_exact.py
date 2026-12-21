"""Adapter for the exact elastic bar solution, the model that should pass."""


def predict(case):
    p = case["parameters"]
    L, EA, q, P = p["L"], p["EA"], p["q"], p["P"]
    return {"u": [(q * L * x - q * x * x / 2 + P * x) / EA for x, *_ in case["points"]]}
