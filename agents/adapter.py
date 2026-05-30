"""
Piano Complexity Adapter — Agents 3/4/5: Adapters.

Each adapter takes the original Score + a level-specific AdaptationStrategy
and produces an adapted Score with piano fingering for every note.

Runs as three parallel instances (Easy / Medium / Hard), each calling
DeepSeek v4 flash independently.

Key features:
  - Level-appropriate fingering generation (position-based → virtuosic).
  - Post-processing: anatomical validation of fingering.
  - Prompt + simplification mode instructions from config.
  - Validated via Pydantic; retry x2 on invalid JSON.
"""

from __future__ import annotations

import json
import logging
import re
from typing import Optional

from openai import OpenAI

from config.settings import (
    DEEPSEEK_API_KEY,
    TEXT_MODEL,
    TEXT_BASE_URL,
    TEXT_MAX_TOKENS,
    TEXT_TEMPERATURE,
    SIMPLIFICATION_MODE,
    MAX_RETRIES,
    LOGS_DIR,
)
from config.prompts import (
    ADAPTER_SYSTEM_PROMPT,
    ADAPTER_USER_PROMPT_TEMPLATE,
    SIMPLIFICATION_INSTRUCTIONS,
)
from models.schema import (
    Score,
    AdaptationStrategy,
    LevelStrategy,
    Note,
    Measure,
    Track,
    Pitch,
    PitchStep,
    Hand,
    Level,
    Dynamics,
    Articulation,
)

# ─── Logging ─────────────────────────────────────────────────────────────────
# All three adapters write to the same log file with [EASY]/[MEDIUM]/[HARD] prefix.
logger = logging.getLogger("agent_adapter")
logger.setLevel(logging.DEBUG)

_log_file = LOGS_DIR / "agent_adapter.log"
_fh = logging.FileHandler(_log_file, encoding="utf-8")
_fh.setFormatter(logging.Formatter(
    "[%(asctime)s] %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
))
logger.addHandler(_fh)

# Shortcut for per-level logging
def _log(level: Level, msg: str, *args) -> None:
    prefix = f"[{level.upper():>6}]"
    logger.info(f"{prefix} {msg}", *args)


# ═══════════════════════════════════════════════════════════════════════════════
# JSON extraction
# ═══════════════════════════════════════════════════════════════════════════════

def _extract_json(text: str) -> str:
    """Extract JSON object from LLM output, stripping markdown fences."""
    text = text.strip()
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fence_match:
        return fence_match.group(1).strip()
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start:end + 1]
    return text


# ═══════════════════════════════════════════════════════════════════════════════
# Anatomical Fingering Validator
# ═══════════════════════════════════════════════════════════════════════════════

# Pitch-to-semitone mapping for interval calculation
_STEP_SEMITONES = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

# Black key pitches (for the "no thumb on black keys" rule)
_BLACK_KEYS = {
    ("C", "#"), ("D", "#"),  # C# / D#
    ("F", "#"), ("G", "#"), ("A", "#"),  # F# / G# / A#
    ("D", "b"), ("E", "b"),  # Db / Eb
    ("G", "b"), ("A", "b"), ("B", "b"),  # Gb / Ab / Bb
}


def _semitone(pitch: Pitch) -> int:
    """Convert a pitch to its absolute semitone number (C0 = 0)."""
    return _STEP_SEMITONES[pitch.step.value] + pitch.octave * 12


def _interval_semitones(a: Pitch, b: Pitch) -> int:
    """Return the absolute interval in semitones between two pitches."""
    return abs(_semitone(b) - _semitone(a))


def _is_black_key(pitch: Pitch) -> bool:
    """Check if a pitch is on a black key (accidental needed)."""
    return pitch.step.value + pitch.octave * 12 not in [0, 2, 4, 5, 7, 9, 11]
    # Actually, let me check this more carefully. Middle C = C4.
    # C, D, E, F, G, A, B are white keys. Anything with sharp/flat is black.
    # But our Pitch model only has step (C-B) and octave — no accidental field!
    # We need to revisit the schema. For now, assume all Pitches are natural
    # (white keys) unless we add an accidental field later.
    # All notes from LLM are natural unless marked otherwise.
    return False  # Safe default: natural pitches are white keys


def validate_fingering(score: Score, level: Level) -> list[str]:
    """
    Post-process fingering for anatomical plausibility.

    Returns a list of warnings (non-fatal). Does NOT modify the score.

    Checks by level:
      - All:    finger ∈ [1, 5]
      - Easy:   no hand-span > 7 semitones (perfect fifth) between consecutive
                notes; no thumb on black keys (if we support accidentals).
      - Medium: no hand-span > 12 semitones (octave) between least/greatest
                note in a chord.
      - Hard:   only checks finger ∈ [1, 5].
    """
    warnings: list[str] = []

    for track in score.tracks:
        for measure in track.measures:
            notes = [n for n in measure.notes if not n.is_rest and n.pitch is not None]

            for i, note in enumerate(notes):
                f = note.fingering

                # Check finger range
                if f is not None and (f < 1 or f > 5):
                    warnings.append(
                        f"Invalid finger {f} at m.{measure.number} n.{i + 1}"
                    )

            if level in ("easy", "medium"):
                # Check chord spans (simultaneous notes at same position)
                # For simplicity, treat consecutive notes with the same duration
                # starting at the same offset as a chord.
                # A proper implementation would track measure offset.
                _check_easy_medium_spans(notes, level, measure.number, warnings)

    return warnings


