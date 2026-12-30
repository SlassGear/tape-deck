"""Shared constants and home-directory resolution for SG-03 Tape Deck."""

from __future__ import annotations

import os
import re
import sys
from pathlib import Path
from typing import Any, Mapping

from .data_folder import ASIDE, CHOICE, data_folder
from .home_move import FAILED, HOME_NAME, HomeMoveError, finish_move, move_old_home, notice

APP_NAME = "Tape Deck"
APP_CODE = "SG-03"
ENGINE_NAME = "ACE-Music-V1-Flash"
APP_VERSION = "0.4.0-preview.1"
DEFAULT_MODEL_REPO = "ACE-Music/ACE-Music-V1-Flash"
DEFAULT_PORT = 23765

# V8.8 Quality Defaults & 3-Tier Quality Presets (Music vs SFX)
DEFAULT_MUSIC_SAMPLER = "midpoint"
DEFAULT_MUSIC_STEPS = 16
DEFAULT_SFX_SAMPLER = "midpoint"
DEFAULT_SFX_STEPS = 16
DEFAULT_MUSIC_ABC = False
DEFAULT_MUSIC_LOOP_PENALTY = 1.25
DEFAULT_LOOP_MODE_PENALTY = 1.18
DEFAULT_SFX_LOOP_PENALTY = 1.2
DEFAULT_MUSIC_HISSYFILTER = 0.25

_CHIPTUNE_8BIT_RE = re.compile(
    r"\b(?:8[-\s]?bit|chiptune|nes|2a03|famicom|game\s*boy|gameboy|dmg|pulse[-\s]?wave|square[-\s]?wave)\b",
    re.IGNORECASE,
)
_CHIPTUNE_8BIT_PROFILES = frozenset({"nes-2a03-pure", "gameboy-dmg-pure"})


def resolve_music_loop_penalty(
    raw_penalty: Any,
    *,
    loop_mode: bool = False,
) -> float:
    """Resolve effective music repetition penalty without clobbering explicit user/preset values (e.g. 1.2)."""
    if loop_mode:
        if (
            raw_penalty in (None, "")
            or abs(float(raw_penalty) - DEFAULT_MUSIC_LOOP_PENALTY) < 1e-6
        ):
            return DEFAULT_LOOP_MODE_PENALTY
        return float(raw_penalty)
    if raw_penalty in (None, ""):
        return DEFAULT_MUSIC_LOOP_PENALTY
    return float(raw_penalty)


def is_8bit_chiptune_context(ctx: Mapping[str, Any] | None) -> bool:
    """Return True for 8-bit hardware/hybrid chiptune contexts (skips auto-hissyfilter to keep LFSR crispness).

    Matches pure/hybrid 8-bit profiles, NES 2A03 ensemble, or explicit 8-bit/NES/Game Boy cues while
    leaving non-8-bit retro styles (e.g. 16-bit SNES orchestral or cozy pixel farm) unaffected.
    """
    if not ctx or not isinstance(ctx, Mapping):
        return False
    if str(ctx.get("creation_mode") or "").strip().lower() == "sfx":
        return False
    profile = str(ctx.get("purity_profile") or "").strip().lower()
    if profile in _CHIPTUNE_8BIT_PROFILES:
        return True
    ens = str(ctx.get("ensemble_id") or "").strip().lower()
    if ens == "nes-2a03-chip":
        return True
    parts: list[str] = []
    for k in ("id", "preset_id", "template_id", "basePresetId", "baseVariantId", "variant_id", "prompt", "caption", "styleEn"):
        v = ctx.get(k)
        if isinstance(v, str) and v.strip():
            parts.append(v)
    style = ctx.get("style")
    if isinstance(style, Mapping):
        for v in style.values():
            if isinstance(v, str) and v.strip():
                parts.append(v)
    comp = ctx.get("composition")
    if isinstance(comp, Mapping):
        if is_8bit_chiptune_context(comp):
            return True
        for b in comp.get("globalBlocks") or []:
            if isinstance(b, Mapping) and b.get("enabled", True) and b.get("kind") == "ensemble" and b.get("value") == "nes-2a03-chip":
                return True
    return bool(_CHIPTUNE_8BIT_RE.search(" ".join(parts)))

QUALITY_PRESETS: dict[str, tuple[str, int]] = {
    "fast": ("ab3", 15),
    "default": ("midpoint", 16),
    "high": ("euler50", 50),
}

SAMPLER_DEFAULT_STEPS: dict[str, int] = {
    "euler50": 50,
    "midpoint": 16,
    "ab3": 15,
    "euler16": 16,
    "euler": 16,
}


def resolve_quality_preset(quality: str | None) -> tuple[str | None, int | None]:
    """Resolve a named quality tier ('fast' | 'default' | 'high') to (sampler, steps)."""
    key = str(quality or "").strip().lower()
    if key in QUALITY_PRESETS:
        return QUALITY_PRESETS[key]
    return None, None


