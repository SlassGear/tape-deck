"""True 5-Channel NES 2A03 Hardware Waveform Synthesizer from ABC Notation.

Zero acoustic samples, zero modern kick drums, zero neural vocoder artifacts:
- Channel 1 (Pulse 1): 50% / 25% duty cycle pulse wave lead + authentic 4-bit stepped envelope & vibrato
- Channel 2 (Pulse 2): 25% / 12.5% duty cycle pulse wave harmony & 16th-note NES chord arpeggiator
- Channel 3 (Triangle): True 4-bit 16-step quantized NES 2A03 triangle bassline (98-196 Hz, zero sub-kick boom)
- Channel 4 (LFSR Noise): Authentic 15-bit NES Linear Feedback Shift Register white/metallic noise percussion
- Channel 5 (1-bit DMC/DPCM): Delta-modulated chip kick (360->92 Hz), snare & bar-4/8 tom fills
- Output stage: Strict Mono (side/mid = 0.000) + NES motherboard analog RC output filter (60 Hz HP + 13.5 kHz LP)

NumPy is imported lazily inside rendering helpers so importing this module and
calling ``parse_abc_score`` work cleanly in minimal Python environments.
"""

from __future__ import annotations

import math
import re
import shutil
import subprocess
import tempfile
import wave
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from .client import AceMusicError, windows_no_window_kwargs

NES_SAMPLE_RATE = 44100
SR = NES_SAMPLE_RATE

NES_DRUM_MODES: tuple[str, ...] = ("full_5ch_dpcm", "lfsr_only", "none")
SUPPORTED_NES_FORMATS: tuple[str, ...] = ("wav", "mp3", "flac", "ogg")

# Authentic NES 2A03 32-step 4-bit quantized triangle values (0..15)
_NES_TRIANGLE_STEPS: tuple[int, ...] = (
    15, 14, 13, 12, 11, 10, 9, 8, 7, 6, 5, 4, 3, 2, 1, 0,
    0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11, 12, 13, 14, 15,
)

_BASE_PC: dict[str, int] = {"C": 0, "D": 2, "E": 4, "F": 5, "G": 7, "A": 9, "B": 11}

# Major-key fifths offsets (circle of fifths from C major = 0)
_TONIC_FIFTHS: dict[str, int] = {
    "Cb": -7, "Gb": -6, "Db": -5, "Ab": -4, "Eb": -3, "Bb": -2, "F": -1,
    "C": 0,
    "G": 1, "D": 2, "A": 3, "E": 4, "B": 5, "F#": 6, "C#": 7,
    "G#": 8, "D#": 9, "A#": 10,
}

# Modal offset in fifths relative to Ionian (major)
_MODE_FIFTHS_OFFSET: dict[str, int] = {
    "": 0,
    "maj": 0,
    "major": 0,
    "ion": 0,
    "ionian": 0,
    "lyd": 1,
    "lydian": 1,
    "mix": -1,
    "mixolydian": -1,
    "dor": -2,
    "dorian": -2,
    "m": -3,
    "min": -3,
    "minor": -3,
    "aeo": -3,
    "aeolian": -3,
    "phr": -4,
    "phryg": -4,
    "phrygian": -4,
    "loc": -5,
    "locr": -5,
    "locrian": -5,
}

_SHARP_ORDER: tuple[str, ...] = ("F", "C", "G", "D", "A", "E", "B")
_FLAT_ORDER: tuple[str, ...] = ("B", "E", "A", "D", "G", "C", "F")

_KEY_PARSE_RE = re.compile(
    r"^([A-Ga-g])([#b♯♭]?)\s*(major|maj|ionian|ion|lydian|lyd|mixolydian|mix|"
    r"dorian|dor|minor|min|aeolian|aeo|phrygian|phryg|phr|locrian|locr|loc|m)?$",
    re.IGNORECASE,
)


@dataclass
class NoteEvent:
    """Single melody note or rest event in beat coordinates."""

    start_beats: float
    dur_beats: float
    midi: int | None  # None = rest
    tied_from_prev: bool = False


@dataclass
class ChordEvent:
    """Timed chord symbol parsed from ABC quote annotations."""

    start_beats: float
    dur_beats: float
    symbol: str
    root_pc: int
    intervals: tuple[int, ...]


def _require_numpy() -> Any:
    """Import numpy lazily so module import works without scientific deps."""
    try:
        import numpy as np  # type: ignore[import-not-found]
    except ImportError as exc:
        raise AceMusicError(
            "numpy is required for NES 2A03 hardware waveform synthesis. "
            "The desktop app contains it, so reinstall the app if you see this there; in a checkout, install numpy."
        ) from exc
    return np


