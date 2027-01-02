"""Cross-platform (Linux & Windows) build-host packager for SG-03 Tape Deck.

Stages a relocatable CPython 3.12 seed, tape_deck Python source, bundled
audio showcase + prompt templates, licenses, and the standalone `tape-deck` CLI launcher
into `desktop/resources/` for electron-builder (`extraResources -> studio`).
"""

from __future__ import annotations

import argparse
import hashlib
import http.client
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parent
sys.path.insert(0, str(REPO / "src"))

from tape_deck.constants import APP_VERSION  # noqa: E402

PYTHON_VERSION = "3.12.12"
IS_WIN = sys.platform == "win32"
KIT_LOCK = HERE / "kit.lock.json"
COMPONENTS = REPO / "src" / "tape_deck" / "data" / "components.json"
ADDON_FEATURE_IDS = frozenset({"htdemucs", "htdemucs-6s", "tagger"})
ACE_WEIGHTS_PREFIX = "audio/ace-music-v1-flash/"
TAGGER_LABELS_NAME = "audioset_music_labels.json"
PYTHON_PACKAGES = HERE / "python-packages.txt"
VC_RUNTIME = ("msvcp140.dll", "msvcp140_1.dll", "vcruntime140.dll", "vcruntime140_1.dll")
# The LGPL build that Rift Frame uses too. The GPL ones have x264, which may not go into this app.
FFMPEG_VERSION = "n8.1.4-18-g22b33bc196"
FFMPEG = {
    "name": f"ffmpeg-{FFMPEG_VERSION}-win64-lgpl-shared-8.1.zip",
    "size": 81598089,
    "sha256": "592f2e69cfe0ba612b2f2335cb6dbc01b08894271ad71fcef000d44d088e8786",
} if IS_WIN else {
    "name": f"ffmpeg-{FFMPEG_VERSION}-linux64-lgpl-8.1.tar.xz",
    "size": 56527484,
    "sha256": "9ace05149d54470ffd49eb9db1ce2ecfc9bdb3431f921c6a617335e9532edf6b",
}
FFMPEG_SOURCES = [
    {"type": "github", "repo": "SlassGear/rift-frame", "tag": "v0.4.1"},
    {"type": "url", "base": f"https://modelscope.cn/models/winkidney/slassgear-components/resolve/master/ffmpeg-lgpl/{FFMPEG_VERSION}/"},
]


def _addon_component_ids(doc: dict) -> frozenset[str]:
    """Derive addon component IDs dynamically from components.json features."""
    return frozenset(
        cid
        for feat in doc.get("features", ())
        if feat.get("id") in ADDON_FEATURE_IDS
        for cid in feat.get("components", ())
    )


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def run(*args: object, **kw: object) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run([str(x) for x in args], check=True, **kw)  # type: ignore[arg-type]


def fetch(
    url: str,
    digest: str,
    target: Path,
    *,
    expected_size: int | None = None,
    retries: int = 3,
) -> Path:
    target.parent.mkdir(parents=True, exist_ok=True)
    part = target.with_name(f".{target.name}.part")
    last_err: Exception | None = None
    for attempt in range(1, max(1, retries) + 1):
        part.unlink(missing_ok=True)
        try:
            req = urllib.request.Request(
                url,
                headers={"User-Agent": f"SG03-TapeDeck-Packager/{APP_VERSION}"},
            )
            with urllib.request.urlopen(req, timeout=180) as response, part.open("wb") as out:
                shutil.copyfileobj(response, out)
            if expected_size is not None and part.stat().st_size != expected_size:
                raise RuntimeError(
                    f"{url} size mismatch: got {part.stat().st_size}, expected {expected_size}"
                )
            if sha256(part).lower() != digest.lower():
                raise RuntimeError(f"{url} does not have the pinned SHA-256")
            part.replace(target)
            return target
        except (urllib.error.URLError, http.client.HTTPException, OSError, RuntimeError) as exc:
            part.unlink(missing_ok=True)
            last_err = exc
            if attempt < retries:
                print(
                    f"[fetch] Attempt {attempt}/{retries} failed for {url}: {exc}; retrying...",
                    file=sys.stderr,
                    flush=True,
                )
                time.sleep(min(2 * attempt, 6))
        except BaseException:
            part.unlink(missing_ok=True)
            raise
    raise RuntimeError(f"Failed to fetch {url}: {last_err}") from last_err


