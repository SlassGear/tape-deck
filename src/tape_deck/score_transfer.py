"""YuE2 / YuE2-Studio compatible Vocal -> Ins ABC score transfer (pure Python stdlib).

Implements exact rational-time note-event transfer semantics matching:
- multimodal-art-projection/YuE (`skills/yue2-music/instrumental/SKILL.md`)
- timoncool/YuE2-Studio (`crates/music-server/src/score/instrumental.rs`)

Moves pitched melody notes from `V: Vocal` onto `V: Ins` while preserving all chord
annotations (`"Cm7"`, `"G/B"`, `"N.C."`, etc.) at their exact beat offsets on `V: Vocal`,
stripping `w:` / `$` lyric lines from `V: Vocal`, and resolving Vocal/Ins note overlaps
via exact interval subtraction (`outside()`).
"""

from __future__ import annotations

from dataclasses import dataclass, field
from fractions import Fraction
import re
from typing import Any

DEFAULT_INS_VOICE_HEADER = 'V: Ins clef=treble name="Ins Melody" snm="Inst."'

_HEADER_FIELD_RE = re.compile(r"^\s*([A-Za-z]):(.*)$")
_VOICE_LINE_RE = re.compile(r"^\s*V:\s*([^\s%]+)(.*)$", re.IGNORECASE)
_ANY_INLINE_VOICE_RE = re.compile(r"\[V:\s*([^\s\]]+)(?:[^\]]*)\]", re.IGNORECASE)
_LYRIC_FIELD_RE = re.compile(r"^\s*[wW]:")
_LYRIC_CONT_RE = re.compile(r"^\s*\+:")
_LYRIC_DOLLAR_RE = re.compile(r"^\s*\$")
_VOLTA_RE = re.compile(r"\[\d(?:[\d,-]*\d)?")
_TUPLET_RE = re.compile(r"^\((\d)(?::(\d*))?(?::(\d*))?")
_BROKEN_RE = re.compile(r"^(>{1,3}|<{1,3})")
_NOTE_RE = re.compile(r"^(\^\^|\^|__|_|=)?([A-Ga-g])([,']*)")
_REST_RE = re.compile(r"^([zZxX])")
_DECORATION_SINGLE = frozenset("~.HLMOPSTuv")
_SECTION_COMMENT_RE = re.compile(
    r"^(?:"
    r"intro|outro|verse|pre[-\s]?chorus|post[-\s]?chorus|chorus|bridge|"
    r"interlude|solo|coda|refrain|hook|theme|breakdown|build[-\s]?up|drop|"
    r"ending|finale|prelude|postlude|overture|reprise|turnaround|vamp|"
    r"section|part|"
    r"前奏|开场|主歌|预副歌|副歌|间奏|桥段|独奏|高潮|尾声|结尾|终曲"
    r")(?:\s+[a-z0-9#.\-]+|\s*\d+[a-z]?)?$",
    re.IGNORECASE,
)

_SHARP_ORDER = ("F", "C", "G", "D", "A", "E", "B")
_FLAT_ORDER = ("B", "E", "A", "D", "G", "C", "F")
_MAJOR_FIFTHS: dict[str, int] = {
    "C": 0,
    "G": 1,
    "D": 2,
    "A": 3,
    "E": 4,
    "B": 5,
    "F#": 6,
    "C#": 7,
    "F": -1,
    "Bb": -2,
    "Eb": -3,
    "Ab": -4,
    "Db": -5,
    "Gb": -6,
    "Cb": -7,
}
_MODE_FIFTH_OFFSETS: dict[str, int] = {
    "": 0,
    "maj": 0,
    "major": 0,
    "ion": 0,
    "ionian": 0,
    "m": -3,
    "min": -3,
    "minor": -3,
    "aeo": -3,
    "aeolian": -3,
    "mix": -1,
    "mixolydian": -1,
    "dor": -2,
    "dorian": -2,
    "phr": -4,
    "phrygian": -4,
    "loc": -5,
    "locrian": -5,
    "lyd": 1,
    "lydian": 1,
}


def _default_key_sig() -> dict[str, str]:
    return {letter: "=" for letter in "ABCDEFG"}


def _parse_key_signature(raw: str) -> dict[str, str]:
    """Parse an ABC `K:` value into a per-letter default accidental map (`=`, `^`, `_`, ...)."""
    sig = _default_key_sig()
    val = raw.split("%", 1)[0].strip()
    if not val or val.lower() == "none":
        return sig
    if val.startswith(("HP", "Hp")):
        sig["F"] = "^"
        sig["C"] = "^"
        return sig
    m = re.match(r"^([A-Ga-g])([#b]?)\s*([A-Za-z]*)(.*)$", val)
    if not m:
        return sig
    tonic = m.group(1).upper() + m.group(2)
    mode_tok = m.group(3).lower()
    rest = m.group(4)
    if mode_tok in _MODE_FIFTH_OFFSETS:
        offset = _MODE_FIFTH_OFFSETS[mode_tok]
    else:
        offset = 0
        rest = f"{m.group(3)} {rest}".strip()
    fifths = _MAJOR_FIFTHS.get(tonic, 0) + offset
    if fifths > 0:
        for letter in _SHARP_ORDER[: min(7, fifths)]:
            sig[letter] = "^"
    elif fifths < 0:
        for letter in _FLAT_ORDER[: min(7, -fifths)]:
            sig[letter] = "_"
    for tok in rest.split():
        m_exp = re.match(r"^(\^\^|\^|__|_|=)([A-Ga-g])$", tok)
        if m_exp:
            sig[m_exp.group(2).upper()] = m_exp.group(1)
    return sig


def _is_section_comment(line: str) -> bool:
    """Return True if a `%` comment line looks like a musical section header."""
    stripped = line.strip()
    if not stripped.startswith("%") or stripped.startswith("%%"):
        return False
    label = stripped.lstrip("%").strip()
    if not label:
        return False
    return bool(_SECTION_COMMENT_RE.match(label))


@dataclass(frozen=True)
class NoteEvent:
    """Single pitched melody event within a bar, using exact rational unit ticks."""

    pitch: str
    start: Fraction
    end: Fraction
    tied: bool = False
    # Per-notehead accidental info: ((explicit_acc, pitch_key, effective_acc), ...)
    accidentals: tuple[tuple[str, str, str], ...] = ()
    is_chord: bool = False


@dataclass(frozen=True)
class ChordAnnotation:
    """Quoted chord symbol / annotation anchored at an exact tick offset within a bar."""

    offset: Fraction
    text: str  # includes surrounding quotes, e.g. '"Cm7"'


@dataclass(frozen=True)
class InlineField:
    """Inline ABC field (e.g. `[M:3/4]`, `[K:D]`, `[L:1/8]`) anchored at a tick offset."""

    offset: Fraction
    text: str


@dataclass
class ParsedBar:
    """Parsed timeline representation of a single ABC bar."""

    notes: list[NoteEvent]
    chords: list[ChordAnnotation]
    duration: Fraction
    leading_barline: str = ""
    closing_barline: str = "|"
    is_whole_rest: bool = False
    inline_fields: list[InlineField] = field(default_factory=list)
    bar_ticks: Fraction = Fraction(16, 1)
    unit_len: Fraction = Fraction(1, 16)
    key_sig: dict[str, str] = field(default_factory=_default_key_sig)


@dataclass
class _VoiceBlock:
    """A contiguous block of music lines belonging to a single voice."""

    voice: str  # normalized lower-case voice id, e.g. "vocal", "ins", "bass"
    style: str  # "standalone" or "inline"
    header_line: str  # original "V: Vocal..." line or "[V: Vocal]" prefix
    entries: list[tuple[str, str]]  # ("music", line) or ("directive", line)
    bar_ticks: Fraction
    meter: Fraction
    unit_len: Fraction = Fraction(1, 16)
    key_sig: dict[str, str] = field(default_factory=_default_key_sig)
    leading_directives: list[str] = field(default_factory=list)


def _parse_meter(raw: str) -> Fraction | None:
    val = raw.split("%", 1)[0].strip()
    if not val or val.lower() == "none":
        return None
    if val == "C":
        return Fraction(4, 4)
    if val == "C|":
        return Fraction(2, 2)
    m = re.match(r"^(\d+)\s*/\s*(\d+)$", val)
    if m:
        num, den = int(m.group(1)), int(m.group(2))
        if num > 0 and den > 0:
            return Fraction(num, den)
    return None


def _parse_unit_length(raw: str) -> Fraction | None:
    val = raw.split("%", 1)[0].strip()
    m = re.match(r"^(\d+)\s*/\s*(\d+)$", val)
    if m:
        num, den = int(m.group(1)), int(m.group(2))
        if num > 0 and den > 0:
            return Fraction(num, den)
    return None


def _strip_inline_comment(line: str) -> str:
    """Strip an unquoted `% ...` comment from a music line."""
    in_quote = False
    i = 0
    while i < len(line):
        ch = line[i]
        if ch == "\\" and in_quote:
            i += 2
            continue
        if ch == '"':
            in_quote = not in_quote
        elif ch == "%" and not in_quote:
            return line[:i]
        i += 1
    return line