def _resolve_key_signature(raw_key: str) -> tuple[str, dict[str, int], str]:
    """Resolve an ABC ``K:`` value to (canonical_key, accidental_map, mode_group).

    Supports all major, natural minor, and modal key signatures (e.g. ``C``, ``Am``,
    ``Dm``, ``Em``, ``F#m``, ``Bb``, ``Ddor``, ``Ephryg``, ``G mixolydian``, ``Flyd``).
    """
    cleaned = raw_key.strip()
    if not cleaned or cleaned.lower() == "none":
        return "C", {}, "major"

    # Strip trailing ABC clef/transpose directives like "K:Dm clef=treble"
    parts = cleaned.split()
    candidate = parts[0]
    if len(parts) >= 2 and parts[1].lower() in _MODE_FIFTHS_OFFSET:
        candidate = f"{parts[0]} {parts[1]}"

    m = _KEY_PARSE_RE.match(candidate)
    if not m:
        return candidate, {}, "major"

    tonic_letter = m.group(1).upper()
    raw_acc = m.group(2).replace("♯", "#").replace("♭", "b")
    tonic = f"{tonic_letter}{raw_acc}"
    mode_raw = (m.group(3) or "").lower()

    base_fifths = _TONIC_FIFTHS.get(tonic)
    if base_fifths is None:
        return candidate, {}, "major"

    mode_offset = _MODE_FIFTHS_OFFSET.get(mode_raw, 0)
    fifths = base_fifths + mode_offset
    # Wrap extreme enharmonic keys (e.g. G#m/A#m or Db phrygian) into [-7, +7]
    while fifths > 7:
        fifths -= 12
    while fifths < -7:
        fifths += 12

    acc_map: dict[str, int] = {}
    if fifths > 0:
        for letter in _SHARP_ORDER[:fifths]:
            acc_map[letter] = 1
    elif fifths < 0:
        for letter in _FLAT_ORDER[:-fifths]:
            acc_map[letter] = -1

    if mode_raw in ("", "maj", "major", "ion", "ionian"):
        canonical = tonic
        mode_group = "major"
    elif mode_raw in ("m", "min", "minor", "aeo", "aeolian"):
        canonical = f"{tonic}m"
        mode_group = "minor"
    elif mode_raw in ("dor", "dorian"):
        canonical = f"{tonic}dor"
        mode_group = "dorian"
    elif mode_raw in ("phr", "phryg", "phrygian"):
        canonical = f"{tonic}phryg"
        mode_group = "phrygian"
    elif mode_raw in ("lyd", "lydian"):
        canonical = f"{tonic}lyd"
        mode_group = "lydian"
    elif mode_raw in ("mix", "mixolydian"):
        canonical = f"{tonic}mix"
        mode_group = "mixolydian"
    elif mode_raw in ("loc", "locr", "locrian"):
        canonical = f"{tonic}loc"
        mode_group = "locrian"
    else:
        canonical = candidate
        mode_group = "major"

    return canonical, acc_map, mode_group


def _parse_chord_symbol(sym: str) -> tuple[int, tuple[int, ...]]:
    """Parse a chord symbol like 'Dm', 'Em7', 'Bb', 'F#dim', 'C/G' into (root_pc, intervals)."""
    s = sym.strip().split("/", 1)[0].strip()
    s = s.replace("♯", "#").replace("♭", "b")
    m = re.match(r"^([A-Ga-g])([#b]?)(.*)$", s)
    if not m:
        return 2, (0, 3, 7)  # Dm fallback
    letter = m.group(1).upper()
    acc = 1 if m.group(2) == "#" else (-1 if m.group(2) == "b" else 0)
    qual = m.group(3).lower()
    root_pc = (_BASE_PC[letter] + acc) % 12

    if qual.startswith("dim"):
        ivs: tuple[int, ...] = (0, 3, 6)
    elif qual.startswith("aug") or qual.startswith("+"):
        ivs = (0, 4, 8)
    elif qual.startswith("sus4"):
        ivs = (0, 5, 7)
    elif qual.startswith("sus2"):
        ivs = (0, 2, 7)
    elif qual.startswith(("m7", "min7", "minor7")) and not qual.startswith("maj"):
        ivs = (0, 3, 7, 10)
    elif (qual.startswith("m") or qual.startswith("min") or qual.startswith("dor") or qual.startswith("phr") or qual.startswith("loc")) and not qual.startswith("maj") and not qual.startswith("mix"):
        ivs = (0, 3, 7)
    elif "7" in qual and "maj" not in qual:
        ivs = (0, 4, 7, 10)
    else:
        ivs = (0, 4, 7)
    return root_pc, ivs


def _parse_frac(s: str, default: float = 1.0) -> float:
    """Parse an ABC duration multiplier like '2', '/2', '3/2', '/'."""
    if not s:
        return default
    if "/" in s:
        parts = s.split("/", 1)
        num = float(parts[0]) if parts[0] else 1.0
        den = float(parts[1]) if parts[1] else 2.0
        return num / max(den, 1e-6)
    return float(s)


def _parse_single_note_midi(
    acc_str: str,
    letter: str,
    oct_str: str,
    key_sig: dict[str, int],
    bar_acc: dict[tuple[str, int], int],
) -> int:
    is_lower = letter.islower()
    base_oct = 5 if is_lower else 4
    base_oct += oct_str.count("'") - oct_str.count(",")
    upper = letter.upper()
    if acc_str:
        if acc_str == "=":
            acc = 0
        elif acc_str.startswith("^"):
            acc = len(acc_str)
        else:
            acc = -len(acc_str)
        bar_acc[(upper, base_oct)] = acc
    else:
        acc = bar_acc.get((upper, base_oct), key_sig.get(upper, 0))
    return 12 * (base_oct + 1) + _BASE_PC[upper] + acc


_CHORD_NOTE_RE = re.compile(r"(\^{1,2}|_{1,2}|=)?([A-Ga-g])([,']*)")
_TOKEN_RE = re.compile(
    r'("[^"]+")'                                                      # 1: chord symbol
    r"|(\|\:?|\:\||\|\])"                                             # 2: barline
    r"|\[([^\[\]]+)\](\d*(?:/\d*)?)(-?)"                              # 3..5: bracketed chord [CEG]2
    r"|(\^{1,2}|_{1,2}|=)?([A-Ga-g])([,']*)(\d*(?:/\d*)?)(-?)"        # 6..10: single note
    r"|([zx])(\d*(?:/\d*)?)"                                          # 11..12: unit rest
    r"|(Z)(\d*)"                                                      # 13..14: multi-bar rest
)


