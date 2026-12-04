from __future__ import annotations

import argparse
import json
from pathlib import Path
from typing import Any

import httpx2
import pytest
from typesafe_sdk import (
    TypeSafeAPIConnectionError,
    TypeSafeAuthenticationError,
    TypeSafeBadRequestError,
    TypeSafeError,
    TypeSafeNotFoundError,
    TypeSafeRateLimitError,
)

from askjev.cli import main
from tests.doubles import (
    StubClient,
    box_response,
    choice_response,
    noul_response,
    score_response,
)

HEADERS = httpx2.Headers({})


class _ExoticError(TypeSafeError):
    """An SDK error subclass the exit-code mapping does not name."""


def test_missing_key_exits_2(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)
    code = main(["noul", "-q", "x"])
    assert code == 2
    error = json.loads(capsys.readouterr().err)
    assert error["ok"] is False


def test_noul_json_and_exit(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    code = main(
        ["noul", "-q", "safe?", "-s", "ls -rm /"],
        client_factory=lambda **_: StubClient(noul_response(0.97)),
    )
    out = capsys.readouterr()
    assert code == 0
    payload = json.loads(out.out)
    assert payload["ok"] is True
    assert payload["model"] == "jev-1.14.0"
    assert payload["answers"][0]["noul"] == 0.97
    assert payload["answers"][0]["question"] == "answer"
    assert payload["usage"]["input_tokens"] == 42


def test_noul_value_and_gate_bands(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    for probability, expected in ((0.97, 0), (0.7, 10), (0.3, 11)):
        code = main(
            ["noul", "-q", "q", "-s", "s", "--gate", "--value"],
            client_factory=lambda api_key=None, p=probability: StubClient(
                noul_response(p)
            ),
        )
        capsys.readouterr()
        assert code == expected


def test_noul_value_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    code = main(
        ["noul", "-q", "q", "-s", "s", "--value"],
        client_factory=lambda **_: StubClient(noul_response(0.42)),
    )
    out = capsys.readouterr()
    assert code == 0
    assert out.out.strip() == "0.42"


def test_choice_requires_two_options(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    code = main(
        ["choice", "-q", "q", "-s", "s", "-o", "a=A"],
        client_factory=lambda **_: StubClient(noul_response(0.5)),
    )
    error = json.loads(capsys.readouterr().err)
    assert code == 2
    assert "two" in error["error"]


def test_choice_gate_uses_selected_probability(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    client = StubClient(
        choice_response("technical", {"billing": 0.1, "technical": 0.85})
    )
    code = main(
        [
            "choice",
            "-q",
            "q",
            "-s",
            "s",
            "-o",
            "billing=B",
            "-o",
            "technical=T",
            "--gate",
            "0.5:0.9",
        ],
        client_factory=lambda **_: client,
    )
    capsys.readouterr()
    assert code == 10  # 0.85 is unsure between 0.5 and 0.9


def test_score_and_box_primary_values(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    code = main(
        ["score", "-q", "q", "-s", "s", "-l", "calm", "-l", "angry", "--value"],
        client_factory=lambda **_: StubClient(
            score_response(1.2, {0: "calm", 1: "angry"}, {0: 0.4, 1: 0.6})
        ),
    )
    out = capsys.readouterr()
    assert code == 0
    assert out.out.strip() == "1.2"

    # box gates on confidence; a real image file is required.
    image = tmp_path / "photo.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 32)
    code = main(
        [
            "box",
            "-q",
            "find it",
            "--image",
            str(image),
            "--gate",
            "0.5:0.95",
            "--value",
        ],
        client_factory=lambda **_: StubClient(
            box_response(0.1, 0.2, 0.3, 0.4, confidence=0.96)
        ),
    )
    out = capsys.readouterr()
    assert code == 0
    assert out.out.strip() == "0.1,0.2,0.3,0.4"

    code = main(
        ["box", "-q", "find it", "--image", str(image), "--gate", "0.5:0.95"],
        client_factory=lambda **_: StubClient(
            box_response(0.1, 0.2, 0.3, 0.4, confidence=0.6)
        ),
    )
    capsys.readouterr()
    assert code == 10


def test_run_passthrough(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    request = {
        "state": {"message": "fix it today"},
        "questions": {"urgent": {"type": "noul", "instructions": "Urgent?"}},
    }
    request_file = tmp_path / "request.json"
    request_file.write_text(json.dumps(request), encoding="utf-8")
    client = StubClient(noul_response(0.99))
    code = main(["run", str(request_file)], client_factory=lambda **_: client)
    out = capsys.readouterr()
    assert code == 0
    assert json.loads(out.out)["answers"][0]["question"] == "answer"
    assert client.calls[0].state == request["state"]


def test_run_rejects_malformed_request(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    bad = tmp_path / "bad.json"
    bad.write_text("{not json", encoding="utf-8")
    code = main(
        ["run", str(bad)], client_factory=lambda **_: StubClient(noul_response(0.5))
    )
    assert code == 2
    error = json.loads(capsys.readouterr().err)
    assert "invalid request JSON" in error["error"]

    bad_shape = tmp_path / "shape.json"
    bad_shape.write_text('{"nope": 1}', encoding="utf-8")
    code = main(
        ["run", str(bad_shape)],
        client_factory=lambda **_: StubClient(noul_response(0.5)),
    )
    assert code == 2


def test_models_command(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")

    class ModelsStub:
        class _Models:
            @staticmethod
            def list() -> Any:
                class _Entry:
                    def model_dump(self, mode: str) -> dict[str, str]:
                        return {"name": "jev-latest"}

                class _Response:
                    models = [_Entry()]

                return _Response()

        def __init__(self, **_: Any) -> None:
            self.models = self._Models()

        def close(self) -> None:
            pass

    code = main(["models"], client_factory=ModelsStub)
    out = capsys.readouterr()
    assert code == 0
    assert json.loads(out.out)["models"][0]["name"] == "jev-latest"


def test_error_mapping_and_json_stderr(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    cases: list[tuple[Exception, int]] = [
        (TypeSafeAuthenticationError(401, None, HEADERS), 3),
        (TypeSafeRateLimitError(429, None, HEADERS), 4),
        (TypeSafeAPIConnectionError("unreachable"), 4),
        (TypeSafeBadRequestError(400, None, HEADERS), 2),
        # A missing model or endpoint is a caller mistake, not an outage.
        (TypeSafeNotFoundError(404, None, HEADERS), 2),
        # A bare TypeSafeError is local input validation, so it maps to usage (2).
        (TypeSafeError("boom"), 2),
        # Unknown SDK error subclasses fall through to the generic error class.
        (_ExoticError("surprise"), 1),
    ]
    for error, expected in cases:
        failing_client = StubClient(error)
        code = main(
            ["noul", "-q", "q", "-s", "s"],
            client_factory=lambda api_key=None, c=failing_client: c,
        )
        capsys.readouterr()
        assert code == expected


def test_local_validation_error_is_usage(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    empty = tmp_path / "empty.json"
    empty.write_text("", encoding="utf-8")
    code = main(
        ["run", str(empty)], client_factory=lambda **_: StubClient(noul_response(0.5))
    )
    error = json.loads(capsys.readouterr().err)
    assert code == 2
    assert "request document" in error["error"]


def test_env_file_key_used_when_env_missing(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    env_file = tmp_path / "custom.env"
    env_file.write_text("TYPESAFE_API_KEY=from-custom\n", encoding="utf-8")
    code = main(
        ["noul", "-q", "q", "-s", "s", "--env-file", str(env_file)],
        client_factory=lambda **_: StubClient(noul_response(0.9)),
    )
    capsys.readouterr()
    assert code == 0


def test_client_closed_after_run(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    client = StubClient(noul_response(0.9))
    main(["noul", "-q", "q", "-s", "s"], client_factory=lambda **_: client)
    capsys.readouterr()
    assert client.closed


def test_client_without_close_still_runs(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")

    class NoCloseClient:
        def __init__(self, **_: Any) -> None:
            pass

        def system_one(
            self, state: Any, questions: Any, *, model: str | None = None, **kwargs: Any
        ) -> Any:
            return noul_response(0.9)

    code = main(["noul", "-q", "q", "-s", "s"], client_factory=NoCloseClient)
    out = capsys.readouterr()
    assert code == 0
    assert json.loads(out.out)["answers"][0]["noul"] == 0.9


def test_score_requires_two_levels(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    code = main(
        ["score", "-q", "q", "-s", "s", "-l", "calm"],
        client_factory=lambda **_: StubClient(noul_response(0.5)),
    )
    error = json.loads(capsys.readouterr().err)
    assert code == 2
    assert "two" in error["error"]


def test_score_gate_uses_top_level_probability(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    code = main(
        [
            "score",
            "-q",
            "q",
            "-s",
            "s",
            "-l",
            "calm",
            "-l",
            "angry",
            "--gate",
            "0.3:0.8",
        ],
        client_factory=lambda **_: StubClient(
            score_response(1.0, {0: "calm", 1: "angry"}, {0: 0.2, 1: 0.8})
        ),
    )
    capsys.readouterr()
    assert code == 0  # top level probability 0.8 >= high 0.8

    code = main(
        [
            "score",
            "-q",
            "q",
            "-s",
            "s",
            "-l",
            "calm",
            "-l",
            "angry",
            "--gate",
            "0.3:0.8",
        ],
        client_factory=lambda **_: StubClient(
            score_response(0.9, {0: "calm", 1: "angry"}, {0: 0.5, 1: 0.5})
        ),
    )
    capsys.readouterr()
    assert code == 10  # 0.5 is unsure between 0.3 and 0.8


def test_box_requires_image(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    code = main(
        ["box", "-q", "q"],
        client_factory=lambda **_: StubClient(noul_response(0.5)),
    )
    error = json.loads(capsys.readouterr().err)
    assert code == 2
    assert "--image" in error["error"]


def test_empty_stdin_state_rejected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import io

    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    code = main(
        ["noul", "-q", "q", "-s", "-"],
        client_factory=lambda **_: StubClient(noul_response(0.5)),
        stdin=io.StringIO(""),
    )
    error = json.loads(capsys.readouterr().err)
    assert code == 2
    assert "stdin" in error["error"]


def test_run_document_sources(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    import io

    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    request = {
        "state": "s",
        "questions": {"urgent": {"type": "noul", "instructions": "u?"}},
    }

    code = main(["run"], client_factory=lambda **_: StubClient(noul_response(0.5)))
    capsys.readouterr()
    assert code == 2

    client = StubClient(noul_response(0.9))
    code = main(
        ["run", "-"],
        client_factory=lambda **_: client,
        stdin=io.StringIO(json.dumps(request)),
    )
    capsys.readouterr()
    assert code == 0
    assert client.calls[0].state == "s"

    at_file = tmp_path / "req.json"
    at_file.write_text(json.dumps(request), encoding="utf-8")
    code = main(
        ["run", f"@{at_file}"],
        client_factory=lambda **_: StubClient(noul_response(0.9)),
    )
    capsys.readouterr()
    assert code == 0

    code = main(
        ["run", "@/nonexistent/req.json"],
        client_factory=lambda **_: StubClient(noul_response(0.9)),
    )
    capsys.readouterr()
    assert code == 2  # OSError from the missing file maps to usage


def test_gate_malformed_spec_is_usage_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    code = main(
        ["noul", "-q", "q", "-s", "s", "--gate", "bogus"],
        client_factory=lambda **_: StubClient(noul_response(0.5)),
    )
    capsys.readouterr()
    assert code == 2


def test_image_state_paths(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    image = tmp_path / "photo.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 32)

    # Text state plus images: text lands under "text", refs under image/image_2.
    client = StubClient(noul_response(0.9))
    code = main(
        [
            "noul",
            "-q",
            "q",
            "-s",
            "some text",
            "--image",
            str(image),
            "--image",
            str(image),
        ],
        client_factory=lambda **_: client,
    )
    capsys.readouterr()
    assert code == 0
    state = client.calls[0].state
    assert state["text"] == "some text"
    assert "image" in state and "image_2" in state

    # JSON state plus images merges refs into the existing dict.
    client = StubClient(noul_response(0.9))
    code = main(
        [
            "noul",
            "-q",
            "q",
            "--json-state",
            "-s",
            '{"message": "hi"}',
            "--image",
            str(image),
        ],
        client_factory=lambda **_: client,
    )
    capsys.readouterr()
    assert code == 0
    assert client.calls[0].state["message"] == "hi"
    assert "image" in client.calls[0].state


def test_question_for_unknown_command() -> None:
    from askjev.cli import question_for

    with pytest.raises(ValueError, match="unknown command"):
        question_for("models", argparse.Namespace(question="q"))


def test_state_sources(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    import io

    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    stdin = io.StringIO("piped state")
    code = main(
        ["noul", "-q", "q", "-s", "-"],
        client_factory=lambda **_: StubClient(noul_response(0.9)),
        stdin=stdin,
    )
    capsys.readouterr()
    assert code == 0

    state_file = tmp_path / "state.txt"
    state_file.write_text("from file", encoding="utf-8")
    client = StubClient(noul_response(0.9))
    code = main(
        ["noul", "-q", "q", "-s", f"@{state_file}"],
        client_factory=lambda **_: client,
    )
    capsys.readouterr()
    assert code == 0
    assert client.calls[0].state == "from file"

    client = StubClient(noul_response(0.9))
    code = main(
        [
            "noul",
            "-q",
            "Does `message` express urgency?",
            "--json-state",
            "-s",
            '{"message": "now"}',
        ],
        client_factory=lambda **_: client,
    )
    capsys.readouterr()
    assert code == 0
    assert client.calls[0].state == {"message": "now"}

    client = StubClient(noul_response(0.9))
    code = main(
        ["noul", "-q", "q", "--json-state", "-s", "{broken"],
        client_factory=lambda **_: client,
    )
    capsys.readouterr()
    assert code == 2


def test_choice_option_format_and_ask_alias(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    code = main(
        ["choice", "-q", "q", "-s", "s", "-o", "no-separator", "-o", "b=B"],
        client_factory=lambda **_: StubClient(
            choice_response("a", {"a": 0.9, "b": 0.1})
        ),
    )
    capsys.readouterr()
    assert code == 2

    client = StubClient(
        choice_response("technical", {"billing": 0.1, "technical": 0.9})
    )
    request = {
        "state": "s",
        "questions": {
            "answer": {
                "type": "choice",
                "instructions": "q",
                "criteria": {"a": "A", "b": "B"},
            }
        },
    }
    request_file = tmp_path / "request.json"
    request_file.write_text(json.dumps(request), encoding="utf-8")
    code = main(
        ["ask", str(request_file)],
        client_factory=lambda **_: client,
    )
    capsys.readouterr()
    assert code == 0
    assert client.calls[0].questions["answer"]["type"] == "choice"


def test_image_key_collision_rejected(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    image = tmp_path / "photo.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 32)
    code = main(
        [
            "noul",
            "-q",
            "q",
            "--json-state",
            "-s",
            '{"image": "already here"}',
            "--image",
            str(image),
        ],
        client_factory=lambda **_: StubClient(noul_response(0.9)),
    )
    error = json.loads(capsys.readouterr().err)
    assert code == 2
    assert "rename" in error["error"]


def test_pretty_output(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    code = main(
        ["noul", "-q", "q", "-s", "s", "--pretty"],
        client_factory=lambda **_: StubClient(noul_response(0.9)),
    )
    out = capsys.readouterr()
    assert code == 0
    assert out.out.startswith("{\n")


def test_empty_question_rejected(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    code = main(
        ["noul", "-q", "   ", "-s", "s"],
        client_factory=lambda **_: StubClient(noul_response(0.5)),
    )
    error = json.loads(capsys.readouterr().err)
    assert code == 2
    assert "question" in error["error"]


def test_gate_rejected_for_run_and_models(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    request = {
        "state": "s",
        "questions": {"q": {"type": "noul", "instructions": "u?"}},
    }
    request_file = tmp_path / "request.json"
    request_file.write_text(json.dumps(request), encoding="utf-8")
    for argv in (
        ["run", str(request_file), "--gate"],
        ["ask", str(request_file), "--gate", "0.3:0.8"],
        ["models", "--gate"],
    ):
        code = main(argv, client_factory=lambda **_: StubClient(noul_response(0.5)))
        error = json.loads(capsys.readouterr().err)
        assert code == 2
        assert "--gate" in error["error"]


def test_image_header_and_box_state(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    image = tmp_path / "photo.png"
    image.write_bytes(b"\x89PNG\r\n\x1a\n" + b"0" * 32)
    image2 = tmp_path / "photo2.png"
    image2.write_bytes(b"\x89PNG\r\n\x1a\n" + b"1" * 32)
    header = {"TypeSafe-Danger-Zone-Images": "true"}

    # Text-only requests need no opt-in header.
    client = StubClient(noul_response(0.9))
    code = main(["noul", "-q", "q", "-s", "s"], client_factory=lambda **_: client)
    capsys.readouterr()
    assert code == 0
    assert client.calls[0].kwargs["extra_headers"] is None

    # Images on a text primitive: header set, all images referenced.
    client = StubClient(noul_response(0.9))
    code = main(
        [
            "noul",
            "-q",
            "q",
            "-s",
            "text",
            "--image",
            str(image),
            "--image",
            str(image2),
        ],
        client_factory=lambda **_: client,
    )
    capsys.readouterr()
    assert code == 0
    assert client.calls[0].kwargs["extra_headers"] == header
    assert client.calls[0].state["text"] == "text"
    assert "image" in client.calls[0].state
    assert "image_2" in client.calls[0].state
    assert len(client.calls[0].kwargs["assets"]) == 2

    # Box keeps the text state and every image instead of discarding them.
    client = StubClient(box_response(0.1, 0.2, 0.3, 0.4))
    code = main(
        [
            "box",
            "-q",
            "the dog in `image`",
            "-s",
            "context",
            "--image",
            str(image),
            "--image",
            str(image2),
        ],
        client_factory=lambda **_: client,
    )
    capsys.readouterr()
    assert code == 0
    assert client.calls[0].kwargs["extra_headers"] == header
    assert client.calls[0].state["text"] == "context"
    assert "image" in client.calls[0].state
    assert "image_2" in client.calls[0].state
    assert len(client.calls[0].kwargs["assets"]) == 2


def test_run_image_header_detection(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    request_file = tmp_path / "request.json"
    header = {"TypeSafe-Danger-Zone-Images": "true"}
    plain = {"state": "s", "questions": {"q": {"type": "noul", "instructions": "u?"}}}
    cases: list[tuple[dict[str, Any], dict[str, str] | None]] = [
        (plain, None),
        ({**plain, "assets": {"ref": {"type": "image"}}}, header),
        (
            {"state": "s", "questions": {"q": {"type": "box", "instructions": "it"}}},
            header,
        ),
        ({"state": "s", "questions": ["not", "a", "mapping"]}, None),
        ({"state": "s", "questions": {"q": "not a question object"}}, None),
    ]
    for request, expected in cases:
        request_file.write_text(json.dumps(request), encoding="utf-8")
        client = StubClient(noul_response(0.9))
        code = main(
            ["run", str(request_file)],
            client_factory=lambda _client=client, **_: _client,
        )
        capsys.readouterr()
        assert code == 0
        assert client.calls[0].kwargs["extra_headers"] == expected


def test_timeout_and_retries_forwarded(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    captured: dict[str, Any] = {}

    def factory(**kwargs: Any) -> StubClient:
        captured.update(kwargs)
        return StubClient(noul_response(0.9))

    code = main(
        ["noul", "-q", "q", "-s", "s", "--timeout", "2.5", "--retries", "0"],
        client_factory=factory,
    )
    capsys.readouterr()
    assert code == 0
    assert captured["api_key"] == "k"
    assert captured["timeout"] == 2.5
    assert captured["retry"].max_retries == 0

    captured.clear()
    main(["noul", "-q", "q", "-s", "s"], client_factory=factory)
    assert "timeout" not in captured
    assert "retry" not in captured


def test_invalid_retries_is_usage(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    monkeypatch.setenv("TYPESAFE_API_KEY", "k")
    code = main(
        ["noul", "-q", "q", "-s", "s", "--retries", "-1"],
        client_factory=lambda **_: StubClient(noul_response(0.5)),
    )
    error = json.loads(capsys.readouterr().err)
    assert code == 2
    assert "max_retries" in error["error"]
