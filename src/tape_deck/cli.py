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
from typing import Any

from .client import AceMusicError, AceMusicManager, ProjectPaths
from .home_move import HomeMoveError
from .constants import APP_VERSION
from .musician import (
    MUSICIAN_CATEGORIES,
    MUSICIAN_PRESETS,
    PRESET_BY_ID,
    apply_recipe_overrides,
    compile_musician_recipe,
    get_musician_catalog,
)
from .presets import PRESET_BY_KEY, STYLE_PRESETS, build_showcase_manifest
from .qa import run_musician_qa_suite
from .qa_gate import check_single_case, lint_prompt_and_recipe, resolve_qa_root, run_static_hard_gate
from .qa_reverse import format_reverse_qa_summary, run_reverse_qa_benchmark
from .review import build_review_page, serve_review
from .score_transfer import transfer_vocal_to_ins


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
            "Please provide a prompt string or `--preset <name>`. Run `./tape-deck presets` to list presets."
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

    _validate_cli_hissyfilter(args.hissyfilter)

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
        hissyfilter=args.hissyfilter,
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
        ov["score"] = Path(args.score_file).read_text(encoding="utf-8")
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
    if getattr(args, "abc", False):
        ov["abc"] = True
    return ov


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
            print(
                f"  {p['id']:<30} [{p['category']:<24}] {p['name']['zh-CN']} ({p['name']['en']}) "
                f"| {p['bpm']} BPM | {p['keyscale']} | {voc}{qa}"
            )
        return 0

    if action == "show":
        preset = PRESET_BY_ID.get(args.preset_id)
        if not preset:
            raise AceMusicError(f"Unknown musician preset '{args.preset_id}'. Run `tape-deck musician presets`.")
        compiled = compile_musician_recipe(preset, prompt_lang=args.lang)
        payload = {"preset": preset, "compiled": compiled}
        if args.json:
            print(json.dumps(payload, ensure_ascii=False, indent=2))
        else:
            print(f"{preset['name']['zh-CN']} ({preset['name']['en']}) [{preset['id']}]")
            print(f"BPM: {preset['bpm']} | Key: {preset['keyscale']} | Meter: {preset['timesignature']}/4 | Duration: {preset['duration']}s")
            print(f"\n[English Prompt]\n{compiled['prompt_en']}")
            print(f"\n[简体中文提示词]\n{compiled['prompt_zh']}")
            print(f"\n[Section Cues / Lyrics]\n{compiled['compiled_lyrics']}")
        return 0

    if action == "skeleton":
        from .abc_skeleton import generate_abc_skeleton
        from .musician import preset_to_modular

        base = PRESET_BY_ID.get(args.preset) if args.preset else MUSICIAN_PRESETS[0]
        if not base:
            raise AceMusicError(f"Unknown musician preset '{args.preset}'")
        recipe = apply_recipe_overrides(base, _build_musician_overrides(args))
        comp = preset_to_modular(recipe)
        skel = generate_abc_skeleton(comp)
        if args.output:
            out_path = Path(args.output).expanduser().resolve()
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
        base = PRESET_BY_ID.get(args.preset) if args.preset else MUSICIAN_PRESETS[0]
        if not base:
            raise AceMusicError(f"Unknown musician preset '{args.preset}'")
        recipe = apply_recipe_overrides(base, _build_musician_overrides(args))
        skeleton_info: dict[str, Any] | None = None
        if getattr(args, "skeleton", False) and not recipe.get("score"):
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
        base = PRESET_BY_ID.get(args.preset) if args.preset else MUSICIAN_PRESETS[0]
        if not base:
            raise AceMusicError(f"Unknown musician preset '{args.preset}'")
        recipe = apply_recipe_overrides(base, _build_musician_overrides(args))
        if getattr(args, "skeleton", False) and not recipe.get("score"):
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
        strategy = args.take_strategy or "twin-seeds"
        base_seed = opts.get("seed")
        all_results: list[dict[str, Any]] = []
        import secrets as _secrets

        for idx in range(takes):
            take_seed = (base_seed if idx == 0 else base_seed + 101 * idx) if (base_seed is not None and base_seed >= 0) else _secrets.randbits(31)
            take_sampling = dict(opts.get("sampling") or {})
            take_plan_cap = opts.get("plan_caption")
            take_plan_lock = bool(opts.get("plan_caption_prompt", False))
            if takes > 1 and strategy == "safe-vs-creative":
                if idx % 2 == 0:
                    take_plan_cap = take_plan_cap or opts["caption"]
                    take_plan_lock = True
                    take_sampling = {**take_sampling, "music": {**(take_sampling.get("music") or {}), "temperature": 0.85}}
                else:
                    take_plan_cap = None
                    take_plan_lock = False
                    take_sampling = {**take_sampling, "music": {**(take_sampling.get("music") or {}), "temperature": 1.15}}

            take_path = (
                output_path
                if takes == 1
                else output_path.with_name(f"{output_path.stem}_take{chr(65 + idx)}{output_path.suffix}")
            )
            _validate_cli_hissyfilter(args.hissyfilter)
            res = mgr.generate(
                caption=opts["caption"],
                output_path=take_path,
                lyrics=opts["lyrics"],
                duration=opts["duration"],
                bpm=opts["bpm"],
                keyscale=opts["keyscale"],
                timesignature=opts["timesignature"],
                seed=take_seed,
                language=opts["language"],
                abc=opts["abc"],
                plan_caption=take_plan_cap,
                plan_caption_prompt=take_plan_lock,
                sampler=args.sampler or opts.get("sampler"),
                steps=args.steps or opts.get("steps"),
                sampling=take_sampling or None,
                cfg_scale=opts.get("cfg_scale"),
                score=opts.get("score"),
                score_semitones=opts.get("score_semitones"),
                score_octaves=opts.get("score_octaves"),
                hissyfilter=args.hissyfilter,
                audio_format=fmt or "mp3",
                auto_start=not args.no_autostart,
                save_metadata=True,
                progress_cb=(None if args.quiet else lambda m, _i=idx: print(f"[musician take {chr(65 + _i)}] {m}", file=sys.stderr, flush=True)),
            )
            all_results.append(res.to_dict())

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
    outputs = []
    for idx in range(takes):
        out_path = base_out if takes == 1 else base_out.with_name(f"{base_out.stem}_v{idx + 1}{base_out.suffix}")
        seed = (args.seed + 101 * idx) if args.seed is not None else None
        res = mgr.generate(
            caption=caption,
            output_path=out_path,
            duration=dur,
            seed=seed,
            abc=False,
            plan_caption=caption,
            plan_caption_prompt=True,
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
        result = run_reverse_qa_benchmark(
            qa_root,
            models_dir=models_dir,
            require_onnx=bool(getattr(args, "require_onnx", False)),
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

    if not getattr(args, "audio_file", None):
        print("Error: audio_file is required unless --detect is specified.", file=sys.stderr)
        return 1

    audio_path = Path(args.audio_file).expanduser().resolve()
    provider = str(getattr(args, "provider", "auto") or "auto").strip().lower()
    raw_cli_choice = getattr(args, "cli", None)
    raw_priority = getattr(args, "priority", None)

    settings_path = mgr.paths.root / "studio_settings.json"
    saved: dict[str, Any] = {}
    if settings_path.is_file():
        try:
            loaded = json.loads(settings_path.read_text(encoding="utf-8"))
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
    call_kwargs: dict[str, Any] = {}
    try:
        sig_params = inspect.signature(analyze_fn).parameters
        accepts_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in sig_params.values())
        if accepts_var_kw or "pipeline_config" in sig_params:
            call_kwargs["pipeline_config"] = pipeline_config
        if accepts_var_kw or "models_dir" in sig_params:
            call_kwargs["models_dir"] = mgr.paths.models_dir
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
                source=args.source,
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
        stem_names = (
            ["drums", "bass", "other", "vocals"]
            if model == "htdemucs"
            else ["drums", "bass", "other", "vocals", "guitar", "piano"]
        )

    out_dir = (
        Path(args.output).expanduser().resolve()
        if args.output
        else (mgr.paths.outputs_dir / "stems" / _slugify(args.session_id, max_len=36)).resolve()
    )
    try:
        out_dir.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise AceMusicError(f"Failed to create stems output directory {out_dir}: {exc}") from exc

    fmt = args.format or "wav"
    saved: list[dict[str, str]] = []
    resolved_out_dir = out_dir.resolve()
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
    p_gen.add_argument("--hissyfilter", type=float, default=None, help="Post-decode hiss reduction strength (0.0-1.0)")
    p_gen.add_argument("-f", "--format", choices=("mp3", "flac", "wav", "ogg"), default=None, help="Output audio format")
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
    p_bat.add_argument("--format", choices=("mp3", "flac", "wav", "ogg"), default=None, help="Override audio format")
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

    # musician (36 presets, structured compiler, AI-skill friendly JSON interface, QA suite)
    p_mus = sub.add_parser("musician", help="Guided Musician Mode: 36 editable presets, bilingual compiler, generation & QA")
    mus_sub = p_mus.add_subparsers(dest="musician_action", required=True)

    p_mp = mus_sub.add_parser("presets", help="List all 36 Musician Mode presets")
    p_mp.add_argument("--category", default=None, help="Filter by category key")
    p_mp.add_argument("--json", action="store_true")

    p_ms = mus_sub.add_parser("show", help="Show full editable recipe and compiled en/zh prompts for a preset")
    p_ms.add_argument("preset_id", help="Preset ID (e.g. 01-8bit-virtuoso)")
    p_ms.add_argument("--lang", choices=("en", "zh-CN"), default="en")
    p_ms.add_argument("--json", action="store_true")

    def _add_recipe_flags(sp: argparse.ArgumentParser) -> None:
        sp.add_argument("--preset", default="01-8bit-virtuoso", help="Base Musician preset ID")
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
        sp.add_argument("--penalty", type=float, default=None, help="Loop-vs-variety repetition penalty (1.00-1.60, default 1.2)")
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
        sp.add_argument("--abc", action="store_true", help="Also generate ABC musical score")
        sp.add_argument(
            "--skeleton",
            action="store_true",
            help="Auto-generate a mode-aware multi-section ABC motif skeleton and lock it as --score",
        )

    p_msk = mus_sub.add_parser("skeleton", help="Generate a mode-aware multi-section ABC motif skeleton for a preset")
    _add_recipe_flags(p_msk)
    p_msk.add_argument("-o", "--output", default=None, help="Optional .abc file path to write the skeleton")
    p_msk.add_argument("--json", action="store_true")

    p_mc = mus_sub.add_parser("compile", help="Compile a preset + structured overrides into bilingual prompt & options")
    _add_recipe_flags(p_mc)
    p_mc.add_argument("--json", action="store_true")

    p_mg = mus_sub.add_parser("gen", help="Compile and generate audio from a Musician Mode preset + overrides")
    _add_recipe_flags(p_mg)
    p_mg.add_argument("--lyrics", default="", help="Override lyrics text")
    p_mg.add_argument("--takes", type=int, choices=(1, 2, 4), default=1, help="Number of candidate takes to generate (1, 2, or 4)")
    p_mg.add_argument("--take-strategy", choices=("twin-seeds", "safe-vs-creative"), default="twin-seeds", help="Multi-take strategy")
    p_mg.add_argument("--sampler", choices=("midpoint", "euler", "euler16", "euler50", "ab3"), default=None)
    p_mg.add_argument("--steps", type=int, default=None)
    p_mg.add_argument("--hissyfilter", type=float, default=None, help="Post-decode hiss reduction strength (0.0-1.0)")
    p_mg.add_argument("-f", "--format", choices=("mp3", "flac", "wav", "ogg"), default=None)
    p_mg.add_argument("-o", "--output", default=None)
    p_mg.add_argument("--no-autostart", action="store_true")
    p_mg.add_argument("--quiet", action="store_true")
    p_mg.add_argument("--json", action="store_true")

    p_mq = mus_sub.add_parser("qa", help="Generate samples & run 100-point QA + control ablations")
    p_mq.add_argument("--out-dir", default=None, help="Output directory (default: outputs/musician_samples)")
    p_mq.add_argument("--presets", default="all", help="Comma-separated preset IDs or 'all'")
    p_mq.add_argument("--skip-existing", action="store_true", help="Reuse existing generated MP3 + meta")
    p_mq.add_argument("--no-ablations", action="store_true", help="Skip 5 control-ablation pairs")
    p_mq.add_argument("--report", default=None, help="Markdown report path (default: docs/QA_REPORT.md)")
    p_mq.add_argument("--html", default=None, help="Interactive QA review HTML path (default: review/musician_qa.html)")
    p_mq.add_argument("--json", action="store_true")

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
    p_st.add_argument("--source", choices=("huggingface", "modelscope", "auto"), default="huggingface", help="Download source for --install")
    p_st.add_argument("-o", "--output", default=None, help="Output directory for downloaded stem files")
    p_st.add_argument("-f", "--format", choices=("wav", "flac", "mp3", "ogg"), default="wav", help="Output audio format for stems")
    p_st.add_argument("--no-autostart", action="store_true", help="Fail instead of auto-starting the service")
    p_st.add_argument("--quiet", action="store_true", help="Suppress progress logs on stderr")
    p_st.add_argument("--json", action="store_true", help="Print result as JSON")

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

    parser = build_parser()
    args = parser.parse_args(argv)
    try:
        paths = ProjectPaths.discover()
    except HomeMoveError as exc:
        print(f"Error: {exc}", file=sys.stderr)
        return 1
    mgr = AceMusicManager(paths=paths, host=args.host, port=args.port)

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
        if args.command == "export-mp4":
            return _cmd_export_mp4(mgr, args)
        parser.print_help()
        return 2
    except AceMusicError as exc:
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
            for sig, prev in prev_handlers:
                try:
                    signal.signal(sig, prev)
                except Exception:
                    pass


if __name__ == "__main__":
    raise SystemExit(main())
