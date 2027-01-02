"""Command-line entrypoint for Tape Deck."""

from __future__ import annotations

import argparse
import json
import math
import re
import signal
import sys
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from . import kit_cli, kit_service, kit_store
from .bundled_tools import use_bundled_tools
from .client import AceMusicError, AceMusicManager, ProjectPaths
from .data_folder import InUse, set_aside
from .home_move import HomeMoveError, _write_json_atomic
from .constants import (
    APP_VERSION,
    DEFAULT_LOOP_MODE_PENALTY,
    DEFAULT_MUSIC_ABC,
    DEFAULT_MUSIC_HISSYFILTER,
    DEFAULT_MUSIC_LOOP_PENALTY,
    DEFAULT_SFX_LOOP_PENALTY,
    DEFAULT_SFX_SAMPLER,
    DEFAULT_SFX_STEPS,
    default_studio_home,
    is_8bit_chiptune_context,
    resolve_music_loop_penalty,
    resolve_sampler_and_steps,
)
from .musician import (
    MUSICIAN_CATEGORIES,
    MUSICIAN_PRESETS,
    PRESET_BY_ID,
    apply_recipe_overrides,
    compile_musician_recipe,
    get_musician_catalog,
    get_preset_or_variant,
)
from .presets import PRESET_BY_KEY, STYLE_PRESETS, build_showcase_manifest
from .qa import evaluate_track_record_qa, run_musician_qa_suite
from .qa_gate import check_single_case, lint_prompt_and_recipe, resolve_qa_root, run_static_hard_gate
from .qa_reverse import format_reverse_qa_summary, run_reverse_qa_benchmark
from .review import build_review_page, serve_review
from .score_transfer import (
    build_instrumental_render_prompt,
    build_vocal_draft_prompt,
    has_vocal_melody,
    infer_draft_language,
    transfer_vocal_to_ins,
)


def _slugify(text: str, max_len: int = 42) -> str:
    slug = re.sub(r"[^a-zA-Z0-9]+", "-", text.lower()).strip("-")
    if not slug:
        slug = "track"
    return slug[:max_len].strip("-") or "track"


_FALLBACK_DRAFT_LYRICS_EN = """[intro]

[verse]
Soft golden shadows drift across the floor
A quiet pulse awakens at the door
We trace a line through evening's gentle haze
And find a simple melody that stays

[chorus]
Rise up and carry every silver note
Across the open sky where rhythms float
Hold on to every cadence warm and bright
Until the melody fills up the night

[bridge]
Turn down the lights and breathe into the space
A different color stepping into place
Suspend the chord before we fall back home

[chorus]
Rise up and carry every silver note
Across the open sky where rhythms float
Hold on to every cadence warm and bright
Until the melody fills up the night

[outro]
Soft echoes linger as the final cadence fades
"""

_FALLBACK_DRAFT_LYRICS_ZH = """[intro]

[verse]
微风拂过长街的灯火
轻声唤醒沉睡的轮廓
一步步走过安静的夜色
把心底的旋律轻轻诉说

[chorus]
让这一段主题在夜空回荡
穿过山海也照亮远方
每一个转折都清晰明亮
把最美的光影留在心上

[bridge]
放慢呼吸走进新的和声
换一种色彩听见远处回声
在停顿之后再次扬起帆

[chorus]
让这一段主题在夜空回荡
穿过山海也照亮远方
每一个转折都清晰明亮
把最美的光影留在心上

[outro]
余音缓缓落回安静的夜色
"""


def _pick_draft_lyrics_template(recipe: dict[str, Any], prompt_lang: str = "en") -> str:
    """Pick the best matching built-in 6-section draft lyrics template via lazy import with clean fallback."""
    templates: Any = None
    for mod_name in ("catalog_v72", "musician"):
        try:
            mod = __import__(f"tape_deck.{mod_name}", fromlist=["DRAFT_LYRICS_TEMPLATES"])
            cand = getattr(mod, "DRAFT_LYRICS_TEMPLATES", None)
            if cand:
                templates = cand
                break
        except Exception:
            continue

    category = str(recipe.get("category") or "").lower()
    recipe_id = str(recipe.get("id") or "").lower()
    want_zh = prompt_lang == "zh-CN" or "guofeng" in category or "guofeng" in recipe_id

    if templates:
        entries: list[dict[str, Any]] = []
        if isinstance(templates, dict):
            for k, v in templates.items():
                if isinstance(v, str) and v.strip():
                    entries.append({"id": str(k), "lyrics": v})
                elif isinstance(v, dict):
                    entries.append({"id": str(k), **v})
        elif isinstance(templates, list):
            entries = [e for e in templates if isinstance(e, dict)]

        def _extract_lyrics(entry: dict[str, Any]) -> str:
            if want_zh:
                for key in ("lyrics_zh", "zh", "lyrics", "text"):
                    val = entry.get(key)
                    if isinstance(val, str) and val.strip():
                        return val.strip()
            for key in ("lyrics_en", "en", "lyrics", "text"):
                val = entry.get(key)
                if isinstance(val, str) and val.strip():
                    return val.strip()
            if isinstance(entry.get("lyrics"), dict):
                lmap = entry["lyrics"]
                pick = lmap.get("zh-CN" if want_zh else "en") or next(iter(lmap.values()), "")
                if isinstance(pick, str) and pick.strip():
                    return pick.strip()
            return ""

        best_score = -1
        best_text = ""
        for entry in entries:
            txt = _extract_lyrics(entry)
            if not txt:
                continue
            score = 0
            eid = str(entry.get("id") or "").lower()
            cats = [str(c).lower() for c in (entry.get("categories") or [])]
            if entry.get("category"):
                cats.append(str(entry["category"]).lower())
            if category and (category in cats or category in eid):
                score += 4
            elangs = str(entry.get("language") or entry.get("lang") or "").lower()
            if (want_zh and elangs.startswith("zh")) or (not want_zh and elangs.startswith("en")):
                score += 2
            if score > best_score:
                best_score = score
                best_text = txt
        if best_text:
            return best_text

    return _FALLBACK_DRAFT_LYRICS_ZH if want_zh else _FALLBACK_DRAFT_LYRICS_EN


def _refuse_existing(args: argparse.Namespace, *files: Path) -> None:
    """Nothing that is there is replaced unasked. Called before the work, not after minutes of rendering."""
    if getattr(args, "force", False):
        return
    for file in files:
        if file.exists():
            raise AceMusicError(f"{file} already exists. Choose another name, or add --force to replace it.")


def _free_output(args: argparse.Namespace, path: Path, files: Callable[[Path], list[Path]]) -> Path:
    """`path`, when none of the `files` written for it is there. A name made here gets a number otherwise: two runs may share a second."""
    if args.output:
        _refuse_existing(args, *files(path))
        return path
    free, number = path, 2
    while any(file.exists() for file in files(free)):
        free, number = path.with_name(f"{path.stem}_{number}{path.suffix}"), number + 1
    return free


def _song_files(path: Path, fmt: str | None) -> list[Path]:
    """What a render writes for `path`: the song, and the score and details beside it."""
    path, fmt = path.expanduser().resolve(), (fmt or "mp3").lower()
    if path.suffix.lower() != f".{fmt}":
        path = path.with_suffix(f".{fmt}")
    return [path, path.with_suffix(".abc"), path.with_suffix(".meta.json")]


