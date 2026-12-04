# Glossary

The vocabulary used by `askjev` and its scripts. Terms from the TypeSafe Jev
API are used as TypeSafe defines them; this glossary records how *this CLI*
uses them.

## Decision types

- **noul** — a yes/no question. The answer is a probability `p(yes)` between 0
  and 1, not a boolean.
- **choice** — a question selecting one of at least two named options. Each
  option is a `KEY=DESCRIPTION` pair supplied with `--option`; the answer is
  the selected key plus its probability.
- **score** — a question answered against an ordered rubric supplied with
  `--level`, lowest first. The answer is an expected score plus probabilities
  per level.
- **box** — a question locating one target in an image. The answer is four
  fractional edges (`left,top,right,bottom`) and an optional confidence.

## Request vocabulary

- **state** — the material Jev evaluates, supplied as text (`-s`), stdin
  (`-s -`), a file (`-s @path`), or JSON (`--json-state`). Questions may refer
  to named JSON fields in backticks.
- **question name** — the key identifying a question in a request. A primitive
  command always uses `answer`; a `run` request may use any names. The CLI
  emits this as the reserved `question` field of each answer.
- **asset** — an image attached to a request. Each asset has a unique
  **reference** string; in `askjev` the first image is named `image`, the
  second `image_2`, and so on.
- **danger-zone header** — `TypeSafe-Danger-Zone-Images: true`, required by the
  API for any request containing an image or a Box question. `askjev` sends it
  automatically.
- **run request** — a JSON document with `state` and `questions` sent verbatim
  by `askjev run`/`ask`, used to batch several questions into one API call.

## Decision gate

- **primary value** — what `--value` prints: the noul probability, the choice
  key, the expected score, or the box edges.
- **primary probability** — what `--gate` evaluates: noul `p(yes)`, the
  selected choice's probability, the highest score level's probability, or
  the box confidence (`0.0` when unreported).
- **three-band gate** — the exit-code protocol: `p >= high` → `0` (act),
  `low < p < high` → `10` (unsure, escalate), `p <= low` → `11` (confident no).
  Defaults are `0.5:0.9`; `--gate LOW:HIGH` overrides them. It applies only to
  primitive commands — one answer per request.
- **exit taxonomy** — `0` success, `1` unexpected error, `2` invalid input,
  `3` authentication, `4` transient/retryable, `10`/`11` gate bands.

## Credentials

- **allowlist** — the rule that only `TYPESAFE_API_KEY` may be read from a
  `.env` file. Endpoint and model overrides come from the process environment
  only, so a planted `.env` cannot redirect traffic.