def parse_abc_score(abc_text: str) -> dict[str, Any]:
    """Parse a single- or multi-voice ABC score into timed melody notes and chord timeline.

    Supports all major, minor, and modal key signatures (``Dm``, ``Em``, ``Ddor``,
    ``Ephryg``, ``Am``, ``C``, etc.), multi-voice ``V: Ins`` / ``V: Vocal`` streams,
    quoted chord symbols (``"Dm"``), ties (``-``), accidentals (``^``/``=``/``_``),
    octave modifiers (``,``/``'``), bracketed chords (``[DFa]``), and rests (``z``/``Z``).
    """
    bpm = 140.0
    unit_beats = 0.25  # L:1/16 -> 0.25 quarter-note beats
    beats_per_bar = 4.0
    key_name = "Dm"
    key_sig: dict[str, int] = {"B": -1}
    mode_group = "minor"

    voice_lines: dict[str, list[str]] = {}
    voice_order: list[str] = []
    cur_voice = "Ins"

    for raw_line in abc_text.splitlines():
        line = raw_line.split("%", 1)[0].strip()
        if not line:
            continue
        if line.startswith("Q:"):
            m = re.search(r"(\d+)\s*/\s*(\d+)\s*=\s*(\d+(?:\.\d+)?)", line)
            if m:
                beat_frac = float(m.group(1)) / max(float(m.group(2)), 1e-6)
                bpm = float(m.group(3)) * (beat_frac * 4.0)
            else:
                m_simple = re.search(r"Q:\s*(?:[^=]*=\s*)?(\d+(?:\.\d+)?)", line)
                if m_simple:
                    bpm = float(m_simple.group(1))
        elif line.startswith("L:"):
            m = re.search(r"L:\s*(\d+)\s*/\s*(\d+)", line)
            if m:
                unit_beats = (float(m.group(1)) / max(float(m.group(2)), 1e-6)) * 4.0
        elif line.startswith("M:"):
            if re.match(r"^M:\s*C\|", line):
                beats_per_bar = 4.0
            elif re.match(r"^M:\s*C\b", line):
                beats_per_bar = 4.0
            else:
                m = re.search(r"M:\s*(\d+)\s*/\s*(\d+)", line)
                if m:
                    beats_per_bar = (float(m.group(1)) / max(float(m.group(2)), 1e-6)) * 4.0
        elif line.startswith("K:"):
            key_name, key_sig, mode_group = _resolve_key_signature(line[2:].strip())
        elif line.startswith("V:"):
            rest = line[2:].strip()
            if rest:
                v_id = rest.split()[0]
                cur_voice = v_id
                if v_id not in voice_lines:
                    voice_lines[v_id] = []
                    voice_order.append(v_id)
        elif re.match(r"^[A-Za-z]:", line):
            continue
        else:
            if cur_voice not in voice_lines:
                voice_lines[cur_voice] = []
                voice_order.append(cur_voice)
            voice_lines[cur_voice].append(line)

    def parse_voice_stream(lines: list[str]) -> tuple[list[NoteEvent], list[ChordEvent]]:
        notes: list[NoteEvent] = []
        chords: list[ChordEvent] = []
        t = 0.0
        bar_acc: dict[tuple[str, int], int] = {}
        pending_tie = False

        for line in lines:
            for m in _TOKEN_RE.finditer(line):
                if m.group(1):
                    sym = m.group(1).strip('"').strip()
                    if sym:
                        rpc, ivs = _parse_chord_symbol(sym)
                        chords.append(ChordEvent(t, beats_per_bar, sym, rpc, ivs))
                elif m.group(2):
                    bar_acc.clear()
                elif m.group(3):
                    # Bracketed chord e.g. [DFa]2 -> pick highest pitch as lead
                    inner, dur_str, tie_str = m.group(3), m.group(4) or "", m.group(5) or ""
                    pitches = [
                        _parse_single_note_midi(
                            nm.group(1) or "", nm.group(2), nm.group(3) or "", key_sig, bar_acc
                        )
                        for nm in _CHORD_NOTE_RE.finditer(inner)
                    ]
                    if pitches:
                        dur = _parse_frac(dur_str, 1.0) * unit_beats
                        midi = max(pitches)
                        if pending_tie and notes and notes[-1].midi == midi:
                            notes[-1].dur_beats += dur
                        else:
                            notes.append(NoteEvent(t, dur, midi, tied_from_prev=pending_tie))
                        t += dur
                        pending_tie = bool(tie_str)
                elif m.group(7):
                    acc_str = m.group(6) or ""
                    letter = m.group(7)
                    oct_str = m.group(8) or ""
                    dur_str = m.group(9) or ""
                    tie_str = m.group(10) or ""
                    dur = _parse_frac(dur_str, 1.0) * unit_beats
                    midi = _parse_single_note_midi(acc_str, letter, oct_str, key_sig, bar_acc)
                    if pending_tie and notes and notes[-1].midi == midi:
                        notes[-1].dur_beats += dur
                    else:
                        notes.append(NoteEvent(t, dur, midi, tied_from_prev=pending_tie))
                    t += dur
                    pending_tie = bool(tie_str)
                elif m.group(11):
                    dur = _parse_frac(m.group(12) or "", 1.0) * unit_beats
                    notes.append(NoteEvent(t, dur, None))
                    t += dur
                    pending_tie = False
                elif m.group(13):
                    bars = int(m.group(14)) if m.group(14) else 1
                    dur = bars * beats_per_bar
                    notes.append(NoteEvent(t, dur, None))
                    t += dur
                    pending_tie = False
        return notes, chords

    parsed_voices: dict[str, tuple[list[NoteEvent], list[ChordEvent]]] = {
        vid: parse_voice_stream(lines) for vid, lines in voice_lines.items()
    }

    # Prefer melody from Ins if it has pitched notes, else Vocal, else first pitched voice
    melody: list[NoteEvent] = []
    preferred_order = ["Ins", "Vocal"] + [v for v in voice_order if v not in ("Ins", "Vocal")]
    for vid in preferred_order:
        v_notes = parsed_voices.get(vid, ([], []))[0]
        if any(n.midi is not None for n in v_notes):
            melody = v_notes
            break

    # Merge chords across voices and deduplicate simultaneous timestamps
    all_chords: list[ChordEvent] = []
    for vid in preferred_order:
        all_chords.extend(parsed_voices.get(vid, ([], []))[1])
    all_chords.sort(key=lambda c: c.start_beats)

    chords: list[ChordEvent] = []
    for c in all_chords:
        if chords and abs(c.start_beats - chords[-1].start_beats) < 1e-4:
            continue
        chords.append(c)

    # Trim trailing empty multi-bar rest and snap total duration up to whole bar boundary
    active_end = max((n.start_beats + n.dur_beats for n in melody if n.midi is not None), default=32.0)
    total_beats = max(beats_per_bar, math.ceil(active_end / beats_per_bar) * beats_per_bar)
    for i, c in enumerate(chords):
        nxt = chords[i + 1].start_beats if i + 1 < len(chords) else total_beats
        c.dur_beats = max(0.25, nxt - c.start_beats)

    return {
        "bpm": bpm,
        "key": key_name,
        "mode_group": mode_group,
        "beats_per_bar": beats_per_bar,
        "total_beats": total_beats,
        "melody": [n for n in melody if n.start_beats < total_beats],
        "chords": [c for c in chords if c.start_beats < total_beats],
    }


