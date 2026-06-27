from splits import overlapping_function_ids


def test_function_identity_is_disjoint_across_splits() -> None:
    training = {"field-001", "field-002"}
    testing = {"field-101", "field-102"}

    assert overlapping_function_ids(training, testing) == set()