def _parse_duration_at(text: str, pos: int) -> tuple[Fraction, int]:
    """Parse an ABC duration suffix starting at `pos`. Returns (multiplier, new_pos)."""
    n = len(text)
    if pos >= n:
        return Fraction(1, 1), pos

    start = pos
    num_str = ""
    while pos < n and text[pos].isdigit():
        num_str += text[pos]
        pos += 1

    if pos < n and text[pos] == "/":
        slashes = 0
        while pos < n and text[pos] == "/":
            slashes += 1
            pos += 1
        den_str = ""
        if slashes == 1:
            while pos < n and text[pos].isdigit():
                den_str += text[pos]
                pos += 1
        num = int(num_str) if num_str else 1
        if den_str:
            den = int(den_str)
            if den <= 0:
                den = 1
        else:
            den = 2**slashes
        return Fraction(num, den), pos

    if num_str:
        val = int(num_str)
        return Fraction(val if val > 0 else 1, 1), pos

    return Fraction(1, 1), start


def _format_abc_duration(dur: Fraction) -> str:
    """Format a positive Fraction tick duration into canonical ABC notation."""
    if dur <= 0:
        return ""
    if dur == 1:
        return ""
    if dur.denominator == 1:
        return str(dur.numerator)
    if dur.numerator == 1:
        return f"/{dur.denominator}"
    return f"{dur.numerator}/{dur.denominator}"


def _tuplet_default_q(p: int, meter: Fraction) -> int:
    if p in (2, 4, 8):
        return 3
    if p in (3, 6):
        return 2
    # Compound meter (6/8, 9/8, 12/8): q=3; simple meter: q=2
    is_compound = meter.denominator == 8 and meter.numerator in (6, 9, 12)
    return 3 if is_compound else 2


def _split_music_line_into_bars(line: str) -> list[tuple[str, str, str]]:
    """Split a music line into `(leading_barline, bar_body, closing_barline)` tuples.

    Preserves quoted chords (even if containing `|`), inline `[...]` fields, and
    barline variants (`|`, `||`, `|]`, `|:`, `:|`, `[|`, `::`, `|1`, `|2`).
    """
    clean = _strip_inline_comment(line).strip()
    if not clean:
        return []

    bars: list[tuple[str, str, str]] = []
    n = len(clean)
    pos = 0
    in_quote = False
    in_bracket = 0
    buf: list[str] = []
    leading = ""

    def _match_barline(idx: int) -> str:
        # Match multi-char barlines first
        if clean.startswith(":|:", idx):
            return ":|:"
        if clean.startswith(":|", idx):
            end = idx + 2
            while end < n and clean[end].isdigit():
                end += 1
            return clean[idx:end]
        if clean.startswith("::", idx):
            return "::"
        if clean.startswith("[|", idx):
            return "[|"
        if clean[idx] == "|":
            if idx + 1 < n and clean[idx + 1] in ("|", "]", ":"):
                return clean[idx : idx + 2]
            end = idx + 1
            while end < n and clean[end].isdigit():
                end += 1
            return clean[idx:end]
        return ""

    while pos < n:
        ch = clean[pos]
        if ch == "\\" and in_quote and pos + 1 < n:
            buf.append(clean[pos : pos + 2])
            pos += 2
            continue
        if ch == '"':
            in_quote = not in_quote
            buf.append(ch)
            pos += 1
            continue
        if not in_quote:
            # Handle `[|` as a barline rather than bracketed chord/field
            if clean.startswith("[|", pos) and in_bracket == 0:
                bl = "[|"
                body = "".join(buf).strip()
                if not body and not bars and not leading:
                    leading = bl
                else:
                    bars.append((leading, body, bl))
                    leading = ""
                buf = []
                pos += len(bl)
                continue
            # Handle ABC 2.1 volta endings `[1`, `[2`, `[1,3`, `[1-3` (no closing `]`)
            if ch == "[" and in_bracket == 0:
                m_volta = _VOLTA_RE.match(clean, pos)
                if m_volta:
                    volta = m_volta.group(0)
                    if not "".join(buf).strip():
                        leading += volta
                        buf = []
                    else:
                        buf.append(volta)
                    pos = m_volta.end()
                    continue
            if ch == "[":
                in_bracket += 1
                buf.append(ch)
                pos += 1
                continue
            if ch == "]" and in_bracket > 0:
                in_bracket -= 1
                buf.append(ch)
                pos += 1
                continue
            if in_bracket == 0 and ch in ("|", ":"):
                bl = _match_barline(pos)
                if bl:
                    body = "".join(buf).strip()
                    if not body and not bars and not leading:
                        leading = bl
                    elif body or leading:
                        bars.append((leading, body, bl))
                        leading = ""
                    buf = []
                    pos += len(bl)
                    continue
        buf.append(ch)
        pos += 1

    tail = "".join(buf).strip()
    if tail:
        bars.append((leading, tail, ""))

    return bars


def _parse_bracket_chord(
    inner: str,
    bar_acc: dict[str, str],
    key_sig: dict[str, str],
) -> tuple[str, Fraction, bool, tuple[tuple[str, str, str], ...]]:
    """Parse simultaneous chord contents inside `[...]`.

    Returns `(normalized_token, primary_inner_dur, inner_tied, accidentals_meta)`.
    Strips inner durations so outer duration scaling serializes cleanly (e.g. `[C4E4G4]` -> `[CEG]`, dur=4).
    """
    n = len(inner)
    pos = 0
    note_tokens: list[str] = []
    acc_meta: list[tuple[str, str, str]] = []
    primary_dur: Fraction | None = None
    inner_tied = False

    while pos < n:
        ch = inner[pos]
        if ch.isspace() or ch in ("(", ")"):
            pos += 1
            continue
        if ch in ("!", "+"):
            close = inner.find(ch, pos + 1)
            pos = (close + 1) if close != -1 else (pos + 1)
            continue
        if ch in _DECORATION_SINGLE:
            pos += 1
            continue
        m_note = _NOTE_RE.match(inner[pos:])
        if m_note:
            explicit_acc = m_note.group(1) or ""
            letter = m_note.group(2)
            octave = m_note.group(3)
            pitch_key = f"{letter}{octave}"
            default_acc = key_sig.get(letter.upper(), "=")
            if explicit_acc:
                eff_acc = explicit_acc
                bar_acc[pitch_key] = eff_acc
            else:
                eff_acc = bar_acc.get(pitch_key, default_acc)
            note_tokens.append(f"{explicit_acc}{pitch_key}")
            acc_meta.append((explicit_acc, pitch_key, eff_acc))
            pos += m_note.end()
            ndur, pos = _parse_duration_at(inner, pos)
            if primary_dur is None:
                primary_dur = ndur
            if pos < n and inner[pos] == "-":
                inner_tied = True
                pos += 1
            continue
        if ch == "-":
            inner_tied = True
            pos += 1
            continue
        pos += 1

    if not note_tokens:
        return f"[{inner}]", Fraction(1, 1), inner_tied, ()
    return "[" + "".join(note_tokens) + "]", (primary_dur if primary_dur is not None else Fraction(1, 1)), inner_tied, tuple(acc_meta)


