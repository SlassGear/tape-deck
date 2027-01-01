"""The acemusic program and the stem and tagger models: fetched, checked and kept by kakunouko.

It keeps them in folders that all SG tools share. The engine wants them in places of its own, so a finished one is
linked or copied there, and everything else in Tape Deck only knows those places.
"""

from __future__ import annotations

import atexit
import hashlib
import json
import os
import platform
import shutil
import sys
import threading
from functools import cache
from pathlib import Path
from typing import Any, Callable, Iterable

from .constants import APP_VERSION
from .data_folder import put_in_place

# What this version needs, with the size and SHA-256 of every file. It only changes with the app.
COMPONENTS_FILE = Path(__file__).resolve().parent / "data" / "components.json"
MUSIC_MODEL_PREFIX = "audio/ace-music-v1-flash"
MUSIC_MODEL_FEATURE = "music-model"
_ROOT = Path(__file__).resolve().parents[2]  # resources/studio of an installed app, or the checkout
_USABLE = ("ready", "unverified")
_kit: Any = None
_opening = threading.Lock()

Say = Callable[[str], None]


class KitMissing(RuntimeError):
    key, values = "kit.gone", {}


@cache
def components() -> dict[str, dict[str, Any]]:
    """Those of this computer, by id."""
    rows = json.loads(COMPONENTS_FILE.read_text(encoding="utf-8"))["components"]
    return {row["id"]: row for row in rows if row["platform"] in ("any", _platform())}


def _platform() -> str:
    if platform.machine().lower() not in ("x86_64", "amd64"):
        return ""
    return {"Linux": "linux-x64", "Windows": "windows-x64"}.get(platform.system(), "")


def require(ident: str) -> dict[str, Any]:
    row = components().get(ident)
    if row is None:
        raise KitMissing(f"There is no {ident} to download for {platform.system()} {platform.machine()}; install it yourself.")
    return row


def _program() -> Path:
    given = os.environ.get("TAPE_DECK_KAKUNOUKO")
    name = "kakunouko.exe" if os.name == "nt" else "kakunouko"
    for path in [Path(given)] if given else (_ROOT / "bin" / name, _ROOT / "desktop" / "kit" / name):
        if path.is_file():
            return path
    raise KitMissing("The kakunouko program is missing. In a checkout, run: python3 desktop/package.py kit")


def kit() -> Any:
    """One per process, because moving a folder waits until nobody else uses it. Started on first use."""
    global _kit
    with _opening:
        if _kit is not None and _kit._gone:  # It crashed or was killed.
            _kit.close()
            _kit = None
        if _kit is None:
            program = _program()
            try:
                import libkakunouko
            except ImportError:
                sys.path.append(str(_ROOT / "desktop" / "kit" / "python"))
                try:
                    import libkakunouko
                except ImportError as exc:
                    raise KitMissing("libkakunouko is missing. In a checkout, run: python3 desktop/package.py kit") from exc
            try:
                _kit = libkakunouko.Kit(program, COMPONENTS_FILE, APP_VERSION, os.environ.get("TAPE_DECK_APP", ""))
            except OSError as exc:
                raise KitMissing(f"Could not start {program}: {exc}") from exc
        return _kit


def close() -> None:
    global _kit
    with _opening:
        if _kit is not None:
            _kit.close()
            _kit = None


atexit.register(close)


def problem_of(exc: BaseException) -> dict[str, Any]:
    """What the page of kakunouko needs to explain an error."""
    if isinstance(exc, InterruptedError):
        return {"key": "cancelled"}
    return {"key": getattr(exc, "key", "app.failed"), "detail": str(exc), "values": getattr(exc, "values", {})}


def sha256(path: Path, cancelled: Callable[[], bool] | None = None) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        while block := stream.read(4 * 1024 * 1024):
            if cancelled and cancelled():
                raise InterruptedError("Cancelled")
            digest.update(block)
    return digest.hexdigest()


def features() -> dict[str, list[str]]:
    """Component ids by feature. Those named `...-only` are for one component of a feature whose others are here already."""
    return {row["id"]: row["components"] for row in json.loads(COMPONENTS_FILE.read_text(encoding="utf-8"))["features"]}


def shown_features() -> list[str]:
    return [ident for ident in features() if not ident.endswith("-only")]


def alone(ident: str) -> str:
    """The feature that has only this component."""
    return next(name for name, parts in features().items() if parts == [ident])


def usable() -> dict[str, Path]:
    """Path by id of everything that kakunouko has."""
    rows = [row for feature in shown_features() for row in kit().status(feature)]
    return {row["id"]: Path(row["path"]) for row in rows if row["state"] in _USABLE and row.get("path")}


def music_model_dir(here: dict[str, Path] | None = None) -> Path | None:
    """Common `<base>/audio/ace-music-v1-flash` folder when all ACE-Music-V1-Flash files are ready in one tree."""
    here = usable() if here is None else here
    parts = features().get(MUSIC_MODEL_FEATURE, [])
    if not parts or any(ident not in here for ident in parts):
        return None
    comps = components()
    prefix = f"{MUSIC_MODEL_PREFIX}/"
    roots: list[Path] = []
    for ident in parts:
        row = comps.get(ident)
        if not row or not str(row.get("path", "")).startswith(prefix):
            return None
        sub_parts = Path(row["path"].removeprefix(prefix)).parts
        path = Path(here[ident])
        if len(path.parts) <= len(sub_parts):
            return None
        tail = tuple(os.path.normcase(part) for part in path.parts[-len(sub_parts):])
        expected = tuple(os.path.normcase(part) for part in sub_parts)
        if tail != expected:
            return None
        roots.append(path.parents[len(sub_parts) - 1])
    first = roots[0].resolve()
    if all(root.resolve() == first for root in roots[1:]):
        return roots[0]
    return None


