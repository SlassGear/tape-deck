"""The engine's Python environment (PyTorch, vLLM), installed through mirrors.

`acemusic setup` takes uv from astral.sh, Python from GitHub and every package from the address written in its own
uv.lock, whatever index the user chose; on many networks in China that never finishes. So the engine unpacks its
project, the same `uv sync` runs here with those addresses replaced, and the engine then checks and accepts the
result. The hashes in uv.lock decide what is accepted, so a mirror can only be slow or missing, not wrong. Therefore the
engine's own package is built last, offline and with the setuptools of uv.lock: a build of its own would take any.
"""

from __future__ import annotations

import os
import re
import subprocess
import threading
from pathlib import Path
from typing import Any, Callable, NamedTuple

from . import kit_store

OURS = "https://modelscope.cn/models/winkidney/slassgear-components/resolve/master"
_PYPI = "https://files.pythonhosted.org/packages/"
_TORCH = re.compile(r"https://download(?:-r2)?\.pytorch\.org/whl/")
_VLLM = "https://github.com/aivrar/vllm-windows-build/releases/download/v0.33.0-win-cu130/"
# What acemusic 0.4.1 says when only the environment is missing, and when it has unpacked its project.
_NEEDS_UV = "ACEMUSIC_UV must point to uv"
_UNPACKED = "and the inference dependencies"
# In the runtime folder from the start of a repair until the engine accepts the result: what a repair that was stopped
# left has to be replaced too, and uv does not see that files are missing in it.
REINSTALL = "reinstall"
# One installation at a time in this process, and no start of the engine meanwhile.
working = threading.Lock()
_uv: subprocess.Popen[str] | None = None


class Route(NamedTuple):
    """Where one attempt downloads from. Empty for the addresses of the publishers."""

    name: str
    index: str = ""
    packages: str = ""
    torch: str = ""
    python: str = ""
    vllm: str = ""


_TSINGHUA = Route(
    "Tsinghua / Aliyun", "https://pypi.tuna.tsinghua.edu.cn/simple", "https://pypi.tuna.tsinghua.edu.cn/packages/",
    "https://mirrors.aliyun.com/pytorch-wheels/", f"{OURS}/python-build-standalone", f"{OURS}/vllm-windows/0.33.0/",
)
_ALIYUN = Route(
    "Aliyun / NJU", "https://mirrors.aliyun.com/pypi/simple", "https://mirrors.aliyun.com/pypi/packages/",
    "https://mirror.nju.edu.cn/pytorch/whl/", "https://registry.npmmirror.com/-/binary/python-build-standalone",
    f"{OURS}/vllm-windows/0.33.0/",
)
_OFFICIAL = Route("PyPI / PyTorch")


def routes(choice: str) -> list[Route]:
    """In the order to try. `choice` is "tsinghua", "aliyun", "default" or the address of an index."""
    if choice == "aliyun":
        return [_ALIYUN, _TSINGHUA, _OFFICIAL]
    if choice == "tsinghua":
        return [_TSINGHUA, _ALIYUN, _OFFICIAL]
    if choice.startswith("http"):
        # A company index has its own file addresses; only the rest can be replaced.
        return [_TSINGHUA._replace(name=choice, index=choice, packages=""), _TSINGHUA, _ALIYUN, _OFFICIAL]
    return [_OFFICIAL, _TSINGHUA, _ALIYUN]


def reroute(lock: str, route: Route) -> str:
    if route.packages:
        lock = lock.replace(_PYPI, route.packages)
    if route.torch:
        lock = _TORCH.sub(lambda _: route.torch, lock)
    if route.vllm:
        lock = lock.replace(_VLLM, route.vllm)
    return lock