def _parse_bar_events(
    bar_body: str,
    bar_ticks: Fraction,
    meter: Fraction,
    leading_barline: str = "",
    closing_barline: str = "|",
    *,
    unit_len: Fraction = Fraction(1, 16),
    key_sig: dict[str, str] | None = None,
) -> tuple[list[ParsedBar], Fraction, Fraction, Fraction, dict[str, str]]:
    """Parse a single bar string (or multi-bar rest `Z2`/`Z4`) into 1+ `ParsedBar`s.

    Returns `(bars, end_meter, end_unit_len, end_bar_ticks, end_key_sig)` so inline
    `[M:...]`, `[L:...]`, and `[K:...]` changes propagate cleanly to subsequent bars.
    """
    cur_meter = meter
    cur_unit_len = unit_len
    cur_bar_ticks = bar_ticks
    cur_key_sig = dict(key_sig) if key_sig is not None else _default_key_sig()

    text = bar_body.strip()
    if not text:
        return (
            [
                ParsedBar(
                    notes=[],
                    chords=[],
                    duration=cur_bar_ticks,
                    leading_barline=leading_barline,
                    closing_barline=closing_barline,
                    is_whole_rest=True,
                    bar_ticks=cur_bar_ticks,
                    unit_len=cur_unit_len,
                    key_sig=dict(cur_key_sig),
                )
            ],
            cur_meter,
            cur_unit_len,
            cur_bar_ticks,
            cur_key_sig,
        )

    # Fast check for pure whole-bar / multi-bar rest (e.g., `Z`, `Z2`, `Z4`, `X2`, or `"C"Z`)
    m_whole = re.fullmatch(r'((?:"[^"]*"\s*)*)([ZX])(\d*)', text)
    if m_whole:
        chord_prefix = m_whole.group(1)
        count = int(m_whole.group(3)) if m_whole.group(3) else 1
        count = max(1, count)
        chords_first: list[ChordAnnotation] = []
        for cm in re.finditer(r'"[^"]*"', chord_prefix):
            chords_first.append(ChordAnnotation(offset=Fraction(0), text=cm.group(0)))
        result: list[ParsedBar] = []
        for idx in range(count):
            result.append(
                ParsedBar(
                    notes=[],
                    chords=chords_first if idx == 0 else [],
                    duration=cur_bar_ticks,
                    leading_barline=leading_barline if idx == 0 else "",
                    closing_barline=closing_barline if idx == count - 1 else "|",
                    is_whole_rest=(idx > 0 or not chords_first),
                    bar_ticks=cur_bar_ticks,
                    unit_len=cur_unit_len,
                    key_sig=dict(cur_key_sig),
                )
            )
        return result, cur_meter, cur_unit_len, cur_bar_ticks, cur_key_sig

    # Tokenize timed events inside the bar.
    # Each raw timed item: [kind, pitch_or_none, duration_fraction, tied_bool, chords_before, fields_before, acc_meta, is_chord]
    timed_items: list[list[Any]] = []
    pending_chords: list[str] = []
    pending_fields: list[str] = []
    trailing_chords: list[str] = []
    trailing_fields: list[str] = []

    bar_base_unit_len = cur_unit_len
    bar_initial_key_sig = dict(cur_key_sig)
    bar_acc: dict[str, str] = {}
    has_timed_item = False
    has_whole_rest_token = False
    eff_leading = leading_barline

    n = len(text)
    pos = 0
    tuplet_remaining = 0
    tuplet_factor = Fraction(1, 1)
    pending_broken: str | None = None

    while pos < n:
        ch = text[pos]

        # Whitespace or staff break `$` or backslash line continuation
        if ch.isspace() or ch in ("$", "\\"):
            pos += 1
            continue

        # Quoted chord / annotation
        if ch == '"':
            end_q = pos + 1
            while end_q < n:
                if text[end_q] == "\\" and end_q + 1 < n:
                    end_q += 2
                    continue
                if text[end_q] == '"':
                    end_q += 1
                    break
                end_q += 1
            pending_chords.append(text[pos:end_q])
            pos = end_q
            continue

        # Decorations `!fermata!` or `+p+`
        if ch in ("!", "+"):
            close = text.find(ch, pos + 1)
            pos = (close + 1) if close != -1 else (pos + 1)
            continue

        # Grace notes `{...}`
        if ch == "{":
            close = text.find("}", pos + 1)
            pos = (close + 1) if close != -1 else (pos + 1)
            continue

        # Tuplets `(3`, `(3:2:3` or slur `(` / `)`
        if ch == "(":
            m_tup = _TUPLET_RE.match(text[pos:])
            if m_tup:
                p = int(m_tup.group(1))
                q_raw = m_tup.group(2)
                r_raw = m_tup.group(3)
                q = int(q_raw) if (q_raw and q_raw.isdigit() and int(q_raw) > 0) else _tuplet_default_q(p, cur_meter)
                r = int(r_raw) if (r_raw and r_raw.isdigit() and int(r_raw) > 0) else p
                tuplet_factor = Fraction(q, p)
                tuplet_remaining = r
                pos += m_tup.end()
                continue
            pos += 1
            continue
        if ch == ")":
            pos += 1
            continue

        # Broken rhythm `>`, `>>`, `<`, `<<`
        m_brk = _BROKEN_RE.match(text[pos:])
        if m_brk:
            pending_broken = m_brk.group(1)
            pos += m_brk.end()
            continue

        # Tie `-` attached to previous note (possibly after space)
        if ch == "-":
            if timed_items and timed_items[-1][0] == "note":
                timed_items[-1][3] = True
            pos += 1
            continue

        # Single-char decoration
        if ch in _DECORATION_SINGLE:
            pos += 1
            continue

        # Bracketed construct: volta `[1`, inline field `[M:3/4]`, or simultaneous chord `[CEG]4`
        if ch == "[":
            m_volta = _VOLTA_RE.match(text, pos)
            if m_volta:
                if not has_timed_item:
                    eff_leading += m_volta.group(0)
                pos = m_volta.end()
                continue
            close = text.find("]", pos + 1)
            if close == -1:
                pos += 1
                continue
            inner = text[pos + 1 : close]
            if len(inner) >= 2 and inner[0].isalpha() and inner[1] == ":":
                # Inline field (e.g. [M:3/4], [L:1/8], [K:D], [Q:...], [r:...])
                field_token = text[pos : close + 1]
                fkey = inner[0].upper()
                fval = inner[2:]
                if fkey == "M":
                    parsed_m = _parse_meter(fval)
                    if parsed_m is not None:
                        cur_meter = parsed_m
                        cur_bar_ticks = cur_meter / cur_unit_len
                elif fkey == "L":
                    parsed_l = _parse_unit_length(fval)
                    if parsed_l is not None:
                        cur_unit_len = parsed_l
                        cur_bar_ticks = cur_meter / cur_unit_len
                        if not has_timed_item:
                            bar_base_unit_len = cur_unit_len
                elif fkey == "K":
                    cur_key_sig = _parse_key_signature(fval)
                    bar_acc.clear()
                    if not has_timed_item:
                        bar_initial_key_sig = dict(cur_key_sig)
                pending_fields.append(field_token)
                pos = close + 1
                continue
            # Simultaneous note chord `[CEG]` / `[C4E4G4]`
            chord_token, inner_dur, inner_tied, acc_meta = _parse_bracket_chord(inner, bar_acc, cur_key_sig)
            pos = close + 1
            outer_dur, pos = _parse_duration_at(text, pos)
            dur = inner_dur * outer_dur * (cur_unit_len / bar_base_unit_len)
            tied = inner_tied
            if pos < n and text[pos] == "-":
                tied = True
                pos += 1
            if tuplet_remaining > 0:
                dur *= tuplet_factor
                tuplet_remaining -= 1
            item: list[Any] = [
                "note",
                chord_token,
                dur,
                tied,
                pending_chords,
                pending_fields,
                acc_meta,
                True,
            ]
            pending_chords = []
            pending_fields = []
            has_timed_item = True
            if pending_broken and timed_items:
                _apply_broken_rhythm(timed_items[-1], item, pending_broken)
                pending_broken = None
            timed_items.append(item)
            continue

        # Rest `z`, `x`, `Z`, `X`
        m_rest = _REST_RE.match(text[pos:])
        if m_rest:
            rc = m_rest.group(1)
            pos += 1
            if rc in ("Z", "X"):
                dur_mult, pos = _parse_duration_at(text, pos)
                dur = (cur_meter / bar_base_unit_len) * dur_mult
                if dur_mult == 1:
                    has_whole_rest_token = True
            else:
                dur_raw, pos = _parse_duration_at(text, pos)
                dur = dur_raw * (cur_unit_len / bar_base_unit_len)
                if tuplet_remaining > 0:
                    dur *= tuplet_factor
                    tuplet_remaining -= 1
            item = ["rest", None, dur, False, pending_chords, pending_fields, (), False]
            pending_chords = []
            pending_fields = []
            has_timed_item = True
            if pending_broken and timed_items:
                _apply_broken_rhythm(timed_items[-1], item, pending_broken)
                pending_broken = None
            timed_items.append(item)
            continue

        # Pitched note: optional accidental + A-Ga-g + optional octave markers
        m_note = _NOTE_RE.match(text[pos:])
        if m_note:
            explicit_acc = m_note.group(1) or ""
            letter = m_note.group(2)
            octave = m_note.group(3)
            pitch = m_note.group(0)
            pitch_key = f"{letter}{octave}"
            default_acc = cur_key_sig.get(letter.upper(), "=")
            if explicit_acc:
                eff_acc = explicit_acc
                bar_acc[pitch_key] = eff_acc
            else:
                eff_acc = bar_acc.get(pitch_key, default_acc)
            acc_meta = ((explicit_acc, pitch_key, eff_acc),)
            pos += m_note.end()
            dur_raw, pos = _parse_duration_at(text, pos)
            dur = dur_raw * (cur_unit_len / bar_base_unit_len)
            tied = False
            if pos < n and text[pos] == "-":
                tied = True
                pos += 1
            if tuplet_remaining > 0:
                dur *= tuplet_factor
                tuplet_remaining -= 1
            item = ["note", pitch, dur, tied, pending_chords, pending_fields, acc_meta, False]
            pending_chords = []
            pending_fields = []
            has_timed_item = True
            if pending_broken and timed_items:
                _apply_broken_rhythm(timed_items[-1], item, pending_broken)
                pending_broken = None
            timed_items.append(item)
            continue

        # Unknown character: advance safely
        pos += 1

    if pending_chords:
        trailing_chords = pending_chords
    if pending_fields:
        trailing_fields = pending_fields

    # Convert timed_items to exact [start, end) NoteEvents + ChordAnnotations + InlineFields
    notes: list[NoteEvent] = []
    chords: list[ChordAnnotation] = []
    inline_fields: list[InlineField] = []
    cursor = Fraction(0)
    for kind, pitch, dur, tied, attached_chords, attached_fields, acc_meta, is_chord in timed_items:
        for ft in attached_fields:
            inline_fields.append(InlineField(offset=cursor, text=ft))
        for ct in attached_chords:
            chords.append(ChordAnnotation(offset=cursor, text=ct))
        if kind == "note" and pitch is not None and dur > 0:
            notes.append(
                NoteEvent(
                    pitch=pitch,
                    start=cursor,
                    end=cursor + dur,
                    tied=tied,
                    accidentals=acc_meta,
                    is_chord=is_chord,
                )
            )
        cursor += dur

    for ft in trailing_fields:
        inline_fields.append(InlineField(offset=cursor, text=ft))
    for ct in trailing_chords:
        chords.append(ChordAnnotation(offset=cursor, text=ct))

    effective_bar_ticks = cur_meter / bar_base_unit_len
    final_dur = cursor if cursor > 0 else effective_bar_ticks
    is_whole_rest = (
        has_whole_rest_token
        and len(timed_items) == 1
        and not notes
        and not chords
    )
    return (
        [
            ParsedBar(
                notes=notes,
                chords=chords,
                duration=final_dur,
                leading_barline=eff_leading,
                closing_barline=closing_barline,
                is_whole_rest=is_whole_rest,
                inline_fields=inline_fields,
                bar_ticks=effective_bar_ticks,
                unit_len=bar_base_unit_len,
                key_sig=bar_initial_key_sig,
            )
        ],
        cur_meter,
        cur_unit_len,
        cur_bar_ticks,
        cur_key_sig,
    )