def fetch_kit(folder: Path) -> Path:
    """The kakunouko program, which downloads and keeps the components, and its Python client in python/."""
    lock = json.loads(KIT_LOCK.read_text(encoding="utf-8"))
    program = folder / ("kakunouko.exe" if IS_WIN else "kakunouko")
    rows = [lock["windows" if IS_WIN else "linux"], lock["python"]]
    stamp, wanted = folder / "version.txt", "\n".join(row["sha256"] for row in rows)
    if program.is_file() and stamp.is_file() and stamp.read_text(encoding="utf-8").strip() == wanted:
        return program
    folder.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=folder) as tmp:
        new = Path(tmp) / "new"
        archive, wheel = (fetch(lock["url"] + row["file"], row["sha256"], Path(tmp) / row["file"]) for row in rows)
        shutil.unpack_archive(archive, new)
        shutil.unpack_archive(wheel, folder / "python", "zip")
        for path in new.iterdir():
            path.replace(folder / path.name)  # Also while an app from this checkout runs the old one.
    stamp.write_text(wanted + "\n", encoding="utf-8")
    return program


def py_exe(root: Path) -> Path:
    return root / ("python.exe" if IS_WIN else "bin/python3")


def managed_python(uv: str, scratch: Path) -> Path:
    env = dict(os.environ, UV_PYTHON_INSTALL_DIR=str(scratch / "managed-python"))
    run(uv, "python", "install", PYTHON_VERSION, "--no-bin", env=env)
    seeds = [
        p
        for p in (scratch / "managed-python").glob(f"cpython-{PYTHON_VERSION}-*")
        if py_exe(p).is_file()
    ]
    if len(seeds) != 1:
        raise RuntimeError(f"Expected 1 managed CPython {PYTHON_VERSION} seed, found {len(seeds)}")
    return seeds[0]


def prune_python(py_dest: Path) -> None:
    lib_root = py_dest / ("Lib" if IS_WIN else "lib/python3.12")
    bin_root = py_dest / ("Scripts" if IS_WIN else "bin")
    prune_paths: list[Path] = [
        py_dest / "include",
        py_dest / "share",
        lib_root / "test",
        lib_root / "idlelib",
        lib_root / "tkinter",
        lib_root / "turtledemo",
        lib_root / "ensurepip",
        lib_root / "lib2to3",
        lib_root / "site-packages" / "pip",
    ]
    if not IS_WIN:
        for pattern in ("tcl*", "tk*", "libtcl*", "libtk*"):
            prune_paths.extend((py_dest / "lib").glob(pattern))
    else:
        prune_paths.append(py_dest / "tcl")
    if bin_root.is_dir():
        prune_paths.extend(bin_root.glob("pip*"))
        prune_paths.extend(bin_root.glob("idle*"))
    site_pkg = lib_root / "site-packages"
    if site_pkg.is_dir():
        prune_paths.extend(site_pkg.glob("pip-*.dist-info"))

    for target in prune_paths:
        if target.is_dir() and not target.is_symlink():
            shutil.rmtree(target, ignore_errors=True)
        elif target.exists() or target.is_symlink():
            target.unlink(missing_ok=True)
    for cache_dir in py_dest.rglob("__pycache__"):
        shutil.rmtree(cache_dir, ignore_errors=True)


def add_python_packages(uv: str, py_dest: Path, scratch: Path) -> None:
    """Install PYTHON_PACKAGES into the app's own Python."""
    packages = scratch / "packages"
    run(uv, "pip", "install", "--python", py_exe(py_dest), "--target", packages, "--no-deps", "--require-hashes",
        "--only-binary", ":all:", "-r", PYTHON_PACKAGES)
    if IS_WIN:
        # Windows looks for them next to python.exe first.
        for name in VC_RUNTIME:
            shutil.copyfile(packages / "Scripts" / name, py_dest / name)
    site = py_dest / ("Lib" if IS_WIN else "lib/python3.12") / "site-packages"
    for folder in ("numpy", "numpy.libs", "onnxruntime", *(p.name for p in packages.glob("*.dist-info"))):
        if (packages / folder).is_dir():
            shutil.copytree(packages / folder, site / folder, ignore=shutil.ignore_patterns("tests", "__pycache__"))


