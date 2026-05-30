# Piano Complexity Adapter — Implementation Plan v1.0

## Status: IN PROGRESS

---

## Finalized Architecture Decisions

### Models & Providers (abstracted from day one)

| Component | Default Model | Notes |
|---|---|---|
| Vision (Agent 1) | `mistral-large` | Max 8 images per request. Provider/model swappable via config |
| Text (Agents 2/3/4/5) | `deepseek-v4-flash` | Provider/model swappable via config |

### Pedagogy: Progressive Spectrum (Approach C)

| Level | Simplification | Hand Range | Fingering |
|---|---|---|---|
| **Easy** | Significant — fewer notes, simpler rhythms, reduced accompaniment | Within one octave, no leaps | Position-based (hand doesn't move) |
| **Medium** | Moderate — structure preserved, technical difficulties smoothed | Comfortable range, limited leaps | Functional, some position shifts |
| **Hard** | Minimal — close to original, small playability adjustments | Full range | Concert-level |

### Simplification Modes (config toggle)

| Mode | Dynamics & Articulations | For |
|---|---|---|
| `preserve` | Keep original, minimal adaptation | Students working on expressiveness |
| `simplify` | Simplify alongside notes (less contrast, basic strokes) | Beginners |

---

## Implementation Phases

### Phase 0 — Infrastructure
- [ ] Directory structure
- [ ] `requirements.txt`
- [ ] `.env.example`
- [ ] `config/settings.py` — all settings, model names, API endpoints
- [ ] `config/prompts.py` — all LLM prompts (no hardcoded strings in agents)
- [ ] `.gitignore`

### Phase 1 — Data Models (`models/schema.py`)
- [ ] `Metadata`, `Pitch`, `Note`, `Measure`, `Track`, `Score` — internal JSON schema
- [ ] `Strategy`, `LevelStrategy`, `Change` — analyst output schema
- [ ] Validators for durations, pitches, octaves, dynamics, articulations
- [ ] Fingering: `int`, 1-5, per note

### Phase 2 — Converter (`converter/music21_converter.py`)
- [ ] `json_to_score()` — Pydantic Score → music21 Score
- [ ] Separate Part per hand (right/left)
- [ ] Export: MusicXML + MIDI

### Phase 3 — Agent 1: Vision (`agents/vision.py`)
- [x] PDF → images via `PyMuPDF` (pure Python, no system deps)
- [ ] Batch pages in groups of ≤8 (Mistral limit)
- [ ] Call Mistral Vision API, ordered page processing
- [ ] Merge batch results into single JSON
- [ ] Pydantic validation + retry x2

### Phase 4 — Agent 2: Analyst (`agents/analyst.py`)
- [ ] Prompt from config
- [ ] Analyze complexity across: tempo, rhythm, polyphony, range, dynamics, articulation
- [ ] Output strategy for Easy/Medium/Hard
- [ ] Pydantic validation + retry x2

### Phase 5 — Agents 3/4/5: Adapters (`agents/adapter.py`)
- [ ] Parametrized by level (easy/medium/hard)
- [ ] Prompt from config, includes level-specific strategy
- [ ] Generates fingering for every note
- [ ] Post-processing: anatomical validation (finger ∈ [1,5], hand span ≤ octave for easy, positional coherence)
- [ ] Parallel execution via `asyncio.gather`
- [ ] Pydantic validation + retry x2

### Phase 6 — Orchestrator (`main.py`)
- [ ] CLI: `python main.py path/to/sheet.pdf`
- [ ] Sequential: Agent 1 → Agent 2 → parallel Agents 3/4/5 → Converter
- [ ] Save output to `output/{title_slug}/`
- [ ] Summary: success/failed per level
- [ ] Graceful degradation: Agent 1/2 failure = stop; Adapter failure = skip level

### Phase 7 — Logging & Error Handling
- [ ] Unified log format with timestamps
- [ ] Per-agent log files in `logs/`
- [ ] Retry decorator with configurable attempts
- [ ] Detailed validation error reporting

### Phase 8 — Project Memory Files
- [ ] `AI_CONTEXT.md` — entry point for AI agents
- [ ] `ARCHITECTURE.md` — structure, pipeline, JSON schema
- [ ] `DECISIONS.md` — key architectural decisions with rationale

---

## File Structure (final)

```
piano-adapter/
├── main.py                      # entry point, orchestrator
├── agents/
│   ├── __init__.py
│   ├── vision.py                # Agent 1 — PDF → JSON
│   ├── analyst.py               # Agent 2 — JSON → strategy
│   └── adapter.py               # Agents 3/4/5 — adaptation (level as param)
├── converter/
│   ├── __init__.py
│   └── music21_converter.py     # JSON → MusicXML + MIDI
├── models/
│   ├── __init__.py
│   └── schema.py                # Pydantic models for JSON validation
├── config/
│   ├── __init__.py
│   ├── settings.py              # model names, API endpoints, limits, paths
│   └── prompts.py               # all LLM prompts
├── logs/
│   ├── agent_vision.log
│   ├── agent_analyst.log
│   └── agent_adapter.log
├── output/
│   └── [title]/
│       ├── easy.xml   /  easy.mid
│       ├── medium.xml /  medium.mid
│       └── hard.xml   /  hard.mid
├── AI_CONTEXT.md
├── ARCHITECTURE.md
├── DECISIONS.md
├── IMPLEMENTATION_PLAN.md       # this file
├── SPEC_v1.md
├── AI_CONTEXT.md                 # includes project rules (was RULES.md)
├── requirements.txt
├── .env.example
└── .gitignore
```

---

## Key Design Principles

1. **Config over hardcoding** — all prompts, model names, API endpoints, limits in `config/`
2. **Provider abstraction** — LLM client layer is swappable; model name changes require only config edits
3. **Fail gracefully** — retry x2, then continue/skip; never crash the whole pipeline for one level
4. **Anatomical validation** — fingering post-processor checks real human hand constraints
5. **Commit after every phase** — per project rules in AI_CONTEXT.md
6. **Keep memory files accurate** — update ARCHITECTURE.md, DECISIONS.md when structure changes

---

## Open Questions

| # | Question | Status |
|---|---|---|
| 1 | GitHub remote URL | Pending — user will add manually |
| 2 | Typical/max PDF page count | Answered: 1-10+ pages |
| 3 | Fingering quality requirements | Answer: "plausible enough" for MVP, may change |
| 4 | DeepSeek API: direct or via proxy? | Pending — user didn't understand question |