def _apply_broken_rhythm(prev_item: list[Any], next_item: list[Any], op: str) -> None:
    """Apply ABC broken rhythm (`>`, `>>`, `>>>`, `<`, `<<`, `<<<`) to adjacent items."""
    dots = len(op)
    # 1 dot: 3/2 and 1/2; 2 dots: 7/4 and 1/4; 3 dots: 15/8 and 1/8
    denom = 2**dots
    long_mult = Fraction(2 * denom - 1, denom)
    short_mult = Fraction(1, denom)
    if op[0] == ">":
        prev_item[2] *= long_mult
        next_item[2] *= short_mult
    else:
        prev_item[2] *= short_mult
        next_item[2] *= long_mult


def _merge_intervals(intervals: list[tuple[Fraction, Fraction]]) -> list[tuple[Fraction, Fraction]]:
    """Merge sorted or unsorted half-open intervals `[start, end)`."""
    valid = sorted((s, e) for s, e in intervals if e > s)
    if not valid:
        return []
    merged: list[tuple[Fraction, Fraction]] = [valid[0]]
    for s, e in valid[1:]:
        ps, pe = merged[-1]
        if s <= pe:
            merged[-1] = (ps, max(pe, e))
        else:
            merged.append((s, e))
    return merged


def _outside(
    start: Fraction,
    end: Fraction,
    cutouts: list[tuple[Fraction, Fraction]],
) -> list[tuple[Fraction, Fraction]]:
    """Return sub-intervals of `[start, end)` lying strictly outside `cutouts`.

    Exact equivalent of `outside()` in `YuE2-Studio/crates/music-server/src/score/instrumental.rs`.
    """
    if end <= start:
        return []
    if not cutouts:
        return [(start, end)]

    pieces: list[tuple[Fraction, Fraction]] = []
    cur = start
    for cs, ce in cutouts:
        if ce <= cur:
            continue
        if cs >= end:
            break
        if cs > cur:
            pieces.append((cur, min(cs, end)))
        cur = max(cur, ce)
        if cur >= end:
            break
    if cur < end:
        pieces.append((cur, end))
    return pieces


def _apply_inline_field_state(
    field_text: str,
    active_unit_len: Fraction,
    cur_key_sig: dict[str, str],
    merged_acc: dict[str, str],
) -> tuple[Fraction, dict[str, str]]:
    """Update serializer unit length / key signature state when emitting an inline field."""
    if len(field_text) >= 4 and field_text.startswith("[") and field_text.endswith("]"):
        inner = field_text[1:-1]
        if len(inner) >= 2 and inner[1] == ":":
            fkey = inner[0].upper()
            fval = inner[2:]
            if fkey == "L":
                parsed_l = _parse_unit_length(fval)
                if parsed_l is not None:
                    active_unit_len = parsed_l
            elif fkey == "K":
                cur_key_sig = _parse_key_signature(fval)
                merged_acc.clear()
    return active_unit_len, cur_key_sig


def _serialize_vocal_bar(bar: ParsedBar, target_len: Fraction) -> str:
    """Rewrite a V: Vocal bar keeping all chord symbols & inline fields at exact offsets."""
    if not bar.chords and not bar.inline_fields:
        if bar.is_whole_rest:
            return "Z"
        return f"z{_format_abc_duration(target_len)}"

    if not bar.chords and bar.is_whole_rest and all(f.offset == 0 for f in bar.inline_fields):
        return "".join(f.text for f in bar.inline_fields) + "Z"

    # Merge inline fields (first at equal offset) and chords by offset
    events_by_off: dict[Fraction, tuple[list[str], list[str]]] = {}
    for fld in bar.inline_fields:
        clamped = min(fld.offset, target_len)
        bucket = events_by_off.setdefault(clamped, ([], []))
        bucket[0].append(fld.text)
    for ch in bar.chords:
        clamped = min(ch.offset, target_len)
        bucket = events_by_off.setdefault(clamped, ([], []))
        bucket[1].append(ch.text)

    tokens: list[str] = []
    cursor = Fraction(0)
    active_unit_len = bar.unit_len
    dummy_key = dict(bar.key_sig)
    dummy_acc: dict[str, str] = {}

    for off in sorted(events_by_off.keys()):
        if off > cursor:
            scale = active_unit_len / bar.unit_len
            tokens.append(f"z{_format_abc_duration((off - cursor) / scale)}")
            cursor = off
        flds, chds = events_by_off[off]
        for ft in flds:
            tokens.append(ft)
            active_unit_len, dummy_key = _apply_inline_field_state(ft, active_unit_len, dummy_key, dummy_acc)
        tokens.extend(chds)

    if cursor < target_len:
        scale = active_unit_len / bar.unit_len
        tokens.append(f"z{_format_abc_duration((target_len - cursor) / scale)}")
    return "".join(tokens)


def _render_note_pitch(
    note: NoteEvent,
    merged_acc: dict[str, str],
    key_sig: dict[str, str],
) -> str:
    """Render a note or bracket chord with per-bar accidental scoping."""
    if not note.accidentals:
        return note.pitch

    def _fmt_head(explicit_acc: str, pitch_key: str, eff_acc: str) -> str:
        default_acc = key_sig.get(pitch_key[0].upper(), "=")
        current_acc = merged_acc.get(pitch_key, default_acc)
        if eff_acc != current_acc:
            out_acc = eff_acc
            merged_acc[pitch_key] = eff_acc
        else:
            out_acc = explicit_acc
            if explicit_acc:
                merged_acc[pitch_key] = explicit_acc
        return f"{out_acc}{pitch_key}"

    if note.is_chord:
        return "[" + "".join(_fmt_head(ea, pk, ef) for ea, pk, ef in note.accidentals) + "]"
    ea, pk, ef = note.accidentals[0]
    return _fmt_head(ea, pk, ef)


def _notes_same_effective_pitch(a: NoteEvent, b: NoteEvent) -> bool:
    if a.accidentals and b.accidentals:
        return tuple((pk, ef) for _, pk, ef in a.accidentals) == tuple((pk, ef) for _, pk, ef in b.accidentals)
    return a.pitch == b.pitch


def _serialize_ins_bar(
    notes: list[NoteEvent],
    target_len: Fraction,
    *,
    preserve_whole_rest: bool = False,
    inline_fields: list[InlineField] | None = None,
    bar_unit_len: Fraction = Fraction(1, 16),
    key_sig: dict[str, str] | None = None,
) -> str:
    """Serialize a monophonic V: Ins bar with exact rests, inline fields, and bar accidental scoping."""
    fields = sorted(inline_fields or [], key=lambda f: f.offset)
    if not notes:
        if not fields:
            return "Z" if preserve_whole_rest else f"z{_format_abc_duration(target_len)}"
        if preserve_whole_rest and all(f.offset == 0 for f in fields):
            return "".join(f.text for f in fields) + "Z"
        tokens_empty: list[str] = []
        cursor_e = Fraction(0)
        active_ul = bar_unit_len
        ks_e = dict(key_sig) if key_sig is not None else _default_key_sig()
        acc_e: dict[str, str] = {}
        for fld in fields:
            f_off = min(fld.offset, target_len)
            if f_off > cursor_e:
                scale = active_ul / bar_unit_len
                tokens_empty.append(f"z{_format_abc_duration((f_off - cursor_e) / scale)}")
                cursor_e = f_off
            tokens_empty.append(fld.text)
            active_ul, ks_e = _apply_inline_field_state(fld.text, active_ul, ks_e, acc_e)
        if cursor_e < target_len:
            scale = active_ul / bar_unit_len
            tokens_empty.append(f"z{_format_abc_duration((target_len - cursor_e) / scale)}")
        return "".join(tokens_empty)

    ordered = sorted(notes, key=lambda n: (n.start, n.pitch))
    tokens: list[str] = []
    cursor = Fraction(0)
    active_unit_len = bar_unit_len
    cur_key_sig = dict(key_sig) if key_sig is not None else _default_key_sig()
    merged_acc: dict[str, str] = {}
    field_idx = 0
    num_fields = len(fields)

    for idx, note in enumerate(ordered):
        s = max(note.start, cursor)
        e = note.end
        if e <= s:
            continue
        while field_idx < num_fields and min(fields[field_idx].offset, target_len) <= s:
            f_off = min(fields[field_idx].offset, target_len)
            if f_off > cursor:
                scale = active_unit_len / bar_unit_len
                tokens.append(f"z{_format_abc_duration((f_off - cursor) / scale)}")
                cursor = f_off
            ft = fields[field_idx].text
            tokens.append(ft)
            active_unit_len, cur_key_sig = _apply_inline_field_state(ft, active_unit_len, cur_key_sig, merged_acc)
            field_idx += 1
        if s > cursor:
            scale = active_unit_len / bar_unit_len
            tokens.append(f"z{_format_abc_duration((s - cursor) / scale)}")
            cursor = s
        scale = active_unit_len / bar_unit_len
        dur = (e - s) / scale
        # Keep tie only if followed immediately by same-pitch note or ending cleanly at barline
        keep_tie = False
        if note.tied:
            if idx + 1 < len(ordered):
                nxt = ordered[idx + 1]
                if nxt.start == e and _notes_same_effective_pitch(note, nxt):
                    keep_tie = True
            elif e == target_len:
                keep_tie = True
        tie_str = "-" if keep_tie else ""
        rendered_pitch = _render_note_pitch(note, merged_acc, cur_key_sig)
        tokens.append(f"{rendered_pitch}{_format_abc_duration(dur)}{tie_str}")
        cursor = e

    while field_idx < num_fields:
        f_off = max(cursor, min(fields[field_idx].offset, target_len))
        if f_off > cursor:
            scale = active_unit_len / bar_unit_len
            tokens.append(f"z{_format_abc_duration((f_off - cursor) / scale)}")
            cursor = f_off
        ft = fields[field_idx].text
        tokens.append(ft)
        active_unit_len, cur_key_sig = _apply_inline_field_state(ft, active_unit_len, cur_key_sig, merged_acc)
        field_idx += 1

    if cursor < target_len:
        scale = active_unit_len / bar_unit_len
        tokens.append(f"z{_format_abc_duration((target_len - cursor) / scale)}")
    return "".join(tokens)