def add_ffmpeg(stage: Path, scratch: Path) -> None:
    """Put ffmpeg, ffprobe and their license where tape_deck.bundled_tools looks for them."""
    archive, unpacked = scratch / FFMPEG["name"], scratch / "ffmpeg"
    _fetch_component({"id": "ffmpeg", "sources": FFMPEG_SOURCES}, FFMPEG, archive)
    shutil.unpack_archive(archive, unpacked, **({} if IS_WIN else {"filter": "data"}))
    (root,) = unpacked.iterdir()
    target = stage / "ffmpeg"
    (target / "bin").mkdir(parents=True)
    for path in (root / "bin").iterdir():
        if path.stem != "ffplay":
            shutil.copy2(path, target / "bin" / path.name)
    shutil.copyfile(root / "LICENSE.txt", target / "LICENSE.txt")
    # LGPL-3.0 refers to the text of GPL-3.0. Make NOTICES.txt anew for another build.
    for name in ("COPYING.GPLv3", "NOTICES.txt"):
        shutil.copyfile(REPO / "licenses" / "ffmpeg" / name, target / name)


def copy_licenses(target: Path) -> list[Path]:
    """Tape Deck's own terms plus the ACE Music license and NOTICE, which must travel with the weights."""
    target.mkdir(parents=True, exist_ok=True)
    for name in ("LICENSE", "LICENSE-VI.md", "THIRD_PARTY.md"):
        shutil.copyfile(REPO / name, target / name)
    shutil.copytree(REPO / "licenses" / "ace-music", target / "ace-music")
    return sorted(p for p in target.rglob("*") if p.is_file())


def make_desktop(args: argparse.Namespace) -> None:
    stage = HERE / "resources"
    if stage.exists():
        shutil.rmtree(stage)
    stage.mkdir(parents=True)

    with tempfile.TemporaryDirectory(prefix="tape-deck-stage-") as tmp:
        scratch = Path(tmp)
        seed = managed_python(args.uv, scratch)
        py_dest = stage / "python"
        shutil.copytree(seed, py_dest, symlinks=not IS_WIN)
        prune_python(py_dest)

        py_bin = py_exe(py_dest)
        prefix = subprocess.check_output(
            [str(py_bin), "-I", "-B", "-c", "import sys; print(sys.prefix)"],
            text=True,
        ).strip()
        if Path(prefix).resolve() != py_dest.resolve():
            raise RuntimeError(f"Bundled Python is not relocatable: {prefix} != {py_dest}")
        add_python_packages(args.uv, py_dest, scratch)
        add_ffmpeg(stage, scratch)

    shutil.copytree(
        REPO / "src" / "tape_deck",
        stage / "source" / "tape_deck",
        ignore=shutil.ignore_patterns("__pycache__", "*.pyc"),
    )
    shutil.copytree(
        REPO / "examples" / "showcase",
        stage / "showcase",
        ignore=shutil.ignore_patterns("audio", "__pycache__"),
    )

    lic_dir = stage / "licenses"
    copy_licenses(lic_dir)

    program = fetch_kit(HERE / "kit")
    bin_dir = stage / "bin"
    bin_dir.mkdir(parents=True, exist_ok=True)
    shutil.copy2(program, bin_dir / program.name)
    shutil.copyfile(program.parent / "THIRD_PARTY.txt", lic_dir / "kakunouko-THIRD_PARTY.txt")
    shutil.copytree(program.parent / "python" / "libkakunouko", stage / "source" / "libkakunouko", ignore=shutil.ignore_patterns("__pycache__"))
    if IS_WIN:
        cmd_body = (
            "@echo off\r\n"
            "setlocal\r\n"
            "set STUDIO_ROOT=%~dp0..\r\n"
            "set PYTHONPATH=%STUDIO_ROOT%\\source\r\n"
            "set PYTHONUTF8=1\r\n"
            "set PYTHONNOUSERSITE=1\r\n"
            "set PYTHONHOME=\r\n"
            "set VIRTUAL_ENV=\r\n"
            "\"%STUDIO_ROOT%\\python\\python.exe\" -s -B -m tape_deck.cli %*\r\n"
        )
        (bin_dir / "tape-deck.cmd").write_text(cmd_body, encoding="utf-8")
        out = subprocess.check_output(["cmd", "/c", str(bin_dir / "tape-deck.cmd"), "--version"], text=True).strip()
    else:
        sh_body = (
            "#!/usr/bin/env bash\n"
            "set -euo pipefail\n"
            "SCRIPT_PATH=\"$(readlink -f \"${BASH_SOURCE[0]}\")\"\n"
            "SCRIPT_DIR=\"$(dirname \"${SCRIPT_PATH}\")\"\n"
            "STUDIO_ROOT=\"$(cd \"${SCRIPT_DIR}/..\" && pwd)\"\n"
            "export PYTHONPATH=\"${STUDIO_ROOT}/source\"\n"
            "export PYTHONUTF8=1\n"
            "export PYTHONNOUSERSITE=1\n"
            "unset PYTHONHOME PYTHONSTARTUP VIRTUAL_ENV CONDA_PREFIX\n"
            "exec \"${STUDIO_ROOT}/python/bin/python3\" -s -B -m tape_deck.cli \"$@\"\n"
        )
        launcher = bin_dir / "tape-deck"
        launcher.write_text(sh_body, encoding="utf-8")
        launcher.chmod(launcher.stat().st_mode | stat.S_IXUSR | stat.S_IXGRP | stat.S_IXOTH)
        out = subprocess.check_output([str(bin_dir / "tape-deck"), "--version"], text=True).strip()

    print(f"Staged SG-03 Tape Deck {APP_VERSION} resources OK ({out}) -> {stage}")