def _infer_style_hint(parsed: dict[str, Any], style_hint: str) -> str:
    """Auto-detect NES arrangement style ('boss' vs 'stage1') when style_hint == 'auto'."""
    hint = str(style_hint or "auto").strip().lower()
    if hint != "auto":
        return hint

    key = str(parsed.get("key") or "")
    key_lower = key.lower()
    mode_group = str(parsed.get("mode_group") or "")
    bpm = float(parsed.get("bpm") or 140.0)

    if mode_group in ("phrygian", "locrian") or "phryg" in key_lower or "locr" in key_lower:
        return "boss"
    if key_lower in ("em", "fm"):
        return "boss"
    if mode_group == "minor" and bpm >= 162.0:
        return "boss"
    if mode_group == "minor" and key_lower in ("c#m", "f#m", "g#m", "cm", "gm", "bbm") and bpm >= 150.0:
        return "boss"
    return "stage1"


def _midi_to_hz(midi: float) -> float:
    return 440.0 * (2.0 ** ((midi - 69.0) / 12.0))


def _get_triangle_lut(np: Any) -> Any:
    return np.array(_NES_TRIANGLE_STEPS, dtype=np.float32) / 7.5 - 1.0


def _quantize_4bit_env(np: Any, env: Any) -> Any:
    """Quantize amplitude envelope to authentic NES 4-bit (16-level) DAC steps."""
    return np.round(np.clip(env, 0.0, 1.0) * 15.0) / 15.0