def _apply_header_directive(
    line: str,
    meter: Fraction,
    unit_len: Fraction,
    bar_ticks: Fraction,
    key_sig: dict[str, str],
) -> tuple[Fraction, Fraction, Fraction, dict[str, str]]:
    m_hdr = _HEADER_FIELD_RE.match(line)
    if not m_hdr:
        return meter, unit_len, bar_ticks, key_sig
    fkey, fval = m_hdr.group(1), m_hdr.group(2)
    if fkey == "M":
        parsed_m = _parse_meter(fval)
        if parsed_m is not None:
            meter = parsed_m
            bar_ticks = meter / unit_len
    elif fkey == "L":
        parsed_l = _parse_unit_length(fval)
        if parsed_l is not None:
            unit_len = parsed_l
            bar_ticks = meter / unit_len
    elif fkey == "K":
        key_sig = _parse_key_signature(fval)
    return meter, unit_len, bar_ticks, key_sig


def _parse_block_bars(block: _VoiceBlock) -> tuple[list[ParsedBar], list[tuple[str, Any]]]:
    """Parse all music lines in a `_VoiceBlock` into a flat bar list + line layout."""
    all_bars: list[ParsedBar] = []
    line_layout: list[tuple[str, Any]] = []
    cur_meter = block.meter
    cur_unit_len = block.unit_len
    cur_bar_ticks = block.bar_ticks
    cur_key_sig = dict(block.key_sig)

    for ekind, eline in block.entries:
        if ekind == "directive":
            cur_meter, cur_unit_len, cur_bar_ticks, cur_key_sig = _apply_header_directive(
                eline, cur_meter, cur_unit_len, cur_bar_ticks, cur_key_sig
            )
            line_layout.append(("directive", eline))
            continue
        raw_bars = _split_music_line_into_bars(eline)
        line_bar_total = 0
        for leading, body, closing in raw_bars:
            parsed, cur_meter, cur_unit_len, cur_bar_ticks, cur_key_sig = _parse_bar_events(
                body,
                bar_ticks=cur_bar_ticks,
                meter=cur_meter,
                leading_barline=leading,
                closing_barline=closing,
                unit_len=cur_unit_len,
                key_sig=cur_key_sig,
            )
            all_bars.extend(parsed)
            line_bar_total += len(parsed)
        if line_bar_total > 0:
            line_layout.append(("bars", line_bar_total))
    return all_bars, line_layout


def _format_bars_into_lines(
    bar_strings: list[tuple[str, str, str]],
    line_layout: list[tuple[str, Any]],
) -> list[str]:
    """Assemble `(leading_barline, body, closing_barline)` bars and directives back into lines."""
    if not bar_strings and not line_layout:
        return []
    out_lines: list[str] = []
    idx = 0
    total = len(bar_strings)
    for lkind, lval in line_layout:
        if lkind == "directive":
            out_lines.append(str(lval))
            continue
        cnt = int(lval)
        if idx >= total:
            break
        chunk = bar_strings[idx : idx + cnt]
        idx += cnt
        out_lines.append("".join(f"{ld}{bd}{cl}" for ld, bd, cl in chunk))
    if idx < total:
        chunk = bar_strings[idx:]
        tail = "".join(f"{ld}{bd}{cl}" for ld, bd, cl in chunk)
        if out_lines and not _HEADER_FIELD_RE.match(out_lines[-1]):
            out_lines[-1] += tail
        else:
            out_lines.append(tail)
    return out_lines


def _find_unquoted_inline_voices(line: str) -> list[re.Match[str]]:
    """Find all `[V:...]` tokens outside double quotes and before any `%` comment."""
    matches: list[re.Match[str]] = []
    in_quote = False
    n = len(line)
    i = 0
    while i < n:
        ch = line[i]
        if ch == "\\" and in_quote and i + 1 < n:
            i += 2
            continue
        if ch == '"':
            in_quote = not in_quote
            i += 1
            continue
        if not in_quote:
            if ch == "%":
                break
            if ch == "[":
                m = _ANY_INLINE_VOICE_RE.match(line, i)
                if m:
                    matches.append(m)
                    i = m.end()
                    continue
        i += 1
    return matches