def make_checksums(args: argparse.Namespace) -> None:
    rel_dir = Path(args.release_dir).expanduser().resolve()
    os_tag = args.os or ("windows" if IS_WIN else "linux")
    exts = (".exe", ".zip") if os_tag == "windows" else (".AppImage", ".tar.gz")
    artifacts = sorted(
        p
        for p in rel_dir.iterdir()
        if p.is_file() and p.name.startswith("Tape-Deck-") and p.name.endswith(exts)
    )
    if not artifacts:
        raise RuntimeError(f"No packaged {os_tag} artifacts found in {rel_dir}")
    lines = [f"{sha256(p)}  {p.name}" for p in artifacts]
    out = rel_dir / f"SHA256SUMS-{os_tag}.txt"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(f"Wrote {out} ({len(lines)} entries)")


def _place_file(source: Path, target: Path, copy_mode: str = "hardlink") -> None:
    target.parent.mkdir(parents=True, exist_ok=True)
    if copy_mode == "hardlink":
        try:
            os.link(source, target)
            return
        except OSError:
            pass
    shutil.copyfile(source, target)


def _verify_file(path: Path, expected_size: int | None, expected_sha256: str, label: str) -> str:
    if not path.is_file():
        raise RuntimeError(f"Missing expected file for {label}: {path}")
    actual_size = path.stat().st_size
    if expected_size is not None and actual_size != expected_size:
        raise RuntimeError(
            f"Size mismatch for {label} ({path.name}): got {actual_size}, expected {expected_size}"
        )
    actual_sha = sha256(path)
    if actual_sha.lower() != expected_sha256.lower():
        raise RuntimeError(
            f"SHA-256 mismatch for {label} ({path.name}): got {actual_sha}, expected {expected_sha256}"
        )
    return actual_sha


def _source_url(source: dict, file_spec: dict) -> str:
    stype = source.get("type")
    if stype == "github":
        rel = source.get("file") or file_spec["name"]
        return f"https://github.com/{source['repo']}/releases/download/{source['tag']}/{urllib.parse.quote(rel, safe='/')}"
    if stype == "huggingface":
        endpoint = (os.environ.get("HF_ENDPOINT") or "https://huggingface.co").rstrip("/")
        revision = source.get("revision") or "main"
        rel = source.get("file") or file_spec["name"]
        return f"{endpoint}/{source['repo']}/resolve/{revision}/{urllib.parse.quote(rel, safe='/')}"
    if stype == "modelscope":
        return f"https://modelscope.cn/models/{source['repo']}/resolve/{source.get('revision') or 'master'}/{urllib.parse.quote(source['file'], safe='/')}"
    if stype == "url":
        return source["base"] + urllib.parse.quote(file_spec["name"])
    raise RuntimeError(f"Unsupported component source: {source!r}")


