"""Output shaping: JSON payloads and bare ``--value`` extraction."""

from __future__ import annotations

import json
import sys
from typing import Any

from askjev.errors import json_line

#: The CLI reserves this key in each answer for the question's name.
QUESTION_KEY = "question"


def render_json(payload: dict[str, Any], pretty: bool) -> str:
    """Serialize a success payload, compact by default."""
    if pretty:
        return json.dumps(payload, indent=2, sort_keys=False)
    return json_line(payload)


def answer_payload(name: str, answer: Any) -> dict[str, Any]:
    """Serialize one answer object, keeping the question's name.

    ``question`` is reserved for the CLI's question name even if a future SDK
    answer object happens to expose a field of the same name.
    """
    data: dict[str, Any] = answer.model_dump(mode="json")
    return {**data, QUESTION_KEY: name}


def primary_value(command: str, answer: Any) -> str:
    """Extract the bare primary value for ``--value`` mode.

    - ``noul``  -> the probability.
    - ``choice`` -> the selected label.
    - ``score`` -> the expected score.
    - ``box``   -> ``left,top,right,bottom`` fractions.
    """
    if command == "noul":
        return str(answer.noul)
    if command == "choice":
        return str(answer.choice)
    if command == "score":
        return str(answer.score)
    if command == "box":
        box = answer.box
        return f"{box.left},{box.top},{box.right},{box.bottom}"
    raise ValueError(f"unknown command for --value: {command!r}")


def primary_probability(command: str, answer: Any) -> float:
    """Extract the probability the gate applies to.

    - ``noul``   -> p(yes).
    - ``choice`` -> the selected option's probability.
    - ``score``  -> the highest level probability.
    - ``box``    -> the answer's confidence (0.0 when unreported).
    """
    if command == "noul":
        return float(answer.noul)
    if command == "choice":
        return float(answer.probabilities.get(answer.choice, 0.0))
    if command == "score":
        return max((float(p) for p in answer.probabilities.values()), default=0.0)
    if command == "box":
        return float(answer.confidence or 0.0)
    raise ValueError(f"unknown command for gating: {command!r}")


def print_stdout(text: str) -> None:
    print(text)


def print_stderr(text: str) -> None:
    print(text, file=sys.stderr)
