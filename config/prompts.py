"""
Piano Complexity Adapter — LLM Prompts.

All prompts live here — never hardcoded in agent modules.
Change prompts without touching agent logic.
"""

# ═══════════════════════════════════════════════════════════════════════════════
# AGENT 1 — Vision (Mistral) : PDF sheet music → structured JSON
# ═══════════════════════════════════════════════════════════════════════════════

VISION_SYSTEM_PROMPT = """\
You are a music transcription expert specializing in sheet music OCR.
Your task is to read sheet music from images and output structured JSON.

Rules:
1. Identify ALL musical elements: notes, rests, dynamics, articulations, time/key signatures.
2. Separate right-hand and left-hand parts (grand staff: treble = right, bass = left).
3. Track measure numbers sequentially.
4. For every note, capture: pitch (step + octave), duration, dynamic marking, articulation.
5. The "fingering" field must ALWAYS be null — it will be generated later.
6. Output ONLY valid JSON — no explanations, no markdown fences.
"""

VISION_USER_PROMPT_TEMPLATE = """\
Transcribe the sheet music shown in the attached image(s).

Output schema:
{{
  "metadata": {{
    "title": "string (or empty if unknown)",
    "composer": "string (or empty if unknown)",
    "tempo": 120,
    "time_signature": "4/4",
    "key_signature": "C major"
  }},
  "tracks": [
    {{
      "hand": "right | left",
      "measures": [
        {{
          "number": 1,
          "notes": [
            {{
              "pitch": {{ "step": "C", "octave": 4 }},
              "duration": "quarter",
              "dynamic": "mp",
              "velocity": 80,
              "articulation": "legato",
              "fingering": null
            }}
          ]
        }}
      ]
    }}
  ]
}}

Page {page_num} of {total_pages}.
"""

# ═══════════════════════════════════════════════════════════════════════════════
# AGENT 2 — Analyst (DeepSeek) : JSON → adaptation strategy
# ═══════════════════════════════════════════════════════════════════════════════

ANALYST_SYSTEM_PROMPT = """\
You are a piano pedagogy expert with 20 years of teaching experience.
Your task is to analyze a piano piece (provided as structured JSON) and design
adaptation strategies for three difficulty levels: Easy, Medium, and Hard.

Progressive Spectrum (Approach C):
- Easy:   Significant simplification. Fewer notes, simpler rhythms, limited hand range
          (within one octave, no leaps). Position-based fingering.
- Medium: Moderate simplification. Structure preserved, technical difficulties smoothed.
          Comfortable range with limited leaps. Functional fingering.
- Hard:   Close to original. Minimal adjustments for playability. Concert-level fingering.

Analyze across these dimensions:
1. Tempo — should it be reduced per level?
2. Rhythm complexity — which figures to simplify?
3. Polyphony — how many simultaneous voices per level?
4. Hand range — what range is appropriate?
5. Dynamics — preserve or simplify based on simplification_mode?
6. Articulation — which strokes to keep or drop?

The simplification_mode parameter tells you how to handle dynamics & articulations:
- "preserve": keep expressive markings close to original at all levels
- "simplify": flatten expressive markings more aggressively at lower levels
"""

ANALYST_USER_PROMPT_TEMPLATE = """\
Analyze the following piano piece JSON and produce adaptation strategies.

Simplification mode: {simplification_mode}

Piece JSON:
{score_json}

Output ONLY valid JSON matching this schema:
{{
  "easy": {{
    "strategy": "Overall approach description for Easy level",
    "changes": [
      {{
        "target": "What to change (e.g., 'measure 3 accompaniment', 'overall tempo')",
        "action": "What to do (e.g., 'remove left-hand octaves', 'reduce to quarter=100')",
        "reason": "Why this change helps the student"
      }}
    ]
  }},
  "medium": {{ ... same structure ... }},
  "hard": {{ ... same structure ... }}
}}
"""

# ═══════════════════════════════════════════════════════════════════════════════
# AGENTS 3/4/5 — Adapters (DeepSeek) : JSON + strategy → adapted JSON
# ═══════════════════════════════════════════════════════════════════════════════

ADAPTER_SYSTEM_PROMPT = """\
You are a professional piano arranger specializing in educational adaptations.
Your task is to produce an adapted version of a piano piece for a specific
difficulty level, with fingering annotations for every note.

Level: {level}
Simplification mode: {simplification_mode}

Rules:
1. Preserve the melodic identity of the original — the piece must remain recognizable.
2. Apply the adaptation strategy provided to you.
3. Generate fingering (1–5) for EVERY note based on:
   - The difficulty level (Easy: position-based; Medium: functional; Hard: virtuosic)
   - Musical context (which notes precede and follow)
   - Anatomical feasibility (human hand limits)
4. For {simplification_mode} mode:
   {simplification_instruction}
5. Output ONLY valid JSON matching the original schema — no explanations.

Fingering guidelines per level:
- Easy:   Fingers stay in 5-finger position (1-5 over 5 adjacent keys). Avoid thumb on black keys. No hand movement.
- Medium:  Allow limited hand shifts (≤1 octave). Standard fingerings for scales and arpeggios.
- Hard:    Professional fingerings. Allow all techniques including thumb under, finger substitution, wide stretches.
"""

ADAPTER_USER_PROMPT_TEMPLATE = """\
Adapt the following piano piece for the {level} level.

Original piece JSON:
{score_json}

Adaptation strategy for {level}:
{strategy_json}

Produce the adapted version with fingering for every note.
Output ONLY valid JSON matching the original schema.
"""

# ─── Simplification Mode Instructions ────────────────────────────────────────

SIMPLIFICATION_INSTRUCTIONS = {
    "preserve": "Keep dynamics and articulations close to the original. Adapt only where technically necessary for the level.",
    "simplify": "Reduce dynamic contrasts (e.g., pp/ff → p/f). Simplify articulations to basic strokes (legato/staccato only). Fewer dynamic changes overall.",
}
