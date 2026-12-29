"""Unit tests for the Hard-Spec QA Admission Gate (qa_gate.py and `cli qa`)."""

from __future__ import annotations

import io
import json
import os
import shutil
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
import sys
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tape_deck.catalog import sha256_file
from tape_deck.cli import main as cli_main
from tape_deck.client import AceMusicManager, ProjectPaths
from tape_deck.qa_gate import (
    REQUIRED_KNOWLEDGE_FILES,
    check_single_case,
    lint_prompt_and_recipe,
    resolve_qa_root,
    run_static_hard_gate,
)
from tape_deck.worker import _generate_fixture_wav


class PromptLinterTests(unittest.TestCase):
    def test_valid_instrumental_prompt_passes(self) -> None:
        lyrics = (
            "[Intro - crisp NES square-wave pickup]\n\n"
            "[Theme A - catchy primary 8-bit melody, triangle bass]\n\n"
            "[Theme B - playful countermelody and fast arpeggios]\n\n"
            "[Bridge - brief atmospheric key shift]\n\n"
            "[Theme A Reprise - full layered 8-bit climax]\n\n"
            "[Outro - clean loop turnaround]"
        )
        res = lint_prompt_and_recipe(
            "Virtuoso 8-bit NES chiptune adventure theme led by square-wave lead, triangle bass, crisp noise drums, instrumental.",
            lyrics=lyrics,
            duration=75,
            creation_mode="instrumental",
            bpm=132,
            keyscale="C major",
        )
        self.assertTrue(res["passed"], res)
        self.assertGreaterEqual(res["score"], 95.0)
        self.assertEqual(res["grade"], "S")
        self.assertEqual(res["issues"], [])

    def test_valid_vocal_prompt_passes(self) -> None:
        lyrics = (
            "[Intro - shimmering Juno synth arpeggio]\n\n"
            "[Verse 1 - intimate female lead vocal]\n"
            "City lights are melting into silver rain\n"
            "Every midnight echo softly calls your name\n\n"
            "[Pre-Chorus - rising synth pads]\n"
            "Hold my hand before the skyline fades away\n"
            "We are brighter than the dawn of yesterday\n\n"
            "[Chorus 1 - full synth-pop arrangement]\n"
            "Stay with me until the neon fades to gold\n"
            "Dancing on the skyline, never growing old\n\n"
            "[Verse 2 - groovier bassline]\n"
            "Static on the radio begins to clear\n"
            "Every distant dream is suddenly right here\n\n"
            "[Chorus 2 - wide high-energy chorus]\n"
            "Stay with me until the neon fades to gold\n"
            "Dancing on the skyline, never growing old\n\n"
            "[Bridge - stripped-back pad breakdown]\n"
            "Even if the city sleeps beneath the tide\n"
            "I will keep this burning frequency alive\n\n"
            "[Final Chorus - soaring climactic chorus]\n"
            "Stay with me until the neon fades to gold\n"
            "Dancing on the skyline, never growing old\n\n"
            "[Outro - warm synth fade]"
        )
        res = lint_prompt_and_recipe(
            "Modern sparkling synth-pop featuring bright expressive female lead vocals, lush Juno pads, warm pulsing analog bass, punchy drums.",
            lyrics=lyrics,
            duration=135,
            creation_mode="vocal",
            bpm=118,
            keyscale="A major",
        )
        self.assertTrue(res["passed"], res)
        self.assertGreaterEqual(res["score"], 95.0)
        self.assertEqual(res["issues"], [])

    def test_valid_sfx_with_negated_melody_passes(self) -> None:
        res = lint_prompt_and_recipe(
            "Massive Hollywood movie trailer sub-bass impact boom and dark brass braam sound effect, "
            "pure sound effect design, no musical melody or rhythm loop.",
            duration=4.0,
            creation_mode="sfx",
        )
        self.assertTrue(res["passed"], res)
        self.assertGreaterEqual(res["score"], 95.0)
        self.assertEqual(res["issues"], [])

    def test_vague_prompt_fails(self) -> None:
        res = lint_prompt_and_recipe("nice music", creation_mode="instrumental")
        self.assertFalse(res["passed"])
        self.assertLess(res["score"], 80.0)
        self.assertTrue(any("vague" in i.lower() for i in res["issues"]))

    def test_shorthand_chorus_x2_fails(self) -> None:
        lyrics = (
            "[Intro]\n\n"
            "[Verse 1]\n"
            "Walking down the empty midnight street\n"
            "Echoes follow every quiet beat\n\n"
            "[Chorus x2]\n"
            "Shine into the morning light tonight\n"
            "Everything is glowing warm and bright\n\n"
            "[Outro]"
        )
        res = lint_prompt_and_recipe(
            "Warm indie pop ballad featuring tender female vocals, acoustic guitar, soft snare, and electric bass.",
            lyrics=lyrics,
            duration=45,
            creation_mode="vocal",
            bpm=96,
        )
        self.assertFalse(res["passed"])
        self.assertTrue(any("shorthand" in i.lower() for i in res["issues"]))

    def test_30s_with_10_sections_mismatch_fails_when_structure_enforced_and_passes_plain_instrumental(self) -> None:
        ten_vocal_sections = "\n\n".join(
            [
                "[Intro]",
                "[Verse 1]\nCity lights are shining bright tonight",
                "[Pre-Chorus]\nHold my hand and watch the skyline glow",
                "[Chorus 1]\nDancing till the morning fades to gold",
                "[Verse 2]\nEchoes drifting softly through the rain",
                "[Pre-Chorus]\nNever let the midnight slip away",
                "[Chorus 2]\nDancing till the morning fades to gold",
                "[Bridge]\nEven when the stars begin to fall",
                "[Final Chorus]\nDancing till the morning fades to gold",
                "[Outro]",
            ]
        )
        # 1. Vocal mode strictly enforces Rule 2 section-vs-duration fit
        res_vocal = lint_prompt_and_recipe(
            "Modern sparkling synth-pop featuring bright expressive female lead vocals, lush Juno pads, warm pulsing analog bass, punchy drums.",
            lyrics=ten_vocal_sections,
            duration=30,
            creation_mode="vocal",
            bpm=118,
        )
        self.assertFalse(res_vocal["passed"], res_vocal)
        self.assertTrue(any("mismatch" in i.lower() for i in res_vocal["issues"]))
        self.assertEqual(res_vocal["metrics"]["structure_fit"]["status"], "too_short_for_structure")
        self.assertTrue(res_vocal["metrics"]["structure_fit"]["structure_enforced"])

        ten_bracket_only = "\n\n".join(
            [
                "[Intro]",
                "[Verse 1]",
                "[Pre-Chorus]",
                "[Chorus 1]",
                "[Verse 2]",
                "[Pre-Chorus]",
                "[Chorus 2]",
                "[Bridge]",
                "[Final Chorus]",
                "[Outro]",
            ]
        )
        # 2. Instrumental WITH explicit ABC score enforces bar-based fit (60 bars @ 110 BPM ~= 131s)
        long_score_60_bars = "X:1\nM:4/4\nQ:1/4=110\nK:C\n" + "|CDEF GABc" * 60 + "|"
        res_scored = lint_prompt_and_recipe(
            "Cinematic epic symphony orchestra with sweeping strings, heroic French horns, and booming timpani, instrumental.",
            lyrics=ten_bracket_only,
            duration=30,
            creation_mode="instrumental",
            bpm=110,
            score_abc=long_score_60_bars,
        )
        self.assertFalse(res_scored["passed"], res_scored)
        self.assertEqual(res_scored["metrics"]["structure_fit"]["status"], "too_short_for_structure")
        self.assertTrue(res_scored["metrics"]["structure_fit"]["structure_enforced"])

        # 3. Plain instrumental WITHOUT explicit score emits soft advisory (never falsely fails lint!)
        res_inst_dense = lint_prompt_and_recipe(
            "Cinematic epic symphony orchestra with sweeping strings, heroic French horns, and booming timpani, instrumental.",
            lyrics=ten_bracket_only,
            duration=30,
            creation_mode="instrumental",
            bpm=110,
        )
        self.assertTrue(res_inst_dense["passed"], res_inst_dense)
        self.assertEqual(res_inst_dense["score"], 100.0)
        self.assertEqual(res_inst_dense["issues"], [])
        self.assertTrue(
            any("Arrangement density advisory" in w for w in res_inst_dense["warnings"]),
            res_inst_dense["warnings"],
        )
        self.assertEqual(res_inst_dense["metrics"]["structure_fit"]["status"], "too_short_for_structure")
        self.assertEqual(res_inst_dense["metrics"]["structure_fit"]["severity"], "advisory")
        self.assertFalse(res_inst_dense["metrics"]["structure_fit"]["structure_enforced"])

        res_inst_sparse = lint_prompt_and_recipe(
            "Cinematic epic symphony orchestra with sweeping strings, heroic French horns, and booming timpani, instrumental.",
            lyrics="[Intro]\n\n[Main Theme]\n\n[Outro]",
            duration=120,
            creation_mode="instrumental",
            bpm=110,
        )
        self.assertTrue(res_inst_sparse["passed"], res_inst_sparse)
        self.assertEqual(res_inst_sparse["score"], 100.0)
        self.assertEqual(res_inst_sparse["issues"], [])
        self.assertTrue(
            any("Arrangement density advisory" in w for w in res_inst_sparse["warnings"]),
            res_inst_sparse["warnings"],
        )
        self.assertEqual(res_inst_sparse["metrics"]["structure_fit"]["status"], "too_long_for_structure")
        self.assertEqual(res_inst_sparse["metrics"]["structure_fit"]["severity"], "advisory")
        self.assertFalse(res_inst_sparse["metrics"]["structure_fit"]["structure_enforced"])

        # 4. Plain instrumental STILL rejects <12s (music_too_short)
        res_inst_short = lint_prompt_and_recipe(
            "Cinematic epic symphony orchestra with sweeping strings, heroic French horns, and booming timpani, instrumental.",
            lyrics="[Intro]\n\n[Outro]",
            duration=8,
            creation_mode="instrumental",
            bpm=110,
        )
        self.assertFalse(res_inst_short["passed"], res_inst_short)
        self.assertEqual(res_inst_short["metrics"]["structure_fit"]["status"], "music_too_short")

    def test_sfx_too_long_fails(self) -> None:
        res = lint_prompt_and_recipe(
            "Massive cinematic explosion shockwave blast with deep sub punch, no melody.",
            duration=15.0,
            creation_mode="sfx",
        )
        self.assertFalse(res["passed"])
        self.assertTrue(any("10.0s" in i for i in res["issues"]))

    def test_sfx_with_unnegated_melody_fails(self) -> None:
        res = lint_prompt_and_recipe(
            "Dramatic cinema impact boom with cheerful catchy melody and chorus hook.",
            duration=3.5,
            creation_mode="sfx",
        )
        self.assertFalse(res["passed"])
        self.assertTrue(any("melodic" in i.lower() for i in res["issues"]))

    def test_contradiction_drumless_and_heavy_drum_kit_fails(self) -> None:
        res = lint_prompt_and_recipe(
            "Peaceful drumless space ambient soundscape anchored by a heavy drum kit and punchy snare, instrumental.",
            duration=60,
            creation_mode="instrumental",
            bpm=80,
        )
        self.assertFalse(res["passed"])
        self.assertTrue(any("contradictory" in i.lower() for i in res["issues"]))

    def test_instrumental_non_bracket_filler_lines_fail_rule3_zxx_safety(self) -> None:
        res = lint_prompt_and_recipe(
            "Warm studio grand piano and cello chamber instrumental with intimate wooden room acoustics.",
            lyrics="[Intro]\n...\n[Outro]",
            duration=60,
            creation_mode="instrumental",
            bpm=92,
            keyscale="D minor",
        )
        self.assertFalse(res["passed"], res)
        self.assertLessEqual(res["score"], 75.0)
        self.assertTrue(any("zxx" in i.lower() or "non-bracket" in i.lower() for i in res["issues"]), res["issues"])

    def test_lint_forwards_timesignature_for_6_8_abc_score(self) -> None:
        # 24 bars in 6/8 at 120 BPM = 3 quarter-note beats/bar * 24 * 60 / 120 = 36s (fits 36s cleanly, NOT 72s!)
        score_6_8 = "X:1\nM:6/8\nL:1/16\nQ:1/4=120\nK:Dm\n" + "|D4 F2 A4 d2" * 24 + "|]"
        res_ok = lint_prompt_and_recipe(
            "Celtic acoustic folk jig led by tin whistle, Irish bouzouki, and bodhran frame drum, instrumental.",
            lyrics="[Intro]\n\n[Theme A]\n\n[Outro]",
            duration=36,
            creation_mode="instrumental",
            bpm=120,
            timesignature="6/8",
            score_abc=score_6_8,
        )
        self.assertTrue(res_ok["passed"], res_ok)
        self.assertEqual(res_ok["metrics"]["structure_fit"]["status"], "ok")
        self.assertIn("24 bars", res_ok["metrics"]["structure_fit"]["en"])

    def test_vocal_overloaded_line_warns_and_bpm_oob_fails(self) -> None:
        long_zh = "青石小巷细雨轻落屋檐一盏灯火照亮旧日诗篇万里山河归途漫漫长夜难眠"
        lyrics = f"[Intro]\n\n[Verse 1]\n{long_zh}\n\n[Chorus 1]\n{long_zh}\n\n[Outro]"
        res = lint_prompt_and_recipe(
            "Mandarin guofeng pop ballad with expressive female vocal, guzheng, dizi flute, and warm strings.",
            lyrics=lyrics,
            duration=45,
            creation_mode="vocal",
            bpm=300,
        )
        self.assertFalse(res["passed"])
        self.assertTrue(any("overloaded" in w.lower() for w in res["warnings"]))
        self.assertTrue(any("bpm" in i.lower() for i in res["issues"]))

    def test_sfx_negated_en_variants_pass(self) -> None:
        prompts = [
            "Crisp sci-fi plasma blast impact sound effect, non-melodic, non-musical, pure foley.",
            "Deep metallic door slam echo boom, melody-free and music-free cinema foley.",
            "Cinematic sub-bass whoosh riser sound effect, no music, melody, or vocals.",
            "Heavy thunder crack explosion foley, no drum groove, no hip-hop beat, without catchy hook.",
        ]
        for p in prompts:
            res = lint_prompt_and_recipe(p, duration=3.5, creation_mode="sfx")
            self.assertTrue(res["passed"], f"Expected PASS for '{p}', got: {res}")
            self.assertEqual(res["issues"], [], f"Unexpected issues for '{p}': {res['issues']}")

    def test_sfx_unnegated_chinese_melodic_fails(self) -> None:
        res = lint_prompt_and_recipe(
            "爆炸重击音效，带欢快歌曲旋律和副歌",
            duration=3.5,
            creation_mode="sfx",
        )
        self.assertFalse(res["passed"], res)
        self.assertTrue(any("melodic" in i.lower() for i in res["issues"]))

        # Negated Chinese melodic SFX passes cleanly
        res_ok = lint_prompt_and_recipe(
            "震撼电影级爆炸重击音效与次低音冲击，纯拟音，无旋律、不含歌曲与副歌。",
            duration=3.5,
            creation_mode="sfx",
        )
        self.assertTrue(res_ok["passed"], res_ok)

    def test_concise_chinese_prompt_passes_cjk_weighting(self) -> None:
        res = lint_prompt_and_recipe(
            "温暖治愈的夏日海边流行歌",
            duration=60,
            creation_mode="instrumental",
        )
        self.assertTrue(res["passed"], res)
        self.assertEqual(res["issues"], [])

    def test_music_duration_zero_and_over_600_fail(self) -> None:
        prompt = "Warm lo-fi hip hop study beat with Rhodes piano, dusty boom-bap drums, and vinyl crackle, instrumental."
        res_zero = lint_prompt_and_recipe(prompt, duration=0, creation_mode="instrumental")
        self.assertFalse(res_zero["passed"], res_zero)
        self.assertTrue(any("duration" in i.lower() for i in res_zero["issues"]))

        res_huge = lint_prompt_and_recipe(prompt, duration=999, creation_mode="instrumental")
        self.assertFalse(res_huge["passed"], res_huge)
        self.assertTrue(any("600" in i for i in res_huge["issues"]))

    def test_shorthand_chorus_2_times_unicode_fails(self) -> None:
        lyrics = (
            "[Intro]\n\n"
            "[Verse 1]\n"
            "Walking down the empty midnight street\n\n"
            "[Chorus 2×]\n"
            "Shine into the morning light tonight\n\n"
            "[Outro]"
        )
        res = lint_prompt_and_recipe(
            "Warm indie pop ballad featuring tender female vocals, acoustic guitar, soft snare, and electric bass.",
            lyrics=lyrics,
            duration=60,
            creation_mode="vocal",
            bpm=96,
        )
        self.assertFalse(res["passed"], res)
        self.assertTrue(any("shorthand" in i.lower() for i in res["issues"]))


