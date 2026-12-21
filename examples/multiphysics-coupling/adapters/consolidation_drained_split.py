"""Adapter for the finite difference consolidation solver with a drained split, unstable at tau = 5."""

from _problems import coupled_problems

MODEL = coupled_problems.ConsolidationFD(scheme="drained-split")


def predict(case):
    return MODEL.predict(case)