def resolve_sampler_and_steps(
    sampler: str | None,
    steps: int | str | None,
    *,
    is_sfx: bool = False,
    quality: str | None = None,
) -> tuple[str, int]:
    """Resolve effective (sampler, steps) using V7.4 defaults & 3-tier quality presets.

    - Music default: midpoint / 16 (production baseline; 32 NFE)
    - SFX default: midpoint / 16 (quality tier does not override SFX)
    - Quality presets (music): fast -> ab3/15, default -> midpoint/16, high -> euler50/50
    - Explicit sampler without steps picks that sampler's recommended step count
      (euler50 -> 50, ab3 -> 15, midpoint/euler16/euler -> 16).
    - Explicit sampler and/or steps always override quality presets and defaults.
    """
    q_sampler, q_steps = (None, None) if is_sfx else resolve_quality_preset(quality)
    raw_sampler = (str(sampler).strip() if sampler is not None else "") or None
    eff_sampler = raw_sampler or q_sampler or (
        DEFAULT_SFX_SAMPLER if is_sfx else DEFAULT_MUSIC_SAMPLER
    )
    if steps not in (None, ""):
        eff_steps = int(steps)
    elif raw_sampler:
        eff_steps = SAMPLER_DEFAULT_STEPS.get(
            raw_sampler.lower(),
            DEFAULT_SFX_STEPS if is_sfx else DEFAULT_MUSIC_STEPS,
        )
    elif q_steps is not None:
        eff_steps = q_steps
    else:
        eff_steps = SAMPLER_DEFAULT_STEPS.get(
            eff_sampler.lower(),
            DEFAULT_SFX_STEPS if is_sfx else DEFAULT_MUSIC_STEPS,
        )
    return eff_sampler, eff_steps

# Online Prompt Templates & Showcase Library (hosted on slassgear.com)
LIBRARY_ORIGIN = (os.environ.get("TAPE_DECK_LIBRARY_ORIGIN") or "https://slassgear.com").rstrip("/")
LIBRARY_INDEX_PATH = "/music/library/index.json"
LIBRARY_SCHEMA = "acemusic.template-library"
LIBRARY_SCHEMA_VERSION = 1

# Release update check endpoint and download page. slassgear.com publishes Tape Deck under the
# id it had as ACE Music Studio (0.1.0 reads this file too); move both once the site renames them.
UPDATE_URL = f"{LIBRARY_ORIGIN}/downloads/ace-music-studio/latest.json"
DOWNLOAD_PAGE_PATH = "/downloads/#ace-music-studio"
UPDATE_SCHEMA = "acemusic.release"

# Default mirror presets for PyPI / Model Hub
PYPI_MIRRORS = {
    "default": "",
    "tsinghua": "https://pypi.tuna.tsinghua.edu.cn/simple",
    "aliyun": "https://mirrors.aliyun.com/pypi/simple",
}

_NOTICE_SHOWN = False


def default_studio_home(
    repo_root: Path | None = None,
    *,
    user_home: Path | None = None,
    follow: bool = True,
) -> Path:
    """Resolve the user data directory for SG-03 Tape Deck.

    Precedence:
    1. TAPE_DECK_HOME env var (explicit override / E2E tests)
    2. Project-local directory if it already has models/ or .runtime/ (developer checkout)
    3. ~/.tape-deck, after moving ACE Music Studio's ~/.ace-music-studio there once (see home_move)

    Raises HomeMoveError when that move fails, so nothing starts a fresh ~/.tape-deck beside the
    old data (which would leave both folders and stop the move from being retried), and when the
    data folder the user chose instead is not connected (see data_folder). Without `follow` that
    choice is not looked at.
    """
    global _NOTICE_SHOWN
    found = data_folder if follow else lambda home: home
    explicit = os.environ.get("TAPE_DECK_HOME")
    if explicit:
        return found(Path(explicit).expanduser().resolve())
    if repo_root is not None:
        if (repo_root / CHOICE).is_file() or (repo_root / ASIDE).is_dir():
            return found(repo_root.resolve())
        if (repo_root / "models").is_dir() and any((repo_root / "models").iterdir()):
            return repo_root.resolve()
        if (repo_root / ".runtime").is_dir() and any((repo_root / ".runtime").iterdir()):
            return repo_root.resolve()

    home_base = (user_home or Path.home()).expanduser()
    status, detail = move_old_home(home_base)
    message = notice(status, home_base, detail)
    if status == FAILED:
        raise HomeMoveError(message)
    if message and not _NOTICE_SHOWN:
        _NOTICE_SHOWN = True
        print(f"[tape-deck] {message}", file=sys.stderr, flush=True)
    new_home = (home_base / HOME_NAME).resolve()
    finish_move(new_home, home_base)
    return found(new_home)
