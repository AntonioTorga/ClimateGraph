"""The names an operation references, read without evaluating it."""

import pytest

from ClimateGraph.utils.dataset_utils import operation_names


@pytest.mark.parametrize(
    ("operation", "names"),
    [
        ("(U10**2 + V10**2)**0.5", {"U10", "V10"}),
        ("*3", {"x"}),
        ("-x", {"x"}),
        ("100 * (Q2 * Presion / (0.622 + Q2))", {"Q2", "Presion"}),
    ],
)
def test_names(operation, names):
    assert operation_names(operation) == names


@pytest.mark.parametrize("operation", ["exp(x)", "x.real", "x +", "x[0]"])
def test_refused(operation):
    with pytest.raises(ValueError):
        operation_names(operation)