def _synth_pulse_note(
    np: Any,
    freq: float,
    n_samples: int,
    duty: float = 0.5,
    sr: int = NES_SAMPLE_RATE,
    vibrato: bool = False,
    staccato: bool = False,
) -> Any:
    if n_samples <= 0 or freq <= 20.0:
        return np.zeros(max(0, n_samples), dtype=np.float32)
    t = np.arange(n_samples, dtype=np.float64) / sr
    if vibrato and n_samples > int(sr * 0.22):
        vib_delay = np.clip((t - 0.12) / 0.10, 0.0, 1.0)
        freq_t = freq * (2.0 ** ((0.18 * vib_delay * np.sin(2.0 * math.pi * 6.2 * t)) / 12.0))
        phase = np.cumsum(freq_t / sr) % 1.0
    else:
        phase = (freq * t) % 1.0

    wave_raw = np.where(phase < duty, 1.0, -1.0).astype(np.float32)
    if staccato:
        env = np.exp(-t * 14.0)
    else:
        env = 0.55 + 0.45 * np.exp(-t * 5.2)

    rel = min(int(sr * 0.004), n_samples // 4)
    if rel > 1:
        env[-rel:] *= np.linspace(1.0, 0.0, rel)
    env = _quantize_4bit_env(np, env).astype(np.float32)
    return wave_raw * env


def _synth_nes_triangle_note(
    np: Any,
    tri_lut: Any,
    freq: float,
    n_samples: int,
    sr: int = NES_SAMPLE_RATE,
    gate: float = 0.94,
) -> Any:
    """True 4-bit 16-level quantized NES 2A03 triangle wave (fat fundamental + 3rd harmonic, zero sub-boom)."""
    if n_samples <= 0 or freq <= 25.0:
        return np.zeros(max(0, n_samples), dtype=np.float32)
    t = np.arange(n_samples, dtype=np.float64) / sr
    phase_idx = ((freq * t * 32.0).astype(np.int64)) & 31
    out = tri_lut[phase_idx].copy()
    gate_end = max(1, int(n_samples * gate))
    if gate_end < n_samples:
        fade = min(36, n_samples - gate_end)
        out[gate_end : gate_end + fade] *= np.linspace(1.0, 0.0, fade, dtype=np.float32)
        out[gate_end + fade :] = 0.0
    return out


def _synth_nes_lfsr_noise(
    np: Any,
    n_samples: int,
    period_divider: int = 8,
    short_mode: bool = False,
    decay_rate: float = 28.0,
    sr: int = NES_SAMPLE_RATE,
    seed: int = 1,
) -> Any:
    """Authentic NES 2A03 15-bit LFSR pseudo-random noise channel (zero modern drum samples)."""
    if n_samples <= 0:
        return np.zeros(0, dtype=np.float32)
    step_samples = max(1, int(period_divider))
    n_steps = (n_samples + step_samples - 1) // step_samples
    reg = seed & 0x7FFF
    if reg == 0:
        reg = 1
    tap = 6 if short_mode else 1
    seq = np.empty(n_steps, dtype=np.float32)
    for i in range(n_steps):
        bit = (reg ^ (reg >> tap)) & 1
        reg = (reg >> 1) | (bit << 14)
        seq[i] = 1.0 if (reg & 1) else -1.0
    noise = np.repeat(seq, step_samples)[:n_samples]
    t = np.arange(n_samples, dtype=np.float64) / sr
    env = _quantize_4bit_env(np, np.exp(-t * decay_rate)).astype(np.float32)
    return noise * env


def _one_pole_hp(np: Any, x: Any, cutoff_hz: float, sr: int = NES_SAMPLE_RATE) -> Any:
    n = len(x)
    spec = np.fft.rfft(x.astype(np.float64))
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    h = (1j * freqs) / (cutoff_hz + 1j * freqs)
    return np.fft.irfft(spec * h, n=n).astype(np.float32)


def _one_pole_lp(np: Any, x: Any, cutoff_hz: float, sr: int = NES_SAMPLE_RATE) -> Any:
    n = len(x)
    spec = np.fft.rfft(x.astype(np.float64))
    freqs = np.fft.rfftfreq(n, 1.0 / sr)
    h = cutoff_hz / (cutoff_hz + 1j * freqs)
    return np.fft.irfft(spec * h, n=n).astype(np.float32)


def _nes_1bit_dpcm_quantize(
    np: Any,
    x: Any,
    clock_hz: float = 14000.0,
    step_size: float = 2.0 / 64.0,
    sr: int = NES_SAMPLE_RATE,
) -> Any:
    """Authentic NES 2A03 Channel 5: 1-bit Delta Modulation (DMC) quantization."""
    n = len(x)
    if n == 0:
        return x.astype(np.float32)
    stride = max(1, int(round(sr / clock_hz)))
    decimated = x[::stride]
    level = 0.0
    out_dec = np.empty(len(decimated), dtype=np.float32)
    for i in range(len(decimated)):
        target = float(decimated[i])
        if target >= level:
            level = min(1.0, level + step_size)
        else:
            level = max(-1.0, level - step_size)
        out_dec[i] = level
    return np.repeat(out_dec, stride)[:n]


def _synth_nes_chip_kick(
    np: Any,
    tri_lut: Any,
    n_samples: int,
    sr: int = NES_SAMPLE_RATE,
    use_dpcm: bool = True,
    seed: int = 1,
) -> Any:
    """Authentic 1990 NES 2A03 8-bit kick: 4-bit triangle pitch-drop (360Hz->92Hz) + 1-bit DPCM crunch + LFSR click."""
    if n_samples <= 0:
        return np.zeros(0, dtype=np.float32)
    t = np.arange(n_samples, dtype=np.float64) / sr
    freq_t = 92.0 + 268.0 * np.exp(-t * 58.0)
    phase_idx = ((np.cumsum(freq_t / sr) * 32.0).astype(np.int64)) & 31
    tri = tri_lut[phase_idx]
    env = _quantize_4bit_env(np, np.exp(-t * 22.0)).astype(np.float32)
    body = tri * env
    click_len = min(int(sr * 0.018), n_samples)
    click = np.zeros(n_samples, dtype=np.float32)
    click[:click_len] = 0.65 * _synth_nes_lfsr_noise(
        np, click_len, period_divider=9, short_mode=False, decay_rate=110.0, sr=sr, seed=seed
    )
    raw = np.clip(body * 0.95 + click, -1.0, 1.0)
    if use_dpcm:
        return _nes_1bit_dpcm_quantize(np, raw, clock_hz=13500.0, step_size=3.0 / 64.0, sr=sr) * env
    return raw


def _synth_nes_chip_tom(
    np: Any,
    tri_lut: Any,
    start_hz: float,
    end_hz: float,
    n_samples: int,
    sr: int = NES_SAMPLE_RATE,
    seed: int = 7,
) -> Any:
    """Authentic 1990 Natsume 1-bit DPCM tom fill (downward pitch sweep quantized via NES 1-bit DMC)."""
    if n_samples <= 0:
        return np.zeros(0, dtype=np.float32)
    t = np.arange(n_samples, dtype=np.float64) / sr
    freq_t = end_hz + (start_hz - end_hz) * np.exp(-t * 26.0)
    phase_idx = ((np.cumsum(freq_t / sr) * 32.0).astype(np.int64)) & 31
    tri = tri_lut[phase_idx]
    env = _quantize_4bit_env(np, np.exp(-t * 18.0)).astype(np.float32)
    click_len = min(int(sr * 0.012), n_samples)
    click = np.zeros(n_samples, dtype=np.float32)
    click[:click_len] = 0.4 * _synth_nes_lfsr_noise(
        np, click_len, period_divider=8, short_mode=False, decay_rate=140.0, sr=sr, seed=seed
    )
    raw = np.clip(tri * env + click, -1.0, 1.0)
    return _nes_1bit_dpcm_quantize(np, raw, clock_hz=14500.0, step_size=3.0 / 64.0, sr=sr) * env


def _synth_nes_dpcm_snare(
    np: Any,
    tri_lut: Any,
    n_samples: int,
    sr: int = NES_SAMPLE_RATE,
    seed: int = 13,
) -> Any:
    """Authentic 1990 NES 2A03 snare: 1-bit DPCM pitched body (240Hz->135Hz) + crisp 15-bit LFSR noise burst."""
    if n_samples <= 0:
        return np.zeros(0, dtype=np.float32)
    t = np.arange(n_samples, dtype=np.float64) / sr
    freq_t = 135.0 + 115.0 * np.exp(-t * 50.0)
    phase_idx = ((np.cumsum(freq_t / sr) * 32.0).astype(np.int64)) & 31
    snap = tri_lut[phase_idx] * _quantize_4bit_env(np, np.exp(-t * 32.0)).astype(np.float32)
    noise = _synth_nes_lfsr_noise(
        np, n_samples, period_divider=3, short_mode=False, decay_rate=20.0, sr=sr, seed=seed
    )
    dpcm_part = _nes_1bit_dpcm_quantize(
        np,
        np.clip(0.75 * snap + 0.35 * noise, -1.0, 1.0),
        clock_hz=15000.0,
        step_size=3.0 / 64.0,
        sr=sr,
    )
    return (0.55 * dpcm_part + 0.95 * noise).astype(np.float32)


def _write_mono_audio(pcm16_bytes: bytes, out_path: Path, fmt: str) -> None:
    """Write strict mono 16-bit PCM WAV directly or encode MP3/FLAC/OGG via ffmpeg."""
    out_path.parent.mkdir(parents=True, exist_ok=True)
    if fmt == "wav":
        with wave.open(str(out_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(NES_SAMPLE_RATE)
            wf.writeframes(pcm16_bytes)
        return

    ffmpeg_bin = shutil.which("ffmpeg")
    if not ffmpeg_bin:
        raise AceMusicError(
            f"ffmpeg is required to encode NES 2A03 audio as '.{fmt}'. "
            "The desktop app contains it, so reinstall the app if you see this there; a checkout can write '.wav' without it."
        )

    with tempfile.NamedTemporaryFile(suffix=".wav", delete=False) as tf:
        wav_path = Path(tf.name)
    try:
        with wave.open(str(wav_path), "wb") as wf:
            wf.setnchannels(1)
            wf.setsampwidth(2)
            wf.setframerate(NES_SAMPLE_RATE)
            wf.writeframes(pcm16_bytes)

        cmd = [ffmpeg_bin, "-y", "-v", "error", "-i", str(wav_path), "-ac", "1", "-ar", str(NES_SAMPLE_RATE)]
        if fmt == "mp3":
            cmd.extend(["-b:a", "192k"])
        elif fmt == "flac":
            cmd.extend(["-codec:a", "flac"])
        elif fmt == "ogg":
            cmd.extend(["-codec:a", "libvorbis", "-q:a", "6"])
        cmd.append(str(out_path))

        proc = subprocess.run(
            cmd,
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            timeout=60,
            **windows_no_window_kwargs(force=True),
        )
        if proc.returncode != 0:
            err_tail = (proc.stderr or "").strip()
            raise AceMusicError(f"ffmpeg failed encoding '.{fmt}': {err_tail or f'exit {proc.returncode}'}")
    finally:
        wav_path.unlink(missing_ok=True)


def render_abc_to_nes_2a03(
    abc_text: str,
    out_path: Path | str,
    *,
    drum_mode: str = "full_5ch_dpcm",
    style_hint: str = "auto",
    audio_format: str | None = None,
    lead_duty: float = 0.5,
    harmony_duty: float = 0.25,
) -> dict[str, Any]:
    """Render an ABC score strictly via calibrated 5-channel NES 2A03 hardware oscillators.

    Args:
        abc_text: Single- or multi-voice ABC notation score.
        out_path: Destination audio path (``.wav``, ``.mp3``, ``.flac``, ``.ogg``).
        drum_mode: One of ``NES_DRUM_MODES`` (``"full_5ch_dpcm"``, ``"lfsr_only"``, ``"none"``).
        style_hint: ``"auto"``, ``"stage1"``, or ``"boss"``.
        audio_format: Explicit output format override (inferred from ``out_path`` if omitted).
        lead_duty: Pulse 1 duty cycle in ``(0, 1)`` (default ``0.5``).
        harmony_duty: Pulse 2 duty cycle in ``(0, 1)`` (default ``0.25``).

    Returns:
        Rich metadata dict describing the rendered hardware audio file.
    """
    if drum_mode not in NES_DRUM_MODES:
        raise ValueError(f"Invalid drum_mode {drum_mode!r}; expected one of {NES_DRUM_MODES}")

    dest = Path(out_path)
    fmt = (audio_format or dest.suffix or "wav").strip().lower().lstrip(".")
    if fmt not in SUPPORTED_NES_FORMATS:
        raise ValueError(f"Unsupported audio_format {fmt!r}; expected one of {SUPPORTED_NES_FORMATS}")

    if not (0.0 < float(lead_duty) < 1.0) or not (0.0 < float(harmony_duty) < 1.0):
        raise ValueError("lead_duty and harmony_duty must lie strictly between 0.0 and 1.0")

    np = _require_numpy()
    tri_lut = _get_triangle_lut(np)

    parsed = parse_abc_score(abc_text)
    resolved_style = _infer_style_hint(parsed, style_hint)
    bpm = float(parsed["bpm"])
    spb = 60.0 / max(bpm, 20.0)
    total_beats = float(parsed["total_beats"])
    n_total = int(math.ceil(total_beats * spb * NES_SAMPLE_RATE)) + int(NES_SAMPLE_RATE * 0.25)

    ch_pulse1 = np.zeros(n_total, dtype=np.float32)
    ch_pulse2 = np.zeros(n_total, dtype=np.float32)
    ch_tri = np.zeros(n_total, dtype=np.float32)
    ch_noise = np.zeros(n_total, dtype=np.float32)
    ch_dpcm = np.zeros(n_total, dtype=np.float32)

    # 1. Channel 1 — Pulse 1 Main Lead
    for ev in parsed["melody"]:
        if ev.midi is None:
            continue
        i0 = int(round(ev.start_beats * spb * NES_SAMPLE_RATE))
        n = int(round(ev.dur_beats * spb * NES_SAMPLE_RATE))
        if i0 >= n_total or n <= 0:
            continue
        n = min(n, n_total - i0)
        midi = ev.midi
        is_low_riff = midi < 57
        lead_midi = midi + 12 if is_low_riff else midi
        duty = 0.25 if is_low_riff else float(lead_duty)
        sig = _synth_pulse_note(
            np,
            _midi_to_hz(lead_midi),
            n,
            duty=duty,
            vibrato=(ev.dur_beats >= 0.75 and not is_low_riff),
            staccato=(ev.dur_beats <= 0.26),
        )
        ch_pulse1[i0 : i0 + n] += sig

        # Subtle NES Pulse 2 harmonized echo on sustained heroic phrases
        if ev.dur_beats >= 0.75 and not is_low_riff:
            echo_delay = int(round(0.25 * spb * NES_SAMPLE_RATE))
            if i0 + echo_delay + n <= n_total:
                ch_pulse2[i0 + echo_delay : i0 + echo_delay + n] += 0.35 * sig

    # 2. Channel 2 (Pulse 2 16th-note NES Arpeggio) & Channel 3 (4-bit Quantized Triangle Bass)
    chords: list[ChordEvent] = list(parsed["chords"])
    if not chords:
        rpc, ivs = _parse_chord_symbol(str(parsed["key"]))
        chords = [ChordEvent(0.0, total_beats, str(parsed["key"]), rpc, ivs)]

    for ch in chords:
        step16 = 0.25
        k = 0
        t_b = ch.start_beats
        arp_notes = [60 + ch.root_pc + iv for iv in ch.intervals]
        arp_pattern = [arp_notes[0], arp_notes[1], arp_notes[2], arp_notes[1]] if len(arp_notes) == 3 else arp_notes

        while t_b < ch.start_beats + ch.dur_beats - 1e-4:
            dur_b = min(step16, ch.start_beats + ch.dur_beats - t_b)
            i0 = int(round(t_b * spb * NES_SAMPLE_RATE))
            n = min(int(round(dur_b * spb * NES_SAMPLE_RATE)), n_total - i0)
            if n > 0 and i0 < n_total:
                arp_midi = arp_pattern[k % len(arp_pattern)]
                while arp_midi > 74:
                    arp_midi -= 12
                sig2 = _synth_pulse_note(
                    np,
                    _midi_to_hz(arp_midi),
                    n,
                    duty=float(harmony_duty),
                    staccato=True,
                )
                ch_pulse2[i0 : i0 + n] += 0.65 * sig2
            t_b += step16
            k += 1

        # Channel 3: Authentic 4-bit 16-step quantized Triangle Bass (MIDI 43..55 -> 98..196 Hz)
        bass_root = 48 + ch.root_pc
        if bass_root > 55:
            bass_root -= 12
        fifth_midi = bass_root - 5 if bass_root >= 48 else bass_root + 7
        b2_midi = bass_root + 1

        step8 = 0.5
        t_b = ch.start_beats
        idx8 = 0
        while t_b < ch.start_beats + ch.dur_beats - 1e-4:
            dur_b = min(step8, ch.start_beats + ch.dur_beats - t_b)
            i0 = int(round(t_b * spb * NES_SAMPLE_RATE))
            n = min(int(round(dur_b * spb * NES_SAMPLE_RATE)), n_total - i0)
            if n > 0 and i0 < n_total:
                if resolved_style == "boss" and (idx8 % 8 == 7):
                    tri_midi = b2_midi
                elif idx8 % 4 == 2:
                    tri_midi = fifth_midi
                elif idx8 % 2 == 1:
                    tri_midi = bass_root + 12 if bass_root <= 47 else bass_root - 5
                else:
                    tri_midi = bass_root
                ch_tri[i0 : i0 + n] += _synth_nes_triangle_note(
                    np, tri_lut, _midi_to_hz(tri_midi), n, gate=0.94
                )
            t_b += step8
            idx8 += 1

    # 3. Channels 4 & 5: Authentic NES 2A03 Hardware Percussion
    if drum_mode == "lfsr_only":
        total_16ths = int(round(total_beats * 4))
        for step in range(total_16ths):
            t_b = step * 0.25
            i0 = int(round(t_b * spb * NES_SAMPLE_RATE))
            if i0 >= n_total:
                break
            pos_in_bar = step % 16
            if pos_in_bar in (4, 12):
                hit_len = min(int(NES_SAMPLE_RATE * 0.095), n_total - i0)
                hit = _synth_nes_lfsr_noise(
                    np, hit_len, period_divider=3, short_mode=False, decay_rate=22.0, seed=17 + step
                )
                ch_noise[i0 : i0 + hit_len] += 0.95 * hit
            elif pos_in_bar == 15 and (step // 16) % 4 == 3:
                hit_len = min(int(NES_SAMPLE_RATE * 0.07), n_total - i0)
                hit = _synth_nes_lfsr_noise(
                    np, hit_len, period_divider=3, short_mode=False, decay_rate=30.0, seed=91 + step
                )
                ch_noise[i0 : i0 + hit_len] += 0.72 * hit
            elif pos_in_bar % 2 == 0:
                hit_len = min(int(NES_SAMPLE_RATE * 0.030), n_total - i0)
                hit = _synth_nes_lfsr_noise(
                    np, hit_len, period_divider=2, short_mode=False, decay_rate=82.0, seed=43 + step
                )
                ch_noise[i0 : i0 + hit_len] += 0.48 * hit
    elif drum_mode == "full_5ch_dpcm":
        kick_hit = _synth_nes_chip_kick(np, tri_lut, int(NES_SAMPLE_RATE * 0.075), use_dpcm=True, seed=11)
        snare_hit = _synth_nes_dpcm_snare(np, tri_lut, int(NES_SAMPLE_RATE * 0.105), seed=29)
        tom_hi = _synth_nes_chip_tom(np, tri_lut, 340.0, 175.0, int(NES_SAMPLE_RATE * 0.085), seed=37)
        tom_mid = _synth_nes_chip_tom(np, tri_lut, 260.0, 140.0, int(NES_SAMPLE_RATE * 0.085), seed=41)
        tom_lo = _synth_nes_chip_tom(np, tri_lut, 205.0, 118.0, int(NES_SAMPLE_RATE * 0.095), seed=47)
        hat_closed = _synth_nes_lfsr_noise(
            np, int(NES_SAMPLE_RATE * 0.030), period_divider=2, short_mode=False, decay_rate=82.0, seed=53
        )
        hat_open = _synth_nes_lfsr_noise(
            np, int(NES_SAMPLE_RATE * 0.085), period_divider=2, short_mode=False, decay_rate=26.0, seed=59
        )
        metal_accent = _synth_nes_lfsr_noise(
            np, int(NES_SAMPLE_RATE * 0.036), period_divider=3, short_mode=True, decay_rate=62.0, seed=61
        )

        kick_steps = (0, 6, 8, 10) if resolved_style == "boss" else (0, 3, 8, 10)
        total_16ths = int(round(total_beats * 4))
        for step in range(total_16ths):
            t_b = step * 0.25
            i0 = int(round(t_b * spb * NES_SAMPLE_RATE))
            if i0 >= n_total:
                break
            bar_idx = step // 16
            pos = step % 16
            is_fill_bar = (bar_idx % 4 == 3)

            if is_fill_bar and pos >= 8:
                if pos in (8, 9):
                    seg = snare_hit[: min(len(snare_hit), n_total - i0)]
                    ch_dpcm[i0 : i0 + len(seg)] += 0.90 * seg
                elif pos == 10:
                    seg = tom_hi[: min(len(tom_hi), n_total - i0)]
                    ch_dpcm[i0 : i0 + len(seg)] += 1.05 * seg
                elif pos == 12:
                    seg = tom_mid[: min(len(tom_mid), n_total - i0)]
                    ch_dpcm[i0 : i0 + len(seg)] += 1.05 * seg
                elif pos == 14:
                    seg = tom_lo[: min(len(tom_lo), n_total - i0)]
                    ch_dpcm[i0 : i0 + len(seg)] += 1.10 * seg
                elif pos == 15:
                    seg = snare_hit[: min(len(snare_hit), n_total - i0)]
                    ch_dpcm[i0 : i0 + len(seg)] += 0.95 * seg
                continue

            if pos in kick_steps:
                seg = kick_hit[: min(len(kick_hit), n_total - i0)]
                ch_dpcm[i0 : i0 + len(seg)] += 1.15 * seg
            if pos in (4, 12):
                seg = snare_hit[: min(len(snare_hit), n_total - i0)]
                ch_dpcm[i0 : i0 + len(seg)] += 1.05 * seg
            elif pos == 14 and bar_idx % 2 == 1:
                seg = hat_open[: min(len(hat_open), n_total - i0)]
                ch_noise[i0 : i0 + len(seg)] += 0.62 * seg
            elif pos % 2 == 0:
                seg = hat_closed[: min(len(hat_closed), n_total - i0)]
                ch_noise[i0 : i0 + len(seg)] += 0.48 * seg
            else:
                seg = hat_closed[: min(len(hat_closed), n_total - i0)]
                ch_noise[i0 : i0 + len(seg)] += (0.34 if resolved_style == "boss" else 0.24) * seg
            if resolved_style == "boss" and pos in (7, 15):
                seg = metal_accent[: min(len(metal_accent), n_total - i0)]
                ch_noise[i0 : i0 + len(seg)] += 0.30 * seg

    # Authentic NES 2A03 hardware mixer balance
    pulse_sum = 0.34 * ch_pulse1 + 0.19 * ch_pulse2
    if drum_mode == "full_5ch_dpcm":
        tnd_sum = 0.68 * ch_tri + 0.44 * ch_noise + 0.60 * ch_dpcm
        channels_used = ["pulse1", "pulse2", "triangle", "lfsr_noise", "dpcm"]
    elif drum_mode == "lfsr_only":
        tnd_sum = 0.68 * ch_tri + 0.44 * ch_noise
        channels_used = ["pulse1", "pulse2", "triangle", "lfsr_noise"]
    else:
        tnd_sum = 0.68 * ch_tri
        channels_used = ["pulse1", "pulse2", "triangle"]
    mono = pulse_sum + tnd_sum

    # Authentic NES motherboard RC output filter: 60 Hz 1st-order HP + 13.5 kHz LP
    mono = _one_pole_hp(np, mono, 60.0, NES_SAMPLE_RATE)
    mono = _one_pole_lp(np, mono, 13500.0, NES_SAMPLE_RATE)

    # Peak normalize cleanly to -1.0 dBFS
    peak = float(np.max(np.abs(mono)) + 1e-9)
    mono = (mono / peak) * 0.89

    pcm16 = np.clip(mono * 32767.0, -32768, 32767).astype(np.int16)
    _write_mono_audio(pcm16.tobytes(), dest, fmt)

    return {
        "output_path": str(dest),
        "audio_format": fmt,
        "bpm": bpm,
        "key": parsed["key"],
        "duration_seconds": round(len(mono) / NES_SAMPLE_RATE, 2),
        "drum_mode": drum_mode,
        "style_hint": resolved_style,
        "channels_used": channels_used,
        "melody_notes": sum(1 for n in parsed["melody"] if n.midi is not None),
        "chords_count": len(chords),
        "sample_rate": NES_SAMPLE_RATE,
        "channels": 1,
    }


__all__ = [
    "ChordEvent",
    "NES_DRUM_MODES",
    "NES_SAMPLE_RATE",
    "NoteEvent",
    "SR",
    "SUPPORTED_NES_FORMATS",
    "parse_abc_score",
    "render_abc_to_nes_2a03",
]
