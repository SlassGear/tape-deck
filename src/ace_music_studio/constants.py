"""Shared constants and home-directory resolution for SG-03 Tape Deck."""

from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "Tape Deck"
APP_CODE = "SG-03"
APP_LEGACY_NAME = "ACE Music Studio"
ENGINE_NAME = "ACE-Music-V1-Flash"
APP_VERSION = "0.1.0"
DEFAULT_MODEL_REPO = "ACE-Music/ACE-Music-V1-Flash"
DEFAULT_RELEASE_BASE = (
    "https://github.com/ACE-Music/ACE-Music-V1-Flash/releases/latest/download"
)
DEFAULT_PORT = 23765

# Online Prompt Templates & Showcase Library (hosted on slassgear.com; legacy URL preserved)
LIBRARY_ORIGIN = (
    os.environ.get("TAPE_DECK_LIBRARY_ORIGIN")
    or os.environ.get("ACE_MUSIC_LIBRARY_ORIGIN")
    or "https://slassgear.com"
).rstrip("/")
LIBRARY_INDEX_PATH = "/music/library/index.json"
LIBRARY_SCHEMA = "acemusic.template-library"
LIBRARY_SCHEMA_VERSION = 1

# Release update check endpoint
UPDATE_URL = f"{LIBRARY_ORIGIN}/downloads/ace-music-studio/latest.json"
UPDATE_SCHEMA = "acemusic.release"

# Default mirror presets for PyPI / Model Hub
PYPI_MIRRORS = {
    "default": "",
    "tsinghua": "https://pypi.tuna.tsinghua.edu.cn/simple",
    "aliyun": "https://mirrors.aliyun.com/pypi/simple",
}

_STATE_MARKERS = (
    "studio_settings.json",
    "tracks_index.json",
    "custom_presets.json",
    "models",
    ".runtime",
    "bin",
    "outputs",
)


def _dir_has_studio_state(directory: Path) -> bool:
    """Return True if *directory* holds existing Tape Deck / ACE Music Studio state."""
    if not directory.is_dir():
        return False
    for marker in _STATE_MARKERS:
        cand = directory / marker
        if cand.is_file():
            return True
        if cand.is_dir() or cand.is_symlink():
            try:
                if any(cand.iterdir()):
                    return True
            except OSError:
                continue
    return False


def default_studio_home(
    repo_root: Path | None = None,
    *,
    user_home: Path | None = None,
) -> Path:
    """Resolve user data directory for SG-03 Tape Deck with lossless legacy inheritance.

    Precedence:
    1. TAPE_DECK_HOME or ACE_MUSIC_STUDIO_HOME env var (explicit override / E2E tests)
    2. Project-local directory if it already has models/ or .runtime/ (developer checkout)
    3. ~/.tape-deck if it already contains user state
    4. Legacy ~/.ace-music-studio if it already contains config, cache, runtime, or 8.6 GiB weights
       (reused in-place so existing users never re-download or reconfigure anything)
    5. ~/.tape-deck for clean new installations
    """
    explicit = os.environ.get("TAPE_DECK_HOME") or os.environ.get("ACE_MUSIC_STUDIO_HOME")
    if explicit:
        return Path(explicit).expanduser().resolve()
    if repo_root is not None:
        if (repo_root / "models").is_dir() and any((repo_root / "models").iterdir()):
            return repo_root.resolve()
        if (repo_root / ".runtime").is_dir() and any((repo_root / ".runtime").iterdir()):
            return repo_root.resolve()

    home_base = (user_home or Path.home()).expanduser()
    new_home = (home_base / ".tape-deck").resolve()
    legacy_home = (home_base / ".ace-music-studio").resolve()

    if _dir_has_studio_state(new_home):
        return new_home
    if _dir_has_studio_state(legacy_home):
        return legacy_home
    return new_home
