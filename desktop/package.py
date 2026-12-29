"""Cross-platform (Linux & Windows) build-host packager for SG-03 Tape Deck.

Stages a relocatable CPython 3.12 seed, tape_deck Python source, bundled
audio showcase + prompt templates, licenses, and the standalone `tape-deck` CLI launcher
into `desktop/resources/` for electron-builder (`extraResources -> studio`).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import stat
import subprocess
import sys
import tempfile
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


def sha256(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as stream:
        while chunk := stream.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def run(*args: object, **kw: object) -> subprocess.CompletedProcess[bytes]:
    return subprocess.run([str(x) for x in args], check=True, **kw)  # type: ignore[arg-type]


def fetch(url: str, digest: str, target: Path) -> Path:
    with urllib.request.urlopen(url, timeout=120) as response, target.open("wb") as out:
        shutil.copyfileobj(response, out)
    if sha256(target) != digest:
        target.unlink()
        raise RuntimeError(f"{url} does not have the pinned SHA-256")
    return target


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


def copy_licenses(target: Path) -> list[Path]:
    """Tape Deck's own terms plus the ACE Music license and NOTICE, which must travel with the weights."""
    target.mkdir(parents=True, exist_ok=True)
    for name in ("LICENSE", "THIRD_PARTY.md"):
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


def _fetch_component(component: dict, target: Path) -> None:
    file, source = component["files"][0], component["sources"][0]
    url = f"https://github.com/{source['repo']}/releases/download/{source['tag']}/{file['name']}"
    print(f"[offline-bundle] Fetching {url} ...", flush=True)
    target.parent.mkdir(parents=True, exist_ok=True)
    fetch(url, file["sha256"], target)


