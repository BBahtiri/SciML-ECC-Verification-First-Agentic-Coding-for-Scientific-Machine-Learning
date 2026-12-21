"""A bar surrogate whose output layer kept a small bias.

Its error on the training loads is under 1%, so a validation-error check
passes it. The zero-input and superposition contracts do not.
"""

TIP = (1000.0 * 2.0**2 / 2 + 5000.0 * 2.0) / 2.1e7


def predict(case):
    p = case["parameters"]
    L, EA, q, P = p["L"], p["EA"], p["q"], p["P"]
    return {
        "u": [(q * L * x - q * x * x / 2 + P * x) / EA + 0.003 * TIP * x / L for x, *_ in case["points"]]
    }
