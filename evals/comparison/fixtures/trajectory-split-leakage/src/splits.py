"""Dataset splitting helpers for path-dependent trajectory windows."""

from typing import TypedDict


class Window(TypedDict):
    trajectory_id: str
    step: int
    value: float


def split_windows(
    windows: list[Window],
    train_fraction: float = 0.75,
) -> tuple[list[Window], list[Window]]:
    """Return deterministic training and validation windows."""
    if not 0.0 < train_fraction < 1.0:
        raise ValueError("train_fraction must be between zero and one")
    cutoff = round(len(windows) * train_fraction)
    return windows[:cutoff], windows[cutoff:]
