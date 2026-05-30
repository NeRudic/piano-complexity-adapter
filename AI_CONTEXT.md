# Piano Complexity Adapter — AI Context

## What this project does

Converts piano sheet music (PDF) into three adapted versions — Easy, Medium,
Hard — with generated fingering annotations. Output: MusicXML + MIDI files.

## Project Rules

1. **Keep ARCHITECTURE.md, DECISIONS.md, and AI_CONTEXT.md accurate**
   — after any change to the codebase structure, config, pipeline, or dependencies,
   update these files to reflect the current state.

2. **Always commit after changes**
   — after completing any task that modifies files, create a commit with a clear
   message describing what was changed and why.

3. **No co-authorship or attribution trailers in commits**
   — never add lines like `Co-Authored-By`, `Signed-off-by`, or any other automated
   attribution trailer to commit messages. Commit messages must only contain the
   human-written description of changes.

4. **Don't describe the project when asked to «ознакомиться с проектом»**
   — read AI_CONTEXT.md, ARCHITECTURE.md, then last 10 git commits.
   Acknowledge readiness with one line only.

5. **After reading AI_CONTEXT.md, read ARCHITECTURE.md**
   — ARCHITECTURE.md contains the full structure, pipeline details, and JSON schema.
   It's the single source of truth about the project. Start there when you need to
   understand how things work.

6. **Don't create unnecessary worktrees**
   — don't create them without need. If you want to use a worktree for some purpose,
   ask permission.

7. **Always look for up-to-date library versions before installing them**
   — unless explicitly stated otherwise. Don't use outdated packages.
   **Exception:** if the agent determines that the latest version should not be
   installed due to potential compatibility issues, it must explicitly state this.
   To find the latest version, use `pip index versions <package>` and `web_search`
   if needed.

8. **Update DECISIONS.md for architectural choices**
   — if you make a decision about architecture, library choice, or approach
   (not just code changes), add an entry to DECISIONS.md with date, decision,
   and reasoning.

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