def _cmd_deploy(mgr: AceMusicManager, args: argparse.Namespace) -> int:
    use_weights = lambda folder: kit_cli._use(mgr, folder)  # noqa: E731
    wrote_progress = False

    def _on_progress(step: dict[str, Any]) -> None:
        nonlocal wrote_progress
        wrote_progress = True
        kit_cli._step(step)

    def _on_status(message: str) -> None:
        nonlocal wrote_progress
        if wrote_progress:
            print(file=sys.stderr)
            wrote_progress = False
        print(f"[deploy] {message}", file=sys.stderr, flush=True)

    kit_service.deploy_with_kakunouko(
        mgr,
        source=args.source,
        pypi_mirror="default",
        precision=args.precision,
        use_weights=use_weights,
        progress=_on_progress,
        status_cb=_on_status,
        skip_binary=args.skip_binary,
        force_binary=args.force_binary,
        skip_download=args.skip_download,
        skip_setup=args.skip_setup,
        dry_run=args.dry_run,
        with_drafter=args.with_drafter,
    )
    if wrote_progress:
        print(file=sys.stderr)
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
            managed=False,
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
            managed=False,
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
    preset_lyrics = ""
    preset_language: str | None = None
    preset_abc: bool | None = None
    preset_plan_caption: str | None = None
    preset_plan_lock = False
    preset_sampling: dict[str, Any] | None = None
    preset_seed: int | None = None
    preset_meter: int | None = None
    preset_duration: int | None = None
    preset_loop_mode = False

    if args.preset:
        variant_arg = getattr(args, "variant", None)
        quick_preset = PRESET_BY_KEY.get(args.preset) if not variant_arg else None
        if quick_preset is not None:
            base_prompt = quick_preset.ambient_prompt if args.ambient else quick_preset.generic_prompt
            if caption:
                caption = f"{base_prompt} {caption}"
            else:
                caption = base_prompt
            if bpm is None:
                bpm = max(60, quick_preset.default_bpm - 14) if args.ambient else quick_preset.default_bpm
            if keyscale is None:
                keyscale = quick_preset.default_key
        else:
            resolved_mus, eff_vid = get_preset_or_variant(args.preset, variant_arg)
            if resolved_mus is None:
                available = ", ".join(PRESET_BY_KEY.keys())
                raise AceMusicError(
                    f"Unknown preset '{args.preset}'"
                    + (f" (variant '{variant_arg}')" if variant_arg else "")
                    + f". Quick presets: {available}; or run `tape-deck musician presets`."
                )
            compiled_mus = compile_musician_recipe(resolved_mus, prompt_lang="en")
            opts_mus = compiled_mus["engine_options"]
            base_prompt = str(opts_mus["caption"])
            caption = f"{base_prompt} {caption}".strip() if caption else base_prompt
            if bpm is None:
                bpm = opts_mus.get("bpm")
            if keyscale is None:
                keyscale = opts_mus.get("keyscale")
            preset_lyrics = str(opts_mus.get("lyrics") or "")
            preset_language = opts_mus.get("language")
            preset_abc = opts_mus.get("abc")
            preset_plan_caption = opts_mus.get("plan_caption")
            preset_plan_lock = bool(opts_mus.get("plan_caption_prompt", False))
            preset_sampling = opts_mus.get("sampling")
            preset_seed = opts_mus.get("seed")
            preset_meter = opts_mus.get("timesignature")
            if opts_mus.get("duration") is not None:
                preset_duration = int(round(float(opts_mus["duration"])))
            preset_loop_mode = bool(resolved_mus.get("loop_mode", False))

    if not caption:
        raise AceMusicError(
            "Please provide a prompt string or `--preset <name>`. Run `./tape-deck presets` to list presets."
        )

    lyrics = args.lyrics or ""
    if args.lyrics_file:
        if args.lyrics_file == "-":
            lyrics = sys.stdin.read()
        else:
            lyrics = Path(args.lyrics_file).read_text(encoding="utf-8")
    if not lyrics and preset_lyrics:
        lyrics = preset_lyrics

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
    output_path = _free_output(args, output_path, lambda path: _song_files(path, fmt))

    def on_progress(msg: str) -> None:
        if not args.quiet:
            print(f"[generate] {msg}", file=sys.stderr, flush=True)

    eff_hissyfilter = _resolve_cli_hissyfilter(
        mgr,
        args.hissyfilter,
        is_sfx=False,
        is_chiptune=is_8bit_chiptune_context({"preset_id": getattr(args, "preset", None), "prompt": caption}),
    )
    eff_sampler, eff_steps = resolve_sampler_and_steps(
        getattr(args, "sampler", None),
        getattr(args, "steps", None),
        is_sfx=False,
        quality=getattr(args, "quality", None),
    )
    loop_mode = bool(getattr(args, "loop_mode", False) or preset_loop_mode)
    raw_pen = getattr(args, "penalty", None)
    if raw_pen is None and isinstance(preset_sampling, dict) and isinstance(preset_sampling.get("music"), dict):
        gen_sampling = dict(preset_sampling)
    else:
        eff_pen = resolve_music_loop_penalty(raw_pen, loop_mode=loop_mode)
        gen_sampling = {
            "music": {
                "temperature": 1.0,
                "penalty": round(max(1.0, min(2.0, eff_pen)), 2),
                "window": 50,
            }
        }

    eff_language = args.language if args.language is not None else preset_language
    eff_seed = args.seed if args.seed is not None else preset_seed
    eff_meter = args.meter if args.meter is not None else preset_meter
    eff_abc = bool(args.abc) if args.abc is not None else bool(preset_abc if preset_abc is not None else DEFAULT_MUSIC_ABC)
    eff_duration = args.duration if args.duration is not None else (preset_duration if preset_duration is not None else 45)

    result = mgr.generate(
        caption=caption,
        output_path=output_path,
        lyrics=lyrics,
        duration=eff_duration,
        bpm=bpm,
        keyscale=keyscale,
        timesignature=eff_meter,
        seed=eff_seed,
        language=eff_language,
        abc=eff_abc,
        plan_caption=preset_plan_caption,
        plan_caption_prompt=preset_plan_lock,
        sampler=eff_sampler,
        steps=eff_steps,
        sampling=gen_sampling,
        hissyfilter=eff_hissyfilter,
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
            if manifest_path.exists():
                print(f"[batch] {manifest_path} is there already and stays as it is; this run uses the default list.", file=sys.stderr)
            else:
                _write_json_atomic(manifest_path, manifest_data)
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
            prev = json.loads(results_file.read_text(encoding="utf-8-sig"))
            existing_by_id = {t["id"]: t for t in prev["tracks"]}
        except (ValueError, KeyError, TypeError):
            print(f"[batch] {results_file} is damaged and was renamed to {set_aside(results_file)}", file=sys.stderr)
    results = dict(existing_by_id)  # What earlier runs made stays listed.

    def save_results() -> None:
        _write_json_atomic(results_file, {
            "title": manifest_data.get("title", "ACE Music V1 Flash Batch Results"),
            "model": manifest_data.get("model", "ACE-Music/ACE-Music-V1-Flash"),
            "generated_at": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "tracks": list(results.values()),
        })

    tracks = manifest_data.get("tracks", [])
    if args.only_genre:
        wanted = set(args.only_genre)
        tracks = [t for t in tracks if t.get("genre_key") in wanted]

    if not args.skip_existing:
        for item in tracks:
            fmt = args.format or item.get("format") or manifest_data.get("audio_format", "mp3")
            _refuse_existing(args, *_song_files(out_dir / (item.get("filename") or f"{item['id']}.{fmt}"), fmt))

    mgr.ensure_ready(auto_start=True)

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
            results[tid] = merged
            continue

        dur = args.duration if args.duration is not None else item.get("duration", 45)
        print(
            f"\n[{idx}/{total}] Generating {item.get('title', tid)} -> {filename} (duration={dur}s) ...",
            file=sys.stderr,
            flush=True,
        )

        def on_progress(msg: str, _prefix: str = f"[{idx}/{total}]") -> None:
            print(f"  {_prefix} {msg}", file=sys.stderr, flush=True)

        is_sfx = (
            str(item.get("creation_mode") or "").strip().lower() == "sfx"
            or str(item.get("genre_key") or "").strip().lower() == "sfx-cinema-film"
            or str(item.get("category") or "").strip().lower() == "sfx-cinema-film"
        )
        raw_abc = item.get("abc")
        item_abc = False if is_sfx else (DEFAULT_MUSIC_ABC if raw_abc is None else bool(raw_abc))

        res = mgr.generate(
            caption=item["prompt"],
            output_path=out_path,
            lyrics=item.get("lyrics", ""),
            duration=dur,
            bpm=item.get("bpm"),
            keyscale=item.get("keyscale"),
            timesignature=item.get("timesignature", 4),
            seed=item.get("seed"),
            abc=item_abc,
            audio_format=fmt,
            auto_start=True,
            save_metadata=True,
            progress_cb=on_progress,
        )
        merged = dict(item)
        merged.update(res.to_dict())
        results[tid] = merged
        save_results()  # After every track.

    save_results()  # Even if all skipped.
    print(f"\n[batch] Finished {total} tracks. Results saved to {results_file}", file=sys.stderr)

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
                f"No results manifest found at {results_file}. Run `./tape-deck batch configs/showcase_8genres.json` first."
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
        print(f"SG-03 Tape Deck v{APP_VERSION} · Powered by ACE-Music-V1-Flash ({doc['platform']}/{doc['arch']})")
        print(f"  Home:    {doc['home_dir']}")
        print(f"  Binary:  {'OK' if doc['binary_ready'] else 'MISSING'} ({doc['binary_path'] or '-'})")
        print(f"  Runtime: {'OK' if doc['runtime_ready'] else 'MISSING'} ({doc['runtime_python'] or '-'})")
        if doc.get("runtime_issue"):
            print(f"           {doc['runtime_issue']} Run `tape-deck deploy`.")
        print(f"  Models:  {'OK' if doc['models_ready'] else 'MISSING'} ({doc['models']['path']})")
        print(f"  Service: {doc['service_readiness']} ({doc['service_host']})")
    return 0


def _build_musician_overrides(args: argparse.Namespace) -> dict[str, Any]:
    ov: dict[str, Any] = {}
    if getattr(args, "recipe_json", None):
        raw = Path(args.recipe_json).read_text(encoding="utf-8") if Path(args.recipe_json).is_file() else args.recipe_json
        parsed = json.loads(raw)
        if isinstance(parsed, dict):
            ov.update(parsed)
    for k in ("bpm", "key", "meter", "duration", "seed", "language"):
        val = getattr(args, k, None)
        if val is not None:
            mapped = {"key": "keyscale", "meter": "timesignature"}.get(k, k)
            ov[mapped] = val
    if getattr(args, "emotion", None):
        ov["emotion"] = {"en": args.emotion, "zh-CN": args.emotion}
    if getattr(args, "atmosphere", None):
        ov["atmosphere"] = {"en": args.atmosphere, "zh-CN": args.atmosphere}
    if getattr(args, "style", None):
        ov["style"] = {"en": args.style, "zh-CN": args.style}
    if getattr(args, "motif", None):
        ov["motif"] = {"en": args.motif, "zh-CN": args.motif}
    if getattr(args, "mode", None):
        ov["mode_flavor"] = args.mode
    if getattr(args, "ensemble", None):
        ov["ensemble_id"] = args.ensemble
    if getattr(args, "direction", None):
        ov["user_direction"] = args.direction
    if getattr(args, "macro", None):
        ov["macro"] = args.macro
    if getattr(args, "temp", None) is not None:
        ov["music_temperature"] = args.temp
    if getattr(args, "penalty", None) is not None:
        ov["loop_penalty"] = args.penalty
    if getattr(args, "cfg", None) is not None:
        ov["cfg_scale"] = args.cfg
    if getattr(args, "score_file", None):
        sp = Path(args.score_file).expanduser().resolve()
        try:
            ov["score"] = sp.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise AceMusicError(f"Failed to read score file {sp}: {exc}") from exc
    if getattr(args, "transpose", None) is not None:
        ov["score_semitones"] = args.transpose
    if getattr(args, "octave", None) is not None:
        ov["score_octaves"] = args.octave
    if getattr(args, "lead", None):
        ov.setdefault("instruments", {})["lead"] = [s.strip() for s in args.lead.split(",") if s.strip()]
    if getattr(args, "harmony", None):
        ov.setdefault("instruments", {})["harmony"] = [s.strip() for s in args.harmony.split(",") if s.strip()]
    if getattr(args, "bass", None):
        ov.setdefault("instruments", {})["bass"] = [s.strip() for s in args.bass.split(",") if s.strip()]
    if getattr(args, "rhythm", None):
        ov.setdefault("instruments", {})["rhythm"] = [s.strip() for s in args.rhythm.split(",") if s.strip()]
    if getattr(args, "texture", None):
        ov.setdefault("instruments", {})["texture"] = [s.strip() for s in args.texture.split(",") if s.strip()]
    if getattr(args, "mixing", None):
        ov["mixing_post"] = [s.strip() for s in args.mixing.split(",") if s.strip()]
    if getattr(args, "lock_plan", False):
        ov["lock_plan_caption"] = True
    if getattr(args, "abc", None) is not None:
        ov["abc"] = bool(args.abc)
    return ov


def _resolve_musician_cli_preset(args: argparse.Namespace) -> dict[str, Any]:
    variant_arg = getattr(args, "variant", None)
    preset_arg = args.preset or MUSICIAN_PRESETS[0]["id"]
    base, _ = get_preset_or_variant(preset_arg, variant_arg)
    if not base:
        raise AceMusicError(
            f"Unknown musician preset '{args.preset}'"
            + (f" (variant '{variant_arg}')" if variant_arg else "")
        )
    return base


def _cmd_musician(mgr: AceMusicManager, args: argparse.Namespace) -> int:
    action = args.musician_action
    samples_dir = mgr.paths.outputs_dir / "musician_samples"

    if action == "presets":
        catalog = get_musician_catalog(samples_dirs=[samples_dir])
        presets = catalog["presets"]
        if args.category:
            presets = [p for p in presets if p["category"] == args.category]
        if args.json:
            print(json.dumps({"count": len(presets), "categories": MUSICIAN_CATEGORIES, "presets": presets}, ensure_ascii=False, indent=2))
            return 0
        print(f"SG-03 Tape Deck Musician Mode Presets ({len(presets)}):\n")
        for p in presets:
            voc = f"Vocal({p['language']})" if not p["instrumental"] else "Inst"
            qa = f" | QA {p['qa_score']}" if p.get("qa_score") is not None else ""
            variants = p.get("variants") or []
            var_str = (
                f" [variants: {', '.join(str(v.get('id')) for v in variants if v.get('id'))}]"
                if variants
                else ""
            )
            print(
                f"  {p['id']:<30} [{p['category']:<24}] {p['name']['zh-CN']} ({p['name']['en']}) "
                f"| {p['bpm']} BPM | {p['keyscale']} | {voc}{qa}{var_str}"
            )
        return 0

    if action == "show":
        variant_arg = getattr(args, "variant", None)
        preset, eff_vid = get_preset_or_variant(args.preset_id, variant_arg)
        if not preset:
            raise AceMusicError(
                f"Unknown musician preset '{args.preset_id}'"
                + (f" (variant '{variant_arg}')" if variant_arg else "")
                + ". Run `tape-deck musician presets`."
            )
        compiled = compile_musician_recipe(preset, prompt_lang=args.lang)
        payload = {"preset": preset, "variant_id": eff_vid, "compiled": compiled}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            vid_suffix = f"@{eff_vid}" if eff_vid and eff_vid != "default" else ""
            print(f"{preset['name']['zh-CN']} ({preset['name']['en']}) [{preset['id']}{vid_suffix}]")
            print(f"BPM: {preset['bpm']} | Key: {preset['keyscale']} | Meter: {preset['timesignature']}/4 | Duration: {preset['duration']}s")
            print(f"\n[English Prompt]\n{compiled['prompt_en']}")
            print(f"\n[简体中文提示词]\n{compiled['prompt_zh']}")
            print(f"\n[Section Cues / Lyrics]\n{compiled['compiled_lyrics']}")
        return 0

    if action == "skeleton":
        from .abc_skeleton import generate_abc_skeleton
        from .musician import preset_to_modular

        base = _resolve_musician_cli_preset(args)
        recipe = apply_recipe_overrides(base, _build_musician_overrides(args))
        comp = preset_to_modular(recipe)
        skel = generate_abc_skeleton(comp)
        if args.output:
            out_path = Path(args.output).expanduser().resolve()
            _refuse_existing(args, out_path)
            out_path.parent.mkdir(parents=True, exist_ok=True)
            out_path.write_text(skel["score_abc"], encoding="utf-8")
        if args.json:
            print(json.dumps(skel, ensure_ascii=False, indent=2))
        else:
            if args.output:
                print(
                    f"Saved ABC skeleton ({skel['total_bars']} bars, {len(skel['sections'])} sections, "
                    f"{skel['abc_key']} @ {skel['bpm']} BPM) -> {args.output}"
                )
            else:
                print(skel["score_abc"])
        return 0

    if action == "compile":
        base = _resolve_musician_cli_preset(args)
        recipe = apply_recipe_overrides(base, _build_musician_overrides(args))
        is_sfx_recipe = (
            str(recipe.get("creation_mode") or "").strip().lower() == "sfx"
            or str(recipe.get("category") or "").strip().lower() == "sfx-cinema-film"
        )
        if is_sfx_recipe and (getattr(args, "skeleton", False) or getattr(args, "score_file", None)):
            raise AceMusicError(
                "--skeleton and --score-file cannot be combined with an SFX preset/recipe "
                "(SFX enforces abc=False with no musical score)."
            )
        skeleton_info: dict[str, Any] | None = None
        if getattr(args, "skeleton", False) and not recipe.get("score") and not is_sfx_recipe:
            from .abc_skeleton import generate_abc_skeleton
            from .musician import preset_to_modular

            skeleton_info = generate_abc_skeleton(preset_to_modular(recipe))
            recipe["score"] = skeleton_info["score_abc"]
            recipe["abc"] = True
        compiled = compile_musician_recipe(recipe, prompt_lang=args.lang)
        if args.json:
            payload: dict[str, Any] = {"recipe": recipe, "compiled": compiled}
            if skeleton_info is not None:
                payload["skeleton"] = skeleton_info
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(compiled["active_prompt"])
        return 0

    if action == "gen":
        base = _resolve_musician_cli_preset(args)
        form_transfer = bool(getattr(args, "form_transfer", False))
        if form_transfer and (getattr(args, "skeleton", False) or getattr(args, "score_file", None)):
            raise AceMusicError(
                "--form-transfer cannot be combined with --skeleton or --score-file "
                "(both supply an ABC score; choose one)."
            )
        overrides = _build_musician_overrides(args)
        loop_mode = bool(getattr(args, "loop_mode", False))
        if loop_mode:
            overrides["loop_mode"] = True
        recipe = apply_recipe_overrides(base, overrides)
        is_sfx_recipe = (
            str(recipe.get("creation_mode") or "").strip().lower() == "sfx"
            or str(recipe.get("category") or "").strip().lower() == "sfx-cinema-film"
        )
        if is_sfx_recipe and (
            form_transfer
            or getattr(args, "skeleton", False)
            or getattr(args, "score_file", None)
        ):
            raise AceMusicError(
                "--skeleton, --score-file, and --form-transfer cannot be combined with an SFX preset/recipe "
                "(SFX enforces abc=False with no musical score)."
            )
        if getattr(args, "skeleton", False) and not recipe.get("score") and not is_sfx_recipe:
            from .abc_skeleton import generate_abc_skeleton
            from .musician import preset_to_modular

            skel = generate_abc_skeleton(preset_to_modular(recipe))
            recipe["score"] = skel["score_abc"]
            recipe["abc"] = True
        compiled = compile_musician_recipe(recipe, prompt_lang=args.lang)
        opts = compiled["engine_options"]
        if args.lyrics:
            opts["lyrics"] = args.lyrics
            opts["language"] = args.language or recipe.get("language") or ("zh" if args.lang == "zh-CN" else "en")
        if loop_mode and not is_sfx_recipe:
            lyrics_len = len(str(opts.get("lyrics") or ""))
            total_budget = 4060 - lyrics_len
            lock_plan = bool(opts.get("plan_caption_prompt", False))
            max_cap_len = min(2000, total_budget) if lock_plan else total_budget
            is_zh = args.lang == "zh-CN"
            loop_phrase = "无缝衔接游戏循环结构，结尾不淡出" if is_zh else "seamless loopable game BGM without fade-out"
            base_cap = str(opts.get("caption") or "").strip()
            already_loop = (
                ("无缝" in base_cap and "不淡出" in base_cap)
                if is_zh
                else ("seamless loop" in base_cap.lower() and ("fade-out" in base_cap.lower() or "fade out" in base_cap.lower()))
            )
            if not already_loop:
                sep = "；" if is_zh else ". "
                end = "。" if is_zh else "."
                cand = f"{base_cap.rstrip('。；. ')}{sep}{loop_phrase}{end}" if base_cap else f"{loop_phrase}{end}"
                if len(cand) <= max_cap_len and (len(cand) + lyrics_len) <= 4060:
                    opts["caption"] = cand
                    if opts.get("plan_caption"):
                        opts["plan_caption"] = cand
            samp = dict(opts.get("sampling") or {})
            msamp = dict(samp.get("music") or {})
            msamp["penalty"] = resolve_music_loop_penalty(msamp.get("penalty"), loop_mode=True)
            samp["music"] = msamp
            opts["sampling"] = samp

        keep_vocal_ref = bool(getattr(args, "keep_vocal_ref", False))
        draft_lyrics_text = ""
        if form_transfer:
            draft_file = getattr(args, "draft_lyrics_file", None)
            if draft_file:
                dp = Path(draft_file).expanduser().resolve()
                if not dp.is_file():
                    raise AceMusicError(f"Draft lyrics file not found: {dp}")
                try:
                    draft_lyrics_text = dp.read_text(encoding="utf-8").strip()
                except (OSError, UnicodeDecodeError) as exc:
                    raise AceMusicError(f"Failed to read draft lyrics file {dp}: {exc}") from exc
                if not draft_lyrics_text:
                    raise AceMusicError(f"Draft lyrics file is empty: {dp}")
            else:
                draft_lyrics_text = _pick_draft_lyrics_template(recipe, prompt_lang=args.lang)

        fmt = args.format
        if args.output:
            output_path = Path(args.output)
            if fmt is None and output_path.suffix:
                fmt = output_path.suffix.lstrip(".").lower()
        else:
            fmt = fmt or "mp3"
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            output_path = mgr.paths.tracks_dir / f"{ts}_{recipe['id']}.{fmt}"

        takes = max(1, min(4, int(args.takes or 1)))

        def paths_of(path: Path) -> list[Path]:
            return [path if takes == 1 else path.with_name(f"{path.stem}_take{chr(65 + idx)}{path.suffix}") for idx in range(takes)]

        def files_of(path: Path) -> list[Path]:
            songs = paths_of(path)
            if keep_vocal_ref:
                songs += [song.with_name(f"{song.stem}_vocal_ref{song.suffix}") for song in songs]
            return [file for song in songs for file in _song_files(song, fmt)]

        take_paths = paths_of(_free_output(args, output_path, files_of))
        strategy = args.take_strategy or "twin-seeds"
        base_seed = opts.get("seed")
        all_results: list[dict[str, Any]] = []
        import secrets as _secrets

        eff_hissyfilter = _resolve_cli_hissyfilter(
            mgr,
            args.hissyfilter,
            is_sfx=is_sfx_recipe,
            is_chiptune=is_8bit_chiptune_context(recipe),
        )
        raw_quality = getattr(args, "quality", None)
        if args.sampler:
            eff_sampler, eff_steps = resolve_sampler_and_steps(
                args.sampler, args.steps, is_sfx=is_sfx_recipe, quality=raw_quality
            )
        elif raw_quality:
            eff_sampler, eff_steps = resolve_sampler_and_steps(
                None, args.steps, is_sfx=is_sfx_recipe, quality=raw_quality
            )
        elif args.steps is not None:
            eff_sampler, eff_steps = resolve_sampler_and_steps(
                opts.get("sampler"), args.steps, is_sfx=is_sfx_recipe
            )
        else:
            eff_sampler, eff_steps = resolve_sampler_and_steps(
                opts.get("sampler"), opts.get("steps"), is_sfx=is_sfx_recipe
            )

        for idx in range(takes):
            take_seed = (base_seed if idx == 0 else base_seed + 101 * idx) if (base_seed is not None and base_seed >= 0) else _secrets.randbits(31)
            take_sampling = dict(opts.get("sampling") or {})
            take_plan_cap = opts.get("plan_caption")
            take_plan_lock = bool(opts.get("plan_caption_prompt", False))
            if takes > 1 and strategy == "safe-vs-creative" and not is_sfx_recipe:
                if idx % 2 == 0:
                    take_sampling = {
                        **take_sampling,
                        "music": {**(take_sampling.get("music") or {}), "temperature": 0.95},
                        "plan": {**(take_sampling.get("plan") or {}), "temperature": 0.95},
                    }
                else:
                    take_plan_cap = None
                    take_plan_lock = False
                    take_sampling = {
                        **take_sampling,
                        "music": {**(take_sampling.get("music") or {}), "temperature": 1.10},
                        "plan": {**(take_sampling.get("plan") or {}), "temperature": 1.08},
                    }

            take_path = take_paths[idx]

            take_caption = opts["caption"]
            take_lyrics = opts["lyrics"]
            take_language = opts["language"]
            take_abc = opts["abc"]
            take_score = opts.get("score")
            transfer_stats: dict[str, Any] | None = None
            vocal_ref_path: str | None = None

            if form_transfer and not take_score and not is_sfx_recipe:
                draft_lang = infer_draft_language(draft_lyrics_text, args.language)
                vocal_caption = build_vocal_draft_prompt(take_caption, draft_lang)
                if keep_vocal_ref:
                    vref_out = take_path.with_name(f"{take_path.stem}_vocal_ref{take_path.suffix}")
                    if not args.quiet:
                        print(f"[musician take {chr(65 + idx)}] Step 1/3 rendering vocal reference -> {vref_out.name} ...", file=sys.stderr, flush=True)
                    v_res = mgr.generate(
                        caption=vocal_caption,
                        output_path=vref_out,
                        lyrics=draft_lyrics_text,
                        duration=opts["duration"],
                        bpm=opts["bpm"],
                        keyscale=opts["keyscale"],
                        timesignature=opts["timesignature"],
                        seed=take_seed,
                        language=draft_lang,
                        abc=True,
                        sampler=eff_sampler,
                        steps=eff_steps,
                        sampling=take_sampling or None,
                        cfg_scale=opts.get("cfg_scale"),
                        hissyfilter=eff_hissyfilter,
                        audio_format=fmt or "mp3",
                        auto_start=not args.no_autostart,
                        save_metadata=True,
                    )
                    draft_abc = v_res.score_abc
                    if not (draft_abc and draft_abc.strip()):
                        raise AceMusicError("Vocal reference render did not produce an ABC score for --form-transfer.")
                    vocal_ref_path = str(v_res.output_path)
                else:
                    if not args.quiet:
                        print(f"[musician take {chr(65 + idx)}] Step 1/3 composing score-only vocal draft ...", file=sys.stderr, flush=True)
                    score_only_res = mgr.compose_score_only(
                        caption=vocal_caption,
                        lyrics=draft_lyrics_text,
                        duration=opts["duration"],
                        bpm=opts["bpm"],
                        keyscale=opts["keyscale"],
                        timesignature=opts["timesignature"],
                        language=draft_lang,
                        seed=take_seed,
                        sampling=take_sampling or None,
                        auto_start=not args.no_autostart,
                    )
                    draft_abc = score_only_res["score_abc"]

                transfer_res = transfer_vocal_to_ins(draft_abc, overlap="vocal")
                transferred_abc = transfer_res["abc"]
                transfer_stats = {
                    "moved": int(transfer_res["moved"]),
                    "trimmed": int(transfer_res["trimmed"]),
                    "dropped": int(transfer_res["dropped"]),
                    "chords_kept": int(transfer_res["chords_kept"]),
                    "sections": list(transfer_res["sections"]),
                    "post_has_vocal": bool(has_vocal_melody(transferred_abc)),
                }
                if not args.quiet:
                    print(
                        f"[musician take {chr(65 + idx)}] Step 2/3 transferred {transfer_stats['moved']} vocal notes -> V: Ins "
                        f"({len(transfer_stats['sections'])} sections, chords_kept={transfer_stats['chords_kept']})",
                        file=sys.stderr,
                        flush=True,
                    )
                take_caption = build_instrumental_render_prompt(take_caption)
                if take_plan_cap:
                    take_plan_cap = build_instrumental_render_prompt(take_plan_cap)
                take_score = transferred_abc
                take_lyrics = ""
                take_language = None
                take_abc = True

            res = mgr.generate(
                caption=take_caption,
                output_path=take_path,
                lyrics=take_lyrics,
                duration=opts["duration"],
                bpm=opts["bpm"],
                keyscale=opts["keyscale"],
                timesignature=opts["timesignature"],
                seed=take_seed,
                language=take_language,
                abc=take_abc,
                plan_caption=take_plan_cap,
                plan_caption_prompt=take_plan_lock,
                sampler=eff_sampler,
                steps=eff_steps,
                sampling=take_sampling or None,
                cfg_scale=opts.get("cfg_scale"),
                score=take_score,
                score_semitones=opts.get("score_semitones"),
                score_octaves=opts.get("score_octaves"),
                hissyfilter=eff_hissyfilter,
                audio_format=fmt or "mp3",
                auto_start=not args.no_autostart,
                save_metadata=True,
                progress_cb=(None if args.quiet else lambda m, _i=idx: print(f"[musician take {chr(65 + _i)}] {m}", file=sys.stderr, flush=True)),
            )
            res_dict = res.to_dict()
            res_dict["loop_mode"] = bool(recipe.get("loop_mode", False))
            if form_transfer and transfer_stats is not None:
                res_dict["form_method"] = "vocal-score-transfer"
                res_dict["transfer_stats"] = transfer_stats
                if vocal_ref_path:
                    res_dict["vocal_ref_path"] = vocal_ref_path
            qa_summary = evaluate_track_record_qa(
                {
                    "id": recipe["id"],
                    "template_id": recipe["id"],
                    "creation_mode": recipe.get("creation_mode") or "instrumental",
                    "genre_key": recipe.get("category") or "custom",
                    "audio_path": str(res.output_path),
                    "prompt": take_caption,
                    "bpm": opts["bpm"],
                    "keyscale": opts["keyscale"],
                    "timesignature": opts["timesignature"],
                    "duration": opts["duration"],
                    "duration_seconds": res.duration_seconds,
                    "elapsed_seconds": res.elapsed_seconds,
                    "instrumental": bool(form_transfer or recipe.get("instrumental", True)),
                    "language": take_language or "",
                    "plan": res.plan,
                }
            )
            if qa_summary is not None:
                res_dict["qa"] = qa_summary
                if not args.quiet and not args.json:
                    print(
                        f"[QA] {res.output_path.name}: {qa_summary['total_score']}/100 "
                        f"({qa_summary['grade']}, {'PASS' if qa_summary['passed'] else 'WARN'})",
                        file=sys.stderr,
                        flush=True,
                    )
            all_results.append(res_dict)

        if args.json:
            payload = {"compiled": compiled, "result": all_results[0], "results": all_results}
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            for r in all_results:
                print(f"Saved: {r['output_path']} (seed={r['seed']})")
        return 0

    if action == "qa":
        out_dir = Path(args.out_dir).expanduser().resolve() if args.out_dir else samples_dir
        preset_ids = [s.strip() for s in args.presets.split(",") if s.strip()] if args.presets and args.presets != "all" else None
        report_path = Path(args.report).expanduser().resolve() if args.report else (mgr.paths.root / "docs" / "QA_REPORT.md")
        html_path = Path(args.html).expanduser().resolve() if args.html else (mgr.paths.review_dir / "musician_qa.html")
        _refuse_existing(args, *(path for named, path in ((args.report, report_path), (args.html, html_path)) if named))
        summary = run_musician_qa_suite(
            mgr,
            out_dir,
            preset_ids=preset_ids,
            skip_existing=args.skip_existing,
            include_ablations=not args.no_ablations,
            report_path=report_path,
            html_path=html_path,
            progress_cb=lambda m: print(m, file=sys.stderr, flush=True),
        )
        if args.json:
            print(json.dumps(summary, ensure_ascii=False, indent=2))
        else:
            print(
                f"\n[QA] Overall: {summary['overall_score']}/100 | "
                f"Presets: {summary['preset_avg_score']}/100 (pass {summary['preset_pass_count']}/{summary['preset_count']}, min {summary['preset_min_score']}) | "
                f"Ablations: {summary['ablation_pass_count']}/{summary['ablation_count']} | "
                f"90+ Gate: {'PASS' if summary['passed_90_gate'] else 'FAIL'}"
            )
            print(f"[QA] Report: {report_path}")
            print(f"[QA] Review HTML: {html_path}")
        return 0 if summary["passed_90_gate"] else 2

    return 2


def _cmd_sfx(mgr: AceMusicManager, args: argparse.Namespace) -> int:
    from .sfx import process_sfx_audio

    caption = (args.prompt or "").strip()
    dur = args.duration
    slug = "sfx"
    if args.preset:
        if args.preset not in PRESET_BY_ID:
            raise AceMusicError(f"Unknown SFX preset '{args.preset}'. Run `tape-deck musician presets --category sfx-cinema-film`.")
        preset = PRESET_BY_ID[args.preset]
        compiled = compile_musician_recipe(preset, prompt_lang="en")
        if not caption:
            caption = compiled["prompt_en"]
        if dur is None:
            dur = float(preset.get("duration") or 3.0)
        slug = preset["id"]
    if not caption:
        raise AceMusicError("Provide an SFX prompt or --preset <id>.")
    dur = max(1.0, min(10.0, float(dur if dur is not None else 3.0)))

    fmt = args.format or "wav"
    ts = datetime.now().strftime("%Y%m%d_%H%M%S")
    base_out = Path(args.output).expanduser().resolve() if args.output else (mgr.paths.outputs_dir / "sfx" / f"{ts}_{slug}.{fmt}")
    takes = int(args.takes or 1)

    def paths_of(path: Path) -> list[Path]:
        return [path if takes == 1 else path.with_name(f"{path.stem}_v{idx + 1}{path.suffix}") for idx in range(takes)]

    base_out = _free_output(args, base_out, lambda path: [file for song in paths_of(path) for file in _song_files(song, fmt)])
    outputs = []
    for idx, out_path in enumerate(paths_of(base_out)):
        seed = (args.seed + 101 * idx) if args.seed is not None else None
        res = mgr.generate(
            caption=caption,
            output_path=out_path,
            duration=dur,
            seed=seed,
            abc=False,
            plan_caption=caption,
            plan_caption_prompt=True,
            sampler=DEFAULT_SFX_SAMPLER,
            steps=DEFAULT_SFX_STEPS,
            audio_format=fmt,
            auto_start=not args.no_autostart,
            save_metadata=True,
        )
        dsp = process_sfx_audio(
            res.output_path,
            trim_silence=not args.no_trim,
            fade_edges=True,
            normalize=not args.no_normalize,
        )
        outputs.append({"output_path": str(res.output_path), "seed": res.seed, "elapsed_seconds": round(res.elapsed_seconds, 2), "dsp": dsp})

    if args.json:
        print(json.dumps({"takes": outputs}, ensure_ascii=False, indent=2))
    else:
        for item in outputs:
            print(f"[SFX] {item['output_path']} (seed={item['seed']}, {item['elapsed_seconds']}s, final={item['dsp'].get('final_duration')}s)")
    return 0


def _cmd_qa(mgr: AceMusicManager, args: argparse.Namespace) -> int:
    action = args.qa_action

    if action == "check-static":
        qa_root = (
            Path(args.root).expanduser().resolve()
            if getattr(args, "root", None)
            else resolve_qa_root(mgr.paths.root)
        )
        result = run_static_hard_gate(qa_root, check_knowledge=True)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            status = "PASS" if result["passed"] else "FAIL"
            print(f"[QA Static Gate] {status} ({result['score']}/100)")
            for chk in result["checks"]:
                mark = "PASS" if chk["passed"] else "FAIL"
                print(f"  [{mark}] {chk['id']}: {chk['name']}")
                for err in chk.get("errors") or []:
                    print(f"         ERROR: {err}")
                for warn in chk.get("warnings") or []:
                    print(f"         WARN:  {warn}")
        return 0 if result["passed"] else 1

    if action == "check-prompt":
        lyrics = args.lyrics or ""
        if args.lyrics_file:
            if args.lyrics_file == "-":
                lyrics = sys.stdin.read()
            else:
                lyrics = Path(args.lyrics_file).read_text(encoding="utf-8")
        result = lint_prompt_and_recipe(
            args.prompt,
            lyrics=lyrics,
            duration=args.duration,
            creation_mode=args.mode,
            bpm=args.bpm,
            keyscale=args.key,
        )
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            status = "PASS" if result["passed"] else "FAIL"
            print(f"[QA Prompt Lint] {status} — {result['score']}/100 (Grade {result['grade']})")
            for iss in result["issues"]:
                print(f"  ISSUE: {iss}")
            for warn in result["warnings"]:
                print(f"  WARN:  {warn}")
            for sug in result["suggestions"]:
                print(f"  TIP:   {sug}")
        return 0 if result["passed"] else 1

    if action == "check-case":
        audio_path = Path(args.audio).expanduser().resolve() if args.audio else None
        result = check_single_case(
            mgr,
            args.id,
            audio_path=audio_path,
            generate=bool(args.generate),
        )
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            status = "PASS" if result["passed"] else "FAIL"
            lint_score = (result.get("lint") or {}).get("score")
            ev = result.get("evaluation") or {}
            ev_score = ev.get("total_score")
            ev_grade = ev.get("grade")
            print(
                f"[QA Case] {result['case_id']} ({result.get('kind')}) — {status} "
                f"| Lint: {lint_score}/100 | Audio QA: {ev_score}/100 ({ev_grade})"
            )
            if result.get("audio_path"):
                print(f"  Audio: {result['audio_path']}")
            if result.get("error"):
                print(f"  ERROR: {result['error']}")
            for iss in result.get("static_issues") or []:
                print(f"  STATIC: {iss}")
            for iss in (result.get("lint") or {}).get("issues") or []:
                print(f"  LINT:  {iss}")
            for iss in ev.get("issues") or []:
                print(f"  AUDIO: {iss}")
        return 0 if result["passed"] else 1

    if action == "check-sections":
        from .qa_gate import evaluate_section_restoration, run_section_restoration_gate

        if getattr(args, "score_file", None):
            score_text = Path(args.score_file).expanduser().resolve().read_text(encoding="utf-8")
            audio_p = Path(args.audio).expanduser().resolve() if getattr(args, "audio", None) else None
            result = evaluate_section_restoration(
                score_text,
                expected_section_count=int(args.expected_sections or 0),
                duration=args.duration,
                bpm=args.bpm,
                timesignature=args.meter or 4,
                audio_path=audio_p,
            )
            if args.json:
                print(json.dumps(result, ensure_ascii=False, indent=2))
            else:
                status = "PASS" if result["passed"] else "FAIL"
                print(
                    f"[QA Section Restoration] {status} — {result['score']}/100 ({result['grade']}) "
                    f"| sections={result['actual_section_count']}/{result['expected_section_count']} {result['sections']}"
                )
                for iss in result["issues"]:
                    print(f"  ISSUE: {iss}")
            return 0 if result["passed"] else 1

        preset_ids = [s.strip() for s in args.presets.split(",") if s.strip()] if getattr(args, "presets", None) else None
        result = run_section_restoration_gate(preset_ids=preset_ids)
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            status = "PASS" if result["passed"] else "FAIL"
            print(
                f"[QA Section Restoration Gate] {status} — {result['passed_count']}/{result['preset_count']} presets "
                f"(min={result['min_score']}/100, zxx_safe={result['custom_cue_zxx_safe']})"
            )
            for err in result["errors"]:
                print(f"  ERROR: {err}")
        return 0 if result["passed"] else 1

    if action == "check-reverse":
        qa_root = (
            Path(args.root).expanduser().resolve()
            if getattr(args, "root", None)
            else resolve_qa_root(mgr.paths.root)
        )
        models_dir = (
            Path(args.models_dir).expanduser().resolve()
            if getattr(args, "models_dir", None)
            else mgr.paths.models_dir
        )
        allow_fb = bool(getattr(args, "allow_fallback", False))
        req_onnx = True if getattr(args, "require_onnx", False) else (False if allow_fb else None)
        result = run_reverse_qa_benchmark(
            qa_root,
            models_dir=models_dir,
            require_onnx=req_onnx,
            allow_fallback=allow_fb,
        )
        if args.json:
            print(json.dumps(result, ensure_ascii=False, indent=2))
        else:
            print(format_reverse_qa_summary(result))
        return 0 if result["passed"] else 1

    return 2


def _print_reverse_summary(audio_file: Path, analysis: dict[str, Any]) -> None:
    mode = analysis.get("recommended_mode") or "instrumental"
    analyzer = analysis.get("analyzer")
    cli_used = analysis.get("cli_used")
    tagger_engine = analysis.get("tagger_engine")
    variation_mode = analysis.get("variation_mode")
    bpm = analysis.get("bpm")
    keyscale = analysis.get("key_label") or analysis.get("keyscale") or analysis.get("key")
    duration = analysis.get("duration_seconds") if analysis.get("duration_seconds") is not None else analysis.get("duration")
    preset_id = analysis.get("recommended_preset_id")
    prompt_en = analysis.get("prompt_en") or ""
    prompt_zh = analysis.get("prompt_zh") or ""

    print(f"[Reverse Analysis] {audio_file.name}")
    meta_parts: list[str] = [f"Mode: {mode}"]
    if analyzer:
        meta_parts.append(f"Analyzer: {analyzer}")
    if cli_used:
        meta_parts.append(f"CLI: {cli_used}")
    if tagger_engine and tagger_engine != "skipped-sfx":
        meta_parts.append(f"Tagger: {tagger_engine}")
    if variation_mode:
        meta_parts.append(f"Variation: {variation_mode}")
    if bpm is not None:
        meta_parts.append(f"BPM: {bpm}")
    if keyscale:
        meta_parts.append(f"Key: {keyscale}")
    if duration is not None:
        try:
            meta_parts.append(f"Duration: {float(duration):.1f}s")
        except (TypeError, ValueError):
            meta_parts.append(f"Duration: {duration}")
    if preset_id:
        meta_parts.append(f"Preset: {preset_id}")
    if analysis.get("target_ensemble_id"):
        meta_parts.append(f"Ensemble: {analysis['target_ensemble_id']}")
    if analysis.get("bridge_solo"):
        meta_parts.append(f"Bridge Solo: {analysis['bridge_solo']}")
    print("  " + " | ".join(meta_parts))
    cp = analysis.get("chord_progression")
    if isinstance(cp, dict) and cp.get("available"):
        pat = f" · {cp['pattern_en']}" if cp.get("pattern_en") else ""
        print(
            f"  Chords (reference): {cp.get('summary', '')} ({cp.get('roman_summary', '')}){pat} "
            f"[conf {cp.get('confidence_pct', 0)}% · {cp.get('confidence_level', 'low')}]"
        )
    if prompt_en:
        print(f"\n[English Prompt]\n{prompt_en}")
    if prompt_zh:
        print(f"\n[中文提示词]\n{prompt_zh}")


def _cmd_reverse(mgr: AceMusicManager, args: argparse.Namespace) -> int:
    import importlib
    import inspect

    _style_reverse = importlib.import_module(".style_reverse", __package__)
    _audio_tagger = importlib.import_module(".audio_tagger", __package__)

    if getattr(args, "detect", False):
        cli_info = _style_reverse.detect_local_ai_clis()
        tagger_info = _audio_tagger.get_tagger_status(mgr.paths.models_dir)
        payload = {"cli": cli_info, "tagger": tagger_info}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print("[Style Reverse Capabilities]")
            avail = cli_info.get("available") or []
            if avail:
                print(f"  Preferred Local AI CLI: {cli_info.get('preferred')}")
                for item in avail:
                    aud = "native audio" if item.get("native_audio") else "MIR+tagger text"
                    print(f"    - {item['id']:<8} {item['label']} ({aud}) -> {item['binary']}")
            else:
                print("  Local AI CLIs: none detected (checked: " + ", ".join(cli_info.get("checked") or []) + ")")
            print(
                f"  Tier-3 CPU Tagger: {tagger_info['provider']} "
                f"(onnx_ready={tagger_info['onnx_ready']}, runtime_ready={tagger_info['runtime_ready']}, "
                f"path={tagger_info['model_path']})"
            )
        return 0

    if getattr(args, "install_tagger", False):
        status = _audio_tagger.install_local_audio_tagger(mgr.paths.models_dir)
        print(json.dumps(status, ensure_ascii=False, indent=2))
        return 0

    if not getattr(args, "audio_file", None):
        print("Error: audio_file is required unless --detect or --install-tagger is specified.", file=sys.stderr)
        return 1

    audio_path = Path(args.audio_file).expanduser().resolve()
    provider = str(getattr(args, "provider", "auto") or "auto").strip().lower()
    raw_cli_choice = getattr(args, "cli", None)
    raw_priority = getattr(args, "priority", None)

    settings_path = mgr.paths.root / "studio_settings.json"
    saved: dict[str, Any] = {}
    if settings_path.is_file():
        try:
            loaded = json.loads(settings_path.read_text(encoding="utf-8-sig"))
            if isinstance(loaded, dict):
                saved = loaded
        except Exception:
            pass
    cli_choice = str(raw_cli_choice or saved.get("style_reverse_cli") or "auto").strip().lower()

    norm_prio_fn = getattr(_style_reverse, "normalize_reverse_priority", None)
    norm_en_fn = getattr(_style_reverse, "normalize_reverse_enabled", None)

    def _norm_priority(seq: list[str] | None) -> list[str]:
        if callable(norm_prio_fn):
            return list(norm_prio_fn(seq))
        base = ["local-tagger", "local-cli", "openai-compatible"]
        out = [x for x in (seq or []) if x in base]
        for b in base:
            if b not in out:
                out.append(b)
        return out

    def _norm_enabled(mapping: dict[str, Any] | None) -> dict[str, bool]:
        if callable(norm_en_fn):
            return dict(norm_en_fn(mapping))
        out = {"local-tagger": True, "local-cli": False, "openai-compatible": False}
        if isinstance(mapping, dict):
            for k in out:
                if k in mapping:
                    out[k] = bool(mapping[k])
        out["local-tagger"] = True
        return out

    engine_alias = {
        "local-tagger": "local-tagger",
        "local-mir": "local-tagger",
        "local-cli": "local-cli",
        "cli": "local-cli",
        "openai-compatible": "openai-compatible",
    }

    if raw_priority:
        parsed_engines: list[str] = []
        for token in str(raw_priority).split(","):
            tok = token.strip().lower()
            if not tok:
                continue
            mapped = engine_alias.get(tok)
            if mapped is None:
                print(
                    f"Error: Unknown engine '{tok}' in --priority. "
                    "Valid values: local-tagger, local-cli, openai-compatible.",
                    file=sys.stderr,
                )
                return 1
            if mapped not in parsed_engines:
                parsed_engines.append(mapped)
        if not parsed_engines:
            print("Error: --priority cannot be empty.", file=sys.stderr)
            return 1
        eff_priority = _norm_priority(parsed_engines)
        eff_enabled = {
            "local-tagger": True,
            "local-cli": "local-cli" in parsed_engines,
            "openai-compatible": "openai-compatible" in parsed_engines,
        }
    elif provider in ("local-tagger", "local-mir"):
        eff_priority = ["local-tagger", "local-cli", "openai-compatible"]
        eff_enabled = {"local-tagger": True, "local-cli": False, "openai-compatible": False}
    elif provider in ("cli", "local-cli"):
        eff_priority = ["local-cli", "local-tagger", "openai-compatible"]
        eff_enabled = {"local-tagger": True, "local-cli": True, "openai-compatible": False}
    elif provider == "openai-compatible":
        eff_priority = ["openai-compatible", "local-tagger", "local-cli"]
        eff_enabled = {"local-tagger": True, "local-cli": False, "openai-compatible": True}
    else:
        # auto: follow saved priority/enabled, defaulting to local-tagger #1 (fast 0-VRAM CPU)
        has_saved_prio = "style_reverse_priority" in saved
        has_saved_en = "style_reverse_enabled" in saved
        legacy_prov = str(saved.get("style_reverse_provider") or "").strip().lower()
        saved_base = str(saved.get("style_reverse_api_base") or "").strip()
        saved_model = str(saved.get("style_reverse_model") or "").strip()
        if (
            not has_saved_prio
            and not has_saved_en
            and legacy_prov == "openai-compatible"
            and saved_base
            and saved_model
        ):
            eff_priority = ["openai-compatible", "local-tagger", "local-cli"]
            eff_enabled = {"local-tagger": True, "local-cli": False, "openai-compatible": True}
        else:
            eff_priority = _norm_priority(saved.get("style_reverse_priority"))
            eff_enabled = _norm_enabled(saved.get("style_reverse_enabled"))

    pipeline_config: dict[str, Any] = {
        "priority": eff_priority,
        "enabled": eff_enabled,
        "cli_id": cli_choice,
        "multimodal_config": {
            "enabled": True,
            "provider": "openai-compatible",
            "api_base": str(saved.get("style_reverse_api_base") or "").strip(),
            "api_key": str(saved.get("style_reverse_api_key") or "").strip(),
            "model": str(saved.get("style_reverse_model") or "").strip(),
        },
    }

    analyze_fn = _style_reverse.analyze_reference_audio
    allow_fallback = bool(getattr(args, "allow_fallback", False))
    call_kwargs: dict[str, Any] = {}
    try:
        sig_params = inspect.signature(analyze_fn).parameters
        accepts_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig_params.values())
        if accepts_var_kw or "pipeline_config" in sig_params:
            call_kwargs["pipeline_config"] = pipeline_config
        if accepts_var_kw or "models_dir" in sig_params:
            call_kwargs["models_dir"] = mgr.paths.models_dir
        if accepts_var_kw or "require_onnx" in sig_params:
            call_kwargs["require_onnx"] = not allow_fallback
        if accepts_var_kw or "allow_fallback" in sig_params:
            call_kwargs["allow_fallback"] = allow_fallback
        if accepts_var_kw or "auto_install_onnx" in sig_params:
            call_kwargs["auto_install_onnx"] = not allow_fallback
    except (TypeError, ValueError):
        pass

    try:
        analysis = analyze_fn(audio_path, **call_kwargs)
    except (FileNotFoundError, ValueError, RuntimeError, OSError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    build_variation = getattr(_style_reverse, "build_reverse_variation_recipe", None)
    if callable(build_variation):
        variation = build_variation(
            analysis,
            variation_mode=getattr(args, "variation", "faithful") or "faithful",
            blueprint_id=getattr(args, "blueprint", None),
            target_ensemble_id=getattr(args, "mashup_ensemble", None),
            bridge_solo=getattr(args, "bridge_solo", None),
        )
        analysis = {**analysis, **variation, "variation": variation}

    if not args.generate:
        if args.json:
            print(json.dumps(analysis, ensure_ascii=False, indent=2))
        else:
            _print_reverse_summary(audio_path, analysis)
        return 0

    prompt_en = str(analysis.get("prompt_en") or "").strip()
    if not prompt_en:
        raise AceMusicError("Style reverse analysis returned an empty prompt_en.")
    recommended_mode = str(analysis.get("recommended_mode") or "instrumental").strip().lower()

    dur: int | float | None = args.duration
    if dur is None:
        if recommended_mode == "sfx":
            raw_dur = analysis.get("duration") or analysis.get("duration_seconds") or 3.0
            try:
                dur = max(1.0, min(10.0, float(raw_dur)))
            except (TypeError, ValueError):
                dur = 3.0
        else:
            dur = analysis.get("recommended_duration") or 45

    bpm_val = analysis.get("bpm")
    bpm_int: int | None = None
    if bpm_val is not None:
        try:
            cand = int(round(float(bpm_val)))
            if 30 <= cand <= 260:
                bpm_int = cand
        except (TypeError, ValueError):
            bpm_int = None

    keyscale_raw = analysis.get("key_label") or analysis.get("keyscale") or analysis.get("key")
    keyscale = str(keyscale_raw).strip() if keyscale_raw else None

    fmt = args.format
    if args.output:
        output_path = Path(args.output)
        if fmt is None and output_path.suffix:
            fmt = output_path.suffix.lstrip(".").lower()
    else:
        fmt = fmt or "mp3"
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = mgr.paths.tracks_dir / f"{ts}_reverse_{_slugify(audio_path.stem)}.{fmt}"
    output_path = _free_output(args, output_path, lambda path: _song_files(path, fmt))

    def on_progress(msg: str) -> None:
        if not args.quiet:
            print(f"[reverse] {msg}", file=sys.stderr, flush=True)

    is_sfx = recommended_mode == "sfx"
    suggested_lyrics = "" if is_sfx else str(analysis.get("suggested_lyrics") or "")
    use_abc = False if is_sfx else bool(analysis.get("recommended_abc", bool(suggested_lyrics)))
    loop_pen = analysis.get("loop_penalty")
    gen_sampling = (
        {"music": {"temperature": 1.0, "penalty": round(float(loop_pen), 2), "window": 50}}
        if (not is_sfx and loop_pen not in (None, ""))
        else None
    )
    res = mgr.generate(
        caption=prompt_en,
        lyrics=suggested_lyrics,
        output_path=output_path,
        abc=use_abc,
        duration=dur,
        bpm=None if is_sfx else bpm_int,
        keyscale=None if is_sfx else keyscale,
        seed=args.seed,
        sampling=gen_sampling,
        plan_caption=prompt_en if is_sfx else None,
        plan_caption_prompt=is_sfx,
        audio_format=fmt or "mp3",
        auto_start=not args.no_autostart,
        save_metadata=True,
        progress_cb=on_progress,
    )

    if args.json:
        print(json.dumps({"analysis": analysis, "result": res.to_dict()}, ensure_ascii=False, indent=2))
    else:
        _print_reverse_summary(audio_path, analysis)
        print(f"\nSaved: {res.output_path} (session={res.session_id}, seed={res.seed})")
    return 0


def _cmd_retake(mgr: AceMusicManager, args: argparse.Namespace) -> int:
    fmt = args.format
    if args.output:
        output_path = Path(args.output)
        if fmt is None and output_path.suffix:
            fmt = output_path.suffix.lstrip(".").lower()
    else:
        fmt = fmt or "mp3"
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        short_id = _slugify(args.session_id, max_len=24)
        output_path = mgr.paths.tracks_dir / f"{ts}_retake_{short_id}.{fmt}"
    output_path = _free_output(args, output_path, lambda path: _song_files(path, fmt))

    def on_progress(msg: str) -> None:
        if not args.quiet:
            print(f"[retake] {msg}", file=sys.stderr, flush=True)

    _validate_cli_hissyfilter(args.hissyfilter)

    res = mgr.retake_session(
        args.session_id,
        args.at,
        output_path,
        seed=args.seed,
        hissyfilter=args.hissyfilter,
        audio_format=fmt or "mp3",
        auto_start=not args.no_autostart,
        progress_callback=on_progress,
    )

    if args.json:
        print(json.dumps(res.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"Saved: {res.output_path} "
            f"(session={res.session_id}, parent={args.session_id}, at={args.at}s, seed={res.seed})"
        )
    return 0


def _cmd_cover(mgr: AceMusicManager, args: argparse.Namespace) -> int:
    prompt = (args.prompt or "").strip()
    if not prompt:
        raise AceMusicError("Cover prompt cannot be empty.")
    audio_path = Path(args.audio_file).expanduser().resolve()

    def on_progress(msg: str) -> None:
        if not args.quiet:
            print(f"[cover] {msg}", file=sys.stderr, flush=True)

    if not args.quiet:
        print(f"[cover] Transcribing melody from {audio_path.name} via SheetSage2 ...", file=sys.stderr, flush=True)
    transcription = mgr.transcribe_audio_to_abc(
        audio_path,
        auto_start=not args.no_autostart,
    )
    abc_score = str(transcription.get("abc") or "").strip()
    if not abc_score:
        raise AceMusicError(
            "Melody transcription returned an empty ABC score. "
            "Configure SheetSage2 first via `acemusic sheetsage2 <folder>`."
        )

    fmt = args.format
    if args.output:
        output_path = Path(args.output)
        if fmt is None and output_path.suffix:
            fmt = output_path.suffix.lstrip(".").lower()
    else:
        fmt = fmt or "mp3"
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        slug = _slugify(prompt or audio_path.stem)
        output_path = mgr.paths.tracks_dir / f"{ts}_cover_{slug}.{fmt}"
    output_path = _free_output(args, output_path, lambda path: _song_files(path, fmt))

    res = mgr.generate(
        caption=prompt,
        output_path=output_path,
        duration=args.duration,
        seed=args.seed,
        score=abc_score,
        score_semitones=args.transpose,
        score_octaves=args.octave,
        audio_format=fmt or "mp3",
        auto_start=not args.no_autostart,
        save_metadata=True,
        progress_cb=on_progress,
    )

    if args.json:
        print(
            json.dumps(
                {"transcription": transcription, "result": res.to_dict()},
                ensure_ascii=False,
                indent=2,
            )
        )
    else:
        print(f"Saved: {res.output_path} (session={res.session_id}, seed={res.seed})")
        if res.score_path:
            print(f"Score: {res.score_path}")
    return 0


_SAFE_STEM_NAME_RE = re.compile(r"[a-zA-Z0-9][a-zA-Z0-9_-]{0,31}")


def _validate_cli_hissyfilter(value: float | None) -> float | None:
    if value is None:
        return None
    if not math.isfinite(value) or value < 0.0 or value > 1.0:
        raise AceMusicError(f"--hissyfilter must be a finite number in 0.0..1.0, got {value!r}.")
    return value


def _resolve_cli_hissyfilter(
    mgr: AceMusicManager,
    raw_value: float | None,
    *,
    is_sfx: bool = False,
    is_chiptune: bool = False,
) -> float | None:
    """Resolve CLI --hissyfilter with smart 0.25 default for non-chiptune music when installed."""
    if raw_value is not None:
        val = _validate_cli_hissyfilter(raw_value)
        if val is None or val == 0.0:
            return None
        return val
    if is_sfx or is_chiptune:
        return None
    try:
        addons = mgr.detect_addons_status()
        if addons.get("hissyfilter_ready"):
            return DEFAULT_MUSIC_HISSYFILTER
    except Exception:
        pass
    return None


def _check_stems_last_attempt(st: dict[str, Any]) -> None:
    last_attempt = st.get("last_attempt")
    if isinstance(last_attempt, dict):
        la_status = str(last_attempt.get("status") or "").lower()
        la_error = str(last_attempt.get("error") or "").strip()
        if la_status in ("failed", "error", "cancelled", "canceled", "stopped") or la_error:
            detail = la_error or la_status or "unknown error"
            raise AceMusicError(f"Stems separation failed ({la_status or 'error'}): {detail}")
    elif isinstance(last_attempt, str):
        la_low = last_attempt.strip().lower()
        if la_low in ("failed", "error", "cancelled", "canceled", "stopped"):
            raise AceMusicError(f"Stems separation failed ({la_low}).")


def _read_optional_lyrics(args: argparse.Namespace) -> str | None:
    lyrics_file = getattr(args, "lyrics_file", None)
    if lyrics_file:
        try:
            if lyrics_file == "-":
                return sys.stdin.read()
            return Path(lyrics_file).expanduser().resolve().read_text(encoding="utf-8")
        except (OSError, UnicodeError) as exc:
            raise AceMusicError(f"Failed to read lyrics file {lyrics_file!r}: {exc}") from exc
    lyrics = getattr(args, "lyrics", None)
    return lyrics if lyrics is not None else None


def _cmd_replace(mgr: AceMusicManager, args: argparse.Namespace) -> int:
    _validate_cli_hissyfilter(args.hissyfilter)
    lyrics = _read_optional_lyrics(args)
    fmt = args.format
    if args.output:
        output_path = Path(args.output)
        if fmt is None and output_path.suffix:
            fmt = output_path.suffix.lstrip(".").lower()
    else:
        fmt = fmt or "mp3"
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        short_id = _slugify(args.session_id, max_len=24)
        output_path = mgr.paths.tracks_dir / f"{ts}_replace_{short_id}.{fmt}"
    output_path = _free_output(args, output_path, lambda path: _song_files(path, fmt))

    def on_progress(msg: str) -> None:
        if not args.quiet:
            print(f"[replace] {msg}", file=sys.stderr, flush=True)

    res = mgr.replace_section(
        args.session_id,
        args.from_seconds,
        args.to_seconds,
        output_path,
        length_seconds=args.length,
        lyrics=lyrics,
        caption=args.caption,
        next_line=args.next_line,
        seed=args.seed,
        hissyfilter=args.hissyfilter,
        audio_format=fmt or "mp3",
        auto_start=not args.no_autostart,
        progress_callback=on_progress,
    )
    if args.json:
        print(json.dumps(res.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"Saved: {res.output_path} "
            f"(session={res.session_id}, parent={args.session_id}, range={args.from_seconds}s..{args.to_seconds}s, seed={res.seed})"
        )
    return 0


def _cmd_rerender(mgr: AceMusicManager, args: argparse.Namespace) -> int:
    _validate_cli_hissyfilter(args.hissyfilter)
    if args.strength is not None:
        if not math.isfinite(args.strength) or args.strength <= 0.0 or args.strength > 1.0:
            raise AceMusicError(
                f"--strength must be a finite number in (0.0, 1.0], got {args.strength!r}."
            )
    lyrics = _read_optional_lyrics(args)
    fmt = args.format
    if args.output:
        output_path = Path(args.output)
        if fmt is None and output_path.suffix:
            fmt = output_path.suffix.lstrip(".").lower()
    else:
        fmt = fmt or "mp3"
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        short_id = _slugify(args.session_id, max_len=24)
        output_path = mgr.paths.tracks_dir / f"{ts}_rerender_{short_id}.{fmt}"
    output_path = _free_output(args, output_path, lambda path: _song_files(path, fmt))

    def on_progress(msg: str) -> None:
        if not args.quiet:
            print(f"[rerender] {msg}", file=sys.stderr, flush=True)

    res = mgr.rerender_session(
        args.session_id,
        output_path,
        strength=args.strength,
        seed=args.seed,
        caption=args.caption,
        lyrics=lyrics,
        hissyfilter=args.hissyfilter,
        audio_format=fmt or "mp3",
        auto_start=not args.no_autostart,
        progress_callback=on_progress,
    )
    if args.json:
        print(json.dumps(res.to_dict(), ensure_ascii=False, indent=2))
    else:
        print(
            f"Saved: {res.output_path} "
            f"(session={res.session_id}, parent={args.session_id}, strength={args.strength}, seed={res.seed})"
        )
    return 0


def _cmd_encode(mgr: AceMusicManager, args: argparse.Namespace) -> int:
    audio_path = Path(args.audio_file).expanduser().resolve()
    lyrics = _read_optional_lyrics(args)
    uploaded = mgr.upload_audio(audio_path, auto_start=not args.no_autostart)
    session_id = uploaded["session_id"]
    if args.title is not None or args.caption is not None or lyrics is not None:
        mgr.update_song_meta(
            session_id,
            title=args.title,
            caption=args.caption,
            lyrics=lyrics,
            auto_start=not args.no_autostart,
        )
    encoded = mgr.encode_session(session_id, auto_start=not args.no_autostart)
    payload = {"session_id": session_id, "upload": uploaded, "encode": encoded}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        print(
            f"Encoded {audio_path.name} -> session={session_id} "
            f"(frames={encoded.get('frames')}, seconds={encoded.get('seconds')})"
        )
    return 0


def _cmd_stems(mgr: AceMusicManager, args: argparse.Namespace) -> int:
    if args.install:
        try:
            from .stems import install_stem_model
        except ImportError as exc:
            raise AceMusicError(f"Stems module unavailable: {exc}") from exc
        model_id = args.model or "htdemucs-6s"
        try:
            res = install_stem_model(
                mgr.paths.models_dir,
                model_id=model_id,
                progress_cb=(None if args.quiet else lambda m: print(f"[stems] {m}", file=sys.stderr, flush=True)),
            )
        except AceMusicError:
            raise
        except Exception as exc:
            raise AceMusicError(str(exc)) from exc
        if args.json:
            print(json.dumps(res, ensure_ascii=False, indent=2))
        else:
            print(f"Installed stem model: {model_id}")
        return 0

    if args.list:
        install_status: dict[str, Any] = {"engine_installed": False, "installed_models": [], "catalog": []}
        try:
            from .stems import get_stems_install_status

            install_status = get_stems_install_status(mgr.paths.models_dir)
        except ImportError:
            pass
        except Exception as exc:
            raise AceMusicError(str(exc)) from exc
        session_stems: dict[str, Any] | None = None
        if args.session_id:
            session_stems = mgr.get_stems(args.session_id, auto_start=not args.no_autostart)
        payload = {"install": install_status, "session": session_stems}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"Stems models installed: {', '.join(install_status.get('installed_models') or []) or '(none)'}")
            if session_stems is not None:
                print(json.dumps(session_stems, ensure_ascii=False, indent=2))
        return 0

    if not args.session_id:
        raise AceMusicError("Provide a session_id (or use --install / --list).")

    model = args.model or "htdemucs-6s"
    fmt = args.format or "wav"
    usual_names = ["drums", "bass", "other", "vocals", *([] if model == "htdemucs" else ["guitar", "piano"])]
    out_dir = (
        Path(args.output).expanduser().resolve()
        if args.output
        else (mgr.paths.outputs_dir / "stems" / _slugify(args.session_id, max_len=36)).resolve()
    )
    _refuse_existing(args, *(out_dir / f"{name}.{fmt}" for name in usual_names))  # Before minutes of separating.
    mgr.start_stems(args.session_id, model=model, auto_start=not args.no_autostart)
    deadline = time.monotonic() + 600.0
    stem_names: list[str] = []
    while True:
        if time.monotonic() > deadline:
            raise AceMusicError(f"Timed out waiting for stems separation on {args.session_id}")
        st = mgr.get_stems(args.session_id, auto_start=False)
        status = str(st.get("status") or "").lower()
        if status in ("failed", "error", "cancelled", "canceled", "stopped"):
            raise AceMusicError(f"Stems separation failed ({status}): {st.get('error', '')}")
        if status not in ("running", "queued", "pending", "in_progress"):
            _check_stems_last_attempt(st)
        raw_stems = st.get("stems") or st.get("tracks") or []
        if status in ("complete", "done", "ready") or (not status and raw_stems):
            reported_model = str(st.get("model") or "").strip()
            if reported_model and reported_model != model:
                raise AceMusicError(
                    f"Stems separation returned model {reported_model!r} instead of requested {model!r}."
                )
            for item in raw_stems:
                if isinstance(item, str):
                    stem_names.append(item)
                elif isinstance(item, dict) and item.get("name"):
                    stem_names.append(str(item["name"]))
            break
        time.sleep(0.6)

    if not stem_names:
        stem_names = usual_names

    try:
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise AceMusicError(f"Failed to create stems output directory {out_dir}: {exc}") from exc

    saved: list[dict[str, str]] = []
    resolved_out_dir = out_dir.resolve()
    _refuse_existing(args, *(resolved_out_dir / f"{str(name).strip()}.{fmt}" for name in stem_names))
    for raw_name in stem_names:
        name = str(raw_name).strip()
        if not _SAFE_STEM_NAME_RE.fullmatch(name):
            raise AceMusicError(f"Invalid stem name returned by server: {raw_name!r}")
        target = (resolved_out_dir / f"{name}.{fmt}").resolve()
        if not target.is_relative_to(resolved_out_dir):
            raise AceMusicError(f"Unsafe stem destination path for {raw_name!r}")
        try:
            dest = mgr.download_stem(
                args.session_id,
                name,
                target,
                audio_format=fmt,
                auto_start=False,
            )
        except AceMusicError:
            raise
        except Exception as exc:
            raise AceMusicError(str(exc)) from exc
        saved.append({"name": name, "path": str(dest)})

    payload = {"session_id": args.session_id, "model": model, "out_dir": str(out_dir), "stems": saved}
    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        for item in saved:
            print(f"Saved stem {item['name']}: {item['path']}")
    return 0


def _cmd_score(_mgr: AceMusicManager, args: argparse.Namespace) -> int:
    action = args.score_action
    if action == "to-instrumental":
        raw_input = str(args.input_file)
        if raw_input == "-":
            abc_text = sys.stdin.read()
        else:
            in_path = Path(raw_input).expanduser().resolve()
            if not in_path.is_file():
                raise AceMusicError(f"ABC score file not found: {in_path}")
            try:
                abc_text = in_path.read_text(encoding="utf-8")
            except OSError as exc:
                raise AceMusicError(f"Failed to read ABC score file {in_path}: {exc}") from exc

        try:
            res = transfer_vocal_to_ins(abc_text, overlap=args.overlap)
        except ValueError as exc:
            raise AceMusicError(str(exc)) from exc

        out_path: Path | None = None
        if args.output:
            out_path = Path(args.output).expanduser().resolve()
            _refuse_existing(args, out_path)
            try:
                out_path.parent.mkdir(parents=True, exist_ok=True)
                out_path.write_text(res["abc"], encoding="utf-8")
            except OSError as exc:
                raise AceMusicError(f"Failed to write output ABC file {out_path}: {exc}") from exc

        if args.json:
            payload = dict(res)
            if out_path is not None:
                payload["output_path"] = str(out_path)
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        elif out_path is not None:
            print(
                f"Saved instrumental ABC: {out_path} "
                f"(moved={res['moved']}, trimmed={res['trimmed']}, dropped={res['dropped']}, chords_kept={res['chords_kept']})"
            )
        else:
            print(res["abc"], end="" if res["abc"].endswith("\n") else "\n")
        return 0
    return 2


def _cmd_nes_render(mgr: AceMusicManager, args: argparse.Namespace) -> int:
    from .nes_synth import render_abc_to_nes_2a03
    from .qa_chiptune import evaluate_chiptune_hardware

    if args.abc_file == "-":
        abc_text = sys.stdin.read()
        stem_hint = "nes2a03"
    else:
        abc_path = Path(args.abc_file).expanduser().resolve()
        if not abc_path.is_file():
            raise AceMusicError(f"ABC score file not found: {abc_path}")
        try:
            abc_text = abc_path.read_text(encoding="utf-8")
        except (OSError, UnicodeDecodeError) as exc:
            raise AceMusicError(f"Failed to read ABC score file {abc_path}: {exc}") from exc
        stem_hint = _slugify(abc_path.stem)

    if not abc_text.strip():
        raise AceMusicError("ABC score input is empty.")

    fmt = args.format
    if args.output:
        output_path = Path(args.output).expanduser().resolve()
        if fmt is None:
            fmt = output_path.suffix.lstrip(".").lower() if output_path.suffix else "mp3"
    else:
        fmt = fmt or "mp3"
        ts = datetime.now().strftime("%Y%m%d_%H%M%S")
        output_path = mgr.paths.tracks_dir / f"{ts}_{stem_hint}_nes2a03.{fmt}"
    output_path = _free_output(args, output_path, lambda path: [path])

    try:
        res = render_abc_to_nes_2a03(
            abc_text,
            output_path,
            drum_mode=args.drums,
            style_hint=args.style,
            audio_format=fmt,
        )
    except AceMusicError:
        raise
    except Exception as exc:
        raise AceMusicError(str(exc)) from exc

    payload: dict[str, Any] = dict(res)
    if args.qa:
        qa_res = evaluate_chiptune_hardware(
            output_path,
            purity_profile="nes-2a03-pure",
            expect_percussion=(args.drums != "none"),
        )
        payload["qa"] = qa_res

    if args.json:
        print(json.dumps(payload, ensure_ascii=False, indent=2))
    else:
        ch_str = ", ".join(res.get("channels_used") or [])
        print(
            f"Rendered NES 2A03 hardware audio: {res['output_path']} "
            f"({res['duration_seconds']}s, {res['bpm']} BPM, key={res['key']}, "
            f"drums={res['drum_mode']}, style={res['style_hint']}, channels=[{ch_str}])"
        )
        if args.qa and isinstance(payload.get("qa"), dict):
            qa_d = payload["qa"]
            print(
                f"Hardware Purity QA: {qa_d['total_score']}/100 ({qa_d['grade']}) "
                f"severity={qa_d['severity']} passed={qa_d['passed']}"
            )
    return 0


def _cmd_export_mp4(_mgr: AceMusicManager, args: argparse.Namespace) -> int:
    try:
        from .video_export import export_track_mp4
    except ImportError as exc:
        raise AceMusicError(f"Video export module unavailable: {exc}") from exc

    audio_path = Path(args.audio_file).expanduser().resolve()
    if not audio_path.is_file():
        raise AceMusicError(f"Audio file not found: {audio_path}")
    output_path = (
        Path(args.output).expanduser().resolve()
        if args.output
        else audio_path.with_suffix(".mp4")
    )
    _refuse_existing(args, output_path)
    try:
        res = export_track_mp4(
            audio_path,
            output_path,
            style=args.style,
            resolution=args.resolution,
            title=args.title or audio_path.stem,
            subtitle=args.subtitle or "",
        )
    except AceMusicError:
        raise
    except Exception as exc:
        raise AceMusicError(str(exc)) from exc
    if args.json:
        print(json.dumps(res, ensure_ascii=False, indent=2))
    else:
        print(f"Exported MP4: {res.get('video_path', output_path)} ({args.style}, {args.resolution})")
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="tape-deck",
        description="SG-03 Tape Deck — Local AI Music Workshop & CLI (Powered by ACE-Music-V1-Flash; ACE Music, https://acemusic.ai)",
    )
    parser.add_argument(
        "--version",
        action="version",
        version=f"SG-03 Tape Deck {APP_VERSION} (Powered by ACE-Music-V1-Flash)",
    )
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
    p_dep.add_argument("--source", choices=("huggingface", "modelscope", "auto"), default="auto")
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
    p_gen.add_argument("--preset", default=None, help="Use a built-in genre or Musician preset (supports parent@variant or legacy alias)")
    p_gen.add_argument("--variant", default=None, help="Optional preset variant ID (e.g. boss-phrygian, hd-stereo)")
    p_gen.add_argument(
        "--ambient",
        action="store_true",
        help="When using --preset, select the customized atmospheric/ambient prompt",
    )
    p_gen.add_argument("-d", "--duration", type=int, default=None, help="Target duration in seconds (default: 45, or preset duration)")
    p_gen.add_argument("--bpm", type=int, default=None, help="Override tempo in BPM")
    p_gen.add_argument("--key", default=None, help='Override musical key, e.g. "C major" or "D minor"')
    p_gen.add_argument("--meter", type=int, default=None, help="Override beats per bar (3, 4, 6)")
    p_gen.add_argument("--lyrics", default="", help="Inline lyrics with section tags (omit for instrumental)")
    p_gen.add_argument("--lyrics-file", default=None, help="Read lyrics from UTF-8 file (or `-` for stdin)")
    p_gen.add_argument("--language", default=None, help="Vocal language code (e.g. en, zh, ja)")
    p_gen.add_argument("--seed", type=int, default=None, help="Deterministic sampling seed")
    p_gen.add_argument(
        "--abc",
        action=argparse.BooleanOptionalAction,
        default=None,
        help="Generate ABC musical score before audio (default: off for best polyphony & anti-repetition; pass --abc to enable)",
    )
    p_gen.add_argument(
        "--quality",
        choices=("fast", "default", "high"),
        default=None,
        help="Generation quality tier: fast (ab3/15), default (midpoint/16), high (euler50/50); explicit --sampler/--steps take precedence",
    )
    p_gen.add_argument("--sampler", choices=("midpoint", "euler", "euler16", "euler50", "ab3"), default=None, help="DiT ODE solver (default: midpoint)")
    p_gen.add_argument("--steps", type=int, default=None, help="DiT ODE step count (default: 16 for midpoint, 15 for ab3, 50 for euler50)")
    p_gen.add_argument("--penalty", type=float, default=None, help="Loop-vs-variety repetition penalty (1.00-1.60, default: 1.25)")
    p_gen.add_argument("--loop-mode", action="store_true", help="Optimize for seamless BGM looping (sets default penalty to 1.18)")
    p_gen.add_argument("--hissyfilter", type=float, default=None, help="Post-decode hiss reduction strength (0.0-1.0; default 0.25 when installed, 0 to disable)")
    p_gen.add_argument("-f", "--format", choices=("mp3", "flac", "wav", "ogg"), default=None, help="Output audio format")
    p_gen.add_argument("-o", "--output", default=None, help="Output file path")
    p_gen.add_argument("--no-autostart", action="store_true", help="Fail instead of auto-starting the service")
    p_gen.add_argument("--no-metadata", action="store_true", help="Do not write sidecar .meta.json")
    p_gen.add_argument("--quiet", action="store_true", help="Suppress progress logs on stderr")
    p_gen.add_argument("--json", action="store_true", help="Print generation result as JSON")
    p_gen.add_argument("--force", action="store_true", help="Replace output files that are there already")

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
    p_bat.add_argument("--format", choices=("mp3", "flac", "wav", "ogg"), default=None, help="Override audio format")
    p_bat.add_argument("--only-genre", action="append", default=None, help="Filter to specific genre_key")
    p_bat.add_argument("--skip-existing", action="store_true", help="Skip tracks whose audio file already exists")
    p_bat.add_argument("--force", action="store_true", help="Replace output files that are there already")
    p_bat.add_argument("--build-review", action="store_true", help="Rebuild review/index.html after batch completes")

    # review
    p_rev = sub.add_parser("review", help="Build and/or serve the interactive HTML review studio")
    p_rev.add_argument("--results", default=None, help="Path to manifest_results.json")
    p_rev.add_argument("--build", action="store_true", help="Rebuild review/index.html")
    p_rev.add_argument("--serve", action="store_true", help="Start local HTTP server for the review page")
    p_rev.add_argument("--bind", default="127.0.0.1", help="Bind address for review server")
    p_rev.add_argument("--port", type=int, default=8788, help="Port for review server (default: 8788)")

    # musician (36 presets, structured compiler, AI-skill friendly JSON interface, QA suite)
    p_mus = sub.add_parser("musician", help="Guided Musician Mode: 36 editable presets, bilingual compiler, generation & QA")
    mus_sub = p_mus.add_subparsers(dest="musician_action", required=True)

    p_mp = mus_sub.add_parser("presets", help="List all 36 Musician Mode presets")
    p_mp.add_argument("--category", default=None, help="Filter by category key")
    p_mp.add_argument("--json", action="store_true")

    p_ms = mus_sub.add_parser("show", help="Show full editable recipe and compiled en/zh prompts for a preset")
    p_ms.add_argument("preset_id", help="Preset ID (supports parent@variant or legacy alias)")
    p_ms.add_argument("--variant", default=None, help="Optional preset variant ID (e.g. boss-phrygian, hd-stereo)")
    p_ms.add_argument("--lang", choices=("en", "zh-CN"), default="en")
    p_ms.add_argument("--json", action="store_true")

    def _add_recipe_flags(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--preset", default="01-8bit-virtuoso", help="Base Musician preset ID (supports parent@variant or legacy alias)")
        sp.add_argument("--variant", default=None, help="Optional preset variant ID (e.g. boss-phrygian, hd-stereo)")
        sp.add_argument("--recipe-json", default=None, help="Inline JSON or path to JSON recipe overrides")
        sp.add_argument("--lang", choices=("en", "zh-CN"), default="en", help="Compiled prompt language")
        sp.add_argument("--bpm", type=int, default=None)
        sp.add_argument("--key", default=None, help='Musical key, e.g. "D minor"')
        sp.add_argument("--meter", type=int, default=None, help="Beats per bar (3, 4, 6)")
        sp.add_argument("-d", "--duration", type=float, default=None)
        sp.add_argument("--seed", type=int, default=None)
        sp.add_argument("--language", default=None, help="Vocal language code (en, zh, ja)")
        sp.add_argument("--style", default=None)
        sp.add_argument("--motif", default=None, help="Melodic motif / contour pattern")
        sp.add_argument("--mode", default=None, help="Modal harmony flavor (ionian, aeolian, dorian, mixolydian, lydian, pentatonic, harmonic-minor, phrygian)")
        sp.add_argument("--ensemble", default=None, help="Ensemble kit ID (e.g. nes-2a03-chip, symphony-orchestra)")
        sp.add_argument("--direction", default=None, help="User custom story/scene/instrument twist fused into preset")
        sp.add_argument("--macro", choices=("dark-boss", "cozy-healing", "epic-cinema", "night-lofi"), default=None, help="Apply quick Variation Macro")
        sp.add_argument("--temp", type=float, default=None, help="Music creativity temperature (0.50-1.50, default 1.0)")
        sp.add_argument("--penalty", type=float, default=None, help="Loop-vs-variety repetition penalty (1.00-1.60, default 1.25)")
        sp.add_argument("--cfg", type=float, default=None, help="DiT guidance cfg_scale (1.0-10.0, default 1.0)")
        sp.add_argument("--score-file", default=None, help="Path to ABC score file for melody adaptation / cover")
        sp.add_argument("--transpose", type=int, default=None, help="Transpose ABC score by semitones (-12..12)")
        sp.add_argument("--octave", type=int, default=None, help="Shift ABC vocal line by octaves (-2..2)")
        sp.add_argument("--lead", default=None, help="Comma-separated lead instruments")
        sp.add_argument("--harmony", default=None, help="Comma-separated harmony instruments")
        sp.add_argument("--bass", default=None, help="Comma-separated bass instruments")
        sp.add_argument("--rhythm", default=None, help="Comma-separated rhythm instruments")
        sp.add_argument("--texture", default=None, help="Comma-separated texture instruments")
        sp.add_argument("--emotion", default=None)
        sp.add_argument("--atmosphere", default=None)
        sp.add_argument("--mixing", default=None, help="Comma-separated mixing/post-production tags")
        sp.add_argument("--lock-plan", action="store_true", help="Lock compiled prompt via plan_caption")
        sp.add_argument(
            "--abc",
            action=argparse.BooleanOptionalAction,
            default=None,
            help="Enable/disable ABC musical score generation (default: off; pass --abc to enable)",
        )
        sp.add_argument(
            "--skeleton",
            action="store_true",
            help="Auto-generate a mode-aware multi-section ABC motif skeleton and lock it as --score",
        )

    p_msk = mus_sub.add_parser("skeleton", help="Generate a mode-aware multi-section ABC motif skeleton for a preset")
    _add_recipe_flags(p_msk)
    p_msk.add_argument("-o", "--output", default=None, help="Optional .abc file path to write the skeleton")
    p_msk.add_argument("--json", action="store_true")
    p_msk.add_argument("--force", action="store_true", help="Replace output files that are there already")

    p_mc = mus_sub.add_parser("compile", help="Compile a preset + structured overrides into bilingual prompt & options")
    _add_recipe_flags(p_mc)
    p_mc.add_argument("--json", action="store_true")

    p_mg = mus_sub.add_parser("gen", help="Compile and generate audio from a Musician Mode preset + overrides")
    _add_recipe_flags(p_mg)
    p_mg.add_argument("--lyrics", default="", help="Override lyrics text")
    p_mg.add_argument(
        "--form-transfer",
        action="store_true",
        help="Method 2 (Vocal->Ins Score Transfer): compose draft vocal ABC score, transfer melody to V: Ins, then render pure instrumental",
    )
    p_mg.add_argument(
        "--draft-lyrics-file",
        default=None,
        help="Optional UTF-8 file containing 6-section draft lyrics for --form-transfer (defaults to matching built-in template)",
    )
    p_mg.add_argument(
        "--keep-vocal-ref",
        action="store_true",
        help="With --form-transfer, render and save full vocal reference audio in Step 1 instead of score-only",
    )
    p_mg.add_argument(
        "--loop-mode",
        action="store_true",
        help="Optimize for seamless BGM looping (sets loop penalty=1.18 and seamless loop cue)",
    )
    p_mg.add_argument("--takes", type=int, choices=(1, 2, 4), default=1, help="Number of candidate takes to generate (1, 2, or 4)")
    p_mg.add_argument("--take-strategy", choices=("twin-seeds", "safe-vs-creative"), default="twin-seeds", help="Multi-take strategy")
    p_mg.add_argument(
        "--quality",
        choices=("fast", "default", "high"),
        default=None,
        help="Generation quality tier: fast (ab3/15), default (midpoint/16), high (euler50/50); explicit --sampler/--steps take precedence",
    )
    p_mg.add_argument(
        "--sampler",
        choices=("midpoint", "euler", "euler16", "euler50", "ab3"),
        default=None,
        help="DiT ODE solver (default: midpoint for music & SFX)",
    )
    p_mg.add_argument(
        "--steps",
        type=int,
        default=None,
        help="DiT ODE step count (default: 16 for midpoint, 15 for ab3, 50 for euler50)",
    )
    p_mg.add_argument(
        "--hissyfilter",
        type=float,
        default=None,
        help="Post-decode hiss reduction strength (0.0-1.0; default 0.25 for music when installed, 0 to disable)",
    )
    p_mg.add_argument("-f", "--format", choices=("mp3", "flac", "wav", "ogg"), default=None)
    p_mg.add_argument("-o", "--output", default=None)
    p_mg.add_argument("--no-autostart", action="store_true")
    p_mg.add_argument("--quiet", action="store_true")
    p_mg.add_argument("--json", action="store_true")
    p_mg.add_argument("--force", action="store_true", help="Replace output files that are there already")

    p_mq = mus_sub.add_parser("qa", help="Generate samples & run 100-point QA + control ablations")
    p_mq.add_argument("--out-dir", default=None, help="Output directory (default: outputs/musician_samples); samples that are there already are renamed, not replaced")
    p_mq.add_argument("--presets", default="all", help="Comma-separated preset IDs or 'all'")
    p_mq.add_argument("--skip-existing", action="store_true", help="Reuse existing generated MP3 + meta")
    p_mq.add_argument("--no-ablations", action="store_true", help="Skip 5 control-ablation pairs")
    p_mq.add_argument("--report", default=None, help="Markdown report path (default: docs/QA_REPORT.md)")
    p_mq.add_argument("--html", default=None, help="Interactive QA review HTML path (default: review/musician_qa.html)")
    p_mq.add_argument("--json", action="store_true")
    p_mq.add_argument("--force", action="store_true", help="Replace a file named with --report or --html")

    # Quick Film & Cinema SFX generator subcommand
    p_sfx = sub.add_parser("sfx", help="Generate short Film & Cinema Sound Effects (1.0s-10.0s) with DSP trim & normalize")
    p_sfx.add_argument("prompt", nargs="?", default=None, help="SFX description (or omit when using --preset)")
    p_sfx.add_argument("--preset", default=None, help="SFX preset ID (e.g. 37-sfx-cinema-boom-braam, 38-sfx-horror-tension-riser)")
    p_sfx.add_argument("-d", "--duration", type=float, default=None, help="Duration in seconds (1.0-10.0)")
    p_sfx.add_argument("--takes", type=int, choices=(1, 2, 4), default=1, help="Number of SFX variations to generate")
    p_sfx.add_argument("--seed", type=int, default=None)
    p_sfx.add_argument("--no-trim", action="store_true", help="Skip automatic leading/trailing silence trim")
    p_sfx.add_argument("--no-normalize", action="store_true", help="Skip -1 dBFS peak normalization")
    p_sfx.add_argument("-f", "--format", choices=("wav", "mp3", "flac", "ogg"), default="wav")
    p_sfx.add_argument("-o", "--output", default=None, help="Output audio path")
    p_sfx.add_argument("--no-autostart", action="store_true")
    p_sfx.add_argument("--json", action="store_true")
    p_sfx.add_argument("--force", action="store_true", help="Replace output files that are there already")

    # Hard-Spec QA Admission Gate subcommand
    p_qa = sub.add_parser("qa", help="Hard-Spec QA Admission Gate: static audit, prompt linter & single-case check")
    qa_sub = p_qa.add_subparsers(dest="qa_action", required=True)

    p_qs = qa_sub.add_parser("check-static", help="Run zero-GPU static Hard QA Gate across catalog, presets, showcases & docs")
    p_qs.add_argument("--root", default=None, help="Optional repository root directory containing docs/ and examples/showcase/")
    p_qs.add_argument("--json", action="store_true")

    p_qp = qa_sub.add_parser("check-prompt", help="Lint a candidate prompt + lyrics + mode/duration/BPM without GPU")
    p_qp.add_argument("prompt", help="Prompt text to lint")
    p_qp.add_argument("--lyrics", default="", help="Inline lyrics or section tags")
    p_qp.add_argument("--lyrics-file", default=None, help="Read lyrics from UTF-8 file (or '-' for stdin)")
    p_qp.add_argument("-d", "--duration", type=float, default=None, help="Target duration in seconds")
    p_qp.add_argument("--mode", choices=("instrumental", "vocal", "sfx"), default="instrumental")
    p_qp.add_argument("--bpm", type=int, default=None, help="Target BPM")
    p_qp.add_argument("--key", default=None, help='Target musical key, e.g. "C major"')
    p_qp.add_argument("--json", action="store_true")

    p_qc = qa_sub.add_parser("check-case", help="Run prompt lint + acoustic/plan QA check for a preset or showcase ID")
    p_qc.add_argument("--id", required=True, help="Preset ID or showcase catalog entry ID")
    p_qc.add_argument("--audio", default=None, help="Optional explicit audio file path to evaluate")
    p_qc.add_argument("--generate", action="store_true", help="Generate audio on local GPU before evaluating")
    p_qc.add_argument("--json", action="store_true")

    p_qsec = qa_sub.add_parser(
        "check-sections",
        help="Run Rule 9 Section Structure Restoration Gate across all 48 music presets or a specific ABC score/audio",
    )
    p_qsec.add_argument("--presets", default=None, help="Optional comma-separated preset IDs (default: all 48 music presets)")
    p_qsec.add_argument("--score-file", default=None, help="Optional path to an .abc score file to verify")
    p_qsec.add_argument("--expected-sections", type=int, default=0, help="Expected number of sections for --score-file")
    p_qsec.add_argument("-d", "--duration", type=float, default=None, help="Target duration in seconds for --score-file")
    p_qsec.add_argument("--bpm", type=int, default=None, help="Target BPM for --score-file")
    p_qsec.add_argument("--meter", type=int, default=4, help="Beats per bar (3, 4, 6) for --score-file")
    p_qsec.add_argument("--audio", default=None, help="Optional audio file path to verify duration against --score-file")
    p_qsec.add_argument("--json", action="store_true")

    p_qr = qa_sub.add_parser(
        "check-reverse",
        help="Run the 14-track 100-point Built-In Instrument Recognition & Style Reverse QA benchmark (CPU-only)",
    )
    p_qr.add_argument("--root", default=None, help="Optional repository root directory containing examples/showcase/audio/")
    p_qr.add_argument("--models-dir", default=None, help="Optional models directory containing audio-tagger/panns_mnv2.onnx")
    p_qr.add_argument(
        "--require-onnx",
        action="store_true",
        help="Fail the gate if any music track falls back to builtin-acoustic instead of real onnx-panns inference",
    )
    p_qr.add_argument(
        "--allow-fallback",
        action="store_true",
        help="Allow fallback to builtin-acoustic DSP heuristics when CPU ONNX audio tagger is unavailable",
    )
    p_qr.add_argument("--json", action="store_true")

    # Style Reverse-Engineering (drag-to-reorder fallback pipeline: local-tagger #1 default; optional local-cli & openai-compatible)
    p_rev_style = sub.add_parser(
        "reverse",
        help="Analyze a reference audio file to reverse-engineer its style prompt (CPU-only unless --generate)",
    )
    p_rev_style.add_argument(
        "audio_file",
        nargs="?",
        default=None,
        help="Path to local reference audio file (wav/mp3/flac); omit when using --detect",
    )
    p_rev_style.add_argument(
        "--detect",
        action="store_true",
        help="Print detected local AI CLIs (agy/claude/codex) and Tier-3 CPU audio tagger status, then exit",
    )
    p_rev_style.add_argument(
        "--install-tagger",
        action="store_true",
        help="Download and install the ~20 MB CPU ONNX PANNs audio tagger model, print JSON status, and exit",
    )
    p_rev_style.add_argument(
        "--allow-fallback",
        action="store_true",
        help="Allow falling back to built-in acoustic DSP heuristics if CPU ONNX audio tagger is unavailable",
    )
    p_rev_style.add_argument(
        "--provider",
        choices=("auto", "local-tagger", "local-mir", "local-cli", "cli", "openai-compatible"),
        default="auto",
        help="Style reverse provider: auto (default: saved priority or local-tagger #1), local-tagger, local-mir, local-cli, cli, or openai-compatible",
    )
    p_rev_style.add_argument(
        "--priority",
        default=None,
        help="Comma-separated engine fallback priority (e.g. local-cli,openai-compatible,local-tagger)",
    )
    p_rev_style.add_argument(
        "--cli",
        choices=("auto", "agy", "claude", "codex"),
        default=None,
        help="Preferred local AI CLI when local-cli runs (default: saved setting or auto -> agy > claude > codex)",
    )
    p_rev_style.add_argument(
        "--variation",
        choices=("faithful", "fresh-twist", "mashup"),
        default="faithful",
        help="Controlled variation mode: faithful (default), fresh-twist, or mashup",
    )
    p_rev_style.add_argument(
        "--mashup-ensemble",
        default=None,
        help="Target ensemble kit ID for --variation mashup (e.g. nes-2a03-chip, symphony-orchestra)",
    )
    p_rev_style.add_argument(
        "--bridge-solo",
        default=None,
        help="Contrasting solo instrument for the Bridge section (used with --variation fresh-twist)",
    )
    p_rev_style.add_argument(
        "--blueprint",
        default=None,
        help="Optional structure blueprint ID (e.g. short-clip, game-bgm-loop, modern-pop-full)",
    )
    p_rev_style.add_argument("--json", action="store_true", help="Print analysis (and generation result) as JSON")
    p_rev_style.add_argument("--force", action="store_true", help="Replace output files that are there already")
    p_rev_style.add_argument("--generate", action="store_true", help="Generate a new track from the reversed style prompt")
    p_rev_style.add_argument("-d", "--duration", type=float, default=None, help="Target duration in seconds when using --generate")
    p_rev_style.add_argument("-o", "--output", default=None, help="Output audio path when using --generate")
    p_rev_style.add_argument("-f", "--format", choices=("mp3", "wav", "flac", "ogg"), default=None, help="Output audio format")
    p_rev_style.add_argument("--seed", type=int, default=None, help="Deterministic sampling seed")
    p_rev_style.add_argument("--no-autostart", action="store_true", help="Fail instead of auto-starting the service")
    p_rev_style.add_argument("--quiet", action="store_true", help="Suppress progress logs on stderr")

    # Session Retake / Regenerate from Cut Point
    p_retake = sub.add_parser(
        "retake",
        help="Regenerate an existing session from a specific timestamp cut point",
    )
    p_retake.add_argument("session_id", help="Existing ACE Music session ID to retake from")
    p_retake.add_argument("--at", type=float, required=True, help="Cut point timestamp in seconds (>= 0)")
    p_retake.add_argument("--seed", type=int, default=None, help="Deterministic sampling seed for the new continuation")
    p_retake.add_argument("--hissyfilter", type=float, default=None, help="Post-decode hiss reduction strength (0.0-1.0)")
    p_retake.add_argument("-f", "--format", choices=("mp3", "wav", "flac", "ogg"), default=None, help="Output audio format")
    p_retake.add_argument("-o", "--output", default=None, help="Output audio path")
    p_retake.add_argument("--no-autostart", action="store_true", help="Fail instead of auto-starting the service")
    p_retake.add_argument("--quiet", action="store_true", help="Suppress progress logs on stderr")
    p_retake.add_argument("--json", action="store_true", help="Print retake result as JSON")
    p_retake.add_argument("--force", action="store_true", help="Replace output files that are there already")

    # Melody Cover / Re-arrangement via SheetSage2 ABC Transcription
    p_cover = sub.add_parser(
        "cover",
        help="Transcribe melody from a reference audio file via SheetSage2 and generate a style cover",
    )
    p_cover.add_argument("audio_file", help="Path to reference audio file to transcribe")
    p_cover.add_argument("prompt", help="Target style/arrangement prompt for the cover")
    p_cover.add_argument("--transpose", type=int, default=None, help="Transpose transcribed ABC melody by semitones (-12..12)")
    p_cover.add_argument("--octave", type=int, default=None, help="Shift transcribed vocal/melody line by octaves (-2..2)")
    p_cover.add_argument("-d", "--duration", type=float, default=None, help="Target duration in seconds")
    p_cover.add_argument("--seed", type=int, default=None, help="Deterministic sampling seed")
    p_cover.add_argument("-f", "--format", choices=("mp3", "wav", "flac", "ogg"), default=None, help="Output audio format")
    p_cover.add_argument("-o", "--output", default=None, help="Output audio path")
    p_cover.add_argument("--no-autostart", action="store_true", help="Fail instead of auto-starting the service")
    p_cover.add_argument("--quiet", action="store_true", help="Suppress progress logs on stderr")
    p_cover.add_argument("--json", action="store_true", help="Print transcription and generation result as JSON")
    p_cover.add_argument("--force", action="store_true", help="Replace output files that are there already")

    # Section Replace / Insert / Cut (acemusic v0.4.1)
    p_rep = sub.add_parser(
        "replace",
        help="Replace, insert, or cut a time range in an existing session (acemusic v0.4.1+)",
    )
    p_rep.add_argument("session_id", help="Existing ACE Music session ID")
    p_rep.add_argument("--from", dest="from_seconds", type=float, required=True, help="Start timestamp in seconds (>= 0; > 0 when generating frames)")
    p_rep.add_argument("--to", dest="to_seconds", type=float, required=True, help="End timestamp in seconds (>= --from)")
    p_rep.add_argument("--length", type=float, default=None, help="Replacement length in seconds (0 to cut the range)")
    p_rep.add_argument("--lyrics", default=None, help="Replacement lyrics text")
    p_rep.add_argument("--lyrics-file", default=None, help="Read replacement lyrics from UTF-8 file (or '-' for stdin)")
    p_rep.add_argument("--caption", default=None, help="Optional updated style caption")
    p_rep.add_argument("--next-line", type=int, default=None, help="Lyrics line index where the suffix resumes")
    p_rep.add_argument("--seed", type=int, default=None, help="Deterministic sampling seed")
    p_rep.add_argument("--hissyfilter", type=float, default=None, help="Post-decode hiss reduction strength (0.0-1.0)")
    p_rep.add_argument("-f", "--format", choices=("mp3", "flac", "wav", "ogg"), default=None, help="Output audio format")
    p_rep.add_argument("-o", "--output", default=None, help="Output audio path")
    p_rep.add_argument("--no-autostart", action="store_true", help="Fail instead of auto-starting the service")
    p_rep.add_argument("--quiet", action="store_true", help="Suppress progress logs on stderr")
    p_rep.add_argument("--json", action="store_true", help="Print result as JSON")
    p_rep.add_argument("--force", action="store_true", help="Replace output files that are there already")

    # Rerender / Remaster (acemusic v0.4.1)
    p_rr = sub.add_parser(
        "rerender",
        help="Re-render / remaster an existing session with optional variation strength (acemusic v0.4.1+)",
    )
    p_rr.add_argument("session_id", help="Existing ACE Music session ID")
    p_rr.add_argument("--strength", type=float, default=None, help="Rerender variation strength (0.0 < strength <= 1.0)")
    p_rr.add_argument("--seed", type=int, default=None, help="Deterministic sampling seed")
    p_rr.add_argument("--caption", default=None, help="Optional updated style caption")
    p_rr.add_argument("--lyrics", default=None, help="Optional updated lyrics text")
    p_rr.add_argument("--lyrics-file", default=None, help="Read updated lyrics from UTF-8 file (or '-' for stdin)")
    p_rr.add_argument("--hissyfilter", type=float, default=None, help="Post-decode hiss reduction strength (0.0-1.0)")
    p_rr.add_argument("-f", "--format", choices=("mp3", "flac", "wav", "ogg"), default=None, help="Output audio format")
    p_rr.add_argument("-o", "--output", default=None, help="Output audio path")
    p_rr.add_argument("--no-autostart", action="store_true", help="Fail instead of auto-starting the service")
    p_rr.add_argument("--quiet", action="store_true", help="Suppress progress logs on stderr")
    p_rr.add_argument("--json", action="store_true", help="Print result as JSON")
    p_rr.add_argument("--force", action="store_true", help="Replace output files that are there already")

    # Encode Uploaded Audio (acemusic v0.4.1)
    p_enc = sub.add_parser(
        "encode",
        help="Upload and encode a local audio file into an editable ACE Music session (acemusic v0.4.1+)",
    )
    p_enc.add_argument("audio_file", help="Path to local audio file to upload and encode")
    p_enc.add_argument("--title", default=None, help="Optional song title metadata")
    p_enc.add_argument("--caption", default=None, help="Optional style caption metadata")
    p_enc.add_argument("--lyrics", default=None, help="Optional inline lyrics metadata")
    p_enc.add_argument("--lyrics-file", default=None, help="Read lyrics metadata from UTF-8 file (or '-' for stdin)")
    p_enc.add_argument("--no-autostart", action="store_true", help="Fail instead of auto-starting the service")
    p_enc.add_argument("--json", action="store_true", help="Print encode result as JSON")

    # Stems Separation & Model Management (acemusic v0.4.1)
    p_st = sub.add_parser(
        "stems",
        help="Separate a session into stems, list stem status, or install Demucs stem models",
    )
    p_st.add_argument("session_id", nargs="?", default=None, help="ACE Music session ID to separate (omit for --install / --list)")
    p_st.add_argument("--model", choices=("htdemucs", "htdemucs-6s"), default=None, help="Stem separation model (default: htdemucs-6s)")
    p_st.add_argument("--install", action="store_true", help="Install the requested stem separation model")
    p_st.add_argument("--list", action="store_true", help="List installed stem models and/or session stems")
    p_st.add_argument("--source", choices=("huggingface", "modelscope", "auto"), default=None, help=argparse.SUPPRESS)  # Every source is tried; scripts may still name one.
    p_st.add_argument("-o", "--output", default=None, help="Output directory for downloaded stem files")
    p_st.add_argument("-f", "--format", choices=("wav", "flac", "mp3", "ogg"), default="wav", help="Output audio format for stems")
    p_st.add_argument("--no-autostart", action="store_true", help="Fail instead of auto-starting the service")
    p_st.add_argument("--quiet", action="store_true", help="Suppress progress logs on stderr")
    p_st.add_argument("--json", action="store_true", help="Print result as JSON")
    p_st.add_argument("--force", action="store_true", help="Replace output files that are there already")

    # ABC Score utilities (Vocal -> Ins instrumental score transfer)
    p_score = sub.add_parser(
        "score",
        help="ABC score utilities (YuE2-compatible Vocal -> Ins instrumental transfer)",
    )
    score_sub = p_score.add_subparsers(dest="score_action", required=True)
    p_sti = score_sub.add_parser(
        "to-instrumental",
        help="Transfer pitched melody notes from V: Vocal to V: Ins while preserving chord symbols",
    )
    p_sti.add_argument("input_file", help="Input .abc score file path (or '-' for stdin)")
    p_sti.add_argument("-o", "--output", default=None, help="Optional output .abc file path")
    p_sti.add_argument(
        "--overlap",
        choices=("vocal", "error"),
        default="vocal",
        help="Overlap resolution mode when V: Vocal overlaps V: Ins notes (default: vocal)",
    )
    p_sti.add_argument("--json", action="store_true", help="Print structured transfer result as JSON")
    p_sti.add_argument("--force", action="store_true", help="Replace output files that are there already")

    # True 5-Channel NES 2A03 Hardware Waveform Synthesizer (0 VRAM CPU)
    p_nes = sub.add_parser(
        "nes-render",
        help="Render an ABC score directly with the True 5-Channel NES 2A03 hardware waveform synthesizer (0 VRAM CPU)",
    )
    p_nes.add_argument("abc_file", help="Path to input .abc score file (or '-' for stdin)")
    p_nes.add_argument(
        "-o",
        "--output",
        default=None,
        help="Output audio file path (default: tracks/<timestamp>_nes2a03.<fmt>)",
    )
    p_nes.add_argument(
        "--drums",
        choices=("full_5ch_dpcm", "lfsr_only", "none"),
        default="full_5ch_dpcm",
        help="NES 2A03 hardware drum channel mode (default: full_5ch_dpcm)",
    )
    p_nes.add_argument(
        "--style",
        choices=("auto", "stage1", "boss"),
        default="auto",
        help="Arrangement style hint (default: auto)",
    )
    p_nes.add_argument(
        "--format",
        choices=("mp3", "wav", "flac", "ogg"),
        default=None,
        help="Output audio format (default: inferred from --output suffix or mp3)",
    )
    p_nes.add_argument(
        "--qa",
        action="store_true",
        help="Run ChiptuneHardwareAnalyzer QA check and attach summary",
    )
    p_nes.add_argument("--json", action="store_true", help="Print render result as JSON")
    p_nes.add_argument("--force", action="store_true", help="Replace output files that are there already")

    # Export Visualizer MP4
    p_mp4 = sub.add_parser(
        "export-mp4",
        help="Render a visualizer MP4 video from an audio file via ffmpeg",
    )
    p_mp4.add_argument("audio_file", help="Input audio file path")
    p_mp4.add_argument("-o", "--output", default=None, help="Output .mp4 file path")
    p_mp4.add_argument("--style", choices=("waveform", "spectrum", "black"), default="waveform", help="Visualizer style")
    p_mp4.add_argument("--resolution", choices=("1280x720", "1920x1080"), default="1280x720", help="Video resolution")
    p_mp4.add_argument("--title", default=None, help="Optional MP4 metadata title")
    p_mp4.add_argument("--subtitle", default=None, help="Optional MP4 metadata subtitle/comment")
    p_mp4.add_argument("--json", action="store_true", help="Print export result as JSON")
    p_mp4.add_argument("--force", action="store_true", help="Replace output files that are there already")

    kit_cli.add_commands(sub)
    return parser


def main(argv: list[str] | None = None) -> int:
    # Ensure UTF-8 stdio on Windows pipes/shells (prevents cp1252 UnicodeEncodeError on ZH/♭ output)
    for stream in (sys.stdout, sys.stderr):
        reconf = getattr(stream, "reconfigure", None)
        if callable(reconf):
            try:
                reconf(encoding="utf-8", errors="replace")
            except Exception:
                pass

    use_bundled_tools()
    parser = build_parser()
    args = parser.parse_args(argv)
    use: InUse | None = None
    try:
        use = InUse(default_studio_home(Path(__file__).resolve().parents[2], follow=False))
        paths = ProjectPaths.discover()
        # The folder chosen in the app, or `deploy` would download the weights a second time.
        if chosen := kit_cli.saved_models_dir(paths.root):
            paths = ProjectPaths.discover(models_dir=chosen)
            if not paths.models_dir.is_dir():
                print(f"Note: the folder of the music model, {paths.models_dir}, cannot be found. Is its disk connected?", file=sys.stderr)
        mgr = AceMusicManager(paths=paths, host=args.host, port=args.port)
    except HomeMoveError as exc:
        if use:
            use.close()
        print(f"Error: {exc}", file=sys.stderr)
        return 1

    prev_handlers: list[tuple[Any, Any]] = []
    cleaning_up = False
    for sig_name in ("SIGTERM", "SIGBREAK"):
        sig = getattr(signal, sig_name, None)
        if sig is None:
            continue

        def _on_signal(_signum: int, _frame: Any, _name: str = sig_name) -> None:
            if cleaning_up:
                return
            raise KeyboardInterrupt(_name)

        try:
            prev = signal.signal(sig, _on_signal)
            if prev is not None:
                prev_handlers.append((sig, prev))
        except Exception:
            pass

    try:
        if args.command == "doctor":
            return _cmd_doctor(mgr, args)
        if args.command == "components":
            return kit_cli.run_components(mgr, args)
        if args.command == "data":
            return kit_cli.run_data(mgr, args, use)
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
        if args.command == "musician":
            return _cmd_musician(mgr, args)
        if args.command == "sfx":
            return _cmd_sfx(mgr, args)
        if args.command == "qa":
            return _cmd_qa(mgr, args)
        if args.command == "reverse":
            return _cmd_reverse(mgr, args)
        if args.command == "retake":
            return _cmd_retake(mgr, args)
        if args.command == "cover":
            return _cmd_cover(mgr, args)
        if args.command == "replace":
            return _cmd_replace(mgr, args)
        if args.command == "rerender":
            return _cmd_rerender(mgr, args)
        if args.command == "encode":
            return _cmd_encode(mgr, args)
        if args.command == "stems":
            return _cmd_stems(mgr, args)
        if args.command == "score":
            return _cmd_score(mgr, args)
        if args.command == "nes-render":
            return _cmd_nes_render(mgr, args)
        if args.command == "export-mp4":
            return _cmd_export_mp4(mgr, args)
        parser.print_help()
        return 2
    except (AceMusicError, HomeMoveError) as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except Exception as exc:
        if not getattr(exc, "key", None):  # Those of kakunouko have one.
            raise
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nInterrupted.", file=sys.stderr)
        return 130
    finally:
        # Auto-stop service if this CLI invocation auto-started it; leave standalone
        # (`service start`) or externally running services untouched.
        cleaning_up = True
        try:
            mgr.cleanup_owned_service()
        finally:
            use.close()
            for sig, prev in prev_handlers:
                try:
                    signal.signal(sig, prev)
                except Exception:
                    pass


if __name__ == "__main__":
    raise SystemExit(main())
