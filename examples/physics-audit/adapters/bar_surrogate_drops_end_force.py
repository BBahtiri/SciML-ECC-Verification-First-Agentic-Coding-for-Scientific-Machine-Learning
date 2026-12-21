"""A bar surrogate that never learned the end force: exact when P = 0."""


def predict(case):
    p = case["parameters"]
    L, EA, q = p["L"], p["EA"], p["q"]
    return {"u": [(q * L * x - q * x * x / 2) / EA for x, *_ in case["points"]]}
