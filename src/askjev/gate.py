"""Three-band decision gate on a primary probability."""

from __future__ import annotations

from askjev.errors import EXIT_GATE_NO, EXIT_GATE_UNSURE, EXIT_OK

DEFAULT_GATE_LOW = 0.5
DEFAULT_GATE_HIGH = 0.9


def parse_gate(spec: str | None) -> tuple[float, float]:
    """Parse ``--gate``: bare for defaults, or ``LOW:HIGH``.

    Raises ``ValueError`` on malformed specs so the caller can exit ``2``.
    """
    if spec is None or spec == "":
        return DEFAULT_GATE_LOW, DEFAULT_GATE_HIGH
    low_text, sep, high_text = spec.partition(":")
    if not sep:
        high_text = low_text
    low = float(low_text)
    high = float(high_text)
    if not 0.0 <= low < high <= 1.0:
        raise ValueError(
            f"gate thresholds must satisfy 0 <= low < high <= 1, got {spec!r}"
        )
    return low, high


def gate_exit(probability: float, low: float, high: float) -> int:
    """Map a probability to the three-band exit code."""
    if probability >= high:
        return EXIT_OK
    if probability > low:
        return EXIT_GATE_UNSURE
    return EXIT_GATE_NO
