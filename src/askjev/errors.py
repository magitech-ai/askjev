"""Exit-code taxonomy and SDK error mapping.

Three-band decision gate (applies to the primary probability of a single
primitive command when ``--gate`` is passed):

- ``0``  — act: probability met or exceeded the high threshold.
- ``10`` — unsure: probability above the low threshold but below the high one.
- ``11`` — confident-no: probability at or below the low threshold.

Error classes occupy ``1``–``4``; ``2`` means "the request was wrong" whether
the CLI or the API rejected it.
"""

from __future__ import annotations

import json
import sys

from typesafe_sdk import (
    TypeSafeAPIConnectionError,
    TypeSafeAPITimeoutError,
    TypeSafeAuthenticationError,
    TypeSafeBadRequestError,
    TypeSafeInternalServerError,
    TypeSafeNotFoundError,
    TypeSafePermissionDeniedError,
    TypeSafeRateLimitError,
    TypeSafeUnprocessableEntityError,
)

EXIT_OK = 0
EXIT_ERROR = 1
EXIT_USAGE = 2
EXIT_AUTH = 3
EXIT_TRANSIENT = 4
EXIT_GATE_UNSURE = 10
EXIT_GATE_NO = 11


def exit_code_for(error: Exception) -> int:
    """Map an SDK error to the CLI's exit-code taxonomy."""
    if isinstance(error, (TypeSafeAuthenticationError, TypeSafePermissionDeniedError)):
        return EXIT_AUTH
    if isinstance(error, TypeSafeNotFoundError):
        # A missing model or endpoint is a caller mistake, not an outage.
        return EXIT_USAGE
    if isinstance(
        error,
        (
            TypeSafeRateLimitError,
            TypeSafeAPIConnectionError,
            TypeSafeAPITimeoutError,
            TypeSafeInternalServerError,
        ),
    ):
        return EXIT_TRANSIENT
    if isinstance(error, (TypeSafeBadRequestError, TypeSafeUnprocessableEntityError)):
        return EXIT_USAGE
    return EXIT_ERROR


def json_line(payload: dict[str, object]) -> str:
    """Serialize a payload as one compact JSON line."""
    return json.dumps(payload, separators=(",", ":"))


def emit_error(message: str, code: int) -> int:
    """Print one JSON error object on stderr and return the exit code."""
    print(json_line({"ok": False, "error": message}), file=sys.stderr)
    return code
