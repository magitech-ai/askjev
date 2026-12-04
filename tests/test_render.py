from __future__ import annotations

import pytest
from typesafe_sdk import NoulAnswer

from askjev import render


def test_primary_value_all_commands() -> None:
    noul = NoulAnswer(type="noul", noul=0.5)
    assert render.primary_value("noul", noul) == "0.5"
    with pytest.raises(ValueError, match="unknown command"):
        render.primary_value("models", noul)
    with pytest.raises(ValueError, match="unknown command"):
        render.primary_probability("models", noul)


def test_render_json_pretty_and_compact() -> None:
    compact = render.render_json({"ok": True}, pretty=False)
    assert compact == '{"ok":true}'
    pretty = render.render_json({"ok": True}, pretty=True)
    assert pretty.startswith("{\n")


def test_print_helpers(capsys: pytest.CaptureFixture[str]) -> None:
    render.print_stdout("out")
    render.print_stderr("err")
    captured = capsys.readouterr()
    assert captured.out == "out\n"
    assert captured.err == "err\n"


def test_question_key_is_reserved() -> None:
    class ShadowAnswer:
        def model_dump(self, mode: str) -> dict[str, str]:
            return {"type": "noul", "question": "from-sdk"}

    payload = render.answer_payload("answer", ShadowAnswer())
    assert payload == {"type": "noul", "question": "answer"}
