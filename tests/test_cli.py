from __future__ import annotations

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
        # A bare TypeSafeError is local input validation, so it maps to usage (2).
        (TypeSafeError("boom"), 2),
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
