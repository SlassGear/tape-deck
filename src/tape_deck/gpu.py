"""Video memory in use, for the status bar. Read only, and only where nvidia-smi exists."""

from __future__ import annotations

import shutil
import subprocess
from typing import Any

from .client import windows_no_window_kwargs


def read_gpu_memory(timeout: float = 4.0) -> list[dict[str, Any]] | None:
    """Memory of every NVIDIA GPU, [] when it could not be read now, None without nvidia-smi."""
    binary = shutil.which("nvidia-smi")
    if not binary:
        return None
    try:
        res = subprocess.run(
            [binary, "--query-gpu=name,memory.used,memory.total", "--format=csv,noheader,nounits"],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
            **windows_no_window_kwargs(force=True),
        )
    except (OSError, subprocess.SubprocessError):
        return []
    if res.returncode != 0:
        return []
    gpus: list[dict[str, Any]] = []
    for line in res.stdout.splitlines():
        name, _, rest = line.partition(",")
        used, _, total = rest.partition(",")
        try:
            gpus.append({"name": name.strip(), "used_mib": int(used), "total_mib": int(total)})
        except ValueError:
            continue  # "[N/A]" on cards that do not report it
    return gpus