class StaticHardGateTests(unittest.TestCase):
    def test_static_hard_gate_passes_on_repo_without_knowledge_flag(self) -> None:
        res = run_static_hard_gate(ROOT, check_knowledge=False)
        self.assertTrue(res["passed"], json.dumps(res, ensure_ascii=False, indent=2))
        self.assertEqual(res["score"], 100.0)
        check_ids = [c["id"] for c in res["checks"]]
        self.assertEqual(
            check_ids,
            [
                "tier1_catalog_audit",
                "preset_lyrics_and_sfx_rules",
                "showcase_catalog_integrity",
                "default_prompt_lint_pass",
                "section_restoration_fidelity_gate",
            ],
        )

    def test_static_hard_gate_detects_missing_knowledge_docs_in_temp_dir(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ace-qa-gate-") as tmp:
            tmp_root = Path(tmp)
            # Copy showcase catalog & audio so only knowledge docs fail
            shutil.copytree(ROOT / "examples" / "showcase", tmp_root / "examples" / "showcase")

            res = run_static_hard_gate(tmp_root, check_knowledge=True)
            self.assertFalse(res["passed"])
            k_check = next(c for c in res["checks"] if c["id"] == "knowledge_and_qa_spec_integrity")
            self.assertFalse(k_check["passed"])
            self.assertEqual(len(k_check["errors"]), len(REQUIRED_KNOWLEDGE_FILES))

            # Now populate all 6 required docs, with bare inline `https://` tokens + only 2 real citations -> still fails
            for rel in REQUIRED_KNOWLEDGE_FILES:
                fp = tmp_root / rel
                fp.parent.mkdir(parents=True, exist_ok=True)
                fp.write_text("# Doc\n" + ("Authoritative specification text. " * 6), encoding="utf-8")
            (tmp_root / "docs/knowledge/04_SOURCES_AND_CITATIONS.md").write_text(
                "# Sources\n"
                "Must include canonical `https://` URLs like `https://` and `https://localhost`.\n"
                "- https://example.com/1\n"
                "- https://example.com/2\n"
                + ("reference text " * 10),
                encoding="utf-8",
            )
            res_low_cite = run_static_hard_gate(tmp_root, check_knowledge=True)
            k_low = next(c for c in res_low_cite["checks"] if c["id"] == "knowledge_and_qa_spec_integrity")
            self.assertFalse(k_low["passed"])
            self.assertEqual(k_low["details"]["https_citations"], 2)
            self.assertTrue(any("citations" in e.lower() for e in k_low["errors"]))

            # Add >= 5 canonical https:// citations -> entire static hard gate passes 100/100!
            (tmp_root / "docs/knowledge/04_SOURCES_AND_CITATIONS.md").write_text(
                "# Sources\n"
                + "\n".join(f"- https://example.org/source-{i}" for i in range(1, 7))
                + "\n"
                + ("Verified canonical primary source documentation. " * 6),
                encoding="utf-8",
            )
            res_ok = run_static_hard_gate(tmp_root, check_knowledge=True)
            self.assertTrue(res_ok["passed"], res_ok["errors"])
            self.assertEqual(res_ok["score"], 100.0)

    def test_static_hard_gate_catches_stale_audio_duration_mismatch(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ace-qa-dur-") as tmp:
            tmp_root = Path(tmp)
            audio_dir = tmp_root / "examples" / "showcase" / "audio"
            audio_dir.mkdir(parents=True)
            short_wav = audio_dir / "fake_stale.wav"
            _generate_fixture_wav(short_wav, duration=2.0)
            catalog_payload = {
                "schema": "acemusic.template-library",
                "version": 1,
                "entries": [
                    {
                        "id": "stale-test-track",
                        "revision": 1,
                        "kind": "showcase",
                        "genre_index": 1,
                        "genre_key": "8bit-bgm",
                        "genre": {"zh-CN": "测试", "en": "Test"},
                        "title": {"zh-CN": "测试曲", "en": "Test Track"},
                        "summary": {"zh-CN": "测试", "en": "Test"},
                        "variant": "generic",
                        "prompt": "Classic upbeat 8-bit chiptune video game music, instrumental.",
                        "lyrics": "",
                        "instrumental": True,
                        "duration": 90,
                        "bpm": 120,
                        "keyscale": "C major",
                        "audio": {
                            "sha256": sha256_file(short_wav),
                            "size": short_wav.stat().st_size,
                            "format": "wav",
                            "path": f"/assets/music/{sha256_file(short_wav)}.wav",
                            "filename": "fake_stale.wav",
                        },
                    }
                ],
            }
            (tmp_root / "examples" / "showcase" / "catalog.json").write_text(
                json.dumps(catalog_payload, indent=2), encoding="utf-8"
            )
            res = run_static_hard_gate(tmp_root, check_knowledge=False)
            self.assertFalse(res["passed"])
            c3 = next(c for c in res["checks"] if c["id"] == "showcase_catalog_integrity")
            self.assertFalse(c3["passed"])
            self.assertTrue(any("duration mismatch" in e.lower() for e in c3["errors"]))


class SingleCaseAndCliTests(unittest.TestCase):
    def setUp(self) -> None:
        self.mgr = AceMusicManager(paths=ProjectPaths.discover(ROOT))
        # cli_main resolves the data folder; keep it off the developer's real home.
        home = tempfile.TemporaryDirectory(prefix="tape-deck-qa-home-")
        self.addCleanup(home.cleanup)
        env = mock.patch.dict(os.environ, {"TAPE_DECK_HOME": home.name})
        env.start()
        self.addCleanup(env.stop)

    def test_resolve_qa_root_falls_back_from_non_repo_home_dir(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ace-home-nonrepo-") as tmp:
            resolved = resolve_qa_root(Path(tmp))
            self.assertTrue((resolved / "examples" / "showcase" / "catalog.json").is_file())

    def test_check_single_case_wav_works_without_ffmpeg(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ace-qa-wav-") as tmp:
            wav_path = Path(tmp) / "boom.wav"
            _generate_fixture_wav(wav_path, duration=4.0)
            with mock.patch("shutil.which", return_value=None):
                res = check_single_case(self.mgr, "37-sfx-cinema-boom-braam", audio_path=wav_path)
            self.assertEqual(res["creation_mode"], "sfx")
            self.assertTrue(res["lint"]["passed"], res)
            self.assertIsNotNone(res["evaluation"], res)
            self.assertNotEqual(res["evaluation"].get("error"), "invalid_audio")
            self.assertGreater(res["evaluation"]["total_score"], 0.0)

    def test_check_single_case_bundled_music_showcase_no_gpu(self) -> None:
        if not shutil.which("ffmpeg"):
            self.skipTest("ffmpeg required to decode bundled MP3")
        res = check_single_case(self.mgr, "01-8bit-bgm-generic")
        self.assertTrue(res["passed"], res)
        self.assertEqual(res["kind"], "showcase")
        self.assertTrue(res["lint"]["passed"])
        self.assertIsNotNone(res["evaluation"])
        self.assertGreaterEqual(res["evaluation"]["total_score"], 90.0)
        self.assertIn(res["evaluation"]["grade"], ("S", "A"))

    def test_check_single_case_bundled_sfx_showcase_no_gpu(self) -> None:
        if not shutil.which("ffmpeg"):
            self.skipTest("ffmpeg required to decode bundled MP3")
        res = check_single_case(self.mgr, "37-sfx-cinema-boom-braam")
        self.assertTrue(res["passed"], res)
        self.assertEqual(res["creation_mode"], "sfx")
        self.assertTrue(res["lint"]["passed"])
        self.assertIsNotNone(res["evaluation"])
        self.assertGreaterEqual(res["evaluation"]["total_score"], 90.0)
        self.assertIn(res["evaluation"]["grade"], ("S", "A"))

    def test_check_single_case_unknown_id_fails(self) -> None:
        res = check_single_case(self.mgr, "does-not-exist-999")
        self.assertFalse(res["passed"])
        self.assertIn("Unknown case id", res.get("error", ""))

    def test_cli_qa_check_prompt_exit_codes(self) -> None:
        buf_ok = io.StringIO()
        with redirect_stdout(buf_ok):
            rc_ok = cli_main([
                "qa", "check-prompt",
                "Warm lo-fi hip hop study beat with dusty Rhodes piano, boom-bap drums, and vinyl crackle, instrumental.",
                "--mode", "instrumental",
                "--duration", "60",
                "--bpm", "78",
                "--key", "F major",
                "--json",
            ])
        self.assertEqual(rc_ok, 0)
        data_ok = json.loads(buf_ok.getvalue())
        self.assertTrue(data_ok["passed"])

        buf_fail = io.StringIO()
        with redirect_stdout(buf_fail):
            rc_fail = cli_main([
                "qa", "check-prompt",
                "Drumless ambient drone with heavy drum kit and punchy snare.",
                "--mode", "instrumental",
                "--duration", "60",
                "--json",
            ])
        self.assertEqual(rc_fail, 1)
        data_fail = json.loads(buf_fail.getvalue())
        self.assertFalse(data_fail["passed"])

    def test_cli_qa_check_case_exit_code_zero(self) -> None:
        if not shutil.which("ffmpeg"):
            self.skipTest("ffmpeg required to decode bundled MP3")
        buf = io.StringIO()
        with redirect_stdout(buf):
            rc = cli_main(["qa", "check-case", "--id", "37-sfx-cinema-boom-braam", "--json"])
        self.assertEqual(rc, 0)
        payload = json.loads(buf.getvalue())
        self.assertTrue(payload["passed"])
        self.assertGreaterEqual(payload["evaluation"]["total_score"], 90.0)

    def test_qa_reverse_rubric_and_cli_check_reverse(self) -> None:
        from tape_deck.qa_reverse import (
            REVERSE_BENCHMARK_CASES,
            extract_instrument_families,
            score_reverse_benchmark_case,
        )

        # Family extraction handles plural drums & strips explicit negations
        self.assertEqual(
            extract_instrument_families(["crisp 8-bit drums", "soaring alto saxophone", "drumless pad"]),
            {"chip", "drums", "sax", "synth"},
        )
        self.assertNotIn("drums", extract_instrument_families("drumless ambient pad with no drums"))

        # Perfect CityPop case scores 100.0 S; forbidden cross-genre hit deducts cleanly
        cp_case = next(c for c in REVERSE_BENCHMARK_CASES if c["id"] == "bench-11-citypop-v2")
        perfect_res = {
            "analyzer": "onnx-tagger+mir",
            "tagger_engine": "onnx-panns",
            "bpm": 112,
            "key_label": "F major",
            "key_scale": "major",
            "recommended_duration": 90,
            "top_presets": [{"preset_id": "44-citypop-tokyo-sunset", "category": "pop-rock-vocal", "similarity": 99}],
            "detected_instruments": [
                "expressive saxophone", "punchy brass horn", "Yamaha DX7 electric piano",
                "clean chorus guitar", "slap bass", "crisp studio drums",
            ],
            "prompt_en": (
                "1980s Tokyo CityPop at 112 BPM in F major with expressive saxophone, punchy brass horn, "
                "Yamaha DX7 electric piano, clean chorus guitar, slap bass, and crisp studio drums, instrumental."
            ),
            "suggested_lyrics": "[Intro]\n\n[Verse 1]\n\n[Chorus 1]\n\n[Bridge]\n\n[Final Chorus]\n\n[Outro]",
            "vocal_detection": {"has_vocals": False, "confidence": 0.01, "label": None},
            "detected_genres": [{"key": "jazz", "confidence": 0.2}],
            "detected_moods": [],
        }
        scored = score_reverse_benchmark_case(cp_case, perfect_res)
        self.assertEqual(scored["total_score"], 100.0)
        self.assertEqual(scored["grade"], "S")
        self.assertEqual(scored["details"]["forbidden_hits"], [])

        # Inject forbidden chip instrument into CityPop -> penalized
        bad_res = dict(perfect_res)
        bad_res["detected_instruments"] = list(perfect_res["detected_instruments"]) + ["8-bit chiptune square-wave"]
        scored_bad = score_reverse_benchmark_case(cp_case, bad_res)
        self.assertIn("chip", scored_bad["details"]["forbidden_hits"])
        self.assertLess(scored_bad["breakdown"]["instrument_f1_35"], 35.0)

        # CLI `qa check-reverse --json` runs cleanly in fallback mode (real 14-track audio decode)
        if shutil.which("ffmpeg"):
            with tempfile.TemporaryDirectory(prefix="ace-no-onnx-") as empty_models:
                # Default qa check-reverse enforces mandatory ONNX and fails when model is absent
                buf_strict = io.StringIO()
                with redirect_stdout(buf_strict):
                    rc_strict = cli_main([
                        "qa", "check-reverse",
                        "--root", str(ROOT),
                        "--models-dir", empty_models,
                        "--json",
                    ])
                self.assertEqual(rc_strict, 1)
                rep_strict = json.loads(buf_strict.getvalue())
                self.assertFalse(rep_strict["passed"])
                self.assertTrue(rep_strict["require_onnx"])

                # Explicit --allow-fallback exercises zero-dep builtin-acoustic fallback cleanly
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = cli_main([
                        "qa", "check-reverse",
                        "--root", str(ROOT),
                        "--models-dir", empty_models,
                        "--allow-fallback",
                        "--json",
                    ])
                self.assertEqual(rc, 0)
                rep = json.loads(buf.getvalue())
                self.assertTrue(rep["passed"])
                self.assertTrue(rep["allow_fallback"])
                self.assertEqual(rep["engine_mode"], "builtin-acoustic+mir")
                self.assertEqual(len(rep["cases"]), len(REVERSE_BENCHMARK_CASES))

        # Fast mocked unit tests covering all 3 `--require-onnx` states (0/13, partial 12/13 + SFX mask guard, full 13/13)
        case_by_file = {c["audio_file"]: c for c in REVERSE_BENCHMARK_CASES}
        fam_sample = {
            "chip": "8-bit square-wave",
            "piano": "acoustic grand piano",
            "guitar": "clean electric guitar",
            "bass": "electric bass",
            "drums": "crisp drums",
            "brass": "punchy brass horn",
            "sax": "expressive saxophone",
            "strings": "lush strings",
            "woodwind": "bamboo flute",
            "plucked-folk": "plucked guzheng",
            "synth": "analog synth pad",
            "mallet": "wooden marimba",
        }

        def _make_mock_analyzer(fallback_ids: set[str], sfx_misclass_onnx: bool = False):
            def _fake_analyze(ap: Path, **_kw: object) -> dict[str, object]:
                c = case_by_file[ap.name]
                if c.get("expect_sfx"):
                    return {
                        "analyzer": "local-mir",
                        "tagger_engine": "onnx-panns" if sfx_misclass_onnx else "skipped-sfx",
                        "recommended_mode": "sfx",
                        "duration_seconds": 3.5,
                        "top_presets": [{"preset_id": "37-sfx-cinema-boom-braam", "category": "sfx-cinema-film", "similarity": 99}],
                        "prompt_en": "Massive Hollywood trailer sub-bass impact boom, pure foley, no musical melody or rhythm loop.",
                    }
                engine = "builtin-acoustic" if c["id"] in fallback_ids else "onnx-panns"
                insts = [fam_sample[f] for f in c["expected_families"]]
                pid = (c.get("expected_preset_ids") or ["01-8bit-virtuoso"])[0]
                cat = c["expected_categories"][0]
                return {
                    "analyzer": "onnx-tagger+mir" if engine == "onnx-panns" else "local-mir",
                    "tagger_engine": engine,
                    "recommended_mode": "instrumental",
                    "bpm": c["gt_bpm"],
                    "key_label": c["gt_key"],
                    "key_scale": "minor" if "minor" in c["gt_key"].lower() else "major",
                    "recommended_duration": 90,
                    "top_presets": [{"preset_id": pid, "category": cat, "similarity": 99}],
                    "detected_instruments": insts,
                    "prompt_en": f"Studio arrangement at {c['gt_bpm']} BPM in {c['gt_key']} with {', '.join(insts)}, instrumental.",
                    "suggested_lyrics": "[Intro]\n\n[Theme A]\n\n[Bridge]\n\n[Outro]",
                    "vocal_detection": {"has_vocals": bool(c.get("expect_vocal")), "confidence": 0.4 if c.get("expect_vocal") else 0.01},
                    "detected_genres": [{"key": "electronic", "confidence": 0.3}],
                    "detected_moods": [],
                }
            return _fake_analyze

        # State 1: 0/13 ONNX -> FAIL (exit 1)
        all_music_ids = {c["id"] for c in REVERSE_BENCHMARK_CASES if not c.get("expect_sfx")}
        with mock.patch("tape_deck.qa_reverse.analyze_reference_audio", side_effect=_make_mock_analyzer(all_music_ids)):
            buf_none = io.StringIO()
            with redirect_stdout(buf_none):
                rc_none = cli_main(["qa", "check-reverse", "--root", str(ROOT), "--require-onnx", "--json"])
        self.assertEqual(rc_none, 1)
        rep_none = json.loads(buf_none.getvalue())
        self.assertFalse(rep_none["passed"])
        self.assertEqual(rep_none["onnx_music_coverage"], "0/13")
        self.assertTrue(any("--require-onnx" in e for e in rep_none["errors"]))

        # State 2: 12/13 ONNX + 1 music fallback even if SFX falsely tagged onnx-panns -> MUST FAIL (no silent mask!)
        with mock.patch(
            "tape_deck.qa_reverse.analyze_reference_audio",
            side_effect=_make_mock_analyzer({"bench-06-guofeng-traditional"}, sfx_misclass_onnx=True),
        ):
            buf_part = io.StringIO()
            with redirect_stdout(buf_part):
                rc_part = cli_main(["qa", "check-reverse", "--root", str(ROOT), "--require-onnx", "--json"])
        self.assertEqual(rc_part, 1)
        rep_part = json.loads(buf_part.getvalue())
        self.assertFalse(rep_part["passed"])
        self.assertEqual(rep_part["onnx_music_coverage"], "12/13")
        self.assertTrue(any("bench-06-guofeng-traditional" in e for e in rep_part["errors"]))

        # State 3: 13/13 ONNX + SFX skipped-sfx -> PASS (exit 0)
        with mock.patch("tape_deck.qa_reverse.analyze_reference_audio", side_effect=_make_mock_analyzer(set())):
            buf_full = io.StringIO()
            with redirect_stdout(buf_full):
                rc_full = cli_main(["qa", "check-reverse", "--root", str(ROOT), "--require-onnx", "--json"])
        self.assertEqual(rc_full, 0)
        rep_full = json.loads(buf_full.getvalue())
        self.assertTrue(rep_full["passed"])
        self.assertEqual(rep_full["onnx_music_coverage"], "13/13")
        self.assertEqual(rep_full["errors"], [])

    def test_v72_catalog_loop_mode_and_showcase_metadata(self) -> None:
        from tape_deck.catalog import parse_library_index
        from tape_deck.musician import (
            BLUEPRINT_BY_ID,
            DRAFT_LYRICS_TEMPLATES,
            MUSICIAN_PRESETS,
            PRESET_BY_ID,
            compile_modular_composition,
            get_musician_catalog,
            preset_to_modular,
        )

        # 67 top-level archetype presets + 14 sub-variants = 81 recipes (75 music + 6 SFX), 9th blueprint game-earworm-loop, 4 draft lyric templates
        self.assertEqual(len(MUSICIAN_PRESETS), 67)
        self.assertIn("game-earworm-loop", BLUEPRINT_BY_ID)
        self.assertTrue(BLUEPRINT_BY_ID["game-earworm-loop"].get("loop_mode"))
        self.assertEqual(len(DRAFT_LYRICS_TEMPLATES), 4)
        cat = get_musician_catalog()
        self.assertEqual(cat["count"], 67)
        self.assertEqual(len(cat["draft_lyrics_templates"]), 4)

        # Loop mode preset defaults loop_penalty to 1.18 (>= 1.15 floor) and preserves explicit 1.2
        loop_preset = PRESET_BY_ID["57-guofeng-changan-loop"]
        mod_loop = preset_to_modular(loop_preset)
        self.assertTrue(mod_loop["loopMode"])
        self.assertEqual(mod_loop["loopPenalty"], 1.18)
        mod_loop["loopPenalty"] = 1.25
        compiled_loop = compile_modular_composition(mod_loop, prompt_lang="en")
        self.assertEqual(compiled_loop["engine_options"]["sampling"]["music"]["penalty"], 1.18)
        mod_loop["loopPenalty"] = 1.2
        compiled_loop_exp = compile_modular_composition(mod_loop, prompt_lang="en")
        self.assertEqual(compiled_loop_exp["engine_options"]["sampling"]["music"]["penalty"], 1.2)
        self.assertIn("loop", compiled_loop["prompt_en"].lower())
        self.assertIn("fade-out", compiled_loop["prompt_en"].lower())

        # Method 2 preset populates draftLyrics from guofeng-battle-6
        anthem_mod = preset_to_modular(PRESET_BY_ID["56-guofeng-battle-anthem"])
        self.assertEqual(anthem_mod["instrumentalStrategy"], "vocal-score-transfer")
        self.assertEqual(anthem_mod["draftLyricsTemplateId"], "guofeng-battle-6")
        self.assertIn("[Chorus 1", anthem_mod["draftLyrics"])

        # Showcase catalog preserves V7.2 fields (score_abc, stage_markers, qa, form_method, default_loop, preset_id, transfer_stats)
        raw_cat = json.loads((ROOT / "examples" / "showcase" / "catalog.json").read_text(encoding="utf-8"))
        entries = parse_library_index(raw_cat)
        by_id = {e["id"]: e for e in entries}
        for sid in (
            "55-guofeng-battle-epic",
            "56-guofeng-battle-anthem",
            "57-guofeng-changan-loop",
            "58-guofeng-wuxia-action-loop",
            "59-guofeng-boss-demon-loop",
            "60-symphonic-rock-boss-loop",
            "61-citypop-6stage-organic",
            "62-8bit-adventure-6stage",
            "63-wuxia-6stage-vocal2ins",
            "64-synthwave-6stage-vocal2ins",
        ):
            self.assertIn(sid, by_id)
            row = by_id[sid]
            self.assertEqual(row["variant"], "v72-featured")
            self.assertTrue(row.get("score_abc"))
            self.assertTrue(row.get("stage_markers"))
            self.assertTrue(row.get("qa", {}).get("passed"))
            self.assertIn(row.get("form_method"), ("organic-arc", "vocal-score-transfer"))
        self.assertTrue(by_id["57-guofeng-changan-loop"]["default_loop"])
        self.assertIn("moved", by_id["56-guofeng-battle-anthem"]["transfer_stats"])


if __name__ == "__main__":
    unittest.main()
