"""Adapter for the exact thermo-elastic bilayer, the model that should pass."""

from _problems import coupled_problems

MODEL = coupled_problems.ThermoelasticBilayer()


def predict(case):
    return MODEL.predict(case)
