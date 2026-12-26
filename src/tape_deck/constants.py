"""Shared constants and home-directory resolution for SG-03 Tape Deck."""

from __future__ import annotations

import os
import sys
from pathlib import Path

from .home_move import FAILED, HOME_NAME, HomeMoveError, finish_move, move_old_home, notice

APP_NAME = "Tape Deck"
APP_CODE = "SG-03"
ENGINE_NAME = "ACE-Music-V1-Flash"
APP_VERSION = "0.3.2"
DEFAULT_MODEL_REPO = "ACE-Music/ACE-Music-V1-Flash"
DEFAULT_RELEASE_BASE = (
    "https://github.com/ACE-Music/ACE-Music-V1-Flash/releases/latest/download"
)
DEFAULT_PORT = 23765

# V7.3 Quality Defaults (Music vs SFX)
DEFAULT_MUSIC_SAMPLER = "euler50"
DEFAULT_MUSIC_STEPS = 50
DEFAULT_SFX_SAMPLER = "midpoint"
DEFAULT_SFX_STEPS = 16
DEFAULT_MUSIC_LOOP_PENALTY = 1.25
DEFAULT_LOOP_MODE_PENALTY = 1.05
DEFAULT_SFX_LOOP_PENALTY = 1.2
DEFAULT_MUSIC_HISSYFILTER = 0.25

SAMPLER_DEFAULT_STEPS: dict[str, int] = {
    "euler50": 50,
    "midpoint": 16,
    "ab3": 15,
    "euler16": 16,
    "euler": 16,
}


def resolve_sampler_and_steps(
    sampler: str | None,
    steps: int | str | None,
    *,
    is_sfx: bool = False,
) -> tuple[str, int]:
    """Resolve effective (sampler, steps) using V7.3 defaults.

    - Music default: euler50 / 50
    - SFX default: midpoint / 16
    - Explicit sampler without steps picks that sampler's recommended step count
      (euler50 -> 50, ab3 -> 15, midpoint/euler16/euler -> 16).
    - Explicit sampler and/or steps are always respected.
    """
    eff_sampler = (str(sampler).strip() if sampler is not None else "") or (
        DEFAULT_SFX_SAMPLER if is_sfx else DEFAULT_MUSIC_SAMPLER
    )
    if steps not in (None, ""):
        eff_steps = int(steps)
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
) -> Path:
    """Resolve the user data directory for SG-03 Tape Deck.

    Precedence:
    1. TAPE_DECK_HOME env var (explicit override / E2E tests)
    2. Project-local directory if it already has models/ or .runtime/ (developer checkout)
    3. ~/.tape-deck, after moving ACE Music Studio's ~/.ace-music-studio there once (see home_move)

    Raises HomeMoveError when that move fails, so nothing starts a fresh ~/.tape-deck beside the
    old data (which would leave both folders and stop the move from being retried).
    """
    global _NOTICE_SHOWN
    explicit = os.environ.get("TAPE_DECK_HOME")
    if explicit:
        return Path(explicit).expanduser().resolve()
    if repo_root is not None:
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
    return new_home
