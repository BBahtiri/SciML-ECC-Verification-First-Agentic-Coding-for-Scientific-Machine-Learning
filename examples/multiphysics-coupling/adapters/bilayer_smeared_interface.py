"""Adapter for a bilayer surrogate with one averaged conductivity: the interface is smeared."""

from _problems import coupled_problems

MODEL = coupled_problems.SmearedInterface()


def predict(case):
    return MODEL.predict(case)
