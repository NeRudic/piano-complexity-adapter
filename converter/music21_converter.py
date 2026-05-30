"""
Piano Complexity Adapter — music21 Converter.

Converts the internal JSON Score model into music21 Score objects
and exports them as MusicXML (.xml) and MIDI (.mid) files.

All output configuration (which formats to export) comes from config/settings.py.
"""

from __future__ import annotations

from pathlib import Path
from typing import Optional

import music21 as m21

from config.settings import MUSICXML_FORMAT, MIDI_FORMAT
from models.schema import Score, Track, Measure, Note, Hand


# ─── Duration mapping ────────────────────────────────────────────────────────
# Maps our Duration enum values → music21 duration type + dots
_DURATION_MAP: dict[str, dict[str, float | int]] = {
    "whole":           {"type": "whole",       "dots": 0},
    "half":            {"type": "half",        "dots": 0},
    "quarter":         {"type": "quarter",     "dots": 0},
    "eighth":          {"type": "eighth",      "dots": 0},
    "sixteenth":       {"type": "16th",        "dots": 0},
    "thirty_second":   {"type": "32nd",        "dots": 0},
    "dotted_whole":    {"type": "whole",       "dots": 1},
    "dotted_half":     {"type": "half",        "dots": 1},
    "dotted_quarter":  {"type": "quarter",     "dots": 1},
    "dotted_eighth":   {"type": "eighth",      "dots": 1},
}


# ─── Dynamics → velocity hint ────────────────────────────────────────────────
_DYNAMIC_VELOCITY: dict[str, int] = {
    "ppp": 20, "pp": 35, "p": 50, "mp": 65, "mf": 80, "f": 95, "ff": 110, "fff": 127,
}


# ─── Articulation mapping ────────────────────────────────────────────────────
def _apply_articulation(m21_note: m21.note.Note, articulation: str) -> None:
    """
    Apply articulation marking to a music21 Note object.

    Uses Standard music21 articulations + expressions for fermata.
    """
    # Ferata lives in music21.expressions, not articulations
    if articulation == "fermata":
        m21_note.expressions.append(m21.expressions.Fermata())
        return

    # Map our articulation names to music21 articulation classes
    art_map: dict[str, type] = {
        "staccato": m21.articulations.Staccato,
        "tenuto":   m21.articulations.Tenuto,
        "accent":   m21.articulations.Accent,
        "marcato":  m21.articulations.StrongAccent,  # marcato ≈ strong accent
    }
    # legato is the default — no explicit articulation needed
    if articulation == "legato":
        return
    art_cls = art_map.get(articulation)
    if art_cls:
        m21_note.articulations.append(art_cls())


# ─── Key Signature Helper ────────────────────────────────────────────────────

def _make_key_signature(key_str: str) -> m21.key.KeySignature:
    """
    Parse a key signature string like "C major", "E-flat major", "F# minor"
    and return a music21 KeySignature object.

    Uses music21's key.Key which expects tonic like 'E-' (not 'Eb' or 'E-flat').
    """
    import re

    key_str = key_str.strip()

    # Normalize: "E-flat" → "Eb", "E flat" → "Eb"
    normalized = key_str.replace("-flat", "b").replace(" flat", "b")
    normalized = normalized.replace("-sharp", "#").replace(" sharp", "#")
    # Capitalize: "eb major" → "Eb major"
    normalized = normalized[0].upper() + normalized[1:]

    # Match tonic + mode: "Eb major", "F# minor", "C major"
    match = re.match(r"^([A-G][#b]?)\s+(major|minor)$", normalized)
    if match:
        tonic = match.group(1)
        mode = match.group(2)
        # music21 uses '-' for flats
        tonic_m21 = tonic.replace("b", "-")
        try:
            m21_key = m21.key.Key(tonic_m21, mode)
            return m21.key.KeySignature(m21_key.sharps)
        except Exception:
            pass  # fall through to default

    # Fallback: try just the tonic string
    try:
        tonic_simple = normalized.split()[0].replace("b", "-")
        m21_key = m21.key.Key(tonic_simple)
        return m21.key.KeySignature(m21_key.sharps)
    except Exception:
        pass

    # Ultimate fallback: C major (0 sharps)
    return m21.key.KeySignature(0)


# ═══════════════════════════════════════════════════════════════════════════════
# Core conversion
# ═══════════════════════════════════════════════════════════════════════════════

