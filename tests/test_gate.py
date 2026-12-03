from __future__ import annotations

import pytest

from askjev import gate


def test_parse_gate_defaults() -> None:
    assert gate.parse_gate(None) == (0.5, 0.9)
    assert gate.parse_gate("") == (0.5, 0.9)


def test_parse_gate_explicit_pair() -> None:
    assert gate.parse_gate("0.2:0.8") == (0.2, 0.8)


def test_parse_gate_rejects_inverted() -> None:
    with pytest.raises(ValueError):
        gate.parse_gate("0.9:0.5")


def test_parse_gate_rejects_out_of_range() -> None:
    with pytest.raises(ValueError):
        gate.parse_gate("0.5:1.5")


def test_parse_gate_single_value_sets_both_and_fails_validation() -> None:
    # A bare single number sets low = high, which can never satisfy low < high.
    with pytest.raises(ValueError):
        gate.parse_gate("0.7")


def test_gate_exit_bands() -> None:
    assert gate.gate_exit(0.95, 0.5, 0.9) == 0
    assert gate.gate_exit(0.9, 0.5, 0.9) == 0  # high is inclusive
    assert gate.gate_exit(0.7, 0.5, 0.9) == 10
    assert gate.gate_exit(0.5, 0.5, 0.9) == 11  # low is exclusive above
    assert gate.gate_exit(0.1, 0.5, 0.9) == 11
