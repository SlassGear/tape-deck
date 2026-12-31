"""Unit tests for Tape Deck backend, catalog, worker, and CLI."""

from __future__ import annotations

import http.server
import json
import os
import socketserver
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tape_deck.catalog import TemplateLibrary, parse_library_index, sha256_file
from tape_deck.client import AceMusicError
from tape_deck.constants import APP_VERSION, LIBRARY_SCHEMA, LIBRARY_SCHEMA_VERSION
from tape_deck.musician import (
    ENSEMBLE_KITS,
    MUSICIAN_CATEGORIES,
    MUSICIAN_PRESETS,
    PRESET_BY_ID,
    apply_recipe_overrides,
    compile_modular_composition,
    compile_musician_recipe,
    get_musician_catalog,
    preset_to_modular,
    validate_recipe_integrity,
)
from tape_deck.qa import audit_music_options_catalog, evaluate_track
from tape_deck.worker import StudioWorker, _generate_fixture_wav


class CatalogTests(unittest.TestCase):
    def test_bundled_showcase_catalog_valid_and_complete(self) -> None:
        showcase_dir = ROOT / "examples" / "showcase"
        cat_file = showcase_dir / "catalog.json"
        self.assertTrue(cat_file.is_file())
        data = json.loads(cat_file.read_text(encoding="utf-8"))
        entries = parse_library_index(data)
        showcases = [e for e in entries if e["kind"] == "showcase"]
        templates = [e for e in entries if e["kind"] == "template"]
        self.assertGreaterEqual(len(showcases), 24)
        self.assertGreaterEqual(len(templates), 6)
        for item in showcases:
            audio = item["audio"]
            audio_file = showcase_dir / "audio" / audio["filename"]
            if not audio_file.is_file() and str(audio["filename"]).startswith("presets/"):
                # Scheme A online-hosted preset audio (fetched on demand from slassgear.com)
                self.assertEqual(len(audio["sha256"]), 64)
                self.assertGreater(audio["size"], 0)
                self.assertEqual(audio["path"], f"/assets/music/{audio['sha256']}.{audio['format']}")
                continue
            self.assertTrue(audio_file.is_file(), f"Missing bundled audio: {audio_file}")
            self.assertEqual(audio_file.stat().st_size, audio["size"])
            self.assertEqual(sha256_file(audio_file), audio["sha256"])

    def test_online_library_refresh_and_sha256_audio_fetch(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ace-lib-test-") as tmp:
            tmp_path = Path(tmp)
            serve_dir = tmp_path / "site"
            (serve_dir / "music" / "library").mkdir(parents=True)
            (serve_dir / "assets" / "music").mkdir(parents=True)

            sample_bytes = b"ID3fake-mp3-data-for-online-library-verification" * 8
            digest = sha256_file_bytes = __import__("hashlib").sha256(sample_bytes).hexdigest()
            (serve_dir / "assets" / "music" / f"{digest}.mp3").write_bytes(sample_bytes)

            online_index = {
                "schema": LIBRARY_SCHEMA,
                "version": LIBRARY_SCHEMA_VERSION,
                "entries": [
                    {
                        "id": "online-test-track",
                        "revision": 2,
                        "kind": "showcase",
                        "genre_index": 1,
                        "genre_key": "lofi-chill",
                        "genre": {"zh-CN": "Lofi 测试", "en": "Lo-fi Test"},
                        "title": {"zh-CN": "在线同步测试曲", "en": "Online Sync Test Track"},
                        "summary": {"zh-CN": "来自 slassgear 在线库", "en": "From slassgear online library"},
                        "prompt": "Warm lo-fi beats for online sync test, instrumental.",
                        "duration": 30,
                        "bpm": 80,
                        "keyscale": "C major",
                        "audio": {
                            "sha256": digest,
                            "size": len(sample_bytes),
                            "format": "mp3",
                            "path": f"/assets/music/{digest}.mp3",
                            "filename": "online_test.mp3",
                        },
                    },
                    {
                        "id": "01-8bit-bgm-generic",
                        "revision": 1,
                        "kind": "showcase",
                        "genre_index": 1,
                        "genre_key": "8bit-bgm",
                        "genre": {"zh-CN": "8-bit 游戏 BGM", "en": "8-Bit Game BGM"},
                        "title": {"zh-CN": "旧版 30s 在线样例", "en": "Stale 30s Online Track"},
                        "summary": {"zh-CN": "旧版不应覆盖内置新版", "en": "Stale rev 1 must not override bundled rev 2"},
                        "prompt": "Stale 30s chiptune.",
                        "duration": 30,
                        "bpm": 140,
                        "keyscale": "C major",
                        "audio": {
                            "sha256": digest,
                            "size": len(sample_bytes),
                            "format": "mp3",
                            "path": f"/assets/music/{digest}.mp3",
                            "filename": "stale_30s.mp3",
                        },
                    },
                ],
            }
            (serve_dir / "music" / "library" / "index.json").write_text(
                json.dumps(online_index), encoding="utf-8"
            )

            handler = lambda *a, **kw: http.server.SimpleHTTPRequestHandler(*a, directory=str(serve_dir), **kw)
            with socketserver.TCPServer(("127.0.0.1", 0), handler) as httpd:
                port = httpd.server_address[1]
                t = threading.Thread(target=httpd.serve_forever, daemon=True)
                t.start()
                try:
                    lib = TemplateLibrary(
                        home_dir=tmp_path / "home",
                        bundled_dir=ROOT / "examples" / "showcase",
                        origin=f"http://127.0.0.1:{port}",
                        enabled=True,
                    )
                    snap = lib.refresh(force=True)
                    self.assertEqual(snap["status"], "ready")
                    self.assertEqual(snap["online_count"], 2)
                    online_item = next(e for e in snap["entries"] if e["id"] == "online-test-track")
                    self.assertEqual(online_item["source"], "online")
                    self.assertFalse(online_item["audio_ready"])
                    fetched = lib.ensure_audio("online-test-track")
                    self.assertTrue(fetched.is_file())
                    self.assertEqual(fetched.read_bytes(), sample_bytes)
                    # Stale online rev 1 must NEVER override bundled rev 2 in snapshot() or ensure_audio()
                    bundled_item = next(e for e in snap["entries"] if e["id"] == "01-8bit-bgm-generic")
                    self.assertEqual(bundled_item["revision"], 2)
                    self.assertEqual(bundled_item["duration"], 60)
                    bundled_audio = lib.ensure_audio("01-8bit-bgm-generic")
                    self.assertEqual(bundled_audio.name, "01_8bit-bgm_generic.mp3")
                    self.assertNotEqual(bundled_audio.read_bytes(), sample_bytes)
                finally:
                    httpd.shutdown()


class WorkerAndCliTests(unittest.TestCase):
    def test_fixture_worker_generate_favorite_rename_export_delete(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ace-worker-test-") as tmp:
            tmp_path = Path(tmp)
            worker = StudioWorker(
                home_dir=tmp_path / "home",
                bundled_showcase_dir=ROOT / "examples" / "showcase",
                fixture_mode=True,
            )
            st = worker.handle("state", {})
            self.assertEqual(st["app_version"], APP_VERSION)
            self.assertTrue(st["setup"]["ready_to_generate"])
            self.assertGreaterEqual(len(st["library"]["entries"]), 22)

            worker.handle(
                "track.generate",
                {
                    "title": "Unit Test 8-bit",
                    "prompt": "Upbeat 8-bit chiptune melody, instrumental",
                    "duration": 30,
                    "bpm": 128,
                    "keyscale": "C major",
                    "abc": True,
                    "take_count": 1,
                },
            )
            deadline = time.time() + 10.0
            while time.time() < deadline:
                st = worker.handle("state", {})
                if st["tracks"]:
                    break
                time.sleep(0.1)
            self.assertEqual(len(st["tracks"]), 1)
            tr = st["tracks"][0]
            self.assertTrue(Path(tr["audio_path"]).is_file())
            self.assertIn("X:1", tr["score_abc"])

            # Favorite & rename
            st = worker.handle("track.favorite", {"id": tr["id"]})
            self.assertTrue(st["tracks"][0]["favorite"])
            st = worker.handle("track.rename", {"id": tr["id"], "title": "Renamed Track"})
            self.assertEqual(st["tracks"][0]["title"], "Renamed Track")

            # Export
            dest = tmp_path / "exported.wav"
            exp = worker.handle("track.export", {"source_path": tr["audio_path"], "dest_path": str(dest)})
            self.assertTrue(Path(exp["exported_path"]).is_file())

            # Delete
            st = worker.handle("track.delete", {"id": tr["id"]})
            self.assertEqual(len(st["tracks"]), 0)

    def test_track_recipe_is_saved_read_on_demand_and_inherited_by_retake(self) -> None:
        def wait_tracks(worker: StudioWorker, count: int) -> dict:
            deadline = time.time() + 10.0
            while time.time() < deadline:
                st = worker.handle("state", {})
                if len(st["tracks"]) >= count and not st["busy"]:
                    return st
                time.sleep(0.05)
            self.fail(f"Timed out waiting for {count} tracks")

        composition = {"freePrompt": "rain", "globalBlocks": [{"kind": "mode", "value": "dorian"}], "stages": []}
        reference = {"filename": "ref.mp3", "bpm": 90}
        with tempfile.TemporaryDirectory(prefix="ace-recipe-test-") as tmp:
            home = Path(tmp) / "home"
            worker = StudioWorker(home_dir=home, fixture_mode=True)
            worker.handle(
                "track.generate",
                {
                    "title": "Rain",
                    "prompt": "rain",
                    "duration": 30,
                    "take_count": 1,
                    "recipe": {"composition": composition, "reference": reference, "other": "dropped"},
                },
            )
            st = wait_tracks(worker, 1)
            track_id = st["tracks"][0]["id"]
            self.assertTrue(st["tracks"][0]["has_recipe"])
            self.assertNotIn("dorian", json.dumps([st["tracks"], st["jobs"]]))
            expected = {"version": 1, "composition": composition, "reference": reference}
            self.assertEqual(worker.handle("track.recipe", {"id": track_id})["recipe"], expected)

            worker.handle("track.retake", {"track_id": track_id, "at_seconds": 2.0, "take_count": 1})
            st = wait_tracks(worker, 2)
            self.assertEqual(st["tracks"][0]["parent_track_id"], track_id)
            self.assertNotIn("dorian", json.dumps([st["tracks"], st["jobs"]]))
            retake_id = st["tracks"][0]["id"]
            worker.shutdown()

            # Survives a restart; a track saved by an older version has none.
            worker = StudioWorker(home_dir=home, fixture_mode=True)
            self.assertEqual(worker.handle("track.recipe", {"id": retake_id})["recipe"], expected)
            worker.tracks.append({"id": "old", "title": "Old", "audio_path": ""})
            self.assertFalse(worker.handle("state", {})["tracks"][-1]["has_recipe"])
            self.assertIsNone(worker.handle("track.recipe", {"id": "old"})["recipe"])
            with self.assertRaises(AceMusicError):
                worker.handle("track.recipe", {"id": "missing"})
            for bad in ("text", {}, {"composition": []}, {"composition": {"x": "a" * 600_000}}):
                with self.assertRaises(AceMusicError):
                    worker.handle("track.generate", {"prompt": "rain", "recipe": bad})
            self.assertFalse(worker.handle("state", {})["busy"])
            worker.shutdown()

    def test_cli_version_and_doctor(self) -> None:
        env = os.environ.copy()
        env["PYTHONPATH"] = str(ROOT / "src")
        with tempfile.TemporaryDirectory(prefix="ace-cli-test-") as tmp:
            env["TAPE_DECK_HOME"] = tmp
            ver = subprocess.check_output(
                [sys.executable, "-m", "tape_deck.cli", "--version"],
                env=env,
                text=True,
            )
            self.assertIn(APP_VERSION, ver)
            doc_raw = subprocess.check_output(
                [sys.executable, "-m", "tape_deck.cli", "doctor", "--json"],
                env=env,
                text=True,
            )
            doc = json.loads(doc_raw)
            self.assertEqual(doc["home_dir"], str(Path(tmp).resolve()))


class MusicianModeTests(unittest.TestCase):
    def test_36_presets_structure_and_bilingual_compilation(self) -> None:
        self.assertEqual(len(MUSICIAN_CATEGORIES), 8)
        cat_keys = [c["key"] for c in MUSICIAN_CATEGORIES]
        self.assertEqual(cat_keys[:4], ["world-electronic-ambient", "pop-rock-vocal", "orchestral-cinema", "game-retro"])
        self.assertEqual(cat_keys[-1], "game-bgm")
        self.assertEqual(len(MUSICIAN_PRESETS), 67)
        self.assertEqual(len(PRESET_BY_ID), 67)

        counts: dict[str, int] = {}
        for p in MUSICIAN_PRESETS:
            counts[p["category"]] = counts.get(p["category"], 0) + 1
            self.assertTrue(p.get("mood_tags"), f"Preset {p['id']} missing mood_tags")
            c_en = compile_musician_recipe(p, prompt_lang="en")
            c_zh = compile_musician_recipe(p, prompt_lang="zh-CN")
            self.assertTrue(len(c_en["prompt_en"]) > 40, p["id"])
            self.assertTrue(len(c_zh["prompt_zh"]) > 30, p["id"])
            self.assertEqual(c_en["engine_options"]["bpm"], p["bpm"])
            self.assertEqual(c_en["engine_options"]["keyscale"], p["keyscale"] or None)
            self.assertTrue(c_en["compiled_lyrics"].startswith("["), p["id"])
        for cat in MUSICIAN_CATEGORIES:
            self.assertGreaterEqual(counts.get(cat["key"], 0), 5, cat["key"])

    def test_v82_100_percent_audition_and_mood_colors(self) -> None:
        import hashlib
        from tape_deck.musician import MOOD_COLOR_IDS, PRESET_AUDIO_MANIFEST, get_musician_catalog

        cat = get_musician_catalog()
        self.assertEqual(len(cat["mood_colors"]), 8)
        self.assertEqual({m["id"] for m in cat["mood_colors"]}, MOOD_COLOR_IDS)
        self.assertEqual(len(cat["categories"]), 8)
        self.assertEqual(
            [c["key"] for c in cat["categories"][:4]],
            ["world-electronic-ambient", "pop-rock-vocal", "orchestral-cinema", "game-retro"],
        )
        self.assertEqual(len(PRESET_AUDIO_MANIFEST), 93)
        for p in cat["presets"]:
            sa = p.get("sample_audio")
            self.assertIsInstance(sa, dict, f"Preset {p['id']} missing sample_audio manifest")
            self.assertEqual(len(sa["sha256"]), 64, p["id"])
            self.assertGreater(sa["size"], 1024, p["id"])
            self.assertEqual(sa["path"], f"/assets/music/{sa['sha256']}.{sa['format']}", p["id"])
            self.assertTrue(p.get("mood_tags"), p["id"])
            for mt in p["mood_tags"]:
                self.assertIn(mt, MOOD_COLOR_IDS, p["id"])

        showcase_dir = Path(__file__).resolve().parents[1] / "examples" / "showcase"
        with tempfile.TemporaryDirectory() as tmp:
            lib = TemplateLibrary(Path(tmp), bundled_dir=showcase_dir, enabled=False)
            snap = lib.snapshot()
            self.assertEqual(len(snap["entries"]), 52)
            valid_cats = {c["key"] for c in MUSICIAN_CATEGORIES}
            for e in snap["entries"]:
                self.assertIsInstance(e.get("audio"), dict, f"Showcase {e['id']} missing audio metadata")
                self.assertIn(e.get("category_key"), valid_cats, e["id"])
                self.assertTrue(e.get("mood_tags"), e["id"])
                for mt in e["mood_tags"]:
                    self.assertIn(mt, MOOD_COLOR_IDS, e["id"])

            # Verify online-first on-demand download & SHA-256 local cache for presets (Rift Frame pattern)
            online_home = Path(tmp).resolve() / "online_home"  # Windows may name the temporary folder in its short form.
            sample_bytes = b"ID3-TEST-MP3-PAYLOAD-" * 128
            sample_sha = hashlib.sha256(sample_bytes).hexdigest()
            sample_rec = {
                "sha256": sample_sha,
                "size": len(sample_bytes),
                "format": "mp3",
                "path": f"/assets/music/{sample_sha}.mp3",
                "filename": "test-preset.mp3",
            }
            class _Handler(http.server.BaseHTTPRequestHandler):
                def do_GET(self_h) -> None:
                    if self_h.path == sample_rec["path"]:
                        self_h.send_response(200)
                        self_h.send_header("Content-Type", "audio/mpeg")
                        self_h.send_header("Content-Length", str(len(sample_bytes)))
                        self_h.end_headers()
                        self_h.wfile.write(sample_bytes)
                    else:
                        self_h.send_response(404)
                        self_h.end_headers()
                def log_message(self_h, *args: Any) -> None:
                    pass

            srv = http.server.ThreadingHTTPServer(("127.0.0.1", 0), _Handler)
            th = threading.Thread(target=srv.serve_forever, daemon=True)
            th.start()
            try:
                origin = f"http://127.0.0.1:{srv.server_address[1]}"
                online_lib = TemplateLibrary(online_home, bundled_dir=None, origin=origin, enabled=True)
                self.assertIsNone(online_lib.resolve_audio_record(sample_rec))
                cached_path = online_lib.ensure_audio_record(sample_rec)
                self.assertTrue(cached_path.is_file())
                self.assertEqual(cached_path.read_bytes(), sample_bytes)
                self.assertEqual(online_lib.resolve_audio_record(sample_rec), cached_path)
            finally:
                srv.shutdown()
                srv.server_close()

    def test_overrides_lock_plan_and_cli_musician(self) -> None:
        base = PRESET_BY_ID["01-8bit-virtuoso"]
        edited = apply_recipe_overrides(
            base,
            {
                "bpm": 144,
                "keyscale": "D minor",
                "lock_plan_caption": True,
                "instruments": {"lead": ["bamboo dizi flute"]},
                "mixing_post": ["cavernous cathedral hall reverb"],
            },
        )
        compiled = compile_musician_recipe(edited, prompt_lang="zh-CN")
        self.assertEqual(compiled["engine_options"]["bpm"], 144)
        self.assertEqual(compiled["engine_options"]["keyscale"], "D minor")
        self.assertTrue(compiled["engine_options"]["plan_caption_prompt"])
        self.assertIn("竹笛", compiled["prompt_zh"])
        self.assertIn("宏大教堂长混响", compiled["prompt_zh"])

        env = os.environ.copy()
        env["PYTHONPATH"] = str(ROOT / "src")
        env["PYTHONUTF8"] = "1"
        out_raw = subprocess.check_output(
            [
                sys.executable, "-m", "tape_deck.cli",
                "musician", "compile", "--preset", "07-lofi-study-classic",
                "--lang", "zh-CN", "--bpm", "72", "--json",
            ],
            env=env,
            text=True,
            encoding="utf-8",
        )
        parsed = json.loads(out_raw)
        self.assertEqual(parsed["compiled"]["engine_options"]["bpm"], 72)
        self.assertIn("Lofi", parsed["compiled"]["prompt_zh"])

    def test_worker_musician_rpc_and_qa_evaluator(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ace-musician-test-") as tmp:
            tmp_path = Path(tmp)
            worker = StudioWorker(
                home_dir=tmp_path / "home",
                bundled_showcase_dir=ROOT / "examples" / "showcase",
                fixture_mode=True,
            )
            st = worker.handle("state", {})
            self.assertEqual(st["musician"]["count"], 67)
            self.assertEqual(len(st["musician"]["blueprints"]), 9)
            self.assertEqual(len(st["musician"]["families"]), 7)
            self.assertEqual(len(st["musician"]["starter_combos"]), 7)
            res = worker.handle(
                "musician.compile",
                {"recipe": PRESET_BY_ID["13-orchestra-epic-symphony"], "prompt_lang": "en"},
            )
            self.assertIn("symphony orchestra", res["prompt_en"].lower())

            wav_path = tmp_path / "sample.wav"
            _generate_fixture_wav(wav_path, duration=6.0, bpm=132)
            recipe = apply_recipe_overrides(PRESET_BY_ID["01-8bit-virtuoso"], {"duration": 6})
            ev = evaluate_track(
                recipe,
                wav_path,
                {
                    "plan": {
                        "bpm": 132,
                        "keyscale": "C major",
                        "timesignature": 4,
                        "duration": 6,
                        "language": "zxx",
                        "caption": compile_musician_recipe(recipe)["prompt_en"],
                    },
                    "duration_seconds": 6.0,
                },
            )
            self.assertGreaterEqual(ev["total_score"], 90.0)

    def test_tier1_catalog_option_audit_and_conflict_guard(self) -> None:
        audit = audit_music_options_catalog()
        self.assertTrue(audit["passed"], f"Catalog audit failed: {audit['errors']} | {audit['warnings']}")
        self.assertEqual(audit["ensemble_count"], 10)
        self.assertEqual(audit["preset_count"], 67)
        self.assertEqual(audit["variant_count"], 14)
        self.assertEqual(audit["total_recipe_count"], 81)
        self.assertGreaterEqual(audit["instrument_option_count"], 100)
        self.assertGreaterEqual(audit["score"], 95.0)

        # Verify real conflict detection works (dry 8-bit + cathedral reverb + drumless + rock drums)
        bad_recipe = apply_recipe_overrides(
            PRESET_BY_ID["01-8bit-virtuoso"],
            {
                "instruments": {"rhythm": ["no drums, drumless free-flowing ambience", "driving energetic rock drums"]},
                "mixing_post": ["authentic dry console chip acoustics", "cavernous cathedral hall reverb"],
            },
        )
        warns = validate_recipe_integrity(bad_recipe)
        codes = {w["code"] for w in warns}
        self.assertIn("rhythm_conflict", codes)
        self.assertIn("reverb_conflict", codes)

    def test_v65_world_folk_presets_and_nonstandard_scales(self) -> None:
        from tape_deck.catalog_world_folk import MODE_SCALE_INTERVALS, NONSTANDARD_MODE_FLAVORS
        from tape_deck.qa import _scale_chroma_energy

        # 1. All 9 non-standard modes are registered and have exact semitone formulas
        self.assertEqual(len(NONSTANDARD_MODE_FLAVORS), 9)
        for mf in NONSTANDARD_MODE_FLAVORS:
            self.assertIn(mf["id"], MODE_SCALE_INTERVALS)
            self.assertEqual(list(MODE_SCALE_INTERVALS[mf["id"]]), mf["intervals"])

        # 2. Exact chromagram scoring distinguishes D Hirajoshi {D,E,F,A,Bb} vs C Ryukyu {C,E,F,G,B}
        # Pitch classes: C=0, D=2, E=4, F=5, G=7, A=9, Bb=10, B=11
        hirajoshi_chroma = [0.0] * 12
        for pc in (2, 4, 5, 9, 10):
            hirajoshi_chroma[pc] = 0.2
        self.assertAlmostEqual(_scale_chroma_energy(hirajoshi_chroma, "D minor", "japanese-hirajoshi"), 1.0, places=3)
        self.assertLess(_scale_chroma_energy(hirajoshi_chroma, "C major", "japanese-ryukyu"), 0.5)

        ryukyu_chroma = [0.0] * 12
        for pc in (0, 4, 5, 7, 11):
            ryukyu_chroma[pc] = 0.2
        self.assertAlmostEqual(_scale_chroma_energy(ryukyu_chroma, "C major", "japanese-ryukyu"), 1.0, places=3)
        self.assertLess(_scale_chroma_energy(ryukyu_chroma, "D minor", "japanese-hirajoshi"), 0.5)

        # 3. All 9 new presets (46-54) compile cleanly with zero integrity errors or mode-key mismatches
        expected_ids = [
            "46-guofeng-wuxia-jianghu",
            "47-guofeng-jiangnan-sizhu",
            "48-japanese-koto-hirajoshi",
            "49-japanese-matsuri-shamisen",
            "50-okinawa-ryukyu-sanshin",
            "51-nordic-viking-ritual",
            "52-nordic-fjord-ballad",
            "53-celtic-highland-reel",
            "54-silk-road-hijaz-caravan",
        ]
        for pid in expected_ids:
            rec = PRESET_BY_ID[pid]
            warns = validate_recipe_integrity(rec)
            self.assertEqual([w for w in warns if w["severity"] == "error"], [], pid)
            self.assertFalse(any(w["code"] == "mode_key_mismatch" for w in warns), f"{pid}: {warns}")
            comp_en = compile_musician_recipe(rec, prompt_lang="en")
            comp_zh = compile_musician_recipe(rec, prompt_lang="zh-CN")
            self.assertGreater(len(comp_en["prompt_en"]), 80, pid)
            self.assertGreater(len(comp_zh["prompt_zh"]), 50, pid)
            if pid == "51-nordic-viking-ritual":
                self.assertIn("tagelharpa", comp_en["prompt_en"].lower())
                self.assertIn("open-fifth", comp_en["prompt_en"].lower())
            if pid == "48-japanese-koto-hirajoshi":
                self.assertIn("hiraj", comp_en["prompt_en"].lower())
            if pid == "50-okinawa-ryukyu-sanshin":
                self.assertIn("ryukyu", comp_en["prompt_en"].lower())

        # 4. Anchor mismatch guard warns when combining major key with minor non-standard scale
        bad_anchor = apply_recipe_overrides(
            PRESET_BY_ID["48-japanese-koto-hirajoshi"],
            {"keyscale": "D major", "mode_flavor": "japanese-hirajoshi"},
        )
        self.assertTrue(any(w["code"] == "mode_key_mismatch" for w in validate_recipe_integrity(bad_anchor)))

    def test_v2_custom_direction_macros_and_dual_take_suno_mode(self) -> None:
        base = PRESET_BY_ID["01-8bit-virtuoso"]
        edited = apply_recipe_overrides(
            base,
            {
                "macro": "dark-boss",
                "user_direction": "snowy midnight castle farewell with lonely music-box solo",
                "music_temperature": 1.15,
                "loop_penalty": 1.05,
                "cfg_scale": 2.5,
            },
        )
        self.assertEqual(edited["bpm"], base["bpm"] + 16)
        self.assertIn("minor", edited["keyscale"].lower())
        self.assertEqual(edited["mode_flavor"], "phrygian")
        compiled = compile_musician_recipe(edited, prompt_lang="zh-CN")
        self.assertIn("snowy midnight castle farewell", compiled["prompt_en"])
        self.assertIn("定制主题与要求：snowy midnight castle farewell", compiled["prompt_zh"])
        self.assertEqual(compiled["engine_options"]["sampling"]["music"]["temperature"], 1.15)
        self.assertEqual(compiled["engine_options"]["sampling"]["music"]["penalty"], 1.05)
        self.assertEqual(compiled["engine_options"]["cfg_scale"], 2.5)

        # Suno-style default x2 generation in StudioWorker (safe-vs-creative)
        with tempfile.TemporaryDirectory(prefix="ace-dualtake-test-") as tmp:
            tmp_path = Path(tmp)
            worker = StudioWorker(
                home_dir=tmp_path / "home",
                bundled_showcase_dir=ROOT / "examples" / "showcase",
                fixture_mode=True,
            )
            worker.handle(
                "track.generate",
                {
                    "title": "Snowy Castle 8-bit",
                    "prompt": compiled["prompt_en"],
                    "user_direction": "snowy midnight castle farewell",
                    "take_strategy": "safe-vs-creative",
                    "seed": 7777,
                    "duration": 30,
                },
            )
            deadline = time.time() + 10.0
            while time.time() < deadline:
                st = worker.handle("state", {})
                if len(st["tracks"]) >= 2:
                    break
                time.sleep(0.1)
            self.assertEqual(len(st["tracks"]), 2)
            t_a, t_b = st["tracks"][0], st["tracks"][1]
            self.assertEqual(t_a["batch_id"], t_b["batch_id"])
            self.assertEqual(t_a["take_label"], "Take A")
            self.assertEqual(t_b["take_label"], "Take B")
            self.assertEqual(t_a["take_variant"], "safe")
            self.assertEqual(t_b["take_variant"], "creative")
            self.assertNotEqual(t_a["seed"], t_b["seed"])
            self.assertTrue(Path(t_a["audio_path"]).is_file())
            self.assertTrue(Path(t_b["audio_path"]).is_file())

    def test_v3_modular_compiler_bypass_stages_and_custom_presets(self) -> None:
        # 1. All 36 presets losslessly expand to modular composition & compile identically in metadata
        for p in MUSICIAN_PRESETS:
            mod = preset_to_modular(p)
            c_old = compile_musician_recipe(p, prompt_lang="en")
            c_mod = compile_modular_composition(mod, prompt_lang="en")
            po_old = c_old["engine_options"]
            po_mod = c_mod["engine_options"]
            self.assertEqual(po_mod.get("bpm"), po_old.get("bpm"))
            self.assertEqual(po_mod.get("keyscale"), po_old.get("keyscale"))
            self.assertEqual(po_mod.get("duration"), po_old.get("duration"))
            self.assertGreaterEqual(len(c_mod["prompt_en"]), 50)
            self.assertGreaterEqual(len(c_mod["prompt_zh"]), 35)

        # 2. Multi-stage cross-genre mashup + single-block Bypass
        comp = {
            "name": "Piano to 8-bit to Orchestra",
            "freePrompt": "heroic winter sunrise journey",
            "instrumental": True,
            "language": "",
            "bpm": 128,
            "keyscale": "D minor",
            "timesignature": 4,
            "duration": 36,
            "globalBlocks": [
                {
                    "uid": "gb-ens-1",
                    "kind": "ensemble",
                    "enabled": True,
                    "labelEn": "NES 8-Bit Chip Rack",
                    "labelZh": "红白机 8-Bit 芯片机架",
                    "value": "nes-chip",
                },
                {
                    "uid": "gb-ens-2",
                    "kind": "ensemble",
                    "enabled": True,
                    "labelEn": "Symphony Orchestra",
                    "labelZh": "交响管弦乐团",
                    "value": "symphony-orchestra",
                },
                {
                    "uid": "gb-fx-bypass",
                    "kind": "mixing",
                    "enabled": False,
                    "labelEn": "lo-fi cassette hiss",
                    "labelZh": "Lo-Fi 磁带嘶声",
                    "value": "lo-fi cassette hiss and dusty vinyl crackle",
                },
                {
                    "uid": "gb-mood-1",
                    "kind": "emotion",
                    "enabled": True,
                    "labelEn": "triumphant heroic awe",
                    "labelZh": "史诗凯旋",
                    "value": "triumphant heroic awe",
                },
            ],
            "stages": [
                {
                    "id": "st-intro",
                    "tag": "Intro",
                    "enabled": True,
                    "customCue": "solo warm opening",
                    "lyrics": "",
                    "blocks": [
                        {
                            "uid": "sb-piano",
                            "kind": "instrument",
                            "role": "lead",
                            "enabled": True,
                            "labelEn": "warm felt upright piano",
                            "labelZh": "柔音毛毡立式钢琴",
                            "value": "warm felt upright piano",
                        },
                    ],
                },
                {
                    "id": "st-chorus",
                    "tag": "Chorus",
                    "enabled": True,
                    "customCue": "full cinematic lift",
                    "lyrics": "",
                    "blocks": [
                        {
                            "uid": "sb-brass",
                            "kind": "instrument",
                            "role": "lead",
                            "enabled": True,
                            "labelEn": "heroic French horn fanfare",
                            "labelZh": "英雄式圆号号角",
                            "value": "heroic French horn fanfare",
                        },
                        {
                            "uid": "sb-bypass-stage",
                            "kind": "instrument",
                            "role": "lead",
                            "enabled": False,
                            "labelEn": "muted brass",
                            "labelZh": "弱音铜管",
                            "value": "muted jazz trumpet",
                        },
                    ],
                },
            ],
            "seed": "2026",
            "takeCount": 2,
            "takeStrategy": "twin-seeds",
            "musicTemperature": 0.9,
            "loopPenalty": 1.0,
            "cfgScale": 2.0,
            "abc": False,
        }
        res = compile_modular_composition(comp, prompt_lang="en")
        self.assertIn("heroic winter sunrise journey", res["prompt_en"])
        self.assertIn("triumphant heroic awe", res["prompt_en"])
        # Bypassed global & stage blocks must NOT leak into compiled output
        self.assertNotIn("cassette hiss", res["prompt_en"])
        self.assertNotIn("muted jazz trumpet", res["compiled_lyrics"])
        # Active stage blocks must appear inside their respective [Stage - ...] headers
        self.assertIn("[Intro -", res["compiled_lyrics"])
        self.assertIn("warm felt upright piano", res["compiled_lyrics"])
        self.assertIn("[Chorus -", res["compiled_lyrics"])
        self.assertIn("heroic French horn fanfare", res["compiled_lyrics"])

        # 3. Worker RPC: compileModular + savePreset + persistence across reload + deletePreset
        with tempfile.TemporaryDirectory(prefix="ace-modular-rpc-") as tmp:
            tmp_path = Path(tmp)
            worker = StudioWorker(
                home_dir=tmp_path / "home",
                bundled_showcase_dir=ROOT / "examples" / "showcase",
                fixture_mode=True,
            )
            rpc_compiled = worker.handle("musician.compileModular", {"composition": comp, "prompt_lang": "zh-CN"})
            self.assertIn("heroic winter sunrise journey", rpc_compiled["prompt_zh"])
            saved = worker.handle(
                "musician.savePreset",
                {
                    "name": "Winter 8-Bit Symphony",
                    "summary": "Piano intro to chiptune and orchestral chorus",
                    "icon": "sparkles",
                    "composition": comp,
                },
            )
            pid = saved["preset"]["id"]
            st1 = worker.handle("state", {})
            self.assertEqual(len(st1["musician"]["custom_presets"]), 1)
            self.assertEqual(st1["musician"]["custom_presets"][0]["id"], pid)

            # Reload worker from same home_dir to verify disk persistence
            worker2 = StudioWorker(
                home_dir=tmp_path / "home",
                bundled_showcase_dir=ROOT / "examples" / "showcase",
                fixture_mode=True,
            )
            st2 = worker2.handle("state", {})
            self.assertEqual(len(st2["musician"]["custom_presets"]), 1)
            self.assertEqual(st2["musician"]["custom_presets"][0]["name"], "Winter 8-Bit Symphony")

            # Delete custom preset
            worker2.handle("musician.deletePreset", {"id": pid})
            st3 = worker2.handle("state", {})
            self.assertEqual(len(st3["musician"]["custom_presets"]), 0)

            # Auto duration (None) & long duration (300s) support in modular compiler + worker
            comp_auto = dict(comp, duration=None)
            res_auto = compile_modular_composition(comp_auto, prompt_lang="en")
            self.assertIsNone(res_auto["engine_options"]["duration"])
            comp_long = dict(comp, duration=300)
            res_long = compile_modular_composition(comp_long, prompt_lang="en")
            self.assertEqual(res_long["engine_options"]["duration"], 300)
            worker2.handle(
                "track.generate",
                {"title": "Auto Duration Test", "prompt": "warm acoustic guitar", "duration": None, "take_count": 1},
            )
            deadline = time.time() + 10.0
            while time.time() < deadline:
                st4 = worker2.handle("state", {})
                if len(st4["tracks"]) >= 1:
                    break
                time.sleep(0.1)
            self.assertEqual(len(st4["tracks"]), 1)
            self.assertEqual(st4["tracks"][0]["duration"], 90)

    def test_client_retries_transient_events_enoent_and_drains_paginated_abc(self) -> None:
        from tape_deck.client import AceMusicManager, ProjectPaths

        with tempfile.TemporaryDirectory(prefix="ace-client-enoent-") as tmp:
            tmp_path = Path(tmp)
            fixture_wav = tmp_path / "source.wav"
            _generate_fixture_wav(fixture_wav, duration=2.0, bpm=120)
            wav_bytes = fixture_wav.read_bytes()

            state = {"events_calls": 0}

            class MockAceHandler(http.server.BaseHTTPRequestHandler):
                def log_message(self, fmt: str, *args: object) -> None:
                    pass

                def do_GET(self) -> None:
                    if self.path == "/api/identity":
                        self._send_json(200, {"service": "acemusic", "version": "0.3.2"})
                    elif self.path == "/api/info":
                        if state["events_calls"] <= 2:
                            self._send_json(
                                200,
                                {"readiness": "ready", "busy": True, "queued": ["sess-race-01"], "running": []},
                            )
                        else:
                            self._send_json(200, {"readiness": "ready", "busy": False, "queued": [], "running": []})
                    elif self.path.startswith("/api/sessions/sess-race-01/events"):
                        state["events_calls"] += 1
                        if state["events_calls"] <= 3:
                            self._send_json(400, {"error": "No such file or directory (os error 2)"})
                            return
                        if "since=0&" in self.path:
                            # Full 256-event page simulating ABC streaming before completion
                            evs = [
                                {"event": "status", "status": "running", "seed": 42, "seq": 1},
                                {
                                    "event": "metadata",
                                    "metadata": {"bpm": 120, "keyscale": "C major", "duration": 2},
                                    "seq": 2,
                                },
                            ] + [
                                {"event": "abc", "text": f"X:1\nK:C\n|C{i}|", "seq": i}
                                for i in range(3, 257)
                            ]
                            self._send_json(200, {"events": evs, "status": "complete", "progress": None})
                        else:
                            # Page 2 after seq 256 containing final abc + audio end
                            evs = [
                                {"event": "abc", "text": "X:1\nK:C\n|CDEF GABc|", "seq": 257},
                                {"event": "audio", "end": 96000, "sample_rate": 48000, "seq": 258},
                            ]
                            self._send_json(200, {"events": evs, "status": "complete", "progress": None})
                    elif self.path == "/api/sessions/sess-race-01/wav":
                        self.send_response(200)
                        self.send_header("Content-Type", "audio/wav")
                        self.send_header("Content-Length", str(len(wav_bytes)))
                        self.end_headers()
                        self.wfile.write(wav_bytes)
                    else:
                        self.send_response(404)
                        self.end_headers()

                def do_POST(self) -> None:
                    length = int(self.headers.get("Content-Length") or 0)
                    if length:
                        self.rfile.read(length)
                    if self.path == "/api/sessions":
                        self._send_json(200, {"id": "sess-race-01", "status": "running", "options": {"seed": 42}})
                    else:
                        self.send_response(404)
                        self.end_headers()

                def _send_json(self, code: int, obj: dict) -> None:
                    raw = json.dumps(obj).encode("utf-8")
                    self.send_response(code)
                    self.send_header("Content-Type", "application/json")
                    self.send_header("Content-Length", str(len(raw)))
                    self.end_headers()
                    self.wfile.write(raw)

            with socketserver.TCPServer(("127.0.0.1", 0), MockAceHandler) as httpd:
                port = httpd.server_address[1]
                t = threading.Thread(target=httpd.serve_forever, daemon=True)
                t.start()
                try:
                    mgr = AceMusicManager(
                        paths=ProjectPaths.discover(tmp_path / "proj"),
                        host=f"http://127.0.0.1:{port}",
                        port=port,
                    )
                    out_wav = tmp_path / "out.wav"
                    res = mgr.generate(
                        caption="8-bit test track",
                        output_path=out_wav,
                        duration=2,
                        abc=True,
                        audio_format="wav",
                        auto_start=False,
                    )
                    self.assertTrue(out_wav.is_file())
                    self.assertEqual(res.seed, 42)
                    self.assertEqual(res.score_abc, "X:1\nK:C\n|CDEF GABc|")
                    self.assertAlmostEqual(res.duration_seconds or 0.0, 2.0, places=1)
                    self.assertGreaterEqual(state["events_calls"], 5)
                finally:
                    httpd.shutdown()

    def test_v4_blueprints_structure_health_sfx_dsp_and_explicit_abc_false(self) -> None:
        from tape_deck.musician import STRUCTURE_BLUEPRINTS, analyze_structure_duration_fit
        from tape_deck.sfx import evaluate_sfx_track, process_sfx_audio

        # 1. Modern vocal preset has full 10-stage dual-Chorus + Bridge structure (135s)
        pop_zh = PRESET_BY_ID["21-guofeng-vocal-zh"]
        tags = [s["tag"] for s in pop_zh["sections"]]
        self.assertEqual(pop_zh["duration"], 135)
        self.assertIn("Chorus 1", tags)
        self.assertIn("Chorus 2", tags)
        self.assertIn("Bridge", tags)
        self.assertIn("Final Chorus", tags)
        self.assertEqual(analyze_structure_duration_fit(preset_to_modular(pop_zh))["status"], "ok")

        # 2. Structure-duration mismatch detection triggers on 150s with only 3 stages
        mismatch = analyze_structure_duration_fit({
            "creationMode": "vocal",
            "duration": 150,
            "stages": [
                {"tag": "Intro", "enabled": True, "lyrics": ""},
                {"tag": "Verse 1", "enabled": True, "lyrics": "line 1\nline 2"},
                {"tag": "Outro", "enabled": True, "lyrics": ""},
            ],
        })
        self.assertEqual(mismatch["status"], "too_long_for_structure")
        self.assertTrue(mismatch["structure_enforced"])
        self.assertEqual(mismatch["suggested_blueprint_id"], "modern-pop-full")
        self.assertEqual(len(STRUCTURE_BLUEPRINTS), 9)

        # 3. Film SFX preset compilation forces abc=False & lock_plan_caption=True
        sfx_p = PRESET_BY_ID["37-sfx-cinema-boom-braam"]
        sfx_mod = preset_to_modular(sfx_p)
        sfx_c = compile_modular_composition(sfx_mod, prompt_lang="en")
        self.assertFalse(sfx_c["engine_options"]["abc"])
        self.assertTrue(sfx_c["engine_options"]["plan_caption_prompt"])
        self.assertEqual(sfx_c["engine_options"]["duration"], 4.0)
        self.assertIsNone(sfx_c["engine_options"]["bpm"])

        # 4. SFX DSP silence trim + fade + peak normalize + evaluator
        with tempfile.TemporaryDirectory(prefix="ace-sfx-dsp-") as tmp:
            tmp_path = Path(tmp)
            raw_wav = tmp_path / "padded_sfx.wav"
            # Build WAV with 0.5s silence + 1.0s tone + 0.5s silence at low amplitude
            import array, math, wave
            sr = 24000
            samples = array.array("h")
            for _ in range(int(sr * 0.5)):
                samples.extend((0, 0))
            for i in range(int(sr * 1.0)):
                v = int(4000 * math.sin(2 * math.pi * 440.0 * i / sr))
                samples.extend((v, v))
            for _ in range(int(sr * 0.5)):
                samples.extend((0, 0))
            with wave.open(str(raw_wav), "wb") as wf:
                wf.setnchannels(2)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(samples.tobytes())

            dsp = process_sfx_audio(raw_wav, trim_silence=True, fade_edges=True, normalize=True)
            self.assertTrue(dsp["processed"])
            self.assertLess(dsp["final_duration"], 1.35)
            self.assertGreater(dsp["trimmed_ms"], 600.0)
            self.assertGreater(dsp["peak_db"], -2.0)

            ev = evaluate_sfx_track(sfx_p, raw_wav)
            self.assertGreaterEqual(ev["total_score"], 90.0)
            self.assertTrue(ev["passed"])

            # 5. StudioWorker SFX mode x4 generation in fixture mode
            worker = StudioWorker(home_dir=tmp_path / "home", fixture_mode=True)
            worker.handle(
                "track.generate",
                {
                    "title": "Sword Clash SFX",
                    "prompt": "Sharp metallic steel sword blade clash impact SFX",
                    "creation_mode": "sfx",
                    "duration": 2.0,
                    "take_count": 4,
                    "sfx_post": {"trim_silence": True, "fade_edges": True, "normalize": True},
                },
            )
            deadline = time.time() + 15.0
            while time.time() < deadline:
                st = worker.handle("state", {})
                if len(st["tracks"]) >= 4:
                    break
                time.sleep(0.1)
            self.assertEqual(len(st["tracks"]), 4)
            self.assertEqual(st["tracks"][0]["creation_mode"], "sfx")
            self.assertTrue(st["tracks"][0]["sfx_dsp"]["processed"])

    def test_plan_a_custom_cue_folding_and_structure_enforcement(self) -> None:
        from tape_deck.musician import analyze_structure_duration_fit
        from tape_deck.qa_gate import lint_prompt_and_recipe

        # 1. User-typed customCue on a preset stage flows into caption (LM sees it) while compiled_lyrics stays bracket-only
        mod = preset_to_modular(PRESET_BY_ID["34-cyberpunk-synthwave"])
        # Unmodified preset must NOT append boilerplate 'drumless' breakdown cue into prompt_en (no contradiction)
        c_unmod = compile_modular_composition(mod, prompt_lang="en")
        self.assertNotIn("Dynamic stage progression", c_unmod["prompt_en"])
        lint_unmod = lint_prompt_and_recipe(
            c_unmod["prompt_en"],
            lyrics=c_unmod["compiled_lyrics"],
            duration=float(c_unmod["engine_options"]["duration"]),
            creation_mode="instrumental",
            bpm=c_unmod["engine_options"]["bpm"],
            keyscale=c_unmod["engine_options"]["keyscale"],
        )
        self.assertTrue(lint_unmod["passed"], lint_unmod)
        self.assertEqual(lint_unmod["issues"], [])

        # Edit a stage customCue (no dragged blocks): must flow into prompt_en, prompt_zh, and engine_options.caption
        mod_edited = preset_to_modular(PRESET_BY_ID["34-cyberpunk-synthwave"])
        mod_edited["stages"][3]["customCue"] = "soaring expressive alto saxophone solo spotlight"
        c_edited = compile_modular_composition(mod_edited, prompt_lang="en")
        self.assertIn("soaring expressive alto saxophone solo spotlight", c_edited["prompt_en"])
        self.assertIn("soaring expressive alto saxophone solo spotlight", c_edited["prompt_zh"])
        self.assertIn("soaring expressive alto saxophone solo spotlight", c_edited["engine_options"]["caption"])
        # compiled_lyrics must remain strictly bracket-only (is_instrumental_lyric / dit_language == zxx safe; no '...' filler)
        non_empty_lines = [ln.strip() for ln in c_edited["compiled_lyrics"].splitlines() if ln.strip()]
        self.assertTrue(non_empty_lines)
        for ln in non_empty_lines:
            self.assertRegex(ln, r"^\[[^\]]+\]$")
            self.assertNotIn("...", ln)

        # 2. Pure freestyle composition with user-typed customCue also propagates cue into caption
        freestyle = {
            "creationMode": "instrumental",
            "instrumental": True,
            "freePrompt": "Warm late-night Tokyo jazz trio with upright bass and brushed snare",
            "globalBlocks": [],
            "stages": [
                {"id": "s1", "tag": "Bridge", "enabled": True, "blocks": [], "customCue": "intimate solo muted trumpet feature", "lyrics": ""},
            ],
            "duration": 90,
        }
        c_free = compile_modular_composition(freestyle, prompt_lang="en")
        self.assertIn("intimate solo muted trumpet feature", c_free["prompt_en"])
        self.assertIn("intimate solo muted trumpet feature", c_free["engine_options"]["caption"])
        self.assertEqual(c_free["compiled_lyrics"].strip(), "[Bridge - intimate solo muted trumpet feature]")

        # 2b. Very long/duplicate customCues are cleanly bounded and deduplicated without caption bloat
        bloated = {
            "creationMode": "instrumental",
            "instrumental": True,
            "freePrompt": "Warm lo-fi studio beat",
            "globalBlocks": [],
            "stages": [
                {
                    "id": f"s{i}",
                    "tag": f"Stage {i}",
                    "enabled": True,
                    "blocks": [],
                    "customCue": ("sweeping lush orchestral strings crescendo " * 8).strip(),
                    "lyrics": "",
                }
                for i in range(1, 12)
            ],
            "duration": 120,
        }
        c_bloated = compile_modular_composition(bloated, prompt_lang="en")
        self.assertLess(len(c_bloated["prompt_en"]), 700)

        # 3. All 54 unmodified presets compile cleanly under 4096 chars and pass prompt lint
        for p in MUSICIAN_PRESETS:
            mc = compile_modular_composition(preset_to_modular(p), prompt_lang="en")
            self.assertLess(len(mc["prompt_en"]) + len(mc["compiled_lyrics"]), 4096, p["id"])
            cmode = str(p.get("creation_mode") or ("instrumental" if p.get("instrumental", True) else "vocal"))
            lr = lint_prompt_and_recipe(
                mc["prompt_en"],
                lyrics=mc["compiled_lyrics"],
                duration=float(p["duration"]) if p.get("duration") is not None else None,
                creation_mode=cmode,
                bpm=mc["engine_options"].get("bpm"),
                keyscale=mc["engine_options"].get("keyscale"),
                score_abc=str(mc["engine_options"].get("score") or ""),
            )
            self.assertTrue(lr["passed"], f"Preset {p['id']} failed modular lint: {lr}")

        # 4. analyze_structure_duration_fit: plain instrumental w/o score emits soft density advisory (structure_enforced=False)
        inst_120_3 = analyze_structure_duration_fit({
            "creationMode": "instrumental",
            "duration": 120,
            "stages": [
                {"tag": "Intro", "enabled": True, "lyrics": ""},
                {"tag": "Theme A", "enabled": True, "lyrics": ""},
                {"tag": "Outro", "enabled": True, "lyrics": ""},
            ],
        })
        self.assertEqual(inst_120_3["status"], "too_long_for_structure")
        self.assertEqual(inst_120_3["severity"], "advisory")
        self.assertFalse(inst_120_3["structure_enforced"])

        inst_30_6 = analyze_structure_duration_fit({
            "creationMode": "instrumental",
            "duration": 30,
            "stages": [{"tag": f"Stage {i}", "enabled": True, "lyrics": ""} for i in range(1, 7)],
        })
        self.assertEqual(inst_30_6["status"], "too_short_for_structure")
        self.assertEqual(inst_30_6["severity"], "advisory")
        self.assertFalse(inst_30_6["structure_enforced"])

        inst_auto = analyze_structure_duration_fit({
            "creationMode": "instrumental",
            "duration": None,
            "stages": [{"tag": f"Stage {i}", "enabled": True, "lyrics": ""} for i in range(1, 7)],
        })
        self.assertEqual(inst_auto["status"], "ok")
        self.assertFalse(inst_auto["structure_enforced"])
        self.assertNotIn("依据当前 6 个段落", inst_auto["zh-CN"])

        inst_too_short = analyze_structure_duration_fit({
            "creationMode": "instrumental",
            "duration": 8.0,
            "stages": [{"tag": "Intro", "enabled": True, "lyrics": ""}],
        })
        self.assertEqual(inst_too_short["status"], "music_too_short")
        self.assertFalse(inst_too_short["structure_enforced"])

        inst_too_long = analyze_structure_duration_fit({
            "creationMode": "instrumental",
            "duration": 650,
            "stages": [{"tag": "Intro", "enabled": True, "lyrics": ""}],
        })
        self.assertEqual(inst_too_long["status"], "too_long")
        self.assertFalse(inst_too_long["structure_enforced"])

        # 5. Explicit ABC score-locked instrumental enforces structure-duration fit (with stages or via ABC bar count)
        scored_mismatch = analyze_structure_duration_fit({
            "creationMode": "instrumental",
            "duration": 150,
            "score": "X:1\nM:4/4\nK:C\n|CDEF GABc|cBAG FEDC|",
            "stages": [
                {"tag": "Intro", "enabled": True, "lyrics": ""},
                {"tag": "Theme A", "enabled": True, "lyrics": ""},
                {"tag": "Outro", "enabled": True, "lyrics": ""},
            ],
        })
        self.assertEqual(scored_mismatch["status"], "too_long_for_structure")
        self.assertTrue(scored_mismatch["structure_enforced"])

        scored_bars_only = analyze_structure_duration_fit({
            "creationMode": "instrumental",
            "duration": 150,
            "bpm": 120,
            "timesignature": 4,
            "score": "X:1\nM:4/4\nK:C\n|CDEF|GABC|cBAG|FEDC|",
            "stages": [],
        })
        self.assertEqual(scored_bars_only["status"], "too_long_for_structure")
        self.assertTrue(scored_bars_only["structure_enforced"])

        scored_ok = analyze_structure_duration_fit({
            "creationMode": "instrumental",
            "duration": 45,
            "score": "X:1\nM:4/4\nK:C\n|CDEF GABc|cBAG FEDC|",
            "stages": [
                {"tag": "Intro", "enabled": True, "lyrics": ""},
                {"tag": "Theme A", "enabled": True, "lyrics": ""},
                {"tag": "Outro", "enabled": True, "lyrics": ""},
            ],
        })
        self.assertEqual(scored_ok["status"], "ok")
        self.assertTrue(scored_ok["structure_enforced"])

    def test_p0_p1_regressions_abc_bars_sanitization_contradictions_and_budget(self) -> None:
        from tape_deck.abc_skeleton import generate_abc_skeleton
        from tape_deck.catalog_v4 import BLUEPRINT_BY_ID, _estimate_abc_score_bars, analyze_structure_duration_fit
        from tape_deck.qa_gate import lint_prompt_and_recipe

        # 1. _estimate_abc_score_bars on real 2-voice interleaved [V: Vocal]/[V: Ins] 60s skeleton -> 30 bars (NOT 60!)
        skel_60 = generate_abc_skeleton({
            "bpm": 120,
            "keyscale": "D minor",
            "timesignature": 4,
            "duration": 60.0,
        })
        self.assertEqual(skel_60["total_bars"], 30)
        self.assertEqual(_estimate_abc_score_bars(skel_60["score_abc"]), 30)

        # Header before K:, quoted chords with |, % comments, ||, |], |:, :| must not miscount bars
        tricky_abc = (
            "X:1\n"
            "T:Title | Not A Bar\n"
            "M:6/8\n"
            "Q:1/4=120\n"
            "V: Vocal\n"
            "K:Dm\n"
            "% Intro | not a bar\n"
            '[V: Vocal] |: "Dm|A"z12 | "C"z12 :| "Bb"z12 || "A7"z12 |] % comment | bar\n'
            "[V: Ins] |: D4 F2 A4 d2 | c4 A2 G4 F2 :| B4 A2 G4 F2 || E4 G2 A4 d2 |]\n"
        )
        self.assertEqual(_estimate_abc_score_bars(tricky_abc), 4)

        # 2. 6/8 meter (ts=6, "6/8", or ABC header M:/Q: fallback) + bar-based sizing even when stage_cnt == 6
        skel_6_8 = generate_abc_skeleton({
            "bpm": 120,
            "keyscale": "D minor",
            "timesignature": 6,
            "duration": 36.0,
        })
        # 36s at 120 BPM in 6/8 (1.5s/bar) == 24 bars
        self.assertEqual(_estimate_abc_score_bars(skel_6_8["score_abc"]), 24)
        # Even with 6 stages and omitted bpm/timesignature (extracted from M:6/8 and Q:1/4=120), 36s fits!
        fit_6_8_ok = analyze_structure_duration_fit({
            "creationMode": "instrumental",
            "duration": 36.0,
            "score": skel_6_8["score_abc"],
            "stages": [{"tag": f"Stage {i}", "enabled": True, "lyrics": ""} for i in range(1, 7)],
        })
        self.assertEqual(fit_6_8_ok["status"], "ok", fit_6_8_ok)
        self.assertIn("24 bars", fit_6_8_ok["en"])
        self.assertIn("24 小节", fit_6_8_ok["zh-CN"])

        # With stage_cnt == 6 and a 30-bar (60s) locked score, bar-based sizing governs (150s -> too_long!)
        fit_score_governs = analyze_structure_duration_fit({
            "creationMode": "instrumental",
            "duration": 150.0,
            "bpm": 120,
            "timesignature": 4,
            "score": skel_60["score_abc"],
            "stages": [{"tag": f"Stage {i}", "enabled": True, "lyrics": ""} for i in range(1, 7)],
        })
        self.assertEqual(fit_score_governs["status"], "too_long_for_structure", fit_score_governs)
        self.assertIn("30 bars", fit_score_governs["en"])
        self.assertIn("30 小节", fit_score_governs["zh-CN"])

        # stage_cnt == 0 with locked score reports "{bars} bars" / "{bars} 小节", NEVER "0 stages" / "0 个段落"
        fit_zero_stages = analyze_structure_duration_fit({
            "creationMode": "instrumental",
            "duration": 150.0,
            "bpm": 120,
            "timesignature": 4,
            "score": skel_60["score_abc"],
            "stages": [],
        })
        self.assertEqual(fit_zero_stages["status"], "too_long_for_structure")
        self.assertIn("30 bars", fit_zero_stages["en"])
        self.assertIn("30 小节", fit_zero_stages["zh-CN"])
        self.assertNotIn("0 stages", fit_zero_stages["en"])
        self.assertNotIn("0 个段落", fit_zero_stages["zh-CN"])

        # 3. musician.py sanitizes newlines / [ ] / </think> / <|...|> in customCue and tag (zxx safe!)
        mod_dirty = preset_to_modular(PRESET_BY_ID["01-8bit-virtuoso"])
        mod_dirty["stages"][0]["tag"] = "Intro\n[Break]</think>"
        mod_dirty["stages"][0]["customCue"] = "bright [chip] lead\r\nsecond line </think> <think> <|im_end|>"
        c_dirty = compile_modular_composition(mod_dirty, prompt_lang="en")
        for ln in [x.strip() for x in c_dirty["compiled_lyrics"].splitlines() if x.strip()]:
            self.assertRegex(ln, r"^\[[^\]]+\]$")
        for field_val in (c_dirty["prompt_en"], c_dirty["prompt_zh"], c_dirty["compiled_lyrics"]):
            self.assertNotIn("</think>", field_val)
            self.assertNotIn("<think>", field_val)
            self.assertNotIn("<|im_end|>", field_val)
        lint_dirty = lint_prompt_and_recipe(
            c_dirty["prompt_en"],
            lyrics=c_dirty["compiled_lyrics"],
            duration=float(c_dirty["engine_options"]["duration"]),
            creation_mode="instrumental",
            bpm=c_dirty["engine_options"]["bpm"],
        )
        self.assertTrue(lint_dirty["passed"], lint_dirty)

        # 4. Blueprint + edited preset contradiction prevention (edm-club-arc + 34-cyberpunk-synthwave, basePresetId=None)
        mod_edm = preset_to_modular(PRESET_BY_ID["34-cyberpunk-synthwave"])
        mod_edm["basePresetId"] = None
        mod_edm["stages"] = [
            {
                "id": f"bp-{i}",
                "tag": s["tag"],
                "enabled": True,
                "blocks": [],
                "customCue": s["cue"],
                "lyrics": "",
            }
            for i, s in enumerate(BLUEPRINT_BY_ID["edm-club-arc"]["stages"])
        ]
        # Also add an explicit custom user cue containing "drumless" to test contradiction guard even beyond boilerplate
        mod_edm["stages"].append({
            "id": "bp-custom",
            "tag": "Interlude",
            "enabled": True,
            "blocks": [],
            "customCue": "custom drumless ambient synth interlude",
            "lyrics": "",
        })
        c_edm = compile_modular_composition(mod_edm, prompt_lang="en")
        self.assertNotIn("drumless", c_edm["prompt_en"].lower())
        self.assertIn("custom drumless ambient synth interlude", c_edm["compiled_lyrics"].lower())
        lint_edm = lint_prompt_and_recipe(
            c_edm["prompt_en"],
            lyrics=c_edm["compiled_lyrics"],
            duration=float(c_edm["engine_options"]["duration"]),
            creation_mode="instrumental",
            bpm=c_edm["engine_options"]["bpm"],
        )
        self.assertTrue(lint_edm["passed"], lint_edm)
        self.assertEqual(lint_edm["issues"], [])

        # 5. P1-4 dynamic ACE-Music char budget (<=2000 when lockPlanCaption=True, <=4060 total caption+lyrics)
        base_long_prompt = ("Warm cinematic studio strings " * 63).strip()  # ~1889 chars (<2000)
        long_prompt_comp = {
            "creationMode": "instrumental",
            "instrumental": True,
            "lockPlanCaption": True,
            "freePrompt": base_long_prompt,
            "globalBlocks": [],
            "stages": [
                {"id": f"b{i}", "tag": f"Stage {i}", "enabled": True, "blocks": [], "customCue": f"unique melodic flourish {i} with brass", "lyrics": ""}
                for i in range(1, 10)
            ],
            "duration": 90,
        }
        c_lock_cap = compile_modular_composition(long_prompt_comp, prompt_lang="en")
        self.assertGreater(len(c_lock_cap["engine_options"]["caption"]), len(base_long_prompt))
        self.assertLessEqual(len(c_lock_cap["engine_options"]["caption"]), 2000)
        self.assertLessEqual(
            len(c_lock_cap["engine_options"]["caption"]) + len(c_lock_cap["engine_options"]["lyrics"]),
            4060,
        )

        base_vocal_prompt = ("Warm indie synth pop ballad " * 45).strip()  # ~1259 chars
        long_lyrics_comp = {
            "creationMode": "vocal",
            "instrumental": False,
            "lockPlanCaption": False,
            "freePrompt": base_vocal_prompt,
            "globalBlocks": [],
            "stages": [
                {
                    "id": f"v{i}",
                    "tag": f"Verse {i}",
                    "enabled": True,
                    "blocks": [],
                    "customCue": f"expressive synth countermelody layer {i}",
                    "lyrics": ("City lights are shining bright across the neon bay\n" * 4).strip(),
                }
                for i in range(1, 10)
            ],
            "duration": 150,
        }
        c_total_cap = compile_modular_composition(long_lyrics_comp, prompt_lang="en")
        self.assertGreater(len(c_total_cap["engine_options"]["caption"]), len(base_vocal_prompt))
        self.assertLessEqual(
            len(c_total_cap["engine_options"]["caption"]) + len(c_total_cap["engine_options"]["lyrics"]),
            4060,
        )

    def test_v71_natural_organic_stage_arc_compiler(self) -> None:
        from tape_deck.qa_gate import lint_prompt_and_recipe

        # 1. Unmodified preset emits empty arrangement_arc and keeps boilerplate out of prompt
        unmod = preset_to_modular(PRESET_BY_ID["34-cyberpunk-synthwave"])
        c_unmod = compile_modular_composition(unmod, prompt_lang="en")
        self.assertEqual(
            c_unmod["arrangement_arc"],
            {"en": "", "zh-CN": "", "active": "", "stage_count": 0},
        )
        self.assertNotIn("Organic arrangement progression", c_unmod["prompt_en"])
        self.assertNotIn("自然编排走向", c_unmod["prompt_zh"])

        # 2. Multi-role customized stages compile to natural EN/ZH prose with localized local blocks
        comp_arc = {
            "creationMode": "instrumental",
            "instrumental": True,
            "freePrompt": "Eastern cinematic journey across misty mountain peaks",
            "globalBlocks": [
                {
                    "uid": "g-lead",
                    "kind": "instrument",
                    "role": "lead",
                    "enabled": True,
                    "value": "plucked guzheng melody",
                }
            ],
            "stages": [
                {
                    "id": "s1",
                    "tag": "Intro",
                    "enabled": True,
                    "customCue": "",
                    "lyrics": "",
                    "blocks": [
                        {
                            "uid": "b1",
                            "kind": "instrument",
                            "role": "lead",
                            "enabled": True,
                            "value": "bamboo dizi flute",
                        }
                    ],
                },
                {
                    "id": "s2",
                    "tag": "Verse 1",
                    "enabled": True,
                    "customCue": "driving pipa pulse",
                    "lyrics": "",
                    "blocks": [
                        {
                            "uid": "b2",
                            "kind": "instrument",
                            "role": "rhythm",
                            "enabled": True,
                            "value": "booming orchestral timpani & taiko",
                        }
                    ],
                },
                {
                    "id": "s3",
                    "tag": "Pre-Chorus",
                    "enabled": True,
                    "customCue": "rising string ostinato",
                    "lyrics": "",
                    "blocks": [],
                },
                {
                    "id": "s4",
                    "tag": "Bridge",
                    "enabled": True,
                    "customCue": "intimate erhu cadenza",
                    "lyrics": "",
                    "blocks": [],
                },
                {
                    "id": "s5",
                    "tag": "Chorus",
                    "enabled": True,
                    "customCue": "soaring brass swell",
                    "lyrics": "",
                    "blocks": [],
                },
                {
                    "id": "s6",
                    "tag": "Outro",
                    "enabled": True,
                    "customCue": "",
                    "lyrics": "",
                    "blocks": [
                        {
                            "uid": "b6",
                            "kind": "instrument",
                            "role": "lead",
                            "enabled": True,
                            "value": "plucked guzheng melody",
                        }
                    ],
                },
            ],
            "duration": 90,
            "bpm": 108,
            "keyscale": "D minor",
        }
        c_en = compile_modular_composition(comp_arc, prompt_lang="en")
        c_zh = compile_modular_composition(comp_arc, prompt_lang="zh-CN")

        arc = c_en["arrangement_arc"]
        self.assertEqual(arc["stage_count"], 6)
        self.assertEqual(arc["active"], arc["en"])
        self.assertEqual(c_zh["arrangement_arc"]["active"], c_zh["arrangement_arc"]["zh-CN"])
        self.assertTrue(arc["en"].startswith("Organic arrangement progression: opens with bamboo dizi flute"))
        # Back-to-back develop roles (Verse 1 -> Pre-Chorus) vary their verb phrasing
        self.assertIn("develops with booming orchestral timpani & taiko, driving pipa pulse", arc["en"])
        self.assertIn("builds further with rising string ostinato", arc["en"])
        self.assertIn("transitions through intimate erhu cadenza", arc["en"])
        self.assertIn("peaks with soaring brass swell", arc["en"])
        self.assertIn(", and resolves with plucked guzheng melody.", arc["en"])
        self.assertNotIn("Dynamic stage progression", c_en["prompt_en"])

        # ZH localization uses _to_zh_term() for local blocks and idiomatic Chinese phrasing
        self.assertTrue(arc["zh-CN"].startswith("自然编排走向：开场以清亮竹笛引入"))
        self.assertIn("随后以震撼定音鼓与大鼓、driving pipa pulse展开推进", arc["zh-CN"])
        self.assertIn("进一步叠加rising string ostinato", arc["zh-CN"])
        self.assertIn("中段过渡至intimate erhu cadenza", arc["zh-CN"])
        self.assertIn("高潮加入soaring brass swell推高张力", arc["zh-CN"])
        self.assertIn("尾声以古筝清脆主奏收束。", arc["zh-CN"])

        # Compiled prompt passes Hard QA Prompt Lint cleanly
        lr = lint_prompt_and_recipe(
            c_en["prompt_en"],
            lyrics=c_en["compiled_lyrics"],
            duration=90.0,
            creation_mode="instrumental",
            bpm=108,
            keyscale="D minor",
        )
        self.assertTrue(lr["passed"], lr)

        # 3. Freestyle path also populates arrangement_arc and respects contradiction guard
        freestyle_arc = {
            "creationMode": "instrumental",
            "instrumental": True,
            "freePrompt": "Energetic 8-bit chiptune with crisp noise-channel 8-bit drums",
            "globalBlocks": [],
            "stages": [
                {"id": "f1", "tag": "Intro", "enabled": True, "blocks": [], "customCue": "sparkling square wave chime", "lyrics": ""},
                {"id": "f2", "tag": "Breakdown", "enabled": True, "blocks": [], "customCue": "drumless quiet pause", "lyrics": ""},
                {"id": "f3", "tag": "Outro", "enabled": True, "blocks": [], "customCue": "playful triumphant cadence", "lyrics": ""},
            ],
            "duration": 60,
        }
        c_free = compile_modular_composition(freestyle_arc, prompt_lang="en")
        self.assertEqual(c_free["arrangement_arc"]["stage_count"], 2)
        self.assertNotIn("drumless", c_free["arrangement_arc"]["en"].lower())
        self.assertEqual(
            c_free["arrangement_arc"]["en"],
            "Organic arrangement progression: opens with sparkling square wave chime and resolves with playful triumphant cadence.",
        )

        # 4. P1/P2 review fixes: 预副歌/pre-drop role classification, idx==0 ZH develop phrasing without 随后,
        #    no !. / ?. punctuation doubling, and unused freestyle parameter removed.
        import inspect
        from tape_deck.musician import (
            _append_stage_summaries_within_budget,
            _classify_stage_arc_role,
        )

        self.assertNotIn("freestyle", inspect.signature(_append_stage_summaries_within_budget).parameters)
        for dev_tag in ("预副歌", "Pre-Drop", "pre drop", "PreDrop", "Pre-Chorus"):
            self.assertEqual(_classify_stage_arc_role(dev_tag, 1), "develop", dev_tag)

        # idx == 0 with role == "develop" uses opening ZH phrasing without "随后"
        # and base_prompt_en ending in "!" / "?" must NOT get an extra "."
        for ending_prompt in ("Epic boss battle!", "Ready for the drop?"):
            comp_dev0 = {
                "creationMode": "instrumental",
                "instrumental": True,
                "freePrompt": ending_prompt,
                "globalBlocks": [],
                "stages": [
                    {
                        "id": "d1",
                        "tag": "预副歌",
                        "enabled": True,
                        "blocks": [],
                        "customCue": "pulsing synth arpeggio",
                        "lyrics": "",
                    },
                    {
                        "id": "d2",
                        "tag": "Pre-Drop",
                        "enabled": True,
                        "blocks": [],
                        "customCue": "snare riser build",
                        "lyrics": "",
                    },
                    {
                        "id": "d3",
                        "tag": "Drop",
                        "enabled": True,
                        "blocks": [],
                        "customCue": "heavy bass slam",
                        "lyrics": "",
                    },
                ],
                "duration": 60,
            }
            c_dev0 = compile_modular_composition(comp_dev0, prompt_lang="en")
            self.assertNotIn("!.", c_dev0["prompt_en"])
            self.assertNotIn("?.", c_dev0["prompt_en"])
            self.assertTrue(
                c_dev0["prompt_en"].startswith(f"{ending_prompt} Organic arrangement progression:"),
                c_dev0["prompt_en"],
            )
            self.assertTrue(
                c_dev0["arrangement_arc"]["zh-CN"].startswith("自然编排走向：以pulsing synth arpeggio展开推进"),
                c_dev0["arrangement_arc"]["zh-CN"],
            )
            self.assertNotIn("随后以", c_dev0["arrangement_arc"]["zh-CN"])
            self.assertIn("builds further with snare riser build", c_dev0["arrangement_arc"]["en"])
            self.assertIn("peaks with heavy bass slam", c_dev0["arrangement_arc"]["en"])


class ServiceLifecycleTests(unittest.TestCase):
    def test_managed_vs_external_service_lifecycle_in_manager_cli_and_worker(self) -> None:
        from unittest import mock
        from tape_deck import cli as cli_mod
        from tape_deck.client import AceMusicManager, ProjectPaths

        with tempfile.TemporaryDirectory(prefix="ace-lifecycle-", ignore_cleanup_errors=True) as tmp:
            root = Path(tmp) / "proj"
            paths = ProjectPaths.discover(root)
            paths.ensure_dirs()
            fake_bin = paths.acemusic_bin
            fake_bin.parent.mkdir(parents=True, exist_ok=True)
            fake_bin.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            fake_bin.chmod(0o755)

            # 1. Manager: starts service when not running -> owns_service=True -> cleanup stops it
            mgr = AceMusicManager(paths=paths)
            running_flag = {"up": False}
            stop_calls = []

            def fake_status() -> dict:
                if running_flag["up"]:
                    return {"running": True, "host": "http://127.0.0.1:23765", "info": {"readiness": "ready"}}
                return {"running": False, "host": "http://127.0.0.1:23765"}

            class FakeProc:
                def wait(self, timeout=None):
                    running_flag["up"] = True
                    return 0
                def poll(self):
                    return 0
                def terminate(self):
                    pass

            def fake_stop():
                stop_calls.append("stop")
                running_flag["up"] = False
                mgr._owns_service = False
                return {"running": False, "host": "http://127.0.0.1:23765"}

            with mock.patch.object(mgr, "service_status", side_effect=fake_status), \
                 mock.patch.object(mgr, "stop_service", side_effect=fake_stop), \
                 mock.patch("subprocess.Popen", return_value=FakeProc()) as popen_mock:
                st = mgr.ensure_ready(auto_start=True)
                self.assertTrue(st["running"])
                self.assertTrue(mgr.owns_service)
                self.assertEqual(popen_mock.call_count, 1)
                # Subsequent ensure_ready reuses running service without spawning again
                mgr.ensure_ready(auto_start=True)
                self.assertEqual(popen_mock.call_count, 1)
                # Cleanup stops owned service
                stopped = mgr.cleanup_owned_service()
                self.assertTrue(stopped)
                self.assertEqual(len(stop_calls), 1)
                self.assertFalse(mgr.owns_service)

            # 2. Manager: external service already running -> never duplicates, cleanup does NOT stop it
            mgr_ext = AceMusicManager(paths=paths)
            ext_stop_calls = []
            with mock.patch.object(
                mgr_ext,
                "service_status",
                return_value={"running": True, "host": "http://127.0.0.1:23765", "info": {"readiness": "ready"}},
            ), mock.patch.object(mgr_ext, "stop_service", side_effect=lambda: ext_stop_calls.append("stop")), \
                 mock.patch("subprocess.Popen") as popen_ext:
                mgr_ext.ensure_ready(auto_start=True)
                self.assertFalse(mgr_ext.owns_service)
                self.assertTrue(mgr_ext.external_service_detected)
                self.assertEqual(popen_ext.call_count, 0)
                self.assertFalse(mgr_ext.cleanup_owned_service())
                self.assertEqual(len(ext_stop_calls), 0)

            # 3. CLI: `service start` is standalone (managed=False) -> NOT stopped when CLI exits
            standalone_events = []

            def fake_start_standalone(self_m, **kw):
                standalone_events.append(("start", kw.get("managed")))
                if kw.get("managed", True):
                    self_m._owns_service = True
                return {"running": True, "host": "http://127.0.0.1:23765", "info": {"readiness": "ready"}}

            def fake_stop_standalone(self_m):
                standalone_events.append(("stop",))
                self_m._owns_service = False
                return {"running": False, "host": "http://127.0.0.1:23765"}

            with mock.patch.object(cli_mod.ProjectPaths, "discover", return_value=paths), \
                 mock.patch.object(AceMusicManager, "start_service", fake_start_standalone), \
                 mock.patch.object(AceMusicManager, "stop_service", fake_stop_standalone):
                rc = cli_mod.main(["service", "start"])
                self.assertEqual(rc, 0)
                self.assertEqual(standalone_events, [("start", False)])

            # 4. CLI: `sfx` auto-starts managed service -> auto-stops on CLI exit (even if generation raises!)
            cli_events = []

            def fake_gen_triggers_start(self_m, *a, **kw):
                self_m.ensure_ready(auto_start=True)
                raise cli_mod.AceMusicError("simulated failure after start")

            def fake_start_managed(self_m, **kw):
                cli_events.append(("start", kw.get("managed")))
                self_m._owns_service = bool(kw.get("managed", True))
                return {"running": True, "host": "http://127.0.0.1:23765", "info": {"readiness": "ready"}}

            def fake_stop_managed(self_m):
                cli_events.append(("stop",))
                self_m._owns_service = False
                return {"running": False, "host": "http://127.0.0.1:23765"}

            with mock.patch.object(cli_mod.ProjectPaths, "discover", return_value=paths), \
                 mock.patch.object(AceMusicManager, "service_status", return_value={"running": False, "host": "http://127.0.0.1:23765"}), \
                 mock.patch.object(AceMusicManager, "start_service", fake_start_managed), \
                 mock.patch.object(AceMusicManager, "stop_service", fake_stop_managed), \
                 mock.patch.object(AceMusicManager, "generate", fake_gen_triggers_start):
                rc = cli_mod.main(["sfx", "Test boom", "-d", "2.0"])
                self.assertEqual(rc, 1)
                self.assertEqual(cli_events, [("start", True), ("stop",)])

            # 5. Desktop StudioWorker: auto-starts on launch when models ready & stops on shutdown()
            worker_events = []
            started_evt = threading.Event()

            def fake_w_start(self_m, **kw):
                worker_events.append(("start", kw.get("managed")))
                self_m._owns_service = bool(kw.get("managed", True))
                started_evt.set()
                return {"running": True, "host": "http://127.0.0.1:23765", "info": {"readiness": "ready"}}

            def fake_w_stop(self_m):
                worker_events.append(("stop",))
                self_m._owns_service = False
                return {"running": False, "host": "http://127.0.0.1:23765"}

            with mock.patch.object(AceMusicManager, "service_status", return_value={"running": False, "host": "http://127.0.0.1:23765"}), \
                 mock.patch.object(AceMusicManager, "detect_binary", return_value=fake_bin), \
                 mock.patch.object(AceMusicManager, "detect_runtime_python", return_value=Path(sys.executable)), \
                 mock.patch.object(AceMusicManager, "detect_models_status", return_value={"ready": True, "path": str(paths.models_dir)}), \
                 mock.patch.object(AceMusicManager, "start_service", fake_w_start), \
                 mock.patch.object(AceMusicManager, "stop_service", fake_w_stop):
                w = StudioWorker(home_dir=Path(tmp) / "w-home", fixture_mode=False)
                self.assertTrue(started_evt.wait(timeout=5.0))
                w.shutdown()
                self.assertEqual(worker_events, [("start", True), ("stop",)])

            # 6. Desktop StudioWorker: external service already running -> never starts or stops it
            ext_w_events = []
            with mock.patch.object(
                AceMusicManager,
                "service_status",
                return_value={"running": True, "host": "http://127.0.0.1:23765", "info": {"readiness": "ready"}},
            ), mock.patch.object(AceMusicManager, "start_service", lambda self_m, **kw: ext_w_events.append("start")), \
                 mock.patch.object(AceMusicManager, "stop_service", lambda self_m: ext_w_events.append("stop")):
                w2 = StudioWorker(home_dir=Path(tmp) / "w2-home", fixture_mode=False)
                time.sleep(0.2)
                w2.shutdown()
                self.assertEqual(ext_w_events, [])

    def test_windows_no_window_sigbreak_and_electron_hardening(self) -> None:
        from unittest import mock
        import subprocess
        from tape_deck import cli as cli_mod
        from tape_deck import client as client_mod
        from tape_deck.client import AceMusicManager, ProjectPaths, windows_no_window_kwargs

        # 1. windows_no_window_kwargs behavior on mocked Windows (GUI vs interactive CLI vs force)
        fake_flag = 0x08000000
        with mock.patch.object(client_mod, "is_windows", return_value=True), \
             mock.patch.object(subprocess, "CREATE_NO_WINDOW", fake_flag, create=True):
            # force=True always returns CREATE_NO_WINDOW (even in interactive terminal)
            with mock.patch.dict(os.environ, {}, clear=False):
                os.environ.pop("TAPE_DECK_GUI_WORKER", None)
                with mock.patch.object(sys.stderr, "isatty", return_value=True):
                    self.assertEqual(windows_no_window_kwargs(force=True), {"creationflags": fake_flag})
                    # Interactive Windows terminal CLI does NOT suppress parent console
                    self.assertEqual(windows_no_window_kwargs(force=False), {})
                # Non-TTY stderr (redirected/GUI) suppresses popup window
                with mock.patch.object(sys.stderr, "isatty", return_value=False):
                    self.assertEqual(windows_no_window_kwargs(force=False), {"creationflags": fake_flag})
            # Explicit GUI worker env always suppresses popup window
            with mock.patch.dict(os.environ, {"TAPE_DECK_GUI_WORKER": "1"}, clear=False), \
                 mock.patch.object(sys.stderr, "isatty", return_value=True):
                self.assertEqual(windows_no_window_kwargs(force=False), {"creationflags": fake_flag})

        # Non-Windows never adds creationflags
        with mock.patch.object(client_mod, "is_windows", return_value=False):
            self.assertEqual(windows_no_window_kwargs(force=True), {})
            self.assertEqual(windows_no_window_kwargs(force=False), {})

        # 2. run_native & start_service forward CREATE_NO_WINDOW + DEVNULL stdin in Windows GUI mode
        with tempfile.TemporaryDirectory(prefix="ace-win-hardening-") as tmp:
            paths = ProjectPaths.discover(Path(tmp) / "proj")
            paths.ensure_dirs()
            fake_bin = paths.acemusic_bin
            fake_bin.parent.mkdir(parents=True, exist_ok=True)
            fake_bin.write_text("#!/bin/sh\nexit 0\n", encoding="utf-8")
            fake_bin.chmod(0o755)
            mgr = AceMusicManager(paths=paths)

            class FakeProc:
                def wait(self, timeout=None):
                    return 0
                def poll(self):
                    return 0
                def terminate(self):
                    pass

            with mock.patch.object(client_mod, "is_windows", return_value=True), \
                 mock.patch.object(subprocess, "CREATE_NO_WINDOW", fake_flag, create=True), \
                 mock.patch.dict(os.environ, {"TAPE_DECK_GUI_WORKER": "1"}, clear=False), \
                 mock.patch.object(mgr, "detect_binary", return_value=fake_bin), \
                 mock.patch.object(mgr, "service_status", return_value={"running": False, "host": "http://127.0.0.1:23765"}), \
                 mock.patch("subprocess.run", return_value=subprocess.CompletedProcess([], 0, "", "")) as run_mock, \
                 mock.patch("subprocess.Popen", return_value=FakeProc()) as popen_mock:
                mgr.run_native(["hardware", "--json"], capture=True, check=False)
                self.assertEqual(run_mock.call_args.kwargs.get("creationflags"), fake_flag)
                self.assertEqual(run_mock.call_args.kwargs.get("stdin"), subprocess.DEVNULL)
                self.assertEqual(run_mock.call_args.kwargs.get("encoding"), "utf-8")
                mgr.run_native(["setup"], capture=False, check=False)
                self.assertEqual(run_mock.call_args.kwargs.get("creationflags"), fake_flag)
                self.assertEqual(run_mock.call_args.kwargs.get("stdin"), subprocess.DEVNULL)
                mgr.start_service(managed=True)
                self.assertEqual(popen_mock.call_args.kwargs.get("creationflags"), fake_flag)
                self.assertEqual(popen_mock.call_args.kwargs.get("stdin"), subprocess.DEVNULL)

        # 3. CLI registers and restores SIGBREAK when available (Windows console close)
        import contextlib
        import io
        import shutil
        sig_calls: list[tuple[int, object]] = []
        fake_sigbreak = 21

        def fake_signal(sig_num, handler):
            sig_calls.append((sig_num, handler))
            return "PREV_HANDLER"

        with mock.patch.object(cli_mod.signal, "SIGBREAK", fake_sigbreak, create=True), \
             mock.patch.object(cli_mod.signal, "signal", side_effect=fake_signal), \
             mock.patch.object(cli_mod.ProjectPaths, "discover", return_value=ProjectPaths.discover(ROOT)), \
             contextlib.redirect_stdout(io.StringIO()):
            rc = cli_mod.main(["presets", "--json"])
            self.assertEqual(rc, 0)
        sigbreak_events = [c for c in sig_calls if c[0] == fake_sigbreak]
        self.assertEqual(len(sigbreak_events), 2)
        self.assertEqual(sigbreak_events[1][1], "PREV_HANDLER")

        # 4. Electron main.cjs Windows hardening + JS syntax checks
        main_cjs_path = ROOT / "desktop" / "main.cjs"
        main_cjs = main_cjs_path.read_text(encoding="utf-8")
        self.assertIn("windowsHide: true", main_cjs)
        self.assertIn("taskkill", main_cjs)
        self.assertIn("TAPE_DECK_GUI_WORKER", main_cjs)
        self.assertIn("SIGBREAK", main_cjs)
        node_bin = shutil.which("node")
        if node_bin:
            chk = subprocess.run([node_bin, "--check", str(main_cjs_path)], capture_output=True, text=True)
            self.assertEqual(chk.returncode, 0, chk.stderr)


class SlassGearBrandingAndMigrationTests(unittest.TestCase):
    def test_tape_deck_is_the_only_cli(self) -> None:
        td_ver = subprocess.check_output([sys.executable, str(ROOT / "tape-deck"), "--version"], text=True).strip()
        self.assertIn("SG-03 Tape Deck", td_ver)
        self.assertIn("ACE-Music-V1-Flash", td_ver)
        self.assertIn(APP_VERSION, td_ver)
        self.assertFalse((ROOT / "acemusic-cli").exists())
        pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
        scripts = pyproject.split("[project.scripts]", 1)[1].split("[", 1)[0]
        self.assertEqual([line for line in scripts.splitlines() if line.strip()], ['tape-deck = "tape_deck.cli:main"'])

    def test_nearest_neighbor_icons_ico_and_skills_present(self) -> None:
        import struct

        icons_dir = ROOT / "desktop" / "branding" / "icons"
        for sz in (16, 32, 48, 64, 128, 256, 512):
            png = icons_dir / f"{sz}x{sz}.png"
            self.assertTrue(png.is_file(), f"Missing desktop icon: {png}")
            header = png.read_bytes()[:24]
            self.assertEqual(header[:8], b"\x89PNG\r\n\x1a\n")
            w, h = struct.unpack(">II", header[16:24])
            self.assertEqual((w, h), (sz, sz))
        self.assertFalse((icons_dir / "24x24.png").exists(), "Non-integer 24x24 icon must not exist")

        ico = (ROOT / "desktop" / "branding" / "icon.ico").read_bytes()
        _, ico_type, count = struct.unpack_from("<HHH", ico, 0)
        self.assertEqual(ico_type, 1)
        self.assertEqual(count, 6)
        self.assertTrue((ROOT / "desktop" / "public" / "favicon.svg").is_file())
        self.assertTrue((ROOT / "desktop" / "ui" / "assets" / "sg-03-unit-64.png").is_file())
        self.assertTrue((ROOT / "skills" / "tape-deck" / "SKILL.md").is_file())
        self.assertEqual([p.name for p in (ROOT / "skills").iterdir()], ["tape-deck"])

    def test_scheme_a_recipe_validation_and_offline_audio_guards(self) -> None:
        import hashlib
        from tape_deck.catalog import TemplateLibrary, validate_entry

        base_row = {
            "id": "case-recipe-check",
            "revision": 1,
            "kind": "template",
            "genre_key": "game-bgm",
            "genre": {"zh-CN": "游戏 BGM", "en": "Game BGM"},
            "variant": "featured",
            "title": {"zh-CN": "模块化案例", "en": "Modular Case"},
            "summary": {"zh-CN": "带原始积木配方", "en": "With original recipe"},
            "accent": "#10b981",
            "prompt": "Energetic chiptune adventure",
            "instrumental": True,
            "bpm": 136,
            "duration": 60,
        }
        # 1. Valid original modular recipe passes and strips unknown keys
        valid_row = {
            **base_row,
            "recipe": {
                "freePrompt": "Heroic adventure",
                "bpm": 136,
                "unknownMaliciousKey": {"nested": True},
                "globalBlocks": [
                    {"kind": "instrument", "value": "8-bit pulse wave lead", "role": "lead", "enabled": True}
                ],
                "stages": [
                    {"tag": "Intro", "enabled": True, "blocks": [], "customCue": "arpeggio", "lyrics": ""}
                ],
            },
        }
        cleaned = validate_entry(valid_row)
        self.assertIn("recipe", cleaned)
        self.assertNotIn("unknownMaliciousKey", cleaned["recipe"])
        self.assertEqual(len(cleaned["recipe"]["globalBlocks"]), 1)

        # 2. Oversized or malformed recipe is rejected
        with self.assertRaises(ValueError):
            validate_entry({**base_row, "recipe": {"freePrompt": "x" * 70000}})
        with self.assertRaises(ValueError):
            validate_entry({
                **base_row,
                "recipe": {
                    "globalBlocks": [{"kind": "instrument", "value": f"blk-{i}"} for i in range(49)],
                },
            })
        with self.assertRaises(ValueError):
            validate_entry({
                **base_row,
                "recipe": {"globalBlocks": [{"kind": "not-a-kind", "value": "foo"}]},
            })

        # 3. ensure_audio_record enforces enabled=False when uncached, yet serves already-cached SHA-256 file offline
        with tempfile.TemporaryDirectory() as tmp:
            lib = TemplateLibrary(Path(tmp), bundled_dir=None, enabled=False)
            payload = b"ID3-offline-cached-audio"
            digest = hashlib.sha256(payload).hexdigest()
            rec = {
                "sha256": digest,
                "size": len(payload),
                "format": "mp3",
                "path": f"/assets/music/{digest}.mp3",
                "filename": "test.mp3",
            }
            with self.assertRaisesRegex(ValueError, "disabled"):
                lib.ensure_audio_record(rec)
            # Pre-populate cache -> offline resolve succeeds
            cached_file = lib.cache_audio_dir / f"{digest}.mp3"
            cached_file.write_bytes(payload)
            self.assertEqual(lib.ensure_audio_record(rec), cached_file.resolve())
            # Invalid format or non-int size never crashes resolve_audio_record
            self.assertIsNone(lib.resolve_audio_record({**rec, "format": "exe"}))
            self.assertIsNone(lib.resolve_audio_record({**rec, "size": "not-a-number"}))


class VocalStyleProfileTests(unittest.TestCase):
    def test_audioset_vocal_index_has_all_verified_527_classes(self) -> None:
        from tape_deck.audio_tagger import AUDIOSET_VOCAL_INDEX

        expected = {
            14: "screaming",
            15: "whispering",
            27: "singing",
            28: "choir",
            30: "chant",
            32: "male-singing",
            33: "female-singing",
            34: "child-singing",
            36: "rapping",
            37: "humming",
            238: "opera",
            254: "vocal-music",
            255: "a-capella",
        }
        self.assertEqual(AUDIOSET_VOCAL_INDEX, expected)

    def test_vocal_profile_classification_archetypes(self) -> None:
        from tape_deck.audio_tagger import classify_vocal_profile

        # 1. Liturgical choir (wet-cathedral even if stereo_width is moderate)
        choir_prof = classify_vocal_profile(
            {"choir": 0.48, "chant": 0.24, "singing": 0.31},
            {"metrics": {"stereo_width": 0.20, "spectral_centroid_hz": 1350.0}},
        )
        self.assertIsNotNone(choir_prof)
        assert choir_prof is not None
        self.assertEqual(choir_prof["ensemble"], "choir")
        self.assertEqual(choir_prof["delivery"], "liturgical-chant")
        self.assertEqual(choir_prof["space"], "wet-cathedral")
        self.assertIn("choir", choir_prof["prompt_en"].lower())
        self.assertIn("合唱", choir_prof["prompt_zh"])
        self.assertIn("choir", choir_prof["sub_scores"])

        # 2. Ethereal operatic female soprano
        opera_prof = classify_vocal_profile(
            {"opera": 0.41, "female-singing": 0.29, "singing": 0.36},
            {"metrics": {"stereo_width": 0.22, "spectral_centroid_hz": 1950.0}},
        )
        self.assertIsNotNone(opera_prof)
        assert opera_prof is not None
        self.assertEqual(opera_prof["ensemble"], "female-solo")
        self.assertEqual(opera_prof["delivery"], "operatic-ethereal")
        self.assertEqual(opera_prof["space"], "wet-cathedral")
        self.assertIn("operatic", opera_prof["prompt_en"].lower())
        self.assertIn("美声", opera_prof["prompt_zh"])

        # 3. White-voice / gritty folk shout (dry close-mic)
        shout_prof = classify_vocal_profile(
            {"singing": 0.34, "female-singing": 0.27, "screaming": 0.21},
            {"metrics": {"stereo_width": 0.12, "spectral_centroid_hz": 2400.0, "crest_factor_db": 13.5}},
        )
        self.assertIsNotNone(shout_prof)
        assert shout_prof is not None
        self.assertEqual(shout_prof["ensemble"], "female-solo")
        self.assertEqual(shout_prof["delivery"], "gritty-shout-folk")
        self.assertEqual(shout_prof["space"], "dry-upfront")
        self.assertIn("close-mic", shout_prof["prompt_en"].lower())
        self.assertIn("呐喊", shout_prof["prompt_zh"])

        # 4. Intimate close-mic breathy whisper
        whisper_prof = classify_vocal_profile(
            {"singing": 0.22, "female-singing": 0.19, "whispering": 0.26},
            {"metrics": {"stereo_width": 0.11, "rms_dbfs": -19.5}},
        )
        self.assertIsNotNone(whisper_prof)
        assert whisper_prof is not None
        self.assertEqual(whisper_prof["ensemble"], "female-solo")
        self.assertEqual(whisper_prof["delivery"], "intimate-breathy")
        self.assertEqual(whisper_prof["space"], "dry-upfront")
        self.assertIn("breathy", whisper_prof["prompt_en"].lower())
        self.assertIn("气声", whisper_prof["prompt_zh"])

        # 5. Dry upfront soul-pop solo
        dry_solo_prof = classify_vocal_profile(
            {"singing": 0.46, "female-singing": 0.37, "vocal-music": 0.25},
            {"metrics": {"stereo_width": 0.10, "spectral_centroid_hz": 1600.0}},
        )
        self.assertIsNotNone(dry_solo_prof)
        assert dry_solo_prof is not None
        self.assertEqual(dry_solo_prof["ensemble"], "female-solo")
        self.assertEqual(dry_solo_prof["delivery"], "soul-pop-lead")
        self.assertEqual(dry_solo_prof["space"], "dry-upfront")
        self.assertIn("upfront dry", dry_solo_prof["prompt_en"].lower())
        self.assertIn("干声贴脸", dry_solo_prof["prompt_zh"])

        # 6. Balanced studio male rap flow
        rap_prof = classify_vocal_profile(
            {"rapping": 0.44, "male-singing": 0.12},
            {"metrics": {"stereo_width": 0.20}},
        )
        self.assertIsNotNone(rap_prof)
        assert rap_prof is not None
        self.assertEqual(rap_prof["ensemble"], "rap-spoken")
        self.assertEqual(rap_prof["delivery"], "rap-flow")
        self.assertEqual(rap_prof["space"], "studio-balanced")

    def test_vocal_profile_strict_gating_prevents_instrumental_false_positives(self) -> None:
        from tape_deck.audio_tagger import classify_vocal_profile

        # Secondary delivery modifiers below 0.35 without primary >= 0.16 must NOT trigger vocals
        noisy_inst = classify_vocal_profile(
            {"screaming": 0.28, "whispering": 0.24, "humming": 0.22, "singing": 0.08, "choir": 0.04},
            {"metrics": {"stereo_width": 0.20}},
        )
        self.assertIsNone(noisy_inst)

        # Solo secondary modifier >= 0.35 (e.g. intense screaming solo) IS allowed
        solo_scream = classify_vocal_profile(
            {"screaming": 0.41, "singing": 0.05},
            {"metrics": {"stereo_width": 0.13}},
        )
        self.assertIsNotNone(solo_scream)
        assert solo_scream is not None
        self.assertEqual(solo_scream["delivery"], "gritty-shout-folk")
        self.assertEqual(solo_scream["space"], "dry-upfront")

    def test_vocal_profile_flows_into_style_reverse_prompts(self) -> None:
        from tape_deck.audio_tagger import classify_vocal_profile
        from tape_deck.style_reverse import _synthesize_mir_prompts

        mir = {
            "recommended_mode": "instrumental",
            "duration_seconds": 90.0,
            "bpm": 108,
            "key_scale": "minor",
            "key_label": "D minor",
            "suggested_mode": "aeolian",
            "metrics": {"stereo_width": 0.11, "low_band_ratio": 0.35, "mid_band_ratio": 0.55, "high_band_ratio": 0.10},
            "descriptors": {"rhythm": "mid-groove", "brightness": "warm", "space": "dry", "dynamics": "expressive"},
        }
        profile = classify_vocal_profile(
            {"singing": 0.45, "female-singing": 0.38},
            mir,
        )
        assert profile is not None
        tagger_res = {
            "engine": "onnx-panns",
            "tags": [],
            "genres": [],
            "moods": [],
            "vocals": {
                "has_vocals": True,
                "confidence": 0.45,
                "label": "singing",
                "profile": profile,
            },
        }
        prompt_en, prompt_zh, _ = _synthesize_mir_prompts(mir, [], tagger_res)
        self.assertIn(profile["prompt_en"], prompt_en)
        self.assertNotIn("expressive vocal performance", prompt_en)
        self.assertIn(profile["prompt_zh"], prompt_zh)
        self.assertNotIn("含人声演唱", prompt_zh)

        # Instrumental fallback stays unchanged when has_vocals is False
        inst_en, inst_zh, _ = _synthesize_mir_prompts(
            mir,
            [],
            {"engine": "onnx-panns", "tags": [], "genres": [], "moods": [], "vocals": {"has_vocals": False, "confidence": 0.02, "label": None, "profile": None}},
        )
        self.assertTrue(inst_en.endswith("instrumental."))
        self.assertTrue(inst_zh.endswith("纯音乐（无人声）。"))

    def test_v83_locked_caption_and_acoustic_folk_invariants(self) -> None:
        from tape_deck.musician import PRESET_BY_ID, compile_musician_recipe

        for pid in ("70-kage-cyber-ninja-8bit", "73-witcher-slavic-white-voice"):
            p = PRESET_BY_ID[pid]
            self.assertTrue(p.get("lock_plan_caption"), f"{pid} must enforce lock_plan_caption=True")
            compiled = compile_musician_recipe(p, prompt_lang="en")
            opts = compiled["engine_options"]
            self.assertTrue(opts.get("plan_caption_prompt"), f"{pid} must set plan_caption_prompt=True")
            self.assertTrue(bool(opts.get("plan_caption")), f"{pid} must provide plan_caption")

        witcher = PRESET_BY_ID["73-witcher-slavic-white-voice"]
        compiled_witcher = compile_musician_recipe(witcher, prompt_lang="en")["prompt_en"].lower()
        self.assertNotIn("electronic", compiled_witcher)
        self.assertNotIn("synth", compiled_witcher)

        acg = PRESET_BY_ID["78-acg-rock-edm-vocal-anthem"]
        self.assertEqual(acg["bpm"], 144)
        self.assertIn("144 BPM", acg["summary"]["en"])
        self.assertIn("144 BPM", acg["summary"]["zh-CN"])


if __name__ == "__main__":
    unittest.main()
