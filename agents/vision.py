"""
Piano Complexity Adapter — Agent 1: Vision.

Reads a PDF of sheet music page by page, sends images to a Vision LLM
(Mistral by default), and assembles the structured JSON Score.

Key design decisions:
  - Pages are processed in batches of up to VISION_MAX_IMAGES_PER_REQUEST (8).
  - Batches are processed sequentially to preserve page order.
  - Results from all batches are merged: measures concatenated and re-numbered.
  - JSON is validated with Pydantic; on failure, the agent retries with
    the validation error included in the prompt (max MAX_RETRIES attempts).
"""

from __future__ import annotations

import base64
import io
import json
import logging
import re
from pathlib import Path
from typing import List

import fitz  # PyMuPDF — pure Python, no system deps
from mistralai.client import Mistral
from PIL.Image import Image
from PIL.Image import frombytes as pil_from_bytes

from config.settings import (
    MISTRAL_API_KEY,
    VISION_MODEL,
    VISION_MAX_IMAGES_PER_REQUEST,
    VISION_MAX_TOKENS,
    VISION_TEMPERATURE,
    MAX_RETRIES,
    LOGS_DIR,
)
from config.prompts import VISION_SYSTEM_PROMPT, VISION_USER_PROMPT_TEMPLATE
from models.schema import Score

# ─── Logging ─────────────────────────────────────────────────────────────────
logger = logging.getLogger("agent_vision")
logger.setLevel(logging.DEBUG)

_log_file = LOGS_DIR / "agent_vision.log"
_fh = logging.FileHandler(_log_file, encoding="utf-8")
_fh.setFormatter(logging.Formatter(
    "[%(asctime)s] [AGENT_VISION] %(levelname)s — %(message)s",
    datefmt="%Y-%m-%d %H:%M:%S",
))
logger.addHandler(_fh)


# ═══════════════════════════════════════════════════════════════════════════════
# PDF → Images
# ═══════════════════════════════════════════════════════════════════════════════

def pdf_to_images(pdf_path: Path, dpi: int = 200) -> List[Image]:
    """
    Convert a PDF file to a list of PIL Images, one per page.

    Uses PyMuPDF (fitz) — pure Python library, no poppler or other
    system dependencies needed.

    Args:
        pdf_path: Path to the PDF file.
        dpi: Resolution for rendering. 200 DPI is a good balance between
             OCR quality and API payload size.

    Returns:
        List of PIL Image objects, ordered by page number.
    """
    logger.info(f"Converting PDF to images: {pdf_path}")

    doc = fitz.open(str(pdf_path))
    zoom = dpi / 72.0  # PyMuPDF default is 72 DPI; zoom to reach target DPI
    matrix = fitz.Matrix(zoom, zoom)

    images: List[Image] = []
    for page_num in range(len(doc)):
        page = doc[page_num]
        pix = page.get_pixmap(matrix=matrix)
        # Convert PyMuPDF pixmap (RGB bytes) → PIL Image
        img = pil_from_bytes("RGB", (pix.width, pix.height), pix.samples)
        images.append(img)

    doc.close()
    logger.info(f"PDF converted: {len(images)} pages at {dpi} DPI")
    return images


# ═══════════════════════════════════════════════════════════════════════════════
# Image encoding
# ═══════════════════════════════════════════════════════════════════════════════

def _image_to_base64_data_uri(image: Image) -> str:
    """
    Encode a PIL Image as a base64 data URI for the Vision API.

    Uses PNG format for lossless quality.
    """
    buf = io.BytesIO()
    image.save(buf, format="PNG")
    encoded = base64.b64encode(buf.getvalue()).decode("utf-8")
    return f"data:image/png;base64,{encoded}"


# ═══════════════════════════════════════════════════════════════════════════════
# JSON extraction from LLM output
# ═══════════════════════════════════════════════════════════════════════════════

