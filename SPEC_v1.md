# Piano Complexity Adapter — Specification v1.0

## Overview

Standalone Python service. Takes a PDF of sheet music, produces three adapted
versions (Easy / Medium / Hard) as MusicXML + MIDI files, with generated
fingering annotations for each level.

---

## Stack

| Component        | Tool                          |
|------------------|-------------------------------|
| Language         | Python 3.11+                  |
| PDF → JSON       | Vision LLM (Mistral Vision)   |
| Adaptation       | DeepSeek-v3 (two-pass)        |
| Music processing | music21                       |
| Validation       | Pydantic                      |
| Parallelism      | asyncio                       |
| Output formats   | MusicXML + MIDI               |

---

## Pipeline

```
PDF (sheet music)
  ↓
[Agent 1] Vision LLM
  → reads PDF page by page
  → outputs structured JSON (see schema)
  → logs → logs/agent_vision.log

[Agent 2] DeepSeek — Pass 1 (Analyst)
  → receives JSON
  → outputs adaptation strategy for all 3 levels
  → logs → logs/agent_analyst.log

[Agents 3/4/5] DeepSeek — Pass 2 (parallel)
  → each receives: original JSON + strategy for its level
  → each outputs: adapted JSON with generated fingering
  → all log → logs/agent_adapter.log with [EASY] [MEDIUM] [HARD] prefix
  
[Converter] music21
  → each adapted JSON → MusicXML + MIDI
```

---

## JSON Schema (internal format)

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
              "fingering": null
            }
          ]
        }
      ]
    }
  ]
}
```

> `fingering` на входе всегда `null` — генерируется LLM на Pass 2 для каждого уровня.

---

## Agent Prompts (outline)

**Agent 1 — Vision:**
```
You are a music transcription expert.
Read this PDF sheet music page by page.
Output ONLY valid JSON matching this schema: [schema].
Do not add any explanation or markdown.
```

**Agent 2 — Analyst:**
```
You are a piano pedagogy expert.
Analyze this JSON and describe the adaptation strategy
for Easy, Medium, and Hard levels.
Consider: tempo, rhythm complexity, polyphony,
range, dynamics, articulation.
Output ONLY valid JSON:
{
  "easy":   { "strategy": "...", "changes": [] },
  "medium": { "strategy": "...", "changes": [] },
  "hard":   { "strategy": "...", "changes": [] }
}
```

**Agents 3/4/5 — Adapters:**
```
You are a piano arranger.
Given the original JSON and this adaptation strategy: [strategy],
produce an adapted version for [LEVEL] level.
Rules:
- Preserve the melodic identity of the original
- Generate fingering for every note based on level and musical context
- Output ONLY valid JSON matching the original schema
```

---

## Logging Format

Each agent appends to its log file on every run.

```
[2026-05-30 14:22:01] [AGENT_VISION] START — file: nocturne.pdf
[2026-05-30 14:22:08] [AGENT_VISION] SUCCESS — 3 pages processed, 214 notes extracted
[2026-05-30 14:22:08] [AGENT_VISION] JSON validated (Pydantic OK)

[2026-05-30 14:22:10] [AGENT_ANALYST] START
[2026-05-30 14:22:15] [AGENT_ANALYST] SUCCESS — strategy generated for 3 levels

[2026-05-30 14:22:16] [EASY]   START
[2026-05-30 14:22:16] [MEDIUM] START
[2026-05-30 14:22:16] [HARD]   START
[2026-05-30 14:22:24] [EASY]   SUCCESS — 214 notes adapted, fingering generated
[2026-05-30 14:22:25] [MEDIUM] SUCCESS — 214 notes adapted, fingering generated
[2026-05-30 14:22:26] [HARD]   SUCCESS — 214 notes adapted, fingering generated
```

---

## Error Handling

- Каждый агент имеет **retry x2** при невалидном JSON
- После 2 неудачных попыток уровень помечается как `failed`, остальные продолжают
- Все ошибки логируются с полным текстом исключения
- Оркестратор выводит итоговый summary: `success / failed` по каждому уровню

---

## File Structure

```
piano-adapter/
├── main.py                      # entry point, orchestrator
├── agents/
│   ├── vision.py                # Agent 1 — PDF → JSON
│   ├── analyst.py               # Agent 2 — JSON → strategy
│   └── adapter.py               # Agents 3/4/5 — adaptation (level as param)
├── converter/
│   └── music21_converter.py     # JSON → MusicXML + MIDI
├── models/
│   └── schema.py                # Pydantic models for JSON validation
├── logs/
│   ├── agent_vision.log
│   ├── agent_analyst.log
│   └── agent_adapter.log
├── output/
│   └── [title]/
│       ├── easy.xml   /  easy.mid
│       ├── medium.xml /  medium.mid
│       └── hard.xml   /  hard.mid
├── AI_CONTEXT.md                # точка входа для AI-агентов
├── ARCHITECTURE.md              # структура проекта и пайплайн
├── DECISIONS.md                 # ключевые архитектурные решения
└── requirements.txt
```

---

## Orchestrator Logic (main.py)

```
1. Accept PDF path as CLI argument
2. Run Agent 1 → validate JSON (Pydantic)
3. Run Agent 2 → validate strategy JSON (Pydantic)
4. Run Agents 3/4/5 in parallel (asyncio.gather)
5. Validate each adapted JSON (Pydantic)
6. Run music21 converter for each valid result
7. Save to output/[title]/
8. Print summary: success / failed per level
```

---

## Project Memory Files

### AI_CONTEXT.md
Точка входа для любого AI-агента в начале сессии. Содержит:
- Цель проекта (1 абзац)
- Правила работы с проектом и кодом(перенести из RULES.md)
- Ссылки на ARCHITECTURE.md и DECISIONS.md
- Инструкция: прочитать последние N git-коммитов для понимания текущего состояния

### ARCHITECTURE.md
- Актуальная структура файлов
- Описание пайплайна
- JSON schema

### DECISIONS.md
Только ключевые архитектурные решения с обоснованием. Формат:

```markdown
## [2026-05-30] Два прохода вместо одного
**Решение:** LLM сначала анализирует (Pass 1), потом адаптирует (Pass 2)
**Почему:** Качество выше — модель сначала "думает", потом "делает"
**Альтернатива:** Один проход — отклонена из-за нестабильного качества
```

---

## Out of Scope (v1)

- Web UI
- MIDI как входной формат
- Аутентификация
- База данных
- Интеграция с обучающей платформой
