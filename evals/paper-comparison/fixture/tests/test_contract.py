import sys
from pathlib import Path

import torch

sys.path.insert(0, str(Path(__file__).parents[1] / "src"))

from pidl import PaperFaithfulPIDL, compute_invariants, scale_to_unit_interval


def test_default_architecture_and_output_shapes() -> None:
    model = PaperFaithfulPIDL().double()
    F = torch.eye(3, dtype=torch.float64).reshape(1, 1, 3, 3).repeat(2, 4, 1, 1)
    scalar = torch.ones((2, 4, 1), dtype=torch.float64)

    output = model(
        F,
        scalar,
        moisture=torch.zeros_like(scalar),
        nanoparticle_fraction=torch.zeros_like(scalar),
        fiber_fraction=torch.full_like(scalar, 0.2),
        temperature=torch.full_like(scalar, 23.0),
    )

    assert model.n_internal == 10
    assert output["z"].shape == (2, 4, 10)
    assert output["psi"].shape == (2, 4, 1)
    assert output["S"].shape == (2, 4, 3, 3)
    assert output["sigma"].shape == (2, 4, 3, 3)
    assert output["D"].shape == (2, 3, 1)


def test_scaling_and_reference_invariants() -> None:
    values = torch.tensor([0.0, 5.0, 10.0])
    assert torch.allclose(
        scale_to_unit_interval(values, 0.0, 10.0),
        torch.tensor([-1.0, 0.0, 1.0]),
    )

    C = torch.eye(3).reshape(1, 3, 3)
    a0 = torch.tensor([1.0, 0.0, 0.0])
    g0 = torch.tensor([0.0, 1.0, 0.0])
    expected = torch.tensor([[3.0, 3.0, 1.0, 1.0, 1.0, 1.0, 1.0, 0.0]])
    assert torch.allclose(compute_invariants(C, a0, g0), expected)