def _extract_json(text: str) -> str:
    """
    Extract the first valid JSON object from LLM output.

    Handles common LLM formatting artifacts:
      - Markdown fences: ```json ... ```
      - Leading/trailing text outside the JSON object.
      - Returns the raw JSON string (whitespace-trimmed).
    """
    text = text.strip()

    # Try to extract from ```json fences first
    fence_match = re.search(r"```(?:json)?\s*([\s\S]*?)```", text)
    if fence_match:
        return fence_match.group(1).strip()

    # Otherwise, find the first '{' and last '}'
    start = text.find("{")
    end = text.rfind("}")
    if start != -1 and end != -1 and end > start:
        return text[start:end + 1]

    return text  # return as-is, let Pydantic handle the error


# ═══════════════════════════════════════════════════════════════════════════════
# Batch processing
# ═══════════════════════════════════════════════════════════════════════════════

def _create_content_blocks(
    images: List[Image],
    page_offset: int,
    total_pages: int,
) -> List[dict]:
    """
    Build the user message content blocks for a batch of images.

    Args:
        images: PIL Images for this batch.
        page_offset: 0-based index of the first page in this batch.
        total_pages: Total number of pages in the PDF.

    Returns:
        List of content blocks for the Mistral API:
        [{"type": "text", "text": "..."}, {"type": "image_url", "image_url": "..."}, ...]
    """
    # Build the text prompt for this batch
    first_page_num = page_offset + 1
    last_page_num = page_offset + len(images)
    text = VISION_USER_PROMPT_TEMPLATE.format(
        page_num=f"{first_page_num}–{last_page_num}",
        total_pages=total_pages,
    )

    blocks: list[dict] = [{"type": "text", "text": text}]

    for i, img in enumerate(images):
        data_uri = _image_to_base64_data_uri(img)
        blocks.append({
            "type": "image_url",
            "image_url": {"url": data_uri},
        })

    return blocks


def _call_vision_api(
    client: Mistral,
    images: List[Image],
    page_offset: int,
    total_pages: int,
    retry_context: str = "",
) -> str:
    """
    Call the Vision LLM for a single batch of pages.

    Args:
        client: Mistral client instance.
        images: PIL Images for this batch (max VISION_MAX_IMAGES_PER_REQUEST).
        page_offset: 0-based index of the first page in this batch.
        total_pages: Total number of pages in the PDF.
        retry_context: Validation error from a previous attempt, if retrying.

    Returns:
        Raw text response from the LLM.
    """
    content_blocks = _create_content_blocks(images, page_offset, total_pages)

    messages = [
        {"role": "system", "content": VISION_SYSTEM_PROMPT},
        {"role": "user", "content": content_blocks},
    ]

    # Include validation error context on retry
    if retry_context:
        messages.append({
            "role": "user",
            "content": (
                "Your previous response failed JSON validation. "
                f"Please fix these errors and try again:\n{retry_context}"
            ),
        })

    logger.info(
        f"Calling Vision API: batch pages {page_offset + 1}–"
        f"{page_offset + len(images)} of {total_pages}"
    )
    response = client.chat.complete(
        model=VISION_MODEL,
        messages=messages,
        max_tokens=VISION_MAX_TOKENS,
        temperature=VISION_TEMPERATURE,
    )

    text = response.choices[0].message.content
    logger.info(f"Vision API responded: {len(text)} chars")
    return text


# ═══════════════════════════════════════════════════════════════════════════════
# Merging
# ═══════════════════════════════════════════════════════════════════════════════

