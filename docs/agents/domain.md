# Domain Docs

How the engineering skills should consume this repo's domain documentation when exploring the codebase.

## Before exploring, read these

- **`GLOSSARY.md`** at the repo root — present; defines the CLI's decision
  types, request vocabulary, gate bands, and credential allowlist.
- **`GLOSSARY-MAP.md`** at the repo root if it exists: it points at one `GLOSSARY.md` per context. (Not present; this is a single-context repo.)
- **`docs/adr/`**: read ADRs that touch the area you're about to work in. (Currently not present in this repo.)

If any of these files don't exist, **proceed silently**. Don't flag their absence; don't suggest creating them upfront. The `/domain-modeling` skill (reached via `/grill-with-docs` and `/improve-codebase-architecture`) creates them lazily when terms or decisions actually get resolved.

## File structure

This repo is a single-context repo with a glossary but no ADRs yet:

```
/
├── GLOSSARY.md
├── (no docs/adr/)
└── src/
    └── askjev/
```

## Use the glossary's vocabulary

When your output names a domain concept (in an issue title, a refactor proposal, a hypothesis, a test name), use the term as defined in `GLOSSARY.md`. Don't drift to synonyms the glossary explicitly avoids.

If the concept you need isn't in the glossary yet, that's a signal: either you're inventing language the project doesn't use (reconsider) or there's a real gap (note it for `/domain-modeling`).

## Flag ADR conflicts

If your output contradicts an existing ADR, surface it explicitly rather than silently overriding:

> _Contradicts an ADR, but worth reopening because…_

(No ADRs exist in this repo yet; this section applies once they are created.)
