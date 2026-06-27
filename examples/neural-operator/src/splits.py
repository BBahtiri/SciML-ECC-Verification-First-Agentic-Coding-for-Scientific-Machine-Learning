"""Function-identity leakage checks for operator datasets."""


def overlapping_function_ids(
    training_ids: set[str],
    test_ids: set[str],
) -> set[str]:
    return training_ids.intersection(test_ids)
