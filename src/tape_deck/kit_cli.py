"""`tape-deck components` and `tape-deck data`: what the environment page of the app does, for the terminal."""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from . import data_folder, kit_store, offline_bundle
from .client import AceMusicError, AceMusicManager
from .constants import default_studio_home
from .data_folder import refuse_program_folder
from .kit_service import KitService, fetch, resolve_kit_bundle_dir, settle, status

KINDS = ("models", "components", "updates")


def saved_models_dir(home: Path) -> Path | None:
    try:
        chosen = json.loads((home / "studio_settings.json").read_text(encoding="utf-8-sig")).get("models_dir")
    except (OSError, ValueError, AttributeError):
        return None
    return Path(chosen).expanduser() if chosen else None


def _save_models_dir(home: Path, folder: Path) -> None:
    file = home / "studio_settings.json"
    try:
        settings = json.loads(file.read_text(encoding="utf-8-sig"))
    except FileNotFoundError:
        settings = {}
    settings["models_dir"] = "" if folder == home / "models" else str(folder)
    working = file.with_suffix(".tmp")
    working.write_text(json.dumps(settings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    working.chmod(0o600)  # It may hold an API key.
    working.replace(file)


def add_commands(sub: Any) -> None:
    features = kit_store.shown_features()
    parser = sub.add_parser("components", help="Install, check and move acemusic, the stem models and the audio tagger")
    parser.add_argument("--json", action="store_true")
    actions = parser.add_subparsers(dest="action", required=True)
    actions.add_parser("status", help="What is installed, and where")
    for name, about in (("install", "Fetch what is missing; an interrupted download goes on"), ("repair", "Check every byte and fetch again what is damaged")):
        part = actions.add_parser(name, help=about)
        part.add_argument("feature", nargs="?", choices=features, help="Default: all")
        if name == "repair":
            part.add_argument("--replace", action="store_true", help="Also replace damaged models that you put there or changed yourself")
    bundle = actions.add_parser("import", help="Import an offline bundle")
    bundle.add_argument("path", type=Path)
    bundle.add_argument("--copy", action="store_true", help="Copy the music model into the data folder, so that the bundle can go; otherwise it is used in the bundle")
    create = actions.add_parser("bundle", help="Make an offline bundle of the components (without the music model)")
    create.add_argument("folder", type=Path)
    create.add_argument("--feature", action="append", choices=features, default=[])
    folder = actions.add_parser("folder", help="Show or change where models, packs and app updates are kept, for all SG tools")
    folder.add_argument("kind", nargs="?", choices=KINDS)
    folder.add_argument("path", nargs="?", type=Path)
    folder.add_argument("--move", action="store_true", help="Take the content along; otherwise the old folder is still read")
    mirror = actions.add_parser("mirror", help="Show or set download mirrors; an empty value goes back to the default")
    mirror.add_argument("--models")
    mirror.add_argument("--packs")

    data = sub.add_parser("data", help="Show or move the folder with songs, results, settings, runtime and music model")
    data.add_argument("--move", type=Path, metavar="FOLDER")
    data.add_argument("--json", action="store_true")


def _step(progress: dict[str, Any]) -> None:
    print(f"\r\033[K{kit_store.describe(progress)}", end="", file=sys.stderr, flush=True)


def run_components(mgr: AceMusicManager, args: argparse.Namespace) -> int:
    kit = kit_store.kit()
    features = kit_store.shown_features()
    use_weights = lambda folder: _use(mgr, folder)  # noqa: E731
    result: Any = None
    if args.action == "status":
        kit_store.take_over(mgr.paths.models_dir)
    if args.action in ("install", "repair"):
        options = {"replace": True} if getattr(args, "replace", False) else {}
        for feature in [args.feature] if args.feature else features:
            fetch(
                mgr,
                args.action,
                feature,
                progress=_step,
                use_weights=use_weights,
                switch_weights=(feature == kit_store.MUSIC_MODEL_FEATURE),
                **options,
            )
        print(file=sys.stderr)
    elif args.action == "import":
        own = offline_bundle.find(args.path)
        if own:
            service = KitService(lambda: mgr, use_weights, lambda: False)
            service.load_bundle(own, copy=args.copy, step=_step)
            print(file=sys.stderr)
        else:
            if not args.copy:
                refuse_program_folder(args.path)
            kit.import_bundle(resolve_kit_bundle_dir(args.path), progress=_step, reference=not args.copy)
            settle(mgr, use_weights=use_weights, switch_weights=True)
            print(file=sys.stderr)
    elif args.action == "bundle":
        refuse_program_folder(args.folder)
        result = {"path": str(kit.create_bundle(args.folder, args.feature, progress=_step))}
    elif args.action == "folder":
        if args.path:
            refuse_program_folder(args.path)
        if args.path and args.move:
            kit.move_location(args.kind, args.path, progress=_step)
            settle(mgr, use_weights=use_weights, switch_weights=True)
        elif args.path:
            kit.set_location(args.kind, args.path)
            settle(mgr, use_weights=use_weights, switch_weights=True)
        result = kit.locations()
    elif args.action == "mirror":
        if args.models is not None or args.packs is not None:
            now = kit.mirrors()
            kit.set_mirrors(**{key: now.get(key, "") if getattr(args, key) is None else getattr(args, key) for key in ("models", "packs")})
        result = kit.mirrors()
    if result is None:
        result = {feature: status(mgr, feature) for feature in features}
        if not args.json:
            for feature, rows in result.items():
                for row in rows:
                    print(f"{feature:<12} {row['id']:<16} {row['state']:<10} {row.get('path') or ''}")
            return 0
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


def _use(mgr: AceMusicManager, folder: Path) -> None:
    from .client import ProjectPaths

    _save_models_dir(mgr.paths.root, folder)
    mgr.paths = ProjectPaths.discover(root=mgr.paths.root, models_dir=folder)


def run_data(mgr: AceMusicManager, args: argparse.Namespace, use: data_folder.InUse) -> int:
    home = default_studio_home(Path(__file__).resolve().parents[2], follow=False)
    if args.move:
        if mgr.service_status().get("running"):
            raise AceMusicError("Stop the engine first: tape-deck service stop")
        last = ()

        def progress(stage: str, done: int, total: int) -> None:
            nonlocal last
            if (now := (stage, done * 100 // max(1, total))) != last:
                last = now
                _step({"stage": stage, "bytes_done": done, "bytes_total": total})

        data_folder.move(home, args.move, use=use, progress=progress)
        print(file=sys.stderr)
    now = data_folder.describe(home)
    print(json.dumps(now, ensure_ascii=False, indent=2) if args.json else now["path"])
    return 0
