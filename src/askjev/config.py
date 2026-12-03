"""Credential resolution with an allowlisted ``.env`` loader.

Rules (D-033):

- The API key comes from the process environment or from an allowlisted key in
  a ``.env`` file — never from a command-line argument, never from a credential
  file written by this tool, and it is never printed or logged.
- Only ``TYPESAFE_API_KEY`` may load from a ``.env`` file. Every other variable
  — in particular ``TYPESAFE_BASE_URL`` and ``TYPESAFE_DEFAULT_MODEL`` — is read
  from the process environment only, so a planted ``.env`` can never redirect
  requests to a different endpoint.
- The file is looked up at ``$ASKJEV_ENV_FILE`` if set, else ``.env`` in the
  working directory, else the nearest ``.env`` in parent directories.
"""

from __future__ import annotations

import os
import sys
from pathlib import Path

from askjev.errors import json_line

API_KEY_VAR = "TYPESAFE_API_KEY"
ENV_FILE_VAR = "ASKJEV_ENV_FILE"
DEFAULT_ENV_FILE = ".env"

#: The only variables a .env file may supply.
ALLOWED_ENV_FILE_KEYS = frozenset({API_KEY_VAR})


def parse_env_file(path: Path) -> tuple[dict[str, str], list[str]]:
    """Parse a ``.env`` file into allowlisted values and rejected key names.

    Returns ``(values, rejected)`` where ``values`` holds only allowlisted keys
    and ``rejected`` lists every non-allowlisted key that appeared in the file.
    """
    values: dict[str, str] = {}
    rejected: list[str] = []
    try:
        text = path.read_text(encoding="utf-8")
    except OSError:
        return values, rejected
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key = key.strip()
        value = value.strip().strip("'\"")
        if key in ALLOWED_ENV_FILE_KEYS:
            if value:
                values[key] = value
        else:
            rejected.append(key)
    return values, rejected


def find_env_file(explicit: str | None = None) -> Path | None:
    """Locate the env file: explicit path, ``$ASKJEV_ENV_FILE``, or cwd walk-up."""
    if explicit:
        candidate = Path(explicit)
        return candidate if candidate.is_file() else None
    from_env = os.environ.get(ENV_FILE_VAR)
    if from_env:
        candidate = Path(from_env)
        return candidate if candidate.is_file() else None
    for directory in [Path.cwd(), *Path.cwd().parents]:
        candidate = directory / DEFAULT_ENV_FILE
        if candidate.is_file():
            return candidate
    return None


def resolve_api_key(env_file_arg: str | None = None) -> tuple[str | None, Path | None]:
    """Return ``(api_key, loaded_env_file)``.

    The process environment wins over the file. A non-allowlisted key found in
    the file is reported on stderr as a JSON warning and ignored.
    """
    from_environment = os.environ.get(API_KEY_VAR, "").strip()
    if from_environment:
        return from_environment, None
    located = find_env_file(env_file_arg)
    if located is None:
        return None, None
    values, rejected = parse_env_file(located)
    if rejected:
        print(
            json_line(
                {
                    "ok": False,
                    "warning": (
                        f"{located}: ignored non-allowlisted keys {sorted(rejected)}; "
                        "only TYPESAFE_API_KEY may load from a .env file"
                    ),
                }
            ),
            file=sys.stderr,
        )
    return values.get(API_KEY_VAR), located
