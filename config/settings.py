"""
Piano Complexity Adapter — Central Configuration.

All tunable settings live here. Nothing is hardcoded in agents.
To override: set environment variables, or edit this file directly.
"""

import os
from pathlib import Path

# ─── Project Paths ───────────────────────────────────────────────────────────
PROJECT_ROOT = Path(__file__).parent.parent.resolve()
LOGS_DIR = PROJECT_ROOT / "logs"
OUTPUT_DIR = PROJECT_ROOT / "output"

# ─── API Keys ────────────────────────────────────────────────────────────────
MISTRAL_API_KEY = os.getenv("MISTRAL_API_KEY", "")
DEEPSEEK_API_KEY = os.getenv("DEEPSEEK_API_KEY", "")

# ─── Vision Provider (Agent 1) ───────────────────────────────────────────────
# Model and provider are swappable — change here, not in agent code.
VISION_PROVIDER = "mistral"           # "mistral" | "openai" | etc.
VISION_MODEL = "mistral-large"        # model name for the chosen provider
VISION_MAX_IMAGES_PER_REQUEST = 8     # Mistral limit: 8 images per call
VISION_MAX_TOKENS = 4096
VISION_TEMPERATURE = 0.0              # deterministic output for transcription

# ─── Text LLM Provider (Agents 2/3/4/5) ──────────────────────────────────────
# Uses OpenAI-compatible API endpoint — DeepSeek and most other providers
# expose compatible endpoints.
TEXT_PROVIDER = "deepseek"
TEXT_MODEL = "deepseek-v4-flash"
TEXT_BASE_URL = os.getenv("DEEPSEEK_BASE_URL", "https://api.deepseek.com/v1")
TEXT_MAX_TOKENS = 8192
TEXT_TEMPERATURE = 0.2                # low temp for structured output

# ─── Simplification Mode ─────────────────────────────────────────────────────
# "preserve" — keep dynamics & articulations close to original
# "simplify" — flatten expressive markings alongside notes
SIMPLIFICATION_MODE: str = os.getenv("SIMPLIFICATION_MODE", "simplify")
# Options: "preserve" | "simplify"

# ─── Retry & Error Handling ──────────────────────────────────────────────────
MAX_RETRIES = 2                       # retry attempts per agent on invalid JSON
RETRY_DELAY_SECONDS = 1.0             # delay between retries

# ─── Output ──────────────────────────────────────────────────────────────────
MUSICXML_FORMAT = True                 # export .xml
MIDI_FORMAT = True                     # export .mid

# Ensure output directories exist
LOGS_DIR.mkdir(parents=True, exist_ok=True)
OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
