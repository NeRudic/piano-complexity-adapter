"""
Piano Complexity Adapter — Agent 2: Analyst.

Takes the structured JSON Score from Agent 1, sends it to DeepSeek v4 flash
for pedagogical analysis, and produces an AdaptationStrategy with level-specific
instructions for Easy, Medium, and Hard.

Key design:
  - Prompt comes from config/prompts.py (never hardcoded here).
  - Uses OpenAI-compatible SDK for DeepSeek (swappable via config).
  - Output validated with Pydantic; retry on failure.
"""

from __future__ import annotations

import json
import logging
import re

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
from config.prompts import ANALYST_SYSTEM_PROMPT, ANALYST_USER_PROMPT_TEMPLATE
from models.schema import Score, AdaptationStrategy

# ─── Logging ─────────────────────────────────────────────────────────────────
logger = logging.getLogger("agent_analyst")
logger.setLevel(logging.DEBUG)

_log_file = LOGS_DIR / "agent_analyst.log"
_fh = logging.FileHandler(_log_file, encoding="utf-8")
_fh.setFormatter(logging.Formatter(
    "[%(asctime)s] [AGENT_ANALYST] %(levelname)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
))
logger.addHandler(_fh)


# ═══════════════════════════════════════════════════════════════════════════════
# JSON extraction (shared utility pattern — same as vision agent)
# ═══════════════════════════════════════════════════════════════════════════════

def _extract_json(text: str) -> str:
    """
    Extract the first valid JSON object from LLM output.

    Handles markdown fences and stray text.
    """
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
# Main entry point
# ═══════════════════════════════════════════════════════════════════════════════

def analyze_score(score: Score) -> AdaptationStrategy:
    """
    Analyze a Score and produce an AdaptationStrategy for all three levels.

    Args:
        score: Validated Score from Agent 1 (Vision).

    Returns:
        AdaptationStrategy with per-level instructions.

    Raises:
        RuntimeError: If all retries are exhausted.
    """
    logger.info("START")
    logger.info(f"Analyzing score: {score.metadata.title or '(untitled)'} — "
                f"{score.n_notes} notes, {len(score.tracks)} tracks")

    # Serialize score to compact JSON for the prompt
    score_json = json.dumps(
        score.model_dump(),
        ensure_ascii=False,
        indent=2,
    )

    client = OpenAI(
        api_key=DEEPSEEK_API_KEY,
        base_url=TEXT_BASE_URL,
    )

    user_prompt = ANALYST_USER_PROMPT_TEMPLATE.format(
        simplification_mode=SIMPLIFICATION_MODE,
        score_json=score_json,
    )

    messages = [
        {"role": "system", "content": ANALYST_SYSTEM_PROMPT},
        {"role": "user", "content": user_prompt},
    ]

    # Retry loop
    for attempt in range(1, MAX_RETRIES + 2):
        try:
            if attempt > 1:
                logger.warning(f"Retry {attempt - 1}/{MAX_RETRIES}")

            logger.info("Calling DeepSeek API for analysis...")
            response = client.chat.completions.create(
                model=TEXT_MODEL,
                messages=messages,
                max_tokens=TEXT_MAX_TOKENS,
                temperature=TEXT_TEMPERATURE,
            )

            raw_text = response.choices[0].message.content
            logger.info(f"Analyst responded: {len(raw_text)} chars")

            # Parse and validate
            json_text = _extract_json(raw_text)
            strategy = AdaptationStrategy.model_validate_json(json_text)

            n_changes = (
                len(strategy.easy.changes)
                + len(strategy.medium.changes)
                + len(strategy.hard.changes)
            )
            logger.info(
                f"SUCCESS — strategy generated for 3 levels, "
                f"{n_changes} total changes"
            )
            return strategy

        except Exception as exc:
            logger.error(f"Attempt {attempt} failed: {exc}")
            if attempt > MAX_RETRIES:
                raise RuntimeError(
                    f"Analyst failed after {MAX_RETRIES} retries. "
                    f"Last error: {exc}"
                ) from exc

    # Unreachable under normal flow
    raise RuntimeError("Analyst: unexpected exit from retry loop")
