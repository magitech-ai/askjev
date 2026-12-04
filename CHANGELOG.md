# Changelog

All notable changes to this project are documented here.

## 0.2.0 — 2026-12-04

### Fixed

- Image and Box requests now include the required
  `TypeSafe-Danger-Zone-Images: true` header. Without it, the API rejects every
  image request with HTTP 400 (the SDK does not add this header itself).
- `box` now uses the common state/asset assembly: every `--image` file and any
  `-s`/`--json-state` text are sent, instead of only the first image path.
- `--gate` on `run`/`ask` and `models` is rejected with exit 2 instead of being
  silently ignored; gating remains defined only for single-answer primitives.
- Local validation uses a dedicated `UsageError`, so a future SDK exception
  subclass cannot be misclassified as a CLI usage error. Bare SDK
  `TypeSafeError` still maps to exit 2; unknown SDK subclasses map to exit 1.
- The `question` output key is explicitly reserved for the question's name.
- An empty or whitespace-only `--question` is rejected locally with exit 2.
- Errors from SDK retry-policy construction (e.g. negative `--retries`) are
  caught by the CLI's error handler and reported as JSON on stderr.

### Added

- `--timeout SECONDS` and `--retries N` on every command.
- `.env` values accept an optional `export` prefix, matching single or double
  quotes, and unquoted inline comments.
- `GLOSSARY.md` for the CLI's domain vocabulary.

### Changed

- Version is now 0.2.0. The agent calling contract in `AGENTS.md` documents
  the image header, Box image references, gate scope, and request tuning.

## 0.1.0

- Initial release: `noul`, `choice`, `score`, `box`, `run`/`ask`, `models`,
  three-band exit-code gate, allowlisted `.env` credential loading, and
  tag-driven PyPI release workflow.
