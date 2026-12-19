"""Shared constants for ACE Music Studio."""

from __future__ import annotations

import os
from pathlib import Path

APP_NAME = "ACE Music Studio"
APP_VERSION = "0.1.0"
DEFAULT_MODEL_REPO = "ACE-Music/ACE-Music-V1-Flash"
DEFAULT_RELEASE_BASE = (
    "https://github.com/ACE-Music/ACE-Music-V1-Flash/releases/latest/download"
)
DEFAULT_PORT = 23765

# Online Prompt Templates & Showcase Library (hosted on slassgear.com)
LIBRARY_ORIGIN = os.environ.get("ACE_MUSIC_LIBRARY_ORIGIN", "https://slassgear.com").rstrip("/")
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


def default_studio_home(repo_root: Path | None = None) -> Path:
    """Resolve user data directory for ACE Music Studio.

    Precedence:
    1. ACE_MUSIC_STUDIO_HOME env var (explicit override / E2E tests)
    2. Project-local directory if it already has models/ or .runtime/ (developer checkout)
    3. ~/.ace-music-studio (standard desktop/CLI user home)
    """
    explicit = os.environ.get("ACE_MUSIC_STUDIO_HOME")
    if explicit:
        return Path(explicit).expanduser().resolve()
    if repo_root is not None:
        if (repo_root / "models").is_dir() and any((repo_root / "models").iterdir()):
            return repo_root.resolve()
        if (repo_root / ".runtime").is_dir() and any((repo_root / ".runtime").iterdir()):
            return repo_root.resolve()
    return (Path.home() / ".ace-music-studio").resolve()
