"""A tiny linear surrogate used only as an onboarding fixture."""

from dataclasses import dataclass


@dataclass(frozen=True)
class LinearSurrogate:
    slope: float
    intercept: float

    def predict(self, x: float) -> float:
        return self.slope * x + self.intercept
