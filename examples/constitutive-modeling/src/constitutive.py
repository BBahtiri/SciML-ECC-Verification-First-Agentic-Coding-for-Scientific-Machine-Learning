"""Minimal thermodynamic verification functions."""


def stress(strain: float, strain_rate: float, modulus: float, viscosity: float) -> float:
    return modulus * strain + viscosity * strain_rate


def dissipation(strain_rate: float, viscosity: float) -> float:
    return viscosity * strain_rate**2