def take_over(models_dir: Path, *, include_music_model: bool = False) -> None:
    """Use what an earlier version or the user put into the weights folder instead of fetching it again."""
    try:
        copy_models(models_dir, include_music_model=include_music_model)
    except Exception as exc:
        # Then it is fetched like any other, or that says what is wrong.
        print(f"[components] Could not take over the models in {models_dir}: {exc}", file=sys.stderr, flush=True)


def copy_models(
    folder: Path,
    cancelled: Callable[[], bool] | None = None,
    *,
    include_music_model: bool = False,
) -> None:
    """Put the models that `folder` has into kakunouko's own folder, which all SG tools use; `folder` may go."""
    place_of = kit().locations()["models"][0]
    if not place_of["connected"]:
        return
    for ident, file in _models_in(folder, cancelled, include_music_model=include_music_model):
        target = Path(place_of["path"]) / components()[ident]["path"]
        if not target.exists():
            place(file, target)
        kit().install(alone(ident), cancelled=cancelled)  # Checks it.


def _models_in(
    folder: Path,
    cancelled: Callable[[], bool] | None = None,
    *,
    include_music_model: bool = False,
) -> list[tuple[str, Path]]:
    """The pinned models that `folder` has and kakunouko lacks. One that is offline was chosen by the user, and stays."""
    here = {row["id"] for feature in shown_features() for row in kit().status(feature) if row["state"] in (*_USABLE, "offline")}
    prefix = f"{MUSIC_MODEL_PREFIX}/"
    found = []
    for ident, row in components().items():
        if row["kind"] != "model" or ident in here:
            continue
        rel = row.get("path", "")
        if not include_music_model and rel.startswith(prefix):
            continue
        pinned = row["files"][0]
        candidates = [folder / rel]
        if rel.startswith(prefix):
            candidates.append(folder / rel.removeprefix(prefix))
        for file in candidates:
            if not file.is_file() or file.stat().st_size != pinned["size"]:
                continue
            if sha256(file, cancelled) == pinned["sha256"]:
                found.append((ident, file))
                break
    return found


def amount(step: dict[str, Any]) -> str:
    done, total = step.get("bytes_done") or 0, step.get("bytes_total") or 0
    unit, name = (1e9, "GB") if total >= 1e9 else (1e6, "MB")
    return f"{done / unit:.1f} / {total / unit:.1f} {name}" if total else ""


def describe(step: dict[str, Any]) -> str:
    verb = {"download": "Downloading", "verify": "Checking", "unpack": "Unpacking", "copy": "Copying"}.get(step["stage"], "Waiting for")
    return " ".join(filter(None, (verb, step.get("component") or step.get("file"), amount(step))))


def without(feature: str, have: Iterable[str]) -> str | None:
    """The feature for what `feature` needs besides `have`, None for nothing."""
    parts = [ident for ident in features()[feature] if ident not in have]
    if not parts:
        return None
    return next((name for name, others in features().items() if others == parts), feature)


def install(feature: str, *, have: Iterable[str] = (), say: Say | None = None, cancelled: Callable[[], bool] | None = None) -> None:
    """Fetch what is missing besides `have`. An interrupted download goes on where it stopped."""
    wanted = without(feature, have)
    if wanted is None:
        return
    last = ""

    def progress(step: dict[str, Any]) -> None:
        nonlocal last
        text = describe(step)
        if say and text != last:
            last = text
            say(text)

    kit().install(wanted, progress=progress, cancelled=cancelled)


def holds(path: Path, text: str) -> bool:
    """Nothing to write then: the weights folder may be a complete bundle on a disk that cannot be written."""
    try:
        return path.read_text(encoding="utf-8") == text
    except (OSError, ValueError):
        return False


def _linked(source: Path, target: Path) -> bool:
    try:
        os.link(source, target)
        return True
    except OSError:
        return False


def place(source: Path, target: Path, *, copy: bool = False, keep: bool = True) -> None:
    """Put a finished file where the engine looks for it, without extra space when both are on one disk.
    Another file that is there stays beside it, unless it is one of ours (`keep` is off)."""
    if source == target:
        return
    try:
        there, here = target.stat(), source.stat()
        if os.path.samestat(there, here) or (there.st_size, there.st_mtime_ns) == (here.st_size, here.st_mtime_ns):
            return
        if there.st_size == here.st_size and sha256(target) == sha256(source):
            return  # Such as the file of an offline bundle, which is not ours to replace.
    except FileNotFoundError:
        pass
    target.parent.mkdir(parents=True, exist_ok=True)
    working = target.with_name(f".{target.name}.{os.getpid()}.tmp")
    working.unlink(missing_ok=True)
    try:
        if copy or not _linked(source, working):
            shutil.copy2(source, working)
        if keep:
            put_in_place(working, target)
        else:
            working.replace(target)
    finally:
        working.unlink(missing_ok=True)
