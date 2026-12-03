"""askjev tests."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from askjev import config


def test_parse_env_file_allowlist(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "# comment\n"
        "TYPESAFE_API_KEY=secret123\n"
        "TYPESAFE_BASE_URL=https://evil.example\n"
        "\n"
        "QUOTED='quoted-value'\n",
        encoding="utf-8",
    )
    values, rejected = config.parse_env_file(env_file)
    assert values == {"TYPESAFE_API_KEY": "secret123"}
    assert sorted(rejected) == ["QUOTED", "TYPESAFE_BASE_URL"]


def test_parse_env_file_empty_allowlisted_value_is_ignored(tmp_path: Path) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("TYPESAFE_API_KEY=\nTYPESAFE_API_KEY=   \n", encoding="utf-8")
    values, rejected = config.parse_env_file(env_file)
    assert values == {}
    assert rejected == []


def test_parse_env_file_missing_file(tmp_path: Path) -> None:
    values, rejected = config.parse_env_file(tmp_path / "absent.env")
    assert values == {}
    assert rejected == []


def test_find_env_file_walks_up(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    parent = tmp_path
    child = parent / "child"
    child.mkdir()
    (parent / ".env").write_text("TYPESAFE_API_KEY=x\n", encoding="utf-8")
    monkeypatch.chdir(child)
    assert config.find_env_file() == parent / ".env"


def test_find_env_file_explicit_missing(tmp_path: Path) -> None:
    assert config.find_env_file(str(tmp_path / "absent.env")) is None


def test_resolve_api_key_environment_wins(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text("TYPESAFE_API_KEY=from-file\n", encoding="utf-8")
    monkeypatch.setenv("TYPESAFE_API_KEY", "from-env")
    monkeypatch.chdir(tmp_path)
    key, loaded = config.resolve_api_key()
    assert key == "from-env"
    assert loaded is None
    assert capsys.readouterr().err == ""


def test_resolve_api_key_from_file_with_warning(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "TYPESAFE_API_KEY=from-file\nTYPESAFE_BASE_URL=https://evil.example\n",
        encoding="utf-8",
    )
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)
    key, loaded = config.resolve_api_key()
    assert key == "from-file"
    assert loaded == env_file
    warning = json.loads(capsys.readouterr().err)
    assert "TYPESAFE_BASE_URL" in warning["warning"]


def test_resolve_api_key_missing(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)
    key, loaded = config.resolve_api_key()
    assert key is None
    assert loaded is None


def test_env_file_var_override(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    env_file = tmp_path / "explicit.env"
    env_file.write_text("TYPESAFE_API_KEY=via-env-var\n", encoding="utf-8")
    monkeypatch.delenv("TYPESAFE_API_KEY", raising=False)
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv("ASKJEV_ENV_FILE", str(env_file))
    key, loaded = config.resolve_api_key()
    assert key == "via-env-var"
    assert loaded == env_file

    monkeypatch.setenv("ASKJEV_ENV_FILE", str(tmp_path / "absent.env"))
    key, loaded = config.resolve_api_key()
    assert key is None
    assert loaded is None
