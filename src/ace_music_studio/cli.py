"""Command-line entrypoint for ACE Music Studio."""

from __future__ import annotations

import argparse
import json
import re
import sys
from datetime import datetime
from pathlib import Path
from typing import Any

from .client import AceMusicError, AceMusicManager, ProjectPaths
from .constants import APP_VERSION
from .presets import PRESET_BY_KEY, STYLE_PRESETS, build_showcase_manifest
from .review import build_review_page, serve_review


def _slugify(text: str, max_len: int = 42) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    if not slug:
        slug = "track"
    return slug[:max_len].strip("-") or "track"


def _cmd_deploy(mgr: AceMusicManager, args: argparse.Namespace) -> int:
    if not args.skip_binary:
        mgr.install_binary(force=args.force_binary)
    if not args.skip_setup:
        mgr.setup_runtime(with_drafter=args.with_drafter)
    if not args.skip_download:
        mgr.download_models(
            source=args.source,
            precision=args.precision,
            dry_run=args.dry_run,
        )
    print("[deploy] ACE Music V1 Flash local deployment ready.", file=sys.stderr)
    return 0


def _cmd_service(mgr: AceMusicManager, args: argparse.Namespace) -> int:
    action = args.service_action
    if action == "start":
        extra_env = {}
        if args.no_flashinfer_sampler:
            extra_env["VLLM_USE_FLASHINFER_SAMPLER"] = "0"
        status = mgr.start_service(
            precision=args.precision,
            staged=args.staged,
            port=args.port,
            extra_env=extra_env or None,
        )
        print(json.dumps(status, ensure_ascii=False, indent=2))
        return 0
    if action == "stop":
        res = mgr.stop_service()
        print(json.dumps(res, ensure_ascii=False, indent=2))
        return 0
    if action == "restart":
        mgr.stop_service()
        status = mgr.start_service(
            precision=args.precision,
            staged=args.staged,
            port=args.port,
        )
        print(json.dumps(status, ensure_ascii=False, indent=2))
        return 0
    if action == "status":
        status = mgr.service_status()
        print(json.dumps(status, ensure_ascii=False, indent=2))
        return 0 if status.get("running") else 1
    if action == "hardware":
        hw = mgr.hardware_info()
        print(json.dumps(hw, ensure_ascii=False, indent=2))
        return 0
    if action == "logs":
        log_path = mgr.service_log_path()
        if not log_path.exists():
            print(f"No service log yet at {log_path}", file=sys.stderr)
            return 1
        lines = log_path.read_text(encoding="utf-8", errors="replace").splitlines()
        for line in lines[-args.tail :]:
            print(line)
        return 0
    return 2


def _cmd_presets(_mgr: AceMusicManager, args: argparse.Namespace) -> int:
    if args.json:
        payload = [
            {
                "key": p.key,
                "name_zh": p.name_zh,
                "name_en": p.name_en,
                "default_bpm": p.default_bpm,
                "default_key": p.default_key,
                "generic_prompt": p.generic_prompt,
                "ambient_prompt": p.ambient_prompt,
            }
            for p in STYLE_PRESETS
        ]
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0

    print("Available music presets (use with `generate --preset <key>`):\n")
    for p in STYLE_PRESETS:
        print(f"  {p.key:<22} {p.name_zh} ({p.name_en}) | {p.default_bpm} BPM | {p.default_key}")
    print("\nTip: Add `--ambient` with `--preset` to use the customized atmospheric prompt.")
    return 0