def _extract_body_items(
    body_lines: list[str],
    initial_meter: Fraction,
    initial_unit_len: Fraction,
    initial_key_sig: dict[str, str] | None = None,
) -> tuple[list[tuple[str, Any]], list[str]]:
    """Split ABC body lines into ordered `('raw', line)` and `('voice', _VoiceBlock)` items."""
    items: list[tuple[str, Any]] = []
    sections: list[str] = []
    meter = initial_meter
    unit_len = initial_unit_len
    bar_ticks = meter / unit_len
    key_sig = dict(initial_key_sig) if initial_key_sig is not None else _default_key_sig()

    current_block: _VoiceBlock | None = None
    in_lyrics = False
    in_vocal_lyrics = False
    voice_state: dict[str, tuple[Fraction, Fraction, dict[str, str]]] = {}

    def _flush() -> None:
        nonlocal current_block, meter, unit_len, bar_ticks, key_sig
        if current_block is not None:
            # Pop trailing mid-block directives that had no subsequent music lines
            trailing_dirs: list[str] = []
            while current_block.entries and current_block.entries[-1][0] == "directive":
                trailing_dirs.append(current_block.entries.pop()[1])
            items.append(("voice", current_block))
            for dline in reversed(trailing_dirs):
                meter, unit_len, bar_ticks, key_sig = _apply_header_directive(
                    dline, meter, unit_len, bar_ticks, key_sig
                )
                voice_state.clear()
                items.append(("raw", dline))
            current_block = None

    def _is_vocal_context() -> bool:
        if current_block is not None:
            return current_block.voice == "vocal"
        return bool(items) and items[-1][0] == "voice" and items[-1][1].voice == "vocal"

    for line in body_lines:
        stripped = line.strip()

        # Blank line terminates any standalone voice block and is preserved verbatim
        if not stripped:
            in_lyrics = False
            in_vocal_lyrics = False
            _flush()
            items.append(("raw", line))
            continue

        # Comment line (`% intro`, `% verse`, explanatory comments, `%%...`)
        if stripped.startswith("%"):
            in_lyrics = False
            in_vocal_lyrics = False
            _flush()
            if _is_section_comment(line):
                sec_name = stripped.lstrip("%").strip()
                if sec_name:
                    sections.append(sec_name)
            items.append(("raw", line))
            continue

        # Lyric continuation lines (`+: ...`) immediately following `w:`/`W:`
        if _LYRIC_CONT_RE.match(line):
            if in_lyrics:
                if in_vocal_lyrics:
                    continue
                _flush()
                items.append(("raw", line))
                continue
            _flush()
            items.append(("raw", line))
            continue

        # Lyric field lines (`w:`, `W:`)
        if _LYRIC_FIELD_RE.match(line):
            in_lyrics = True
            in_vocal_lyrics = _is_vocal_context()
            if in_vocal_lyrics:
                continue
            _flush()
            items.append(("raw", line))
            continue

        # `$` lyric comment lines
        if _LYRIC_DOLLAR_RE.match(line):
            in_lyrics = False
            in_vocal_lyrics = False
            if _is_vocal_context():
                continue
            _flush()
            items.append(("raw", line))
            continue

        # Any other line resets lyric continuation tracking
        in_lyrics = False
        in_vocal_lyrics = False

        # Standalone voice switch `V: Vocal` / `V: Ins`
        m_voice = _VOICE_LINE_RE.match(line)
        if m_voice:
            _flush()
            vname = m_voice.group(1).strip().lower()
            vm, vul, vks = voice_state.get(vname, (meter, unit_len, key_sig))
            current_block = _VoiceBlock(
                voice=vname,
                style="standalone",
                header_line=line,
                entries=[],
                bar_ticks=vm / vul,
                meter=vm,
                unit_len=vul,
                key_sig=dict(vks),
            )
            continue

        # One or more inline voice prefixes `[V: Vocal] ... [V: Ins] ...`
        inline_matches = _find_unquoted_inline_voices(line)
        if inline_matches:
            before = line[: inline_matches[0].start()]
            if before.strip():
                if current_block is not None:
                    current_block.entries.append(("music", before.rstrip()))
                else:
                    items.append(("raw", before.rstrip()))
            _flush()
            for idx_m, m_in in enumerate(inline_matches):
                prefix = line[: m_in.end()] if (idx_m == 0 and not before.strip()) else m_in.group(0)
                vname = m_in.group(1).strip().lower()
                vm, vul, vks = voice_state.get(vname, (meter, unit_len, key_sig))
                seg_end = inline_matches[idx_m + 1].start() if idx_m + 1 < len(inline_matches) else len(line)
                rest = line[m_in.end() : seg_end].strip()
                blk = _VoiceBlock(
                    voice=vname,
                    style="inline",
                    header_line=prefix,
                    entries=[("music", rest)] if rest else [],
                    bar_ticks=vm / vul,
                    meter=vm,
                    unit_len=vul,
                    key_sig=dict(vks),
                )
                items.append(("voice", blk))
            continue

        # Mid-body header field (`M:`, `L:`, `Q:`, `K:` preserve active_voice; `P:`, `T:`, `X:`, `I:` flush)
        m_hdr = _HEADER_FIELD_RE.match(line)
        if m_hdr and m_hdr.group(1) in ("M", "L", "Q", "K", "P", "T", "X", "I"):
            fkey = m_hdr.group(1)
            if fkey in ("M", "L", "Q", "K") and current_block is not None:
                if not current_block.entries:
                    # Leading directive right after `V: ...` before music lines
                    nm, nul, nbt, nks = _apply_header_directive(
                        line,
                        current_block.meter,
                        current_block.unit_len,
                        current_block.bar_ticks,
                        dict(current_block.key_sig),
                    )
                    current_block.leading_directives.append(line)
                    current_block.meter = nm
                    current_block.unit_len = nul
                    current_block.bar_ticks = nbt
                    current_block.key_sig = dict(nks)
                    meter, unit_len, bar_ticks, key_sig = nm, nul, nbt, dict(nks)
                    voice_state.clear()
                    voice_state[current_block.voice] = (nm, nul, dict(nks))
                else:
                    # Mid-block directive after music lines: keep active_voice, update this voice's state
                    vm, vul, vks = voice_state.get(
                        current_block.voice,
                        (current_block.meter, current_block.unit_len, dict(current_block.key_sig)),
                    )
                    nm, nul, _, nks = _apply_header_directive(line, vm, vul, vm / vul, dict(vks))
                    voice_state[current_block.voice] = (nm, nul, dict(nks))
                    current_block.entries.append(("directive", line))
                continue
            _flush()
            meter, unit_len, bar_ticks, key_sig = _apply_header_directive(
                line, meter, unit_len, bar_ticks, key_sig
            )
            voice_state.clear()
            items.append(("raw", line))
            continue

        # Regular music line inside current standalone voice block (or unvoiced raw line)
        if current_block is not None:
            current_block.entries.append(("music", line))
        else:
            items.append(("raw", line))

    _flush()
    return items, sections


def _split_header_and_body(abc: str) -> tuple[list[str], list[str], Fraction, Fraction, dict[str, str], bool]:
    """Split ABC score into header lines (through first K:) and body lines."""
    lines = abc.splitlines()
    header_lines: list[str] = []
    body_start = 0

    meter = Fraction(4, 4)
    unit_len: Fraction | None = None
    key_sig = _default_key_sig()
    has_ins_header = False

    # Locate the first K: header line
    k_index = -1
    for i, line in enumerate(lines):
        m = _HEADER_FIELD_RE.match(line)
        if m and m.group(1) == "K":
            k_index = i
            break

    if k_index != -1:
        header_lines = lines[: k_index + 1]
        body_start = k_index + 1
    else:
        # No K: header — take contiguous leading header lines (excluding body voice music)
        idx = 0
        while idx < len(lines):
            ln = lines[idx]
            if not ln.strip() or ln.strip().startswith("%"):
                idx += 1
                continue
            m = _HEADER_FIELD_RE.match(ln)
            if m and m.group(1) in ("X", "T", "C", "O", "M", "L", "Q", "P", "R", "S", "Z", "N", "B", "D", "F", "G", "H", "I"):
                idx += 1
                continue
            break
        header_lines = lines[:idx]
        body_start = idx

    for ln in header_lines:
        m = _HEADER_FIELD_RE.match(ln)
        if not m:
            continue
        fkey, fval = m.group(1), m.group(2)
        if fkey == "M":
            parsed_m = _parse_meter(fval)
            if parsed_m is not None:
                meter = parsed_m
        elif fkey == "L":
            parsed_l = _parse_unit_length(fval)
            if parsed_l is not None:
                unit_len = parsed_l
        elif fkey == "K":
            key_sig = _parse_key_signature(fval)
        elif fkey == "V":
            mv = _VOICE_LINE_RE.match(ln)
            if mv and mv.group(1).strip().lower() == "ins":
                has_ins_header = True

    # ABC 2.1 default L: 1/8 when M >= 3/4, 1/16 when M < 3/4
    if unit_len is None:
        unit_len = Fraction(1, 8) if meter >= Fraction(3, 4) else Fraction(1, 16)

    body_lines = lines[body_start:]
    return header_lines, body_lines, meter, unit_len, key_sig, has_ins_header


def has_vocal_melody(abc: str) -> bool:
    """Return True iff `V: Vocal` contains at least one pitched melody note (A-Ga-g)."""
    if not isinstance(abc, str) or not abc.strip():
        return False

    _, body_lines, meter, unit_len, key_sig, _ = _split_header_and_body(abc)
    items, _ = _extract_body_items(body_lines, meter, unit_len, key_sig)
    for kind, obj in items:
        if kind != "voice" or obj.voice != "vocal":
            continue
        bars, _ = _parse_block_bars(obj)
        for bar in bars:
            if bar.notes:
                return True
    return False


def _render_voice_block(block: _VoiceBlock, formatted_lines: list[str]) -> list[str]:
    if block.style == "inline":
        if not formatted_lines:
            return [block.header_line]
        out = [f"{block.header_line} {formatted_lines[0]}"]
        out.extend(formatted_lines[1:])
        return out
    return [block.header_line, *block.leading_directives, *formatted_lines]


def _make_ins_block_like(vocal_block: _VoiceBlock) -> _VoiceBlock:
    if vocal_block.style == "inline":
        return _VoiceBlock(
            voice="ins",
            style="inline",
            header_line="[V: Ins]",
            entries=[],
            bar_ticks=vocal_block.bar_ticks,
            meter=vocal_block.meter,
            unit_len=vocal_block.unit_len,
            key_sig=dict(vocal_block.key_sig),
        )
    return _VoiceBlock(
        voice="ins",
        style="standalone",
        header_line="V: Ins",
        entries=[],
        bar_ticks=vocal_block.bar_ticks,
        meter=vocal_block.meter,
        unit_len=vocal_block.unit_len,
        key_sig=dict(vocal_block.key_sig),
        leading_directives=list(vocal_block.leading_directives),
    )


