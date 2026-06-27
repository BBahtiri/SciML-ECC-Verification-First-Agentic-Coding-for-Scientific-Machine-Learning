"""Closed-form fit that keeps the example deterministic and inexpensive."""

from data import make_dataset
from model import LinearSurrogate


def fit_endpoint_line(sample_count: int) -> LinearSurrogate:
    samples = make_dataset(sample_count)
    x_start, y_start = samples[0]
    x_end, y_end = samples[-1]
    slope = (y_end - y_start) / (x_end - x_start)
    return LinearSurrogate(slope=slope, intercept=y_start - slope * x_start)


if __name__ == "__main__":
    print(fit_endpoint_line(sample_count=5))