def _cmd_generate(mgr: AceMusicManager, args: argparse.Namespace) -> int:
    caption = (args.prompt or "").strip()
    bpm = args.bpm
    keyscale = args.key

    if args.preset:
        preset = PRESET_BY_KEY.get(args.preset)
        if not preset:
            available = ", ".join(PRESET_BY_KEY.keys())
            raise AceMusicError(f"Unknown preset '{args.preset}'. Available: {available}")
        base_prompt = preset.ambient_prompt if args.ambient else preset.generic_prompt
        if caption:
            caption = f"{base_prompt} {caption}"
        else:
            caption = base_prompt
        if bpm is None:
            bpm = max(60, preset.default_bpm - 14) if args.ambient else preset.default_bpm
        if keyscale is None:
            keyscale = preset.default_key

    if not caption:
        raise AceMusicError(
            "Please provide a prompt string or `--preset <name>`. Run `./acemusic-cli presets` to list presets."
        )

    lyrics = args.lyrics or ""
    if args.lyrics_file:
        if args.lyrics_file == "-":
            lyrics = sys.stdin.read()
        else:
            lyrics = Path(args.lyrics_file).read_text(encoding="utf-8")

    fmt = args.format
    if args.output:
        output_path = Path(args.output)
        if fmt is None and output_path.suffix:
            fmt = output_path.suffix.lstrip(".").lower()
    else:
        fmt = fmt or "mp3"
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        name_hint = args.preset if args.preset else _slugify(caption)
        output_path = mgr.paths.tracks_dir / f"{ts}_{name_hint}.{fmt}"

    def on_progress(msg: str) -> None:
        if not args.quiet:
            print(f"[generate] {msg}", file=sys.stderr, flush=True)

    result = mgr.generate(
        caption=caption,
        output_path=output_path,
        lyrics=lyrics,
        duration=args.duration,
        bpm=bpm,
        keyscale=keyscale,
        timesignature=args.meter,
        seed=args.seed,
        language=args.language,
        abc=args.abc,
        audio_format=fmt or "mp3",
        auto_start=not args.no_autostart,
        save_metadata=not args.no_metadata,
        progress_cb=on_progress,
    )

    if args.json:
        print(json.dumps(result.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(f"Saved: {result.output_path}")
        if result.score_path:
            print(f"Score: {result.score_path}")
    return 0


def _cmd_batch(mgr: AceMusicManager, args: argparse.Namespace) -> int:
    manifest_path = Path(args.manifest).expanduser().resolve()
    if not manifest_path.exists():
        if args.manifest == "showcase":
            manifest_data = build_showcase_manifest(
                duration=args.duration or 45,
                audio_format=args.format or "mp3",
            )
            manifest_path = mgr.paths.configs_dir / "showcase_8genres.json"
            manifest_path.write_text(
                json.dumps(manifest_data, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
        else:
            raise AceMusicError(f"Manifest not found: {manifest_path}")
    else:
        manifest_data = json.loads(manifest_path.read_text(encoding="utf-8"))

    out_dir = Path(args.out_dir).expanduser().resolve() if args.out_dir else mgr.paths.showcase_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    results_file = out_dir / "manifest_results.json"

    existing_by_id: dict[str, dict[str, Any]] = {}
    if results_file.exists():
        try:
            prev = json.loads(results_file.read_text(encoding="utf-8"))
            for t in prev.get("tracks", []):
                existing_by_id[t["id"]] = t
        except Exception:
            pass

    tracks = manifest_data.get("tracks", [])
    if args.only_genre:
        wanted = set(args.only_genre)
        tracks = [t for t in tracks if t.get("genre_key") in wanted]

    mgr.ensure_ready(auto_start=True)

    completed_tracks: list[dict[str, Any]] = []
    total = len(tracks)

    for idx, item in enumerate(tracks, start=1):
        tid = item["id"]
        fmt = args.format or item.get("format") or manifest_data.get("audio_format", "mp3")
        filename = item.get("filename") or f"{tid}.{fmt}"
        out_path = out_dir / filename
        meta_path = out_path.with_suffix(".meta.json")

        if args.skip_existing and out_path.exists() and out_path.stat().st_size > 1024:
            print(f"[{idx}/{total}] SKIP existing {filename}", file=sys.stderr, flush=True)
            merged = dict(item)
            if tid in existing_by_id:
                merged.update(existing_by_id[tid])
            elif meta_path.exists():
                try:
                    meta = json.loads(meta_path.read_text(encoding="utf-8"))
                    merged.update(meta)
                except Exception:
                    pass
            merged["output_path"] = str(out_path)
            completed_tracks.append(merged)
            continue

        dur = args.duration if args.duration is not None else item.get("duration", 45)
        print(
            f"\n[{idx}/{total}] Generating {item.get('title', tid)} -> {filename} (duration={dur}s) ...",
            file=sys.stderr,
            flush=True,
        )

        def on_progress(msg: str, _prefix: str = f"[{idx}/{total}]") -> None:
            print(f"  {_prefix} {msg}", file=sys.stderr, flush=True)

        res = mgr.generate(
            caption=item["prompt"],
            output_path=out_path,
            lyrics=item.get("lyrics", ""),
            duration=dur,
            bpm=item.get("bpm"),
            keyscale=item.get("keyscale"),
            timesignature=item.get("timesignature", 4),
            seed=item.get("seed"),
            abc=bool(item.get("abc", False)),
            audio_format=fmt,
            auto_start=True,
            save_metadata=True,
            progress_cb=on_progress,
        )
        merged = dict(item)
        merged.update(res.to_dict())
        completed_tracks.append(merged)

        # Save incremental checkpoint after every track
        payload = {
            "title": manifest_data.get("title", "ACE Music V1 Flash Batch Results"),
            "model": manifest_data.get("model", "ACE-Music/ACE-Music-V1-Flash"),
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "tracks": completed_tracks,
        }
        results_file.write_text(
            json.dumps(payload, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    # Final write (even if all skipped)
    payload = {
        "title": manifest_data.get("title", "ACE Music V1 Flash Batch Results"),
        "model": manifest_data.get("model", "ACE-Music/ACE-Music-V1-Flash"),
        "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "tracks": completed_tracks,
    }
    results_file.write_text(
        json.dumps(payload, ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    print(f"\n[batch] Finished {len(completed_tracks)} tracks. Results saved to {results_file}", file=sys.stderr)

    if args.build_review:
        review_html = mgr.paths.review_dir / "index.html"
        build_review_page(results_file, review_html, mgr.paths.root)
        print(f"[review] Built interactive review page: {review_html}", file=sys.stderr)

    return 0


def _cmd_review(mgr: AceMusicManager, args: argparse.Namespace) -> int:
    results_file = (
        Path(args.results).expanduser().resolve()
        if args.results
        else mgr.paths.showcase_dir / "manifest_results.json"
    )
    review_html = mgr.paths.review_dir / "index.html"

    if args.build or not review_html.exists():
        if not results_file.exists():
            raise AceMusicError(
                f"No results manifest found at {results_file}. Run `./acemusic-cli batch configs/showcase_8genres.json` first."
            )
        build_review_page(results_file, review_html, mgr.paths.root)
        print(f"Built review page: {review_html}")

    if args.serve:
        serve_review(mgr.paths.root, host=args.bind, port=args.port)
    return 0


def _cmd_doctor(mgr: AceMusicManager, args: argparse.Namespace) -> int:
    doc = mgr.doctor()
    if args.json:
        print(json.dumps(doc, ensure_ascii=False, indent=2))
    else:
        print(f"ACE Music Studio v{APP_VERSION} ({doc['platform']}/{doc['arch']})")
        print(f"  Home:    {doc['home_dir']}")
        print(f"  Binary:  {'OK' if doc['binary_ready'] else 'MISSING'} ({doc['binary_path'] or '-'})")
        print(f"  Runtime: {'OK' if doc['runtime_ready'] else 'MISSING'} ({doc['runtime_python'] or '-'})")
        print(f"  Models:  {'OK' if doc['models_ready'] else 'MISSING'} ({doc['models']['path']})")
        print(f"  Service: {doc['service_readiness']} ({doc['service_host']})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="acemusic-cli",
        description="ACE Music Studio — Local deployment manager & music generation CLI for ACE-Music-V1-Flash",
    )
    parser.add_argument("--version", action="version", version=f"ACE Music Studio {APP_VERSION}")
    parser.add_argument(
        "--host",
        default=None,
        help="Override local ACE Music service URL (e.g. http://127.0.0.1:23765)",
    )
    parser.add_argument(
        "--port",
        type=int,
        default=23765,
        help="Default port for local ACE Music service (default: 23765)",
    )

    sub = parser.add_subparsers(dest="command", required=True)

    # doctor
    p_doc = sub.add_parser("doctor", help="Check local binary, runtime, weights, and service readiness")
    p_doc.add_argument("--json", action="store_true")

    # deploy
    p_dep = sub.add_parser("deploy", help="Install binary, setup Python/GPU runtime, and download weights")
    p_dep.add_argument("--source", choices=("huggingface", "modelscope", "auto"), default="huggingface")
    p_dep.add_argument("--precision", choices=("bf16", "int8", "int4", "fp8", "mxfp8"), default=None)
    p_dep.add_argument("--with-drafter", action="store_true", help="Prepare optional DSpark drafter on NVIDIA")
    p_dep.add_argument("--force-binary", action="store_true", help="Re-download acemusic binary")
    p_dep.add_argument("--skip-binary", action="store_true")
    p_dep.add_argument("--skip-setup", action="store_true")
    p_dep.add_argument("--skip-download", action="store_true")
    p_dep.add_argument("--dry-run", action="store_true", help="Preview model files to download")

    # service
    p_svc = sub.add_parser("service", help="Manage the local ACE Music background inference service")
    p_svc.add_argument(
        "service_action",
        choices=("start", "stop", "restart", "status", "hardware", "logs"),
    )
    p_svc.add_argument("--precision", choices=("bf16", "int8", "int4", "fp8", "mxfp8"), default=None)
    p_svc.add_argument("--staged", action="store_true", help="Run LM and audio workers one at a time (lower VRAM)")
    p_svc.add_argument("--no-flashinfer-sampler", action="store_true", help="Set VLLM_USE_FLASHINFER_SAMPLER=0")
    p_svc.add_argument("--tail", type=int, default=80, help="Lines to print for `service logs`")

    # presets
    p_pre = sub.add_parser("presets", help="List built-in curated genre presets")
    p_pre.add_argument("--json", action="store_true")

    # generate / gen
    p_gen = sub.add_parser(
        "generate",
        aliases=["gen"],
        help="Generate a music track from a text prompt or preset",
    )
    p_gen.add_argument("prompt", nargs="?", default="", help="Text description of the music to generate")
    p_gen.add_argument("--preset", default=None, help="Use a built-in genre preset (see `presets`)")
    p_gen.add_argument(
        "--ambient",
        action="store_true",
        help="When using --preset, select the customized atmospheric/ambient prompt",
    )
    p_gen.add_argument("-d", "--duration", type=int, default=45, help="Target duration in seconds (default: 45)")
    p_gen.add_argument("--bpm", type=int, default=None, help="Override tempo in BPM")
    p_gen.add_argument("--key", default=None, help='Override musical key, e.g. "C major" or "D minor"')
    p_gen.add_argument("--meter", type=int, default=None, help="Override beats per bar (3, 4, 6)")
    p_gen.add_argument("--lyrics", default="", help="Inline lyrics with section tags (omit for instrumental)")
    p_gen.add_argument("--lyrics-file", default=None, help="Read lyrics from UTF-8 file (or `-` for stdin)")
    p_gen.add_argument("--language", default=None, help="Vocal language code (e.g. en, zh, ja)")
    p_gen.add_argument("--seed", type=int, default=None, help="Deterministic sampling seed")
    p_gen.add_argument("--abc", action="store_true", help="Generate ABC musical score before audio")
    p_gen.add_argument("-f", "--format", choices=("mp3", "flac", "wav"), default=None, help="Output audio format")
    p_gen.add_argument("-o", "--output", default=None, help="Output file path")
    p_gen.add_argument("--no-autostart", action="store_true", help="Fail instead of auto-starting the service")
    p_gen.add_argument("--no-metadata", action="store_true", help="Do not write sidecar .meta.json")
    p_gen.add_argument("--quiet", action="store_true", help="Suppress progress logs on stderr")
    p_gen.add_argument("--json", action="store_true", help="Print generation result as JSON")

    # batch
    p_bat = sub.add_parser("batch", help="Generate a batch of tracks from a JSON manifest")
    p_bat.add_argument(
        "manifest",
        nargs="?",
        default="configs/showcase_8genres.json",
        help="Path to manifest JSON (or `showcase` to create default 8-genre manifest)",
    )
    p_bat.add_argument("--out-dir", default=None, help="Output directory (default: outputs/showcase)")
    p_bat.add_argument("--duration", type=int, default=None, help="Override duration for all tracks")
    p_bat.add_argument("--format", choices=("mp3", "flac", "wav"), default=None, help="Override audio format")
    p_bat.add_argument("--only-genre", action="append", default=None, help="Filter to specific genre_key")
    p_bat.add_argument("--skip-existing", action="store_true", help="Skip tracks whose audio file already exists")
    p_bat.add_argument("--build-review", action="store_true", help="Rebuild review/index.html after batch completes")

    # review
    p_rev = sub.add_parser("review", help="Build and/or serve the interactive HTML review studio")
    p_rev.add_argument("--results", default=None, help="Path to manifest_results.json")
    p_rev.add_argument("--build", action="store_true", help="Rebuild review/index.html")
    p_rev.add_argument("--serve", action="store_true", help="Start local HTTP server for the review page")
    p_rev.add_argument("--bind", default="127.0.0.1", help="Bind address for review server")
    p_rev.add_argument("--port", type=int, default=8788, help="Port for review server (default: 8788)")

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    paths = ProjectPaths.discover()
    mgr = AceMusicManager(paths=paths, host=args.host, port=args.port)

    try:
        if args.command == "doctor":
            return _cmd_doctor(mgr, args)
        if args.command == "deploy":
            return _cmd_deploy(mgr, args)
        if args.command == "service":
            return _cmd_service(mgr, args)
        if args.command == "presets":
            return _cmd_presets(mgr, args)
        if args.command in ("generate", "gen"):
            return _cmd_generate(mgr, args)
        if args.command == "batch":
            return _cmd_batch(mgr, args)
        if args.command == "review":
            return _cmd_review(mgr, args)
        parser.print_help()
        return 2
    except AceMusicError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130


if __name__ == "__main__":
    raise SystemExit(main())
