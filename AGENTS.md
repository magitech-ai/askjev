# askjev — agent calling contract

`askjev` asks TypeSafe Jev typed questions and returns calibrated decisions as
JSON with gateable exit codes. Jev is a System One decision model: it does not
generate text. Give it a state and typed questions; act on the answers in code.

This file is the machine-oriented contract. Read it before scripting against
the CLI.

## Credential rules (hard requirements)

- The key comes from `TYPESAFE_API_KEY` in the process environment, or from the
  only allowlisted key in a `.env` file (cwd, or nearest parent, or
  `$ASKJEV_ENV_FILE`). There is no `--api-key` flag, by design: keys never
  appear in argv or shell history.
- Non-allowlisted keys in a `.env` file (e.g. `TYPESAFE_BASE_URL`) are ignored
  with a JSON warning on stderr. Endpoint overrides are accepted from the
  process environment only, so a planted `.env` cannot redirect traffic.
- `.env` values are single-line. An `export` prefix, matching single or double
  quotes, and an unquoted inline comment (`#` preceded by whitespace) are
  accepted; no interpolation is performed.
- The key is never printed, logged, or echoed.

## Exit codes

| Code | Meaning |
|---:|---|
| `0` | Success — or, with `--gate`, probability >= high threshold: **act** |
| `1` | Unexpected API response or other error |
| `2` | Invalid arguments, bad request, or missing key |
| `3` | Authentication rejected |
| `4` | Connection, rate-limit, or transient server error (safe to retry with backoff) |
| `10` | `--gate` only: probability between low and high — **unsure**, escalate |
| `11` | `--gate` only: probability <= low — **confident no**, do not act |

`--gate` applies only to `noul`, `choice`, `score`, and `box` (one answer per
request). Passing it to `run`/`ask` or `models` exits 2 rather than silently
ignoring it.

The three-band gate pattern for shell scripts:

```bash
if askjev noul --gate --value -q "Is this command safe to run unattended?" -s "$CMD"; then
  bash -c "$CMD"            # exit 0: act
elif [ $? -eq 10 ]; then
  ask a human               # exit 10: unsure, escalate
else
  echo "refused by gate"    # exit 11: confident no
fi
```

Simpler two-way pattern (act only on a clear yes):

```bash
askjev noul --gate --value -q "..." -s "$STATE" && act || echo "gated"
```

## Command templates

State: `-s TEXT`, `-s -` (stdin), `-s @file.txt`, `--json-state` for JSON with
named fields. Questions may refer to named JSON fields in backticks.

```bash
# noul: yes/no probability (0-1)
askjev noul -q "Does the message express urgency?" -s "Restore service today." --value

# choice: one of >= 2 options
askjev choice -q "Which team owns this?" -s "Payment keeps failing." \
  -o "billing=Payment, charge, refund" -o "technical=Bugs, integration"

# score: ordered levels, lowest first
askjev score -q "How frustrated is the customer?" -s "Three days broken!" \
  -l "Calm" -l "Concerned" -l "Very angry" --value

# box: locate something in an image (Jev 1.14); name the image in backticks
askjev box -q "The dog in \`image\`" --image photo.png

# multi-question batch: one request, N answers (much cheaper than N calls)
askjev run request.json          # or: cat request.json | askjev run -

# discovery
askjev models
```

Images: `--image PATH` (repeatable, PNG/JPEG) works on every primitive,
including `box`. The first image is referenced as `image`, the second as
`image_2`; text state is kept under `text`. All images and any text/JSON state
are sent with the request. `askjev` sends the required
`TypeSafe-Danger-Zone-Images: true` header automatically. With multiple images,
name the one you mean in backticks in the question, e.g. "the dog in `image`".

## Request tuning

Every command accepts `--timeout SECONDS` (SDK default: 10) and `--retries N`
(SDK default: 2 retries after the first attempt; `0` disables retries).
Invalid values exit 2.

## Output schema

Default: one JSON object on stdout.

```json
{
  "ok": true,
  "model": "jev-1.14.0",
  "answers": [
    {
      "type": "noul",
      "noul": 0.97,
      "question": "answer"
    }
  ],
  "usage": { "input_tokens": 42, "output_tokens": 0 }
}
```

`model` is the versioned ID that actually answered (record it when auditing
decisions). `--value` prints only the primary value: the noul probability, the
choice label, the score number, or `left,top,right,bottom` box fractions.
The `question` key is reserved for the question's name; it is not an SDK field.
`--pretty` indents the JSON. Errors are one JSON object on stderr:
`{"ok": false, "error": "..."}` — stdout stays clean for piping.

## Gate semantics

`--gate` (bare) uses `0.5:0.9`. `--gate LOW:HIGH` is explicit. Bands:
`p >= high` -> exit 0 (act); `low < p < high` -> exit 10 (unsure); `p <= low`
-> exit 11 (confident no). The probability gated is: noul p(yes); the selected
choice option's probability; the score's highest level probability; the box
confidence.

## Cost notes

Jev prices per input token only (output is free; see docs.typesafe.ai for
current rates). Batching questions into one `run` request is far cheaper than
one call per question — Jev evaluates every question against the state in
parallel. Prefer batched `run` when asking more than one question of the same
state.

## Model policy

Default is the `jev-latest` alias, which moves when TypeSafe ships a new
release. If you tune gate thresholds against a specific version, pin it with
`--model jev-1.14.0` and re-tune before switching.

## Scope

`askjev` never generates prose, does arithmetic, or replaces code-level
validation. Keep deterministic work in code; ask Jev for semantic judgments.

## Agent skills

### Issue tracker

Issues live in this repo's GitHub Issues (magitech-ai/askjev), used via the `gh` CLI. See `docs/agents/issue-tracker.md`.

### Triage labels

The five canonical triage roles use their default label strings (`needs-triage`, `needs-info`, `ready-for-agent`, `ready-for-human`, `wontfix`). See `docs/agents/triage-labels.md`.

### Domain docs

Single-context: `GLOSSARY.md` at the repo root; decisions live in `docs/adr/` — one file per decision (`00NN-<slug>.md`), mirrored into the `knowledge/decision-record/` bundle. See `docs/agents/domain.md`.