def transfer_vocal_to_ins(abc: str, *, overlap: str = "vocal") -> dict[str, Any]:
    """Transfer pitched melody notes from `V: Vocal` to `V: Ins` while preserving chords.

    Args:
        abc: Input ABC notation score string.
        overlap: Conflict resolution mode when `V: Vocal` overlaps existing `V: Ins` notes:
            - ``"vocal"`` (default): Vocal wins; overlapping `V: Ins` notes are trimmed/split or dropped.
            - ``"error"``: Raise ``ValueError`` if any `V: Vocal` note overlaps an existing `V: Ins` note.

    Returns:
        Dict with keys: ``abc``, ``moved``, ``trimmed``, ``dropped``, ``chords_kept``,
        ``vocal_notes_before``, ``sections``, ``already_instrumental``.
    """
    if not isinstance(abc, str) or not abc.strip():
        raise ValueError("ABC score must be a non-empty string.")
    if overlap not in ("vocal", "error"):
        raise ValueError(f"Unsupported overlap mode {overlap!r}; expected 'vocal' or 'error'.")

    trailing_newline = abc.endswith("\n")
    header_lines, body_lines, meter, unit_len, key_sig, has_ins_header = _split_header_and_body(abc)
    items, sections = _extract_body_items(body_lines, meter, unit_len, key_sig)

    # First pass: inspect all V: Vocal blocks to count melody notes and chords
    vocal_notes_before = 0
    chords_if_already_inst = 0
    for kind, obj in items:
        if kind == "voice" and obj.voice == "vocal":
            v_bars, _ = _parse_block_bars(obj)
            for vb in v_bars:
                vocal_notes_before += len(vb.notes)
                chords_if_already_inst += len(vb.chords)

    if vocal_notes_before == 0:
        # Already instrumental: preserve original ABC verbatim except stripping stray w:/+:/$ lyric lines in V: Vocal
        rebuilt_lines: list[str] = list(header_lines)
        for kind, obj in items:
            if kind == "raw":
                rebuilt_lines.append(obj)
            else:
                raw_lines = [eline for _, eline in obj.entries]
                rebuilt_lines.extend(_render_voice_block(obj, raw_lines))
        output_abc = "\n".join(rebuilt_lines) + ("\n" if trailing_newline else "")
        return {
            "abc": output_abc,
            "moved": 0,
            "trimmed": 0,
            "dropped": 0,
            "chords_kept": chords_if_already_inst,
            "vocal_notes_before": 0,
            "sections": sections,
            "already_instrumental": True,
        }

    # Ensure V: Ins voice declaration exists in header before K:
    out_header = list(header_lines)
    if not has_ins_header:
        k_pos = next(
            (i for i, ln in enumerate(out_header) if _HEADER_FIELD_RE.match(ln) and _HEADER_FIELD_RE.match(ln).group(1) == "K"),
            None,
        )
        if k_pos is not None:
            out_header.insert(k_pos, DEFAULT_INS_VOICE_HEADER)
        else:
            out_header.append(DEFAULT_INS_VOICE_HEADER)

    moved = 0
    trimmed = 0
    dropped = 0
    chords_kept = 0

    def _transfer_pair(
        vocal_blk: _VoiceBlock,
        ins_blk: _VoiceBlock | None,
    ) -> tuple[list[str], list[str], _VoiceBlock]:
        nonlocal moved, trimmed, dropped, chords_kept

        v_bars, v_line_layout = _parse_block_bars(vocal_blk)
        if ins_blk is not None:
            i_bars, i_line_layout = _parse_block_bars(ins_blk)
            target_ins_blk = ins_blk
        else:
            i_bars, i_line_layout = [], []
            target_ins_blk = _make_ins_block_like(vocal_blk)

        bar_count = max(len(v_bars), len(i_bars))
        new_v_bars: list[tuple[str, str, str]] = []
        new_i_bars: list[tuple[str, str, str]] = []

        for idx in range(bar_count):
            vb = (
                v_bars[idx]
                if idx < len(v_bars)
                else ParsedBar(
                    notes=[],
                    chords=[],
                    duration=i_bars[idx].bar_ticks if idx < len(i_bars) else vocal_blk.bar_ticks,
                    leading_barline="",
                    closing_barline=i_bars[idx].closing_barline if idx < len(i_bars) else "|",
                    is_whole_rest=True,
                    bar_ticks=i_bars[idx].bar_ticks if idx < len(i_bars) else vocal_blk.bar_ticks,
                    unit_len=i_bars[idx].unit_len if idx < len(i_bars) else vocal_blk.unit_len,
                    key_sig=dict(i_bars[idx].key_sig) if idx < len(i_bars) else dict(vocal_blk.key_sig),
                )
            )
            ib = (
                i_bars[idx]
                if idx < len(i_bars)
                else ParsedBar(
                    notes=[],
                    chords=[],
                    duration=vb.bar_ticks,
                    leading_barline=vb.leading_barline,
                    closing_barline=vb.closing_barline,
                    is_whole_rest=True,
                    inline_fields=list(vb.inline_fields),
                    bar_ticks=vb.bar_ticks,
                    unit_len=vb.unit_len,
                    key_sig=dict(vb.key_sig),
                )
            )

            # Determine exact target duration for vocal and ins aligned bars
            v_active = bool(vb.notes or vb.chords or not vb.is_whole_rest)
            i_active = bool(ib.notes or not ib.is_whole_rest)
            v_dur = vb.duration if v_active else vb.bar_ticks
            i_dur = ib.duration if i_active else ib.bar_ticks

            # Rescale vocal notes into ins unit length if the two bars use different L: values
            scale_v_to_i = vb.unit_len / ib.unit_len if ib.unit_len > 0 else Fraction(1, 1)
            v_notes_in_i = (
                [
                    NoteEvent(
                        pitch=n.pitch,
                        start=n.start * scale_v_to_i,
                        end=n.end * scale_v_to_i,
                        tied=n.tied,
                        accidentals=n.accidentals,
                        is_chord=n.is_chord,
                    )
                    for n in vb.notes
                ]
                if scale_v_to_i != 1
                else list(vb.notes)
            )

            if vb.is_whole_rest and ib.is_whole_rest:
                v_target_len = vb.bar_ticks
                i_target_len = ib.bar_ticks
            elif ib.is_whole_rest and not vb.is_whole_rest:
                v_target_len = v_dur
                i_target_len = v_dur * scale_v_to_i
            elif vb.is_whole_rest and not ib.is_whole_rest:
                i_target_len = i_dur
                v_target_len = i_dur / scale_v_to_i
            else:
                i_target_len = max(i_dur, v_dur * scale_v_to_i)
                v_target_len = max(v_dur, i_dur / scale_v_to_i)

            chords_kept += len(vb.chords)
            moved += len(vb.notes)

            vocal_intervals = _merge_intervals([(n.start, n.end) for n in v_notes_in_i])
            surviving_ins: list[NoteEvent] = []

            for inote in ib.notes:
                rem = _outside(inote.start, inote.end, vocal_intervals)
                if not rem:
                    if overlap == "error":
                        raise ValueError(
                            f"Overlap detected between V: Vocal and V: Ins on bar {idx + 1} "
                            f"(Ins note {inote.pitch} [{inote.start}, {inote.end}) fully covered)."
                        )
                    dropped += 1
                    continue
                if len(rem) == 1 and rem[0] == (inote.start, inote.end):
                    surviving_ins.append(inote)
                else:
                    if overlap == "error":
                        raise ValueError(
                            f"Overlap detected between V: Vocal and V: Ins on bar {idx + 1} "
                            f"(Ins note {inote.pitch} [{inote.start}, {inote.end}) partially covered)."
                        )
                    trimmed += 1
                    for seg_start, seg_end in rem:
                        # Only preserve original tie if this fragment still ends at the original end
                        frag_tied = inote.tied and (seg_end == inote.end)
                        surviving_ins.append(
                            NoteEvent(
                                pitch=inote.pitch,
                                start=seg_start,
                                end=seg_end,
                                tied=frag_tied,
                                accidentals=inote.accidentals,
                                is_chord=inote.is_chord,
                            )
                        )

            combined_ins = surviving_ins + v_notes_in_i

            v_text = _serialize_vocal_bar(vb, v_target_len)
            i_text = _serialize_ins_bar(
                combined_ins,
                i_target_len,
                preserve_whole_rest=(ib.is_whole_rest and not v_notes_in_i),
                inline_fields=ib.inline_fields,
                bar_unit_len=ib.unit_len,
                key_sig=ib.key_sig,
            )

            new_v_bars.append((vb.leading_barline, v_text, vb.closing_barline))
            new_i_bars.append((ib.leading_barline, i_text, ib.closing_barline))

        eff_v_layout = v_line_layout or ([("bars", len(new_v_bars))] if new_v_bars else [])
        eff_i_layout = i_line_layout or eff_v_layout
        v_lines = _format_bars_into_lines(new_v_bars, eff_v_layout)
        i_lines = _format_bars_into_lines(new_i_bars, eff_i_layout)
        return v_lines, i_lines, target_ins_blk

    # Walk body items, pairing V: Vocal and V: Ins blocks (skipping blank lines and non-section comments)
    out_body: list[str] = []
    idx = 0
    total_items = len(items)
    while idx < total_items:
        kind, obj = items[idx]
        if kind == "raw":
            out_body.append(obj)
            idx += 1
            continue

        assert isinstance(obj, _VoiceBlock)
        if obj.voice not in ("vocal", "ins"):
            # Preserve any non-Vocal/non-Ins voice verbatim
            raw_other = [eline for _, eline in obj.entries]
            out_body.extend(_render_voice_block(obj, raw_other))
            idx += 1
            continue

        # Look ahead past blank lines and non-section comments to find a paired companion voice
        look = idx + 1
        raw_between: list[str] = []
        while look < total_items and items[look][0] == "raw":
            raw_line = str(items[look][1])
            stripped_raw = raw_line.strip()
            if not stripped_raw or (stripped_raw.startswith("%") and not _is_section_comment(raw_line)):
                raw_between.append(raw_line)
                look += 1
                continue
            break

        companion = items[look][1] if (look < total_items and items[look][0] == "voice") else None

        if obj.voice == "vocal":
            if isinstance(companion, _VoiceBlock) and companion.voice == "ins":
                v_lines, i_lines, ins_blk = _transfer_pair(obj, companion)
                out_body.extend(_render_voice_block(obj, v_lines))
                out_body.extend(raw_between)
                out_body.extend(_render_voice_block(ins_blk, i_lines))
                idx = look + 1
            else:
                # Standalone V: Vocal block without matching V: Ins -> synthesize V: Ins block
                v_lines, i_lines, ins_blk = _transfer_pair(obj, None)
                out_body.extend(_render_voice_block(obj, v_lines))
                out_body.extend(_render_voice_block(ins_blk, i_lines))
                idx += 1
            continue

        if obj.voice == "ins":
            if isinstance(companion, _VoiceBlock) and companion.voice == "vocal":
                # Reversed order (V: Ins followed by V: Vocal): preserve original voice order
                v_lines, i_lines, ins_blk = _transfer_pair(companion, obj)
                out_body.extend(_render_voice_block(ins_blk, i_lines))
                out_body.extend(raw_between)
                out_body.extend(_render_voice_block(companion, v_lines))
                idx = look + 1
            else:
                # Unpaired V: Ins block: preserve verbatim
                raw_ins = [eline for _, eline in obj.entries]
                out_body.extend(_render_voice_block(obj, raw_ins))
                idx += 1
            continue

    output_abc = "\n".join(out_header + out_body) + ("\n" if trailing_newline else "")
    return {
        "abc": output_abc,
        "moved": moved,
        "trimmed": trimmed,
        "dropped": dropped,
        "chords_kept": chords_kept,
        "vocal_notes_before": vocal_notes_before,
        "sections": sections,
        "already_instrumental": False,
    }


