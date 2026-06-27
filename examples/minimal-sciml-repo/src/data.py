"""Deterministic data for the minimal SciML-ECC example."""


def make_dataset(sample_count: int) -> list[tuple[float, float]]:
    if sample_count < 2:
        raise ValueError("sample_count must be at least 2")

    return [
        (x := index / (sample_count - 1), 2.0 * x + 1.0)
        for index in range(sample_count)
    ]
