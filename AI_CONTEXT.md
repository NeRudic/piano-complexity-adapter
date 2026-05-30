# Piano Complexity Adapter — AI Context

## What this project does

Converts piano sheet music (PDF) into three adapted versions — Easy, Medium,
Hard — with generated fingering annotations. Output: MusicXML + MIDI files.

## Project rules

See `RULES.md` for the full rule set. Key points:
- Keep ARCHITECTURE.md and DECISIONS.md accurate after changes.
- Commit after every meaningful change.
- No co-authorship trailers in commits.
- Don't create unnecessary worktrees.
- Update DECISIONS.md for architectural choices.

## How to understand current state

1. Read `ARCHITECTURE.md` — structure, pipeline, JSON schema.
2. Read `DECISIONS.md` — key architectural decisions and rationale.
3. Read the last 10 git commits: `git log --oneline -10`.
4. Read `IMPLEMENTATION_PLAN.md` — tracks progress across phases.

## Entry points

- **Pipeline**: `main.py` — CLI orchestrator
- **Config**: `config/settings.py` — all tunable parameters
- **Prompts**: `config/prompts.py` — all LLM prompts
- **Data models**: `models/schema.py` — Pydantic validation contracts

## Key references

- `ARCHITECTURE.md` — full structure + pipeline + JSON schema
- `DECISIONS.md` — decisions log
- `SPEC_v1.md` — original specification
- `IMPLEMENTATION_PLAN.md` — implementation progress tracker