def _note_to_m21(note: Note) -> m21.note.GeneralNote:
    """
    Convert a single Note from our internal model to a music21 object.

    Returns music21.note.Note or music21.note.Rest.
    """
    if note.is_rest:
        m21_rest = m21.note.Rest()
        m21_rest.duration = _make_duration(note.duration.value)
        return m21_rest

    # Create the note
    m21_note = m21.note.Note()
    m21_note.pitch = m21.pitch.Pitch(
        step=note.pitch.step.value,
        octave=note.pitch.octave,
    )
    m21_note.duration = _make_duration(note.duration.value)

    # Volume (use note velocity, fall back to dynamic-based velocity)
    vel = note.velocity if note.velocity != 80 else _DYNAMIC_VELOCITY.get(
        note.dynamic.value, 80
    )
    m21_note.volume.velocity = vel

    # Dynamic marking
    m21_note.expressions.append(
        m21.dynamics.Dynamic(note.dynamic.value)
    )

    # Articulation
    _apply_articulation(m21_note, note.articulation.value)

    # Fingering (optional — only present after adaptation)
    if note.fingering is not None:
        m21_note.articulations.append(
            m21.articulations.Fingering(note.fingering)
        )

    return m21_note


def _make_duration(dur_str: str) -> m21.duration.Duration:
    """
    Convert a duration string to a music21 Duration object.
    Handles straightforward and dotted durations.
    """
    dspec = _DURATION_MAP.get(dur_str)
    if dspec is None:
        # Fallback: try parsing as music21 duration string
        return m21.duration.Duration(dur_str)

    dur = m21.duration.Duration()
    dur.type = dspec["type"]
    dur.dots = int(dspec["dots"])
    return dur


def _measure_to_m21(measure: Measure) -> m21.stream.Measure:
    """Convert a Measure to a music21 Measure with all its notes."""
    m21_measure = m21.stream.Measure(number=measure.number)
    for note in measure.notes:
        m21_measure.append(_note_to_m21(note))
    return m21_measure


def _track_to_part(track: Track) -> m21.stream.Part:
    """
    Convert a Track to a music21 Part with appropriate clef.

    Right hand → treble clef, Left hand → bass clef.
    """
    part = m21.stream.Part()
    # Set clef based on hand
    clef = m21.clef.TrebleClef() if track.hand == Hand.right else m21.clef.BassClef()
    part.append(clef)

    for measure in track.measures:
        part.append(_measure_to_m21(measure))
    return part


def json_to_score(score: Score) -> m21.stream.Score:
    """
    Convert our internal Score model to a music21 Score.

    The returned Score is ready for export to MusicXML or MIDI.
    """
    m21_score = m21.stream.Score()

    # Metadata
    meta = score.metadata
    m21_score.metadata = m21.metadata.Metadata()
    if meta.title:
        m21_score.metadata.title = meta.title
    if meta.composer:
        m21_score.metadata.composer = meta.composer

    # Tempo marking at the beginning
    tempo_mm = m21.tempo.MetronomeMark(number=meta.tempo)
    m21_score.append(tempo_mm)

    # Time and key signature (applied to first part)
    ts = m21.meter.TimeSignature(meta.time_signature)
    ks = _make_key_signature(meta.key_signature)

    # Convert each track → Part
    for track in score.tracks:
        part = _track_to_part(track)
        # Insert time & key into first measure of each part
        if part.getElementsByClass(m21.stream.Measure):
            first_measure = part.getElementsByClass(m21.stream.Measure)[0]
            first_measure.insert(0, ks)
            first_measure.insert(0, ts)
            # Also put tempo in first measure's first voice
            first_measure.insert(0, tempo_mm)
        m21_score.insert(0, part)

    return m21_score


# ═══════════════════════════════════════════════════════════════════════════════
# Export helpers
# ═══════════════════════════════════════════════════════════════════════════════

def export_score(
    score: Score,
    output_dir: Path,
    level: str,
) -> dict[str, Optional[Path]]:
    """
    Convert a Score to music21 and export as configured formats.

    Args:
        score: Our internal Score model.
        output_dir: Directory to save output files.
        level: Level name for filename (easy/medium/hard).

    Returns:
        Dict with paths to generated files: {"xml": Path, "mid": Path}.
        Values are None for disabled formats.
    """
    output_dir.mkdir(parents=True, exist_ok=True)
    m21_score = json_to_score(score)

    result: dict[str, Optional[Path]] = {"xml": None, "mid": None}

    if MUSICXML_FORMAT:
        xml_path = output_dir / f"{level}.xml"
        m21_score.write("musicxml", fp=str(xml_path))
        result["xml"] = xml_path

    if MIDI_FORMAT:
        mid_path = output_dir / f"{level}.mid"
        m21_score.write("midi", fp=str(mid_path))
        result["mid"] = mid_path

    return result