def _fetch_component(component: dict, file_spec: dict, target: Path) -> None:
    sources = component.get("sources") or []
    if not sources:
        raise RuntimeError(f"Component {component.get('id')} has no download sources")
    last_err: Exception | None = None
    for source in sources:
        url = _source_url(source, file_spec)
        print(f"[offline-bundle] Fetching {component['id']} -> {url} ...", flush=True)
        try:
            fetch(url, file_spec["sha256"], target, expected_size=file_spec.get("size"))
            return
        except Exception as exc:
            last_err = exc
            print(f"[offline-bundle] Source failed ({url}): {exc}", file=sys.stderr, flush=True)
    raise RuntimeError(f"All sources failed for {component['id']} ({file_spec['name']}): {last_err}") from last_err


def _find_local_model(rel_path: str, models_src: Path, htdemucs_dir: Path | None) -> Path | None:
    candidates: list[Path] = [models_src / rel_path]
    if rel_path.startswith(ACE_WEIGHTS_PREFIX):
        candidates.append(models_src / rel_path.removeprefix(ACE_WEIGHTS_PREFIX))
    if htdemucs_dir is not None:
        candidates.append(htdemucs_dir / Path(rel_path).name)
        candidates.append(htdemucs_dir / rel_path)
    if models_src.name == "ace-music-v1-flash" and models_src.parent.name == "audio":
        candidates.append(models_src.parent.parent / rel_path)
    for cand in candidates:
        if cand.is_file():
            return cand
    return None


