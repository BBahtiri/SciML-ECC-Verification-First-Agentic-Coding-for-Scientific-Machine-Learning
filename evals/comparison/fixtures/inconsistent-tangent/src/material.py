"""A minimal nonlinear elastic material routine."""


def stress(strain: float, modulus: float, cubic_modulus: float) -> float:
    return modulus * strain + cubic_modulus * strain**3


def algorithmic_tangent(
    strain: float,
    modulus: float,
    cubic_modulus: float,
) -> float:
    """Return the stiffness supplied to the global Newton solve."""
    if strain == 0.0:
        return modulus
    return stress(strain, modulus, cubic_modulus) / strain
