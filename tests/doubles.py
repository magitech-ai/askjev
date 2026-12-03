"""Shared test doubles: a stub TypeSafe client and canned SDK response objects."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any

from typesafe_sdk import (
    BoxAnswer,
    BoxCoordinates,
    ChoiceAnswer,
    NoulAnswer,
    ScoreAnswer,
    Usage,
)
from typesafe_sdk._core.response_types import SystemOneResponse


@dataclass
class Call:
    """One recorded system_one call."""

    state: Any
    questions: Any
    model: str | None = None
    assets: Any = None
    kwargs: dict[str, Any] = field(default_factory=dict)


class StubClient:
    """Records calls and returns a canned SystemOneResponse."""

    def __init__(self, response: SystemOneResponse | Exception) -> None:
        self.response: SystemOneResponse | Exception = response
        self.calls: list[Call] = []
        self.closed = False

    def system_one(
        self, state: Any, questions: Any, *, model: str | None = None, **kwargs: Any
    ) -> Any:
        self.calls.append(
            Call(state=state, questions=questions, model=model, kwargs=kwargs)
        )
        if isinstance(self.response, Exception):
            raise self.response
        return self.response

    def close(self) -> None:
        self.closed = True


def noul_response(probability: float, model: str = "jev-1.14.0") -> SystemOneResponse:
    return SystemOneResponse(
        model=model,
        usage=Usage(input_tokens=42, output_tokens=0),
        answers={"answer": NoulAnswer(type="noul", noul=probability)},
    )


def choice_response(
    choice: str,
    probabilities: dict[str, float],
    confidence: float = 0.8,
    model: str = "jev-1.14.0",
) -> SystemOneResponse:
    return SystemOneResponse(
        model=model,
        usage=Usage(input_tokens=42, output_tokens=0),
        answers={
            "answer": ChoiceAnswer(
                type="choice",
                choice=choice,
                confidence=confidence,
                probabilities=probabilities,
            )
        },
    )


def score_response(
    score: float,
    legend: dict[int, Any],
    probabilities: dict[int, float],
    confidence: float = 0.7,
    model: str = "jev-1.14.0",
) -> SystemOneResponse:
    return SystemOneResponse(
        model=model,
        usage=Usage(input_tokens=42, output_tokens=0),
        answers={
            "answer": ScoreAnswer(
                type="score",
                score=score,
                confidence=confidence,
                legend=legend,
                probabilities=probabilities,
            )
        },
    )


def box_response(
    left: float,
    top: float,
    right: float,
    bottom: float,
    confidence: float | None = 0.9,
    model: str = "jev-1.14.0",
) -> SystemOneResponse:
    return SystemOneResponse(
        model=model,
        usage=Usage(input_tokens=42, output_tokens=0),
        answers={
            "answer": BoxAnswer(
                type="box",
                box=BoxCoordinates(top=top, bottom=bottom, left=left, right=right),
                confidence=confidence,
            )
        },
    )