def prepare(
    manager: Any,
    *,
    mirror: str = "default",
    repair: bool = False,
    say: Callable[[str], None],
    cancelled: Callable[[], bool] | None = None,
) -> dict[str, str]:
    """Install what is missing; `repair` also tries what is there. Returns the environment for the `acemusic setup` that checks and accepts the result."""
    runtime = manager.paths.runtime_dir
    unfinished = runtime / REINSTALL
    # The engine looks for a finished environment before it looks for uv.
    state, text = _ask(manager, runtime / "no-uv-yet")
    broken = unfinished.exists()
    if state == 0:
        if not (repair or broken):
            return {}
        say("Checking PyTorch and vLLM ...")
        ready = _broken(manager)
        if ready is None:
            unfinished.unlink(missing_ok=True)
            return {}
        broken = True
        say("The GPU environment does not work; installing it again ...")
        unfinished.touch()
        ready.unlink()  # Without this mark the engine checks and accepts it anew.
    elif _NEEDS_UV not in text:
        raise RuntimeError(_last(text) or "acemusic setup failed")  # No graphics card, for example.

    kit_store.install("uv-only", say=say, cancelled=cancelled)
    uv = kit_store.kit().path("uv") / ("uv.exe" if os.name == "nt" else "uv-x86_64-unknown-linux-gnu/uv")
    found = {"ACEMUSIC_UV": str(uv), "UV_HTTP_TIMEOUT": "300"}
    before = {path: path.stat().st_mtime_ns for path in runtime.glob("*/project/uv.lock")}
    say("Unpacking the engine's project ...")
    state, text = _ask(manager, uv, {"UV_OFFLINE": "1"})
    if state == 0 and not broken:
        return found
    locks = [path for path in runtime.glob("*/project/uv.lock")]
    if not locks or state != 0 and f"Python 3.13 {_UNPACKED}" not in text:
        return found  # An AMD card, or an engine that works differently: it does everything itself.
    lock = max(locks, key=lambda path: (path not in before, path.stat().st_ctime_ns))
    pristine = lock.read_text(encoding="utf-8")
    revision = lock.parent.parent
    venv = _environment(revision)
    extras = (["vllm"] if os.name == "nt" else ["pytorch", "vllm"]) + (["singing"] if (runtime / "extras" / "singing").is_file() else [])
    sync = [str(uv), "sync", "--python", "3.13", "--managed-python", "--no-dev", "--no-editable", "--frozen"]
    sync += [part for extra in extras for part in ("--extra", extra)]
    packages = [*sync, "--no-install-project", *(["--reinstall"] if broken else [])]
    engine = [*sync, "--offline", "--no-build-isolation-package", "acemusic", *(["--reinstall-package", "acemusic"] if broken else [])]

    problem = ""
    try:
        for route in routes(mirror):
            if cancelled and cancelled():
                raise InterruptedError("Cancelled")
            say(f"Downloading Python, PyTorch and vLLM ({route.name}) ...")
            lock.write_text(reroute(pristine, route), encoding="utf-8", newline="\n")
            env = manager.build_env(include_detected_python=False)
            for key in ("UV_PYTHON_PREFERENCE", "PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV", "CONDA_PREFIX", "UV_OFFLINE"):
                env.pop(key, None)
            env |= {
                "UV_PROJECT_ENVIRONMENT": str(venv), "UV_PYTHON_INSTALL_DIR": str(runtime / "python"),
                "UV_PYTHON_DOWNLOADS": "automatic", "UV_HTTP_TIMEOUT": "60", "PYTHONNOUSERSITE": "1", "PYTHONUTF8": "1",
            }
            if route.index:
                env["UV_DEFAULT_INDEX"] = route.index
            if route.python:
                env["UV_PYTHON_INSTALL_MIRROR"] = route.python
            done, problem = _run(packages, lock.parent, env, say, cancelled)
            if done:
                done, problem = _run(engine, lock.parent, env, say, cancelled)
            if done:
                return found
            say(f"{route.name} did not work: {_last(problem)}")
    finally:
        lock.write_text(pristine, encoding="utf-8", newline="\n")
    raise RuntimeError(f"Could not install the GPU environment: {_last(problem)}")


