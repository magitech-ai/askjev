"""The askjev command-line interface.

Commands: ``noul``, ``choice``, ``score``, ``box``, ``run`` (alias ``ask``),
``models``. One JSON object on stdout; errors as JSON on stderr; exit codes
carry the decision gate (see ``askjev.errors``).

The client is injected (``client_factory``) so tests run without network.
"""

from __future__ import annotations

import argparse
import json
import sys
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any, TextIO, cast

from typesafe_sdk import (
    Box,
    Choice,
    Image,
    Noul,
    Score,
    TypeSafeClient,
    TypeSafeError,
)
from typesafe_sdk._core.response_types import SystemOneResponse

from askjev import config
from askjev.errors import (
    EXIT_OK,
    EXIT_USAGE,
    emit_error,
    exit_code_for,
)
from askjev.gate import gate_exit, parse_gate
from askjev.render import (
    answer_payload,
    primary_probability,
    primary_value,
    render_json,
)

ClientFactory = Callable[..., Any]

PRIMITIVES = ("noul", "choice", "score", "box")


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="askjev",
        description=(
            "Ask TypeSafe Jev typed questions and get calibrated decisions as JSON. "
            "Jev does not generate text: it answers noul (yes/no probability), "
            "choice, score, and box questions about a state."
        ),
    )
    parser.add_argument("--version", action="version", version="askjev 0.1.0")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument(
        "--model", default=None, help="Model ID or alias (default: jev-latest)."
    )
    common.add_argument(
        "--env-file",
        default=None,
        help="Path to a .env file; only TYPESAFE_API_KEY is read from it.",
    )
    common.add_argument(
        "--pretty", action="store_true", help="Pretty-print JSON output."
    )
    common.add_argument(
        "--value",
        action="store_true",
        help="Print only the primary value (probability, label, score, or box).",
    )
    common.add_argument(
        "--gate",
        nargs="?",
        const="",
        default=None,
        metavar="LOW:HIGH",
        help=(
            "Three-band exit codes on the primary probability: 0 act, 10 unsure, "
            "11 confident-no. Bare for 0.5:0.9 defaults."
        ),
    )
    state = argparse.ArgumentParser(add_help=False)
    state.add_argument(
        "-s",
        "--state",
        default=None,
        help="State text; '-' reads stdin, '@path' reads a file.",
    )
    state.add_argument(
        "--json-state",
        action="store_true",
        help="Parse the state as JSON (named fields are referable in questions).",
    )
    state.add_argument(
        "-i",
        "--image",
        action="append",
        default=[],
        metavar="PATH",
        help="Attach a PNG/JPEG image; repeatable. Referenced as image, image_2, ...",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    for name in PRIMITIVES:
        sub = subparsers.add_parser(
            name,
            parents=[common, state],
            help=f"Ask one {name} question.",
        )
        sub.add_argument(
            "-q", "--question", required=True, help="Question instructions."
        )
        if name == "choice":
            sub.add_argument(
                "-o",
                "--option",
                action="append",
                required=True,
                default=[],
                metavar="KEY=DESCRIPTION",
                help="One option; repeatable, at least two required.",
            )
        if name == "score":
            sub.add_argument(
                "-l",
                "--level",
                action="append",
                required=True,
                default=[],
                metavar="LEVEL",
                help="One ordered level, lowest first; repeatable, min two.",
            )

    runner = subparsers.add_parser(
        "run",
        parents=[common],
        aliases=["ask"],
        help="Send a complete System One request (JSON file or stdin).",
        description="Send a complete System One request document as-is.",
    )
    runner.add_argument(
        "request", nargs="?", default=None, help="Request JSON path, or '-' for stdin."
    )

    subparsers.add_parser(
        "models",
        parents=[common],
        help="List the models available to the account.",
    )
    return parser


def read_state(args: argparse.Namespace, stdin: TextIO) -> str | dict[str, Any] | None:
    """Resolve the state from arguments, stdin (only via '-'), or a file reference."""
    raw: str | None = args.state
    if raw is None:
        return None
    if raw == "-":
        raw = stdin.read()
        if not raw.strip():
            raise TypeSafeError("state '-' read no input from stdin.")
    elif raw.startswith("@"):
        raw = Path(raw[1:]).read_text(encoding="utf-8")
    if args.json_state:
        try:
            return cast(dict[str, Any], json.loads(raw))
        except json.JSONDecodeError as error:
            raise TypeSafeError(f"--json-state: invalid JSON: {error}") from error
    return raw


def parse_options(values: list[str]) -> dict[str, str]:
    """Parse repeated ``KEY=DESCRIPTION`` option flags into a criteria mapping."""
    if len(values) < 2:
        raise TypeSafeError(
            "choice requires at least two --option KEY=DESCRIPTION values."
        )
    criteria: dict[str, str] = {}
    for option in values:
        key, sep, description = option.partition("=")
        if not sep or not key.strip():
            raise TypeSafeError(f"option {option!r} must be KEY=DESCRIPTION.")
        criteria[key.strip()] = description.strip()
    return criteria


def question_for(command: str, args: argparse.Namespace) -> Any:
    """Build the single-question mapping for a primitive command."""
    if command == "noul":
        return {"answer": Noul(instructions=args.question)}
    if command == "choice":
        return {
            "answer": Choice(
                instructions=args.question, criteria=parse_options(args.option)
            )
        }
    if command == "score":
        if len(args.level) < 2:
            raise TypeSafeError(
                "score requires at least two --level values, lowest first."
            )
        return {"answer": Score(instructions=args.question, criteria=list(args.level))}
    if command == "box":
        if not args.image:
            raise TypeSafeError("box requires at least one --image PATH.")
        return {"answer": Box(instructions=args.question)}
    raise ValueError(f"unknown command: {command!r}")


def assets_and_state(
    args: argparse.Namespace,
    state: str | dict[str, Any] | None,
) -> tuple[str | dict[str, Any] | None, dict[str, Image]]:
    """Attach images and fold their references into a JSON state.

    The first image is referenced as ``image``, the second as ``image_2``, and
    so on; text state is kept under ``text``.
    """
    if not args.image:
        return state, {}
    assets: dict[str, Image] = {}
    references: dict[str, str] = {}
    for index, path in enumerate(args.image):
        image = Image(Path(path))
        name = "image" if index == 0 else f"image_{index + 1}"
        assets[str(image)] = image
        references[name] = str(image)
    if isinstance(state, dict):
        for name in references:
            if name in state:
                raise TypeSafeError(
                    f"state already contains key {name!r}; "
                    "rename it or drop the colliding --image."
                )
        state.update(references)
        return state, assets
    payload: dict[str, Any] = dict(references)
    if state is not None:
        payload["text"] = state
    return payload, assets


def primitive_exit(
    command: str,
    gate_spec: str | None,
    answer: Any,
) -> int:
    """Exit code for a primitive: the three-band gate when enabled, else 0."""
    if gate_spec is None:
        return EXIT_OK
    low, high = parse_gate(gate_spec)
    return gate_exit(primary_probability(command, answer), low, high)


def run_request(
    client: Any,
    args: argparse.Namespace,
    stdin: TextIO,
) -> tuple[dict[str, Any], str | None, int]:
    """Execute the parsed command; return (payload, primary value, exit code)."""
    command = args.command
    if command == "models":
        response = client.models.list()
        payload = {
            "ok": True,
            "models": [entry.model_dump(mode="json") for entry in response.models],
        }
        return payload, None, EXIT_OK

    if command in ("run", "ask"):
        raw = args.request
        if raw is None:
            raise TypeSafeError("run requires a request document (path or '-').")
        if raw == "-":
            raw = stdin.read()
        elif raw.startswith("@"):
            raw = Path(raw[1:]).read_text(encoding="utf-8")
        else:
            raw = Path(raw).read_text(encoding="utf-8")
        if not raw.strip():
            raise TypeSafeError("run requires a request document (path or stdin).")
        try:
            request = json.loads(raw)
        except json.JSONDecodeError as error:
            raise TypeSafeError(f"run: invalid request JSON: {error}") from error
        if (
            not isinstance(request, dict)
            or "state" not in request
            or "questions" not in request
        ):
            raise TypeSafeError(
                "run: request must be an object with 'state' and 'questions'."
            )
        response = client.system_one(
            request["state"],
            request["questions"],
            model=request.get("model", args.model),
        )
        return _response_payload(response), None, EXIT_OK

    state = read_state(args, stdin)
    state, assets = assets_and_state(args, state)
    questions = question_for(command, args)
    if command == "box":
        response = client.system_one(
            Image(Path(args.image[0])),
            questions,
            model=args.model,
        )
    else:
        response = client.system_one(
            state if state is not None else "",
            questions,
            model=args.model,
            assets=assets or None,
        )
    answer = response.answers["answer"]
    payload = _response_payload(response)
    return (
        payload,
        primary_value(command, answer),
        primitive_exit(command, args.gate, answer),
    )


def _response_payload(response: SystemOneResponse) -> dict[str, Any]:
    return {
        "ok": True,
        "model": response.model,
        "answers": [
            answer_payload(name, answer) for name, answer in response.answers.items()
        ],
        "usage": {
            "input_tokens": response.usage.input_tokens,
            "output_tokens": response.usage.output_tokens,
        },
    }


def main(
    argv: Sequence[str] | None = None,
    client_factory: ClientFactory = TypeSafeClient,
    stdin: TextIO | None = None,
) -> int:
    """Entry point; returns the process exit code."""
    parser = build_parser()
    args = parser.parse_args(argv)
    stdin = stdin if stdin is not None else sys.stdin

    api_key, _env_file = config.resolve_api_key(args.env_file)
    if api_key is None:
        return emit_error(
            "TYPESAFE_API_KEY is not set; export it or put it in a .env file "
            "(only the key variable is read from .env).",
            EXIT_USAGE,
        )

    try:
        client = client_factory(api_key=api_key)
        try:
            payload, value, exit_code = run_request(client, args, stdin)
        finally:
            close = getattr(client, "close", None)
            if callable(close):
                close()
    except TypeSafeError as error:
        # A bare TypeSafeError is local input validation; API errors map by class.
        code = EXIT_USAGE if type(error) is TypeSafeError else exit_code_for(error)
        return emit_error(str(error), code)
    except (OSError, ValueError) as error:
        return emit_error(str(error), EXIT_USAGE)

    if args.value and value is not None:
        print(value)
        return exit_code

    print(render_json(payload, args.pretty))
    return exit_code
