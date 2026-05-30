"""
Piano Complexity Adapter — Orchestrator.

Entry point for the pipeline:
  1. PDF → Agent 1 (Vision) → Score JSON
  2. Score → Agent 2 (Analyst) → AdaptationStrategy
  3. Score + Strategy → Agents 3/4/5 (Adapters, parallel) → Adapted Scores
  4. Adapted Scores → music21 Converter → MusicXML + MIDI files

Usage:
  python main.py path/to/sheet_music.pdf
"""

from __future__ import annotations

import asyncio
import logging
import re
import sys
from pathlib import Path
from typing import Optional

from config.settings import OUTPUT_DIR
from models.schema import Score, AdaptationStrategy, Level, LEVELS
from agents.vision import transcribe_pdf
from agents.analyst import analyze_score
from agents.adapter import adapt_score
from converter.music21_converter import export_score

# ─── Logging ─────────────────────────────────────────────────────────────────
logging.basicConfig(
    level=logging.INFO,
    format="[%(asctime)s] [ORCHESTRATOR] %(levelname)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
)
logger = logging.getLogger("orchestrator")


# ═══════════════════════════════════════════════════════════════════════════════
# Helpers
# ═══════════════════════════════════════════════════════════════════════════════

def _slugify(title: str) -> str:
    """
    Convert a piece title to a safe directory name.

    Example: "Clair de Lune" → "clair_de_lune"
    """
    if not title:
        return "untitled"
    # Lowercase, replace non-alphanumeric with underscore
    slug = re.sub(r"[^a-zA-Z0-9]+", "_", title.lower())
    return slug.strip("_") or "untitled"


async def _adapt_level(
    score: Score,
    strategy: AdaptationStrategy,
    level: Level,
) -> tuple[Level, Optional[Score]]:
    """
    Adapt a single level in a thread pool.

    Returns (level, adapted_score) or (level, None) on failure.
    """
    try:
        level_strategy = getattr(strategy, level)
        adapted = await asyncio.to_thread(
            adapt_score, score, level_strategy, level
        )
        return (level, adapted)
    except Exception as exc:
        logger.error(f"[{level.upper():>6}] FAILED: {exc}")
        return (level, None)


# ═══════════════════════════════════════════════════════════════════════════════
# Main pipeline
# ═══════════════════════════════════════════════════════════════════════════════

async def run_pipeline(pdf_path: Path) -> dict[Level, bool]:
    """
    Run the full piano complexity adaptation pipeline.

    Args:
        pdf_path: Path to the input PDF file.

    Returns:
        Dict mapping each level to success (True) or failure (False).
    """
    logger.info("=" * 60)
    logger.info(f"Pipeline START — file: {pdf_path.name}")
    logger.info("=" * 60)

    # ── Stage 1: Vision ──────────────────────────────────────────────────
    logger.info("Stage 1/4: Transcribing PDF → JSON (Agent 1 — Vision)")
    try:
        score = transcribe_pdf(pdf_path)
        logger.info(f"Stage 1 OK — {score.n_notes} notes, "
                    f"{len(score.tracks)} tracks, "
                    f"title: '{score.metadata.title or '(untitled)'}'")
    except Exception as exc:
        logger.critical(f"Stage 1 FAILED: {exc}")
        logger.critical("Pipeline aborted — cannot continue without Score.")
        return {level: False for level in LEVELS}

    # ── Stage 2: Analyst ─────────────────────────────────────────────────
    logger.info("Stage 2/4: Analyzing → Strategy (Agent 2 — Analyst)")
    try:
        strategy = analyze_score(score)
        logger.info("Stage 2 OK — strategies for Easy/Medium/Hard generated")
    except Exception as exc:
        logger.critical(f"Stage 2 FAILED: {exc}")
        logger.critical("Pipeline aborted — cannot continue without Strategy.")
        return {level: False for level in LEVELS}

    # ── Stage 3: Adapters (parallel) ─────────────────────────────────────
    logger.info("Stage 3/4: Adapting (Agents 3/4/5 — parallel)")
    tasks = [
        _adapt_level(score, strategy, level)
        for level in LEVELS
    ]
    adapter_results = await asyncio.gather(*tasks)

    adapted_scores: dict[Level, Optional[Score]] = {}
    for level, adapted in adapter_results:
        adapted_scores[level] = adapted

    # ── Stage 4: Convert ─────────────────────────────────────────────────
    logger.info("Stage 4/4: Converting → MusicXML + MIDI (music21)")
    title_slug = _slugify(score.metadata.title)
    piece_dir = OUTPUT_DIR / title_slug
    piece_dir.mkdir(parents=True, exist_ok=True)

    results: dict[Level, bool] = {}
    for level in LEVELS:
        adapted = adapted_scores.get(level)
        if adapted is None:
            results[level] = False
            continue

        try:
            exported = export_score(adapted, piece_dir, level)
            files = []
            if exported.get("xml"):
                files.append(f"{level}.xml")
            if exported.get("mid"):
                files.append(f"{level}.mid")
            logger.info(f"[{level.upper():>6}] SAVED — {', '.join(files)} → {piece_dir}")
            results[level] = True
        except Exception as exc:
            logger.error(f"[{level.upper():>6}] Convert FAILED: {exc}")
            results[level] = False

    return results


# ═══════════════════════════════════════════════════════════════════════════════
# CLI entry point
# ═══════════════════════════════════════════════════════════════════════════════

def main() -> None:
    """Parse arguments and run the pipeline."""
    if len(sys.argv) < 2:
        print("Usage: python main.py path/to/sheet_music.pdf")
        sys.exit(1)

    pdf_path = Path(sys.argv[1])

    if not pdf_path.exists():
        print(f"Error: file not found — {pdf_path}")
        sys.exit(1)

    if pdf_path.suffix.lower() != ".pdf":
        print("Error: only PDF files are supported (v1).")
        sys.exit(1)

    results = asyncio.run(run_pipeline(pdf_path))

    # ── Summary ──────────────────────────────────────────────────────────
    print()
    print("=" * 40)
    print("  PIANO COMPLEXITY ADAPTER — Summary")
    print("=" * 40)
    all_ok = True
    for level in LEVELS:
        status = "✅ OK" if results[level] else "❌ FAILED"
        if not results[level]:
            all_ok = False
        print(f"  {level.upper():>6}: {status}")
    print("=" * 40)
    print(f"  Output: {OUTPUT_DIR}")
    print("=" * 40)

    sys.exit(0 if all_ok else 1)


if __name__ == "__main__":
    main()
