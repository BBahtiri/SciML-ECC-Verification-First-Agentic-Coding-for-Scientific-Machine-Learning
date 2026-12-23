from data import make_dataset
from model import LinearSurrogate
from train import fit_endpoint_line


def test_linear_surrogate_predicts_expected_value() -> None:
    model = LinearSurrogate(slope=2.0, intercept=1.0)

    assert model.predict(0.5) == 2.0


def test_dataset_covers_the_unit_interval() -> None:
    assert make_dataset(3) == [(0.0, 1.0), (0.5, 2.0), (1.0, 3.0)]


def test_fit_recovers_the_line_behind_the_data() -> None:
    model = fit_endpoint_line(sample_count=5)

    assert (model.slope, model.intercept) == (2.0, 1.0)