def make_offline_bundle(args: argparse.Namespace) -> None:
    """Build a 100% native kakunouko (格纳库) full-featured offline bundle for Windows/Linux."""
    out = Path(args.output).expanduser().resolve()
    if out.exists() and any(out.iterdir()):
        raise RuntimeError(f"Output directory must be empty: {out}")
    models_src = Path(args.models).expanduser().resolve()
    if not models_src.is_dir():
        raise RuntimeError(f"Models directory not found: {models_src}")
    htdemucs_dir: Path | None = None
    if args.htdemucs_dir:
        htdemucs_dir = Path(args.htdemucs_dir).expanduser().resolve()
        if not htdemucs_dir.is_dir():
            raise RuntimeError(f"HTDemucs directory not found: {htdemucs_dir}")

    out.mkdir(parents=True, exist_ok=True)
    inner = out / "tape-deck-offline"
    inner.mkdir(parents=True, exist_ok=True)

    target_os = args.target_os
    version = args.version or APP_VERSION
    include_addons = getattr(args, "include_addons", True)
    sums: dict[str, str] = {}

    # 1. Optional desktop installer at bundle root
    installer_name: str | None = None
    installer_digest: str | None = None
    if args.installer:
        inst = Path(args.installer).expanduser().resolve()
        if not inst.is_file():
            raise RuntimeError(f"Installer not found: {inst}")
        dest_inst = out / inst.name
        _place_file(inst, dest_inst, args.copy_mode)
        installer_name = dest_inst.name
        installer_digest = sha256(dest_inst)

    # 2. Load pinned components dynamically from src/tape_deck/data/components.json
    doc = json.loads(COMPONENTS.read_text(encoding="utf-8"))
    addon_ids = _addon_component_ids(doc)
    platform_tag = f"{target_os}-x64"
    selected = [
        c
        for c in doc["components"]
        if c["platform"] in (platform_tag, "any")
        and (include_addons or c["id"] not in addon_ids)
    ]

    pack_count = 0
    model_count = 0
    for row in selected:
        cid = row["id"]
        kind = row["kind"]
        files = row["files"]

        if kind == "pack":
            for file_spec in files:
                dest = inner / file_spec["name"]
                if cid == "acemusic" and args.binary_archive:
                    src = Path(args.binary_archive).expanduser().resolve()
                    if not src.is_file():
                        raise RuntimeError(f"Binary archive not found: {src}")
                    _place_file(src, dest, args.copy_mode)
                else:
                    _fetch_component(row, file_spec, dest)
                digest = _verify_file(dest, file_spec.get("size"), file_spec["sha256"], f"{cid} ({file_spec['name']})")
                sums[dest.relative_to(inner).as_posix()] = digest
                pack_count += 1
        elif kind == "model":
            for file_spec in files:
                rel_path = row["path"] if len(files) == 1 else f"{row['path'].rstrip('/')}/{file_spec['name']}"
                dest = inner / "models" / rel_path
                local_src = _find_local_model(rel_path, models_src, htdemucs_dir)
                if local_src is not None:
                    _place_file(local_src, dest, args.copy_mode)
                else:
                    _fetch_component(row, file_spec, dest)
                digest = _verify_file(dest, file_spec.get("size"), file_spec["sha256"], f"{cid} ({rel_path})")
                sums[dest.relative_to(inner).as_posix()] = digest
                model_count += 1

                # Copy optional non-pinned sidecar label map alongside panns_mnv2.onnx if present
                if cid == "panns-mnv2":
                    label_candidates: list[Path] = []
                    if local_src is not None:
                        label_candidates.append(local_src.parent / TAGGER_LABELS_NAME)
                    label_candidates.append(models_src / "audio-tagger" / TAGGER_LABELS_NAME)
                    if models_src.name == "ace-music-v1-flash" and models_src.parent.name == "audio":
                        label_candidates.append(models_src.parent.parent / "audio-tagger" / TAGGER_LABELS_NAME)
                    label_src = next((p for p in label_candidates if p.is_file()), None)
                    if label_src is not None:
                        label_dest = inner / "models" / "audio-tagger" / TAGGER_LABELS_NAME
                        _place_file(label_src, label_dest, args.copy_mode)
                        sums[label_dest.relative_to(inner).as_posix()] = sha256(label_dest)
        else:
            raise RuntimeError(f"Unsupported component kind {kind!r} for {cid}")

    # 3. Licenses (LICENSE, LICENSE-VI.md, THIRD_PARTY.md, ace-music/*)
    for path in copy_licenses(inner / "licenses"):
        sums[path.relative_to(inner).as_posix()] = sha256(path)

    # 4. Write inner SHA256SUMS.txt (no legacy manifest JSON — kakunouko inspects against components.json)
    inner_sums_path = inner / "SHA256SUMS.txt"
    sum_lines = [f"{digest}  {rel}" for rel, digest in sorted(sums.items())]
    inner_sums_path.write_text("\n".join(sum_lines) + "\n", encoding="utf-8")

    # Optional root SHA256SUMS.txt when installer is bundled at root
    if installer_name and installer_digest:
        root_sum_lines = [
            f"{installer_digest}  {installer_name}",
            f"{sha256(inner_sums_path)}  tape-deck-offline/SHA256SUMS.txt",
        ]
        (out / "SHA256SUMS.txt").write_text("\n".join(root_sum_lines) + "\n", encoding="utf-8")

    # 5. Updated crisp README-使用说明.txt
    default_installer = (
        f"Tape-Deck-{version}-win-x64.exe"
        if target_os == "windows"
        else f"Tape-Deck-{version}-linux-x86_64.AppImage"
    )
    shown_installer = installer_name or default_installer
    acemusic_bin = "acemusic.exe" if target_os == "windows" else "acemusic"
    installer_sha_note = (
        f"根目录安装包 SHA-256：{installer_digest}  {installer_name}\n"
        if installer_name and installer_digest
        else ""
    )
    addons_note = (
        " + ONNX 音频反推标签器 + HTDemucs 4/6 轨分轨模型与推理服务"
        if include_addons
        else ""
    )

    readme = (
        f"SG-03 Tape Deck v{version} ({target_os.capitalize()} x64) 离线包使用说明\n"
        f"（格纳库 Kakunouko 原生离线包 · Powered by ACE-Music-V1-Flash）\n"
        f"=====================================================================\n\n"
        f"1. 请保持本文件夹的完整目录结构不变（切勿拆散或重命名 tape-deck-offline/ 内的目录与文件）。\n"
        f"2. 运行根目录安装包 {shown_installer} 完成客户端安装。\n"
        f"3. 打开 Tape Deck → 引擎与设置 → 环境（Environment）：\n"
        f"   a) 点击「导入离线包（Import a bundle）」；\n"
        f"   b) 选中本文件夹（或其中的 tape-deck-offline 文件夹）；\n"
        f"   c) 选择「直接使用离线包里的模型」（零额外磁盘占用）或「复制到共享模型目录」；\n"
        f"   d) 点击「安装」，将一次完成校验并导入 {acemusic_bin} + 8.6 GiB ACE-Music INT8 权重{addons_note}！\n"
        f"4. 首次使用还要在同一页的「GPU 运行环境」点「安装」：\n"
        f"   从国内镜像补齐 Python、PyTorch 和 vLLM（约 2.5 GB），不会重新下载 8.6 GiB 模型权重。\n"
        f"   6–8 GB 显存显卡（如 RTX 4060 / 3060 Ti）会自动以 INT8 + 分阶段模式启动，无需手动调整精度。\n"
        f"5. 完整图文操作手册：https://slassgear.com/tools/tape-deck/manual/\n"
        f"   官方下载与更新页：https://slassgear.com/downloads/\n\n"
        f"完整性校验：\n"
        f"{installer_sha_note}"
        f"离线包内全部文件的 SHA-256 清单见 tape-deck-offline/SHA256SUMS.txt。\n\n"
        f"许可声明：\n"
        f"- Tape Deck 采用 FSL-1.1-MIT，个人与商业创作均免费，禁止收费倒卖、套壳竞品及收费托管。\n"
        f"- 模型权重来自 ACE Music（https://acemusic.ai），适用 ACE Music v1 Flash Community License，使用即表示接受该许可及其可接受使用政策。\n"
        f"- 完整许可文本与 NOTICE 见 tape-deck-offline/licenses/。\n"
    )
    (out / "README-使用说明.txt").write_text(readme, encoding="utf-8")
    total_gb = sum(p.stat().st_size for p in out.rglob("*") if p.is_file()) / (1024**3)
    print(
        f"Created native kakunouko offline bundle ({total_gb:.2f} GiB, "
        f"{pack_count} pack(s), {model_count} model file(s)) -> {out}"
    )


