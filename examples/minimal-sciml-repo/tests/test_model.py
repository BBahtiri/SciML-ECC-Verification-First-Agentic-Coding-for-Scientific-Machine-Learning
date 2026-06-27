from model import LinearSurrogate


def test_linear_surrogate_predicts_expected_value() -> None:
    model = LinearSurrogate(slope=2.0, intercept=1.0)

    assert model.predict(0.5) == 2.0