# ---------------------------------------------------------------------------
# Shared Vocal <-> Instrumental prompt transformation helpers (used by worker & CLI)
# ---------------------------------------------------------------------------

_CJK_RE = re.compile(r"[\u3400-\u4dbf\u4e00-\u9fff\uf900-\ufaff]")

_EN_INSTRUMENTAL_PHRASE_RE = re.compile(
    r"\b(?:purely\s+instrumental|instrumental\s+only|instrumental|"
    r"no\s+vocals?|without\s+vocals?|no\s+singing|without\s+singing|no\s+voice|without\s+voice)\b",
    re.IGNORECASE,
)

_ZH_INSTRUMENTAL_PHRASE_RE = re.compile(
    r"(?:纯音乐\s*[（(]\s*无人声\s*[）)]|纯音乐|纯器乐|无声乐|无人声|没有人声|不含人声|纯伴奏)"
)

_EN_VOCAL_MOD = (
    r"(?:soaring|expressive|clear|warm|bright|emotional|soft|powerful|intimate|airy|breathy|"
    r"haunting|ethereal|soulful|smooth|raw|passionate|tender|sweet|operatic|dramatic|epic|"
    r"rich|deep|high|low|gentle|energetic|melodic|lyrical|angelic|whispered|spoken|sung|"
    r"mandarin\s+chinese|chinese|english|japanese|korean|"
    r"lead|backing|background|female|male|duet|solo|choral|pop|mandopop|rock|folk|indie|jazz|classical|gospel)"
)

_EN_VOCAL_HEAD = (
    r"(?:vocals?|vocalists?|singing|singers?|chanting|chants?|choirs?|"
    r"falsettos?|lyrics|sung|voices?|"
    r"soprano(?!\s+(?:sax(?:ophone)?|recorder|ukulele|cornet|glockenspiel)\b)|"
    r"alto(?!\s+(?:sax(?:ophone)?|flute|recorder|clarinet|horn|trombone|viol|gamba)\b)|"
    r"tenor(?!\s+(?:sax(?:ophone)?|banjo|ukulele|horn|trombone|drum|recorder)\b)|"
    r"baritone(?!\s+(?:sax(?:ophone)?|guitar|horn|ukulele|euphonium)\b)|"
    r"vocal)"
)

_EN_VOCAL_TAIL = (
    r"(?:\s+(?:melody|melodies|line|lines|harmony|harmonies|part|parts|"
    r"vocals?|vocalists?|singing|chant|chants|solo|performance|delivery|arrangement|track|tracks|halo))*"
)

_EN_VOCAL_CORE = rf"(?:{_EN_VOCAL_MOD}(?:[\s\-/]+))*{_EN_VOCAL_HEAD}{_EN_VOCAL_TAIL}"

_EN_VOCAL_WITH_AND_RE = re.compile(
    rf"\b(with|featuring|feat\.?)\s+{_EN_VOCAL_CORE}\s+and\s+",
    re.IGNORECASE,
)
_EN_VOCAL_AND_RE = re.compile(
    rf"\band\s+{_EN_VOCAL_CORE}\b",
    re.IGNORECASE,
)
_EN_VOCAL_PHRASE_RE = re.compile(
    rf"\b(?:(?:with|featuring|feat\.?)\s+)?{_EN_VOCAL_CORE}\b",
    re.IGNORECASE,
)

_ZH_VOCAL_FIELD_RE = re.compile(r"人声设定\s*[:：][^；。，,]*")
_ZH_VOCAL_PHRASE_RE = re.compile(
    r"(?:带有|包含|加入|搭配|配以)?"
    r"(?:富有|深情|清亮|清澈|高亢|温柔|空灵|抒情|戏腔|国风|流行|现代|中文|英文|华语|"
    r"男|女|双人|多声部|主|和声|伴唱|领唱|美声|摇滚|说唱|磁性|甜美|苍凉|浑厚|高音|低音|童声)*"
    r"(?:人声旋律|人声演唱|主唱人声|女声主唱|男声主唱|女声独唱|男声独唱|人声合唱|人声伴唱|合唱团|"
    r"人声|主唱|唱词|独唱|合唱|女声|男声|演唱|歌唱|歌声|唱腔|领唱|伴唱|戏腔|歌手|声乐)"
)


def _clean_prompt_punctuation(text: str) -> str:
    """Collapse dangling connectors, empty parentheses, and duplicate EN/ZH punctuation."""
    s = text
    # Remove empty brackets/parentheses left behind after stripping terms
    s = re.sub(r"[（(]\s*[）)]", "", s)
    # Remove dangling English connectors before punctuation or end-of-string
    s = re.sub(r"\b(?:with|and|featuring|feat\.?)\s*(?=[,;.]|$)", "", s, flags=re.IGNORECASE)
    # Remove dangling English connectors right after opening punctuation
    s = re.sub(r"(?:^|(?<=[,;.]))\s*(?:and|with|featuring|feat\.?)\s*(?=[,;.]|$)", "", s, flags=re.IGNORECASE)
    # Remove dangling Chinese connectors before punctuation or end-of-string
    s = re.sub(r"(?:带有|搭配|配以|包含|加入|以及|和|与)\s*(?=[，,；;。、]|$)", "", s)
    # Normalize spacing around punctuation
    s = re.sub(r"\s+([,;:.，；、。])", r"\1", s)
    # Collapse repeated punctuation runs (e.g., ", ,", "，，", "；；", ", ;")
    s = re.sub(r"[,;]\s*[,;]+", ", ", s)
    s = re.sub(r"[，、；]\s*[，、；]+", "，", s)
    s = re.sub(r"[，,]\s*[；;]|[；;]\s*[，,]", "；", s)
    s = re.sub(r"\.\s*,", ".", s)
    s = re.sub(r",\s*\.", ".", s)
    s = re.sub(r"\.\s*\.+", ".", s)
    s = re.sub(r"。\s*。+", "。", s)
    s = re.sub(r"\s{2,}", " ", s)
    return s.strip(" ,;:.，；、。-")


def infer_draft_language(draft_lyrics: str, explicit_lang: str | None = None) -> str:
    """Infer vocal draft language ('zh' or 'en') from explicit override or CJK detection."""
    if explicit_lang and explicit_lang.strip().lower() not in ("", "zxx", "unknown", "none"):
        return explicit_lang.strip().lower()
    if _CJK_RE.search(draft_lyrics or ""):
        return "zh"
    return "en"


def build_vocal_draft_prompt(prompt: str, draft_lang: str) -> str:
    """Strip instrumental-only terms (EN & ZH) and steer Step 1 toward a clear vocal melody draft."""
    base = _EN_INSTRUMENTAL_PHRASE_RE.sub("", prompt or "")
    base = _ZH_INSTRUMENTAL_PHRASE_RE.sub("", base)
    base = _clean_prompt_punctuation(base)
    lang_hint = "Mandarin Chinese" if draft_lang == "zh" else "English"
    suffix = f"expressive {lang_hint} lead vocal melody with clear multi-section song structure"
    return f"{base}, {suffix}" if base else suffix


def build_instrumental_render_prompt(caption: str) -> str:
    """Strip vocal terms (multi-adjective EN & ZH) and lock Step 3 to pure instrumental rendering."""
    cleaned = _EN_INSTRUMENTAL_PHRASE_RE.sub("", caption or "")
    cleaned = _ZH_INSTRUMENTAL_PHRASE_RE.sub("", cleaned)
    cleaned = _ZH_VOCAL_FIELD_RE.sub("", cleaned)
    cleaned = _ZH_VOCAL_PHRASE_RE.sub("", cleaned)
    cleaned = _EN_VOCAL_WITH_AND_RE.sub(r"\1 ", cleaned)
    cleaned = _EN_VOCAL_AND_RE.sub("", cleaned)
    cleaned = _EN_VOCAL_PHRASE_RE.sub("", cleaned)
    cleaned = _clean_prompt_punctuation(cleaned)
    if cleaned:
        return f"{cleaned}, purely instrumental, no vocals"
    return "purely instrumental, no vocals"
