# Piano Complexity Adapter — Architecture

## File Structure

```
piano-adapter/
├── main.py                      # CLI entry point, pipeline orchestrator
├── agents/
│   ├── __init__.py
│   ├── vision.py                # Agent 1 — PDF → JSON (Mistral Vision)
│   ├── analyst.py               # Agent 2 — JSON → AdaptationStrategy (DeepSeek)
│   └── adapter.py               # Agents 3/4/5 — Adaptation + fingering (DeepSeek)
├── converter/
│   ├── __init__.py
│   └── music21_converter.py     # JSON → MusicXML + MIDI
├── models/
│   ├── __init__.py
│   └── schema.py                # Pydantic models (Score, Strategy, etc.)
├── config/
│   ├── __init__.py
│   ├── settings.py              # All tunable parameters, API keys
│   └── prompts.py               # All LLM prompts
├── logs/                        # Per-agent log files
├── output/                      # Generated MusicXML + MIDI
├── IMPLEMENTATION_PLAN.md
├── AI_CONTEXT.md
├── ARCHITECTURE.md              # This file
├── DECISIONS.md
├── SPEC_v1.md
├── AI_CONTEXT.md              # project rules + AI entry point
├── requirements.txt
└── .env.example
```

## Pipeline

```
PDF (sheet music)
  ↓
[Agent 1: Vision] Mistral Vision (mistral-large)
  → PDF → images (PyMuPDF, ≤8 per batch)
  → batch → structured JSON Score
  → logs/agent_vision.log
  ↓
[Agent 2: Analyst] DeepSeek v4 flash
  → Score JSON → AdaptationStrategy (Easy/Medium/Hard)
  → logs/agent_analyst.log
  ↓
[Agents 3/4/5: Adapters] DeepSeek v4 flash (parallel, asyncio.gather)
  → Score + LevelStrategy → adapted Score with fingering
  → logs/agent_adapter.log (prefixed [EASY]/[MEDIUM]/[HARD])
  ↓
[Converter] music21
  → adapted Score → MusicXML (.xml) + MIDI (.mid)
  → output/{title}/easy.xml, easy.mid, ...
```

## JSON Schema

### Internal Score Format

```json
{
  "metadata": {
    "title": "string",
    "composer": "string",
    "tempo": 120,
    "time_signature": "4/4",
    "key_signature": "C major"
  },
  "tracks": [
    {
      "hand": "right | left",
      "measures": [
        {
          "number": 1,
          "notes": [
            {
              "pitch": { "step": "C", "octave": 4 },
              "duration": "quarter",
              "dynamic": "mp",
              "velocity": 80,
              "articulation": "legato",
              "fingering": null,
              "is_rest": false
            }
          ]
        }
      ]
    }
  ]
}
```

### Adaptation Strategy Format (Agent 2 output)

```json
{
  "easy": {
    "strategy": "Overall approach for Easy level",
    "changes": [
      {
        "target": "What to change",
        "action": "How to change it",
        "reason": "Pedagogical rationale"
      }
    ]
  },
  "medium": { ... },
  "hard": { ... }
}
```

## Key Design Principles

1. **Config over hardcoding** — prompts, model names, API endpoints → `config/`
2. **Provider abstraction** — swap models/providers via config, not code
3. **Graceful degradation** — one level failing doesn't kill the pipeline
4. **Retry with feedback** — validation errors go back to the LLM for correction
5. **Anatomical validation** — fingering is post-processed for physical plausibility

## Models (swappable via config)

| Component | Default Model | Provider |
|---|---|---|
| Vision (Agent 1) | `mistral-large` | Mistral |
| Text (Agents 2-5) | `deepseek-v4-flash` | DeepSeek (OpenAI-compatible) |

## Pedagogy: Progressive Spectrum

| Level | Simplification | Hand Range | Fingering |
|---|---|---|---|
| Easy | Significant simplification | ≤1 octave, no leaps | Position-based (5-finger) |
| Medium | Moderate, structure preserved | Comfortable, limited shifts | Functional |
| Hard | Minimal, close to original | Full range | Concert-level |

## Simplification Modes (config toggle: `SIMPLIFICATION_MODE`)

| Mode | Dynamics & Articulations |
|---|---|
| `preserve` | Keep original expressive markings |
| `simplify` | Flatten contrasts, basic strokes only |
