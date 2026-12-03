# askjev

An agent-facing CLI for [TypeSafe Jev](https://docs.typesafe.ai), the System
One decision model. Send a state and typed questions; get calibrated answers
(`noul`, `choice`, `score`, `box`) as JSON, with exit codes that carry a
three-band confidence gate so shell scripts and agent skills can act, escalate,
or refuse without parsing anything.

Built on the official [`typesafe-sdk`](https://docs.typesafe.ai/sdk.md). No
community dependencies.

> Unofficial tooling around an official SDK: this project is not affiliated
> with or endorsed by TypeSafe AI.

## Why

Existing `jev` CLIs are either unmaintained, single-maintainer, or missing
primitives. `askjev` combines the best audited ideas — an allowlisted `.env`
credential loader that cannot be redirected by a planted file, a documented
agent calling contract (`AGENTS.md` in this repo), three-band confidence exit
codes, and image pre-flight — on the vendor's own SDK.

## Install

Zero-install via `uvx` (fetches from PyPI and caches; pin with `askjev@0.1.0`):

```sh
uvx askjev noul -q "Is this urgent?" -s "Restore service today." --value
```

Or install persistently:

```sh
uv tool install askjev
# or from a checkout:
uv tool install --from . askjev
```

## Quick start

```sh
export TYPESAFE_API_KEY=...          # or put it in a git-ignored .env
askjev noul -q "Is this urgent?" -s "Restore service today." --value
# 0.98
```

Full command reference, output schema, exit codes, and scripting patterns:
[AGENTS.md](AGENTS.md) (the calling contract agents read) and `askjev --help`.

## Decision gate

```sh
askjev noul --gate --value -q "Safe to run unattended?" -s "$CMD"
```

Exit `0` act, `10` unsure (escalate), `11` confident no. Thresholds default to
`0.5:0.9`; override with `--gate 0.3:0.95`.

## Credentials

The key is read from `TYPESAFE_API_KEY` or the allowlisted key in a `.env`
file. Only the key may come from a file; endpoint and model overrides are
env-var only. There is no `--api-key` flag. The key is never printed.

## Development

```sh
uv sync
uv run pytest          # unit tests; no network needed; 100% statement + branch coverage
uv run ruff check .
uv run mypy .
```

Live calls need `TYPESAFE_API_KEY`; tests are offline by design. The coverage
gate is pinned at 100% statements and 100% branches (`--cov-branch`; the
workspace-wide floor — see `agents-home/scripts/check_coverage_gate.py`): every
line and branch must run under test, and tests pinning behavior are verified by
mutation (deliberately breaking the behavior must fail the suite).

## Releasing

Releases are tag-driven: push a tag `v1.2.3` and GitHub Actions runs the gates,
builds the sdist/wheel with `uv build`, and publishes to PyPI via
[trusted publishing](https://docs.pypi.org/trusted-publishers/) (OIDC — no API
token is stored in the repository).

One-time setup (repository owner, on PyPI):

1. On `pypi.org` → *Manage project* (after the first manual upload) or
   *Publishing* → **Add a new pending publisher** with:
   - Owner `magitech-ai`, repository `askjev`, workflow `release.yml`,
     environment `release`.
2. On GitHub, create the `release` environment for this repository.
3. Push the tag; the `publish` job attests provenance automatically.

Until the pending publisher is configured, `uv tool install --from . askjev`
installs from a checkout.

## License

[MIT](LICENSE)