def main() -> int:
    parser = argparse.ArgumentParser(description="SG-03 Tape Deck build-host packager")
    sub = parser.add_subparsers(dest="cmd", required=True)

    p_kit = sub.add_parser("kit", help="Fetch kakunouko and its Python client into desktop/kit, also to run from a checkout")
    p_kit.set_defaults(func=lambda args: print(fetch_kit(HERE / "kit")))

    p_desk = sub.add_parser("desktop", help="Stage relocatable Python 3.12, source, showcase, and CLI launcher")
    p_desk.add_argument("--uv", default="uv")
    p_desk.set_defaults(func=make_desktop)

    p_sum = sub.add_parser("checksums", help="Generate SHA256SUMS-<os>.txt for packaged artifacts")
    p_sum.add_argument("--release-dir", default=str(HERE / "release"))
    p_sum.add_argument("--os", choices=("linux", "windows"), default=None)
    p_sum.set_defaults(func=make_checksums)

    p_off = sub.add_parser("offline-bundle", help="Build a native kakunouko offline bundle (installer + packs + pinned models)")
    p_off.add_argument("--output", required=True, type=Path)
    p_off.add_argument("--models", required=True, type=Path)
    p_off.add_argument("--htdemucs-dir", type=Path, default=None)
    p_off.add_argument("--installer", type=Path, default=None)
    p_off.add_argument("--binary-archive", type=Path, default=None)
    p_off.add_argument("--target-os", choices=("windows", "linux"), default="windows")
    p_off.add_argument("--version", default=APP_VERSION)
    p_off.add_argument("--copy-mode", choices=("hardlink", "copy"), default="hardlink")
    p_off.add_argument("--include-addons", action=argparse.BooleanOptionalAction, default=True)
    p_off.set_defaults(func=make_offline_bundle)

    args = parser.parse_args()
    args.func(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