def make_offline_bundle(args: argparse.Namespace) -> None:
    """Build a verified portable Windows/Linux offline bundle for cloud-drive sharing."""
    out = Path(args.output).expanduser().resolve()
    if out.exists() and any(out.iterdir()):
        raise RuntimeError(f"Output directory must be empty: {out}")
    out.mkdir(parents=True, exist_ok=True)
    inner = out / "tape-deck-offline"
    inner.mkdir(parents=True, exist_ok=True)

    target_os = args.target_os
    version = args.version or APP_VERSION
    sums: dict[str, str] = {}

    # 1. Optional desktop installer at bundle root
    if args.installer:
        inst = Path(args.installer).expanduser().resolve()
        if not inst.is_file():
            raise RuntimeError(f"Installer not found: {inst}")
        dest_inst = out / inst.name
        _place_file(inst, dest_inst, args.copy_mode)

    # 2. The pinned acemusic archive for the target OS
    rows = {
        c["id"]: c
        for c in json.loads(COMPONENTS.read_text(encoding="utf-8"))["components"]
        if c["platform"] in (f"{target_os}-x64", "any")
    }
    engine = rows["acemusic"]["files"][0]
    asset_name = engine["name"]
    bin_archive = inner / asset_name
    if args.binary_archive:
        _place_file(Path(args.binary_archive).expanduser().resolve(), bin_archive, args.copy_mode)
        if sha256(bin_archive) != engine["sha256"]:
            raise RuntimeError(f"{args.binary_archive} is not the pinned {asset_name}")
    else:
        _fetch_component(rows["acemusic"], bin_archive)
    bin_digest = sha256(bin_archive)
    sums[asset_name] = bin_digest

    # 3. Model weights (config.json + lm-* + dit + decoder)
    models_src = Path(args.models).expanduser().resolve()
    if not models_src.is_dir():
        raise RuntimeError(f"Models directory not found: {models_src}")
    models_dest = inner / "models"
    model_records: list[dict[str, object]] = []
    for fpath in sorted(models_src.rglob("*")):
        if not fpath.is_file():
            continue
        rel = fpath.relative_to(models_src)
        if any(part.startswith(".") for part in rel.parts):
            continue
        dest = models_dest / rel
        _place_file(fpath, dest, args.copy_mode)
        rel_str = (Path("models") / rel).as_posix()
        digest = sha256(dest)
        sums[rel_str] = digest
        model_records.append({"path": rel_str, "size": dest.stat().st_size, "sha256": digest})
    # The stem models are of no use without the program that runs them.
    if any((models_dest / rows[i]["path"]).is_file() for i in ("htdemucs", "htdemucs-6s")):
        server = models_dest / rows["audiocpp-server"]["path"]
        if not server.is_file():
            _fetch_component(rows["audiocpp-server"], server)
            rel_str = server.relative_to(inner).as_posix()
            sums[rel_str] = sha256(server)
            model_records.append({"path": rel_str, "size": server.stat().st_size, "sha256": sums[rel_str]})

    # 4. Licenses
    for path in copy_licenses(inner / "licenses"):
        sums[path.relative_to(inner).as_posix()] = sha256(path)

    manifest_name = f"tape-deck-offline-v{version}-{target_os}-x64.json"
    manifest = {
        "schema": "tape-deck-offline-bundle",
        "schema_version": 1,
        "release": f"v{version}",
        "platform": f"{target_os}-x64",
        "models_dir": "models",
        "binary": {
            "path": asset_name,
            "size": bin_archive.stat().st_size,
            "sha256": bin_digest,
        },
        "models": model_records,
    }
    manifest_path = inner / manifest_name
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    sums[manifest_name] = sha256(manifest_path)

    sum_lines = [f"{digest}  {rel}" for rel, digest in sorted(sums.items())]
    (inner / "SHA256SUMS.txt").write_text("\n".join(sum_lines) + "\n", encoding="utf-8")

    readme = (
        f"SG-03 Tape Deck v{version} ({target_os.capitalize()} x64) 离线包使用说明\n"
        f"（Powered by ACE-Music-V1-Flash）\n"
        f"=====================================================================\n\n"
        f"1. 保持本文件夹的完整目录结构不变（不要把 tape-deck-offline 里的文件拆散）。\n"
        f"2. 先双击运行根目录的安装包（Tape-Deck-{version}-win-x64.exe）完成客户端安装。\n"
        f"   （安装后即可直接打开「模板与案例库」，全部积木模板内置于本地，示例音频支持在线按需试听并自动缓存至本机！）\n"
        f"3. 如需在本地 NVIDIA 显卡（8 GB 及以上显存）上生成新音乐：\n"
        f"   a) 打开 Tape Deck → 顶部进入「引擎与设置」\n"
        f"   b) 点击「导入离线包」，选中本目录中的：\n"
        f"      tape-deck-offline/{manifest_name}\n"
        f"   c) 应用会自动校验并提取 Windows 原生 acemusic.exe，原地挂载 8.6 GiB 模型权重（不重复占空间）。\n"
        f"   d) 若首次在本机运行，点击「一键自动部署环境与模型」（已选清华镜像源，仅补齐 Python/vLLM GPU 运行时，不再重复下载 8.6 GiB 权重）。\n"
        f"   e) 点击「启动本地推理服务」，等待状态变为「本地引擎就绪」即可开始创作！\n\n"
        f"可用 tape-deck-offline/SHA256SUMS.txt 核对所有文件完整性。\n\n"
        f"许可：Tape Deck 采用 FSL-1.1-MIT，个人和商业使用均免费，禁止收费倒卖、套壳竞品和收费托管。官方下载页 https://slassgear.com/downloads/ 。\n"
        f"模型权重来自 ACE Music（https://acemusic.ai），适用 ACE Music v1 Flash Community License，使用即表示接受该许可及其可接受使用政策。\n"
        f"许可全文和 NOTICE 在 tape-deck-offline/licenses/。\n"
    )
    (out / "README-使用说明.txt").write_text(readme, encoding="utf-8")
    total_gb = sum(p.stat().st_size for p in out.rglob("*") if p.is_file()) / (1024**3)
    print(f"Created offline bundle ({total_gb:.2f} GiB, {len(model_records)} model files) -> {out}")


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

    p_off = sub.add_parser("offline-bundle", help="Build a portable offline bundle (installer + native binary + weights)")
    p_off.add_argument("--output", required=True, type=Path)
    p_off.add_argument("--models", required=True, type=Path)
    p_off.add_argument("--installer", type=Path, default=None)
    p_off.add_argument("--binary-archive", type=Path, default=None)
    p_off.add_argument("--target-os", choices=("windows", "linux"), default="windows")
    p_off.add_argument("--version", default=APP_VERSION)
    p_off.add_argument("--copy-mode", choices=("hardlink", "copy"), default="hardlink")
    p_off.set_defaults(func=make_offline_bundle)

    args = parser.parse_args()
    args.func(args)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