def _merge_scores(scores: List[Score]) -> Score:
    """
    Merge multiple partial Scores (one per batch) into a single Score.

    Strategy:
      - Metadata is taken from the first Score.
      - Measures are concatenated across batches for each track.
      - Measure numbers are re-assigned sequentially.

    Args:
        scores: List of Score objects in page order.

    Returns:
        A single merged Score.
    """
    if len(scores) == 1:
        return scores[0]

    merged_meta = scores[0].metadata

    # Collect tracks: we expect the same hands in each score
    merged_tracks = []
    # Use tracks from first score as template
    for track_idx, first_track in enumerate(scores[0].tracks):
        hand = first_track.hand
        all_measures = []

        # Concatenate measures from each batch for this track
        for score in scores:
            if track_idx < len(score.tracks):
                all_measures.extend(score.tracks[track_idx].measures)

        # Re-number measures sequentially
        for i, measure in enumerate(all_measures, start=1):
            measure.number = i

        merged_tracks.append(first_track.model_copy(
            update={"measures": all_measures}
        ))

    return Score(metadata=merged_meta, tracks=merged_tracks)


# ═══════════════════════════════════════════════════════════════════════════════
# Main entry point
# ═══════════════════════════════════════════════════════════════════════════════

def transcribe_pdf(pdf_path: Path) -> Score:
    """
    Main entry point for Agent 1.

    Converts a PDF of sheet music into a validated Score JSON.

    Pipeline:
      1. PDF → images (one per page)
      2. Batch images (max 8 per API call)
      3. For each batch: call Vision LLM → validate JSON
      4. Merge batch results
      5. Validate final merged score

    Args:
        pdf_path: Path to the PDF file.

    Returns:
        Validated Score object.

    Raises:
        RuntimeError: If all retries are exhausted on any batch.
        FileNotFoundError: If the PDF doesn't exist.
    """
    if not pdf_path.exists():
        raise FileNotFoundError(f"PDF not found: {pdf_path}")

    logger.info(f"START — file: {pdf_path.name}")

    # Step 1: PDF → images
    images = pdf_to_images(pdf_path)
    total_pages = len(images)
    logger.info(f"{total_pages} pages to process")

    # Step 2: Initialize Mistral client
    client = Mistral(api_key=MISTRAL_API_KEY)

    # Step 3: Process in batches
    batch_size = VISION_MAX_IMAGES_PER_REQUEST
    batch_scores: List[Score] = []

    for batch_start in range(0, total_pages, batch_size):
        batch_images = images[batch_start:batch_start + batch_size]
        batch_num = batch_start // batch_size + 1
        total_batches = (total_pages + batch_size - 1) // batch_size

        logger.info(
            f"Processing batch {batch_num}/{total_batches} "
            f"(pages {batch_start + 1}–{batch_start + len(batch_images)})"
        )

        # Retry loop
        raw_text = ""
        for attempt in range(1, MAX_RETRIES + 2):  # +2 because first attempt + retries
            try:
                retry_ctx = ""
                if attempt > 1:
                    retry_ctx = raw_text  # pass previous error context
                    logger.warning(
                        f"Retry {attempt - 1}/{MAX_RETRIES} for batch {batch_num}"
                    )

                raw_text = _call_vision_api(
                    client, batch_images, batch_start, total_pages,
                    retry_context=retry_ctx,
                )
                json_text = _extract_json(raw_text)
                score = Score.model_validate_json(json_text)
                batch_scores.append(score)
                logger.info(
                    f"Batch {batch_num}/{total_batches} OK — "
                    f"{score.n_notes} notes extracted"
                )
                break  # success, exit retry loop

            except Exception as exc:
                logger.error(
                    f"Batch {batch_num} attempt {attempt} failed: {exc}"
                )
                if attempt > MAX_RETRIES:
                    raise RuntimeError(
                        f"Batch {batch_num}/{total_batches} failed after "
                        f"{MAX_RETRIES} retries. Last error: {exc}"
                    ) from exc

    # Step 4: Merge batch results
    final_score = _merge_scores(batch_scores)

    # Step 5: Final validation
    # Re-validate the merged score (measure numbers, total structure)
    final_score = Score.model_validate(final_score.model_dump())
    logger.info(
        f"SUCCESS — {total_pages} pages processed, "
        f"{final_score.n_notes} total notes extracted"
    )
    logger.info("JSON validated (Pydantic OK)")

    return final_score