def adopt(manager: Any) -> None:
    """Have the engine check and mark an environment that Tape Deck up to 0.4.2 had finished without it."""
    runtime = manager.paths.runtime_dir
    if manager.detect_runtime_python() or (runtime / REINSTALL).exists() or manager.runtime_broken() or not any(runtime.glob("*/venv")):
        return
    if working.acquire(blocking=False):
        try:
            _ask(manager, runtime / "no-uv-yet")  # Without uv it can install nothing.
        finally:
            working.release()


def _broken(manager: Any) -> Path | None:
    """The engine's mark of a finished environment when that one cannot load PyTorch. The engine itself only looks at
    the mark, not at what an antivirus program or a full disk has done since."""
    from .client import windows_no_window_kwargs

    python = manager.detect_runtime_python()
    if python is None or not python.is_relative_to(manager.paths.runtime_dir):
        return None  # The user's own environment is not ours to change.
    ready = python.parents[2] / "ready"
    try:
        config = (python.parents[1] / "pyvenv.cfg").read_text(encoding="utf-8", errors="replace")
    except FileNotFoundError:
        config = ""  # Damaged.
    version = re.search(r"^version(?:_info)? *= *(\S+)", config, re.M)
    if not ready.is_file() or version and not version[1].startswith("3.13."):
        return None  # Another Python is that of the engine for AMD cards, which only the engine installs.
    env = {key: value for key, value in os.environ.items() if key not in ("PYTHONHOME", "PYTHONPATH", "VIRTUAL_ENV")}
    answer = subprocess.run(
        [str(python), "-I", "-c", "import torch, transformers, vllm, acemusic.engine"],
        cwd=python.parents[2], env=env, stdin=subprocess.DEVNULL, capture_output=True, **windows_no_window_kwargs(force=True),
    )
    return ready if answer.returncode else None


def _environment(revision: Path) -> Path:
    """Where the engine expects it: a repaired one has a folder of its own, named in `active`."""
    try:
        return revision / (revision / "active").read_text(encoding="utf-8").strip() / "venv"
    except OSError:
        return revision / "venv"


def _ask(manager: Any, uv: Path, extra: dict[str, str] | None = None) -> tuple[int, str]:
    answer = manager.run_native(
        ["setup"], capture=True, check=False, include_detected_python=False, extra_env={"ACEMUSIC_UV": str(uv), **(extra or {})},
    )
    return answer.returncode, f"{answer.stdout or ''}\n{answer.stderr or ''}"


def stop() -> None:
    """The app ends, and Windows would leave uv working."""
    if (process := _uv) is not None and process.poll() is None:
        process.kill()


def _last(text: str) -> str:
    """The lines that say what went wrong, without the progress before them."""
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    start = next((at for at, line in enumerate(lines) if line.lower().startswith(("error", "× ", "x "))), max(0, len(lines) - 4))
    return " ".join(lines[start:])[-800:]


def _run(
    command: list[str], folder: Path, env: dict[str, str], say: Callable[[str], None], cancelled: Callable[[], bool] | None,
) -> tuple[bool, str]:
    from .client import windows_no_window_kwargs

    global _uv
    process = _uv = subprocess.Popen(
        command, cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
        encoding="utf-8", errors="replace", **windows_no_window_kwargs(force=True),
    )
    lines: list[str] = []

    def read() -> None:
        assert process.stdout is not None
        for line in process.stdout:
            lines.append(line)
            if line.strip():
                say(line.strip())

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    try:
        while True:
            try:
                process.wait(0.5)
                break
            except subprocess.TimeoutExpired:
                if cancelled and cancelled():
                    raise InterruptedError("Cancelled") from None
    finally:
        if process.poll() is None:
            process.kill()
            process.wait()
        reader.join(5)
        if process.stdout is not None:
            process.stdout.close()
    return process.returncode == 0, "".join(lines)