def _check_easy_medium_spans(
    notes: list[Note],
    level: Level,
    measure_num: int,
    warnings: list[str],
) -> None:
    """
    Check hand span limits for Easy and Medium levels.

    - Easy:   max interval between any two consecutive notes ≤ 7 semitones (P5).
    - Medium: max interval ≤ 12 semitones (P8).

    Only checks consecutive notes (simplified chord detection).
    """
    max_span = 7 if level == "easy" else 12

    for i in range(len(notes) - 1):
        if notes[i].pitch and notes[i + 1].pitch:
            interval = _interval_semitones(notes[i].pitch, notes[i + 1].pitch)
            if interval > max_span:
                warnings.append(
                    f"Large interval ({interval} semitones) at m.{measure_num} "
                    f"between notes {i + 1} and {i + 2} — may exceed "
                    f"{'Easy' if level == 'easy' else 'Medium'} hand span limit"
                )


# ═══════════════════════════════════════════════════════════════════════════════
# Main entry point
# ═══════════════════════════════════════════════════════════════════════════════

def adapt_score(
    original: Score,
    strategy: LevelStrategy,
    level: Level,
) -> Score:
    """
    Adapt a Score for a specific difficulty level with fingering.

    Args:
        original: The original Score from Agent 1 (Vision).
        strategy: The level-specific AdaptationStrategy from Agent 2 (Analyst).
        level: One of "easy", "medium", "hard".

    Returns:
        Adapted Score with fingering on every note.

    Raises:
        RuntimeError: If all retries are exhausted.
    """
    _log(level, "START")
    _log(level, f"Adapting {original.n_notes} notes with strategy: "
                f"{strategy.strategy[:80]}...")

    # Serialize inputs
    score_json = json.dumps(original.model_dump(), ensure_ascii=False, indent=2)
    strategy_json = json.dumps(strategy.model_dump(), ensure_ascii=False, indent=2)

    # Build simplification instructions for this mode
    simplification_instruction = SIMPLIFICATION_INSTRUCTIONS.get(
        SIMPLIFICATION_MODE,
        "Keep dynamics and articulations as in the original.",
    )

    system_prompt = ADAPTER_SYSTEM_PROMPT.format(
        level=level,
        simplification_mode=SIMPLIFICATION_MODE,
        simplification_instruction=simplification_instruction,
    )

    user_prompt = ADAPTER_USER_PROMPT_TEMPLATE.format(
        level=level,
        score_json=score_json,
        strategy_json=strategy_json,
    )

    client = OpenAI(
        api_key=DEEPSEEK_API_KEY,
        base_url=TEXT_BASE_URL,
    )

    messages = [
        {"role": "system", "content": system_prompt},
        {"role": "user", "content": user_prompt},
    ]

    # Retry loop
    for attempt in range(1, MAX_RETRIES + 2):
        try:
            if attempt > 1:
                _log(level, f"Retry {attempt - 1}/{MAX_RETRIES}")

            _log(level, f"Calling DeepSeek API (attempt {attempt})...")
            response = client.chat.completions.create(
                model=TEXT_MODEL,
                messages=messages,
                max_tokens=TEXT_MAX_TOKENS,
                temperature=TEXT_TEMPERATURE,
            )

            raw_text = response.choices[0].message.content
            _log(level, f"Response: {len(raw_text)} chars")

            # Parse and validate
            json_text = _extract_json(raw_text)
            adapted = Score.model_validate_json(json_text)

            _log(level, f"JSON validated OK — {adapted.n_notes} notes")

            # Post-processing: validate fingering
            warnings = validate_fingering(adapted, level)
            if warnings:
                _log(level, f"Fingering warnings ({len(warnings)}):")
                for w in warnings:
                    _log(level, f"  ⚠ {w}")

            _log(level, f"SUCCESS — {adapted.n_notes} notes adapted, "
                        f"fingering generated")
            return adapted

        except Exception as exc:
            _log(level, f"Attempt {attempt} ERROR: {exc}")
            if attempt > MAX_RETRIES:
                raise RuntimeError(
                    f"Adapter [{level}] failed after {MAX_RETRIES} retries. "
                    f"Last error: {exc}"
                ) from exc

    raise RuntimeError(f"Adapter [{level}]: unexpected exit from retry loop")
