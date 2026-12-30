"""V8.8 Regression tests for the 8-bit & preset repetition / quality degradation bug.

Locks down all 4 empirically diagnosed root causes:
1. Upstream-aligned `abc=False` default across presets, compilers, worker, CLI, and reverse
   (while preserving opt-in `abc=True`, explicit `score`, and `vocal-score-transfer`).
2. `DEFAULT_LOOP_MODE_PENALTY = 1.18` (>= 1.15 anti-stutter floor), zero `1.05` loop presets,
   and explicit `loop_penalty=1.2` (e.g. `70-kage-cyber-ninja-8bit`) never clobbered.
3. `safe-vs-creative` Take A preserves unlocked CoT arrangement expansion (`plan_lock=False`)
   and uses balanced `temperature=0.95` instead of greedy `0.85` + forced lock.
4. Auto-`hissyfilter` skips pure/retro 8-bit chiptune tracks to preserve LFSR noise crispness
   while remaining active (`0.25`) for regular music.
"""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from typing import Any
from unittest.mock import patch

from tape_deck.client import GenerationResult
from tape_deck.constants import (
    DEFAULT_LOOP_MODE_PENALTY,
    DEFAULT_MUSIC_ABC,
    DEFAULT_MUSIC_HISSYFILTER,
    DEFAULT_MUSIC_LOOP_PENALTY,
)
from tape_deck.musician import (
    MUSICIAN_PRESETS,
    PRESET_BY_ID,
    compile_modular_composition,
    compile_musician_recipe,
    preset_to_modular,
    resolve_preset_by_id,
)
from tape_deck.worker import StudioWorker


def _wait_job(worker: StudioWorker, job_id: str, timeout: float = 10.0) -> dict[str, Any]:
    import time

    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        st = worker.state()
        job = next((j for j in st["jobs"] if j["id"] == job_id), None)
        if job and job["status"] in ("complete", "error", "cancelled"):
            return job
        time.sleep(0.02)
    raise TimeoutError(f"Job {job_id} did not finish within {timeout}s")


class TestV88RepetitionRegression(unittest.TestCase):
    def test_constants_restore_upstream_abc_false_and_safe_loop_penalty_floor(self) -> None:
        self.assertIs(DEFAULT_MUSIC_ABC, False)
        self.assertGreaterEqual(DEFAULT_LOOP_MODE_PENALTY, 1.15)
        self.assertAlmostEqual(DEFAULT_LOOP_MODE_PENALTY, 1.18)

    def test_all_builtin_presets_default_abc_false_and_no_105_loop_penalty(self) -> None:
        for preset in MUSICIAN_PRESETS:
            pid = preset["id"]
            self.assertIs(
                bool(preset.get("abc", False)),
                False,
                f"Preset {pid} should default to abc=False to avoid single-staff ABC monotony",
            )
            lp = preset.get("loop_penalty")
            if lp is not None:
                self.assertGreaterEqual(
                    float(lp),
                    1.15,
                    f"Preset {pid} has unsafe loop_penalty={lp} (< 1.15 causes severe loop collapse)",
                )

    def test_explicit_loop_penalty_120_not_clobbered_on_loop_mode_presets(self) -> None:
        p70 = PRESET_BY_ID["70-kage-cyber-ninja-8bit"]
        self.assertTrue(p70.get("loop_mode"))
        self.assertAlmostEqual(float(p70["loop_penalty"]), 1.2)

        c_rec = compile_musician_recipe(p70)["engine_options"]
        self.assertAlmostEqual(c_rec["sampling"]["music"]["penalty"], 1.2)

        mod70 = preset_to_modular(p70)
        self.assertAlmostEqual(float(mod70["loopPenalty"]), 1.2)
        c_mod = compile_modular_composition(mod70)["engine_options"]
        self.assertAlmostEqual(c_mod["sampling"]["music"]["penalty"], 1.2)

    def test_locked_8bit_variants_use_safe_penalty_and_temperature(self) -> None:
        for pid in ("61-8bit-nes-pure-chip", "62-8bit-dungeon-boss-locked", "63-8bit-gameboy-chiptune-locked"):
            p = PRESET_BY_ID[pid]
            eo = compile_modular_composition(preset_to_modular(p))["engine_options"]
            self.assertIs(eo["abc"], False)
            self.assertGreaterEqual(eo["sampling"]["music"]["penalty"], 1.18)
            self.assertGreaterEqual(eo["sampling"]["music"]["temperature"], 0.95)

        gb = resolve_preset_by_id("01-8bit-virtuoso", "gameboy-locked")
        assert gb is not None
        gb_eo = compile_modular_composition(preset_to_modular(gb))["engine_options"]
        self.assertIs(gb_eo["abc"], False)
        self.assertGreaterEqual(gb_eo["sampling"]["music"]["penalty"], 1.18)

    def test_compilers_default_abc_false_but_respect_opt_in_and_score(self) -> None:
        base_recipe = {
            "creation_mode": "instrumental",
            "style": {"en": "NES 8-bit adventure chiptune", "zh-CN": "8-bit 冒险"},
            "instruments": {"lead": ["dual NES square-wave lead"]},
            "instrumental": True,
            "duration": 60,
        }
        eo = compile_musician_recipe(base_recipe)["engine_options"]
        self.assertIs(eo["abc"], False)
        self.assertAlmostEqual(eo["sampling"]["music"]["penalty"], DEFAULT_MUSIC_LOOP_PENALTY)

        eo_opt = compile_musician_recipe({**base_recipe, "abc": True})["engine_options"]
        self.assertIs(eo_opt["abc"], True)

        eo_score = compile_musician_recipe({**base_recipe, "score": "X:1\nK:C\nCDEF|"})["engine_options"]
        self.assertIs(eo_score["abc"], True)

        comp = {"creationMode": "instrumental", "freePrompt": "8-bit hero melody", "duration": 60}
        self.assertIs(compile_modular_composition(comp)["engine_options"]["abc"], False)
        self.assertIs(compile_modular_composition({**comp, "abc": True})["engine_options"]["abc"], True)
        self.assertIs(
            compile_modular_composition({**comp, "score": "X:1\nK:C\nCDEF|"})["engine_options"]["abc"],
            True,
        )

    def test_worker_safe_vs_creative_preserves_unlocked_plan_and_balanced_temp(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            worker = StudioWorker(home_dir=Path(td), fixture_mode=False)
            captured: list[dict[str, Any]] = []

            def _fake_generate(**kwargs: Any) -> GenerationResult:
                captured.append(kwargs)
                out = Path(kwargs["output_path"])
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(b"RIFF\x00\x00\x00\x00WAVE")
                return GenerationResult(
                    session_id=f"sess-{len(captured)}",
                    output_path=out,
                    audio_format="mp3",
                    elapsed_seconds=0.1,
                    duration_seconds=60.0,
                    seed=kwargs.get("seed") or 1,
                    caption=kwargs["caption"],
                    plan={"bpm": 154, "keyscale": "E minor", "duration": 60, "caption": "Expanded CoT plan"},
                )

            with (
                patch.object(worker.manager, "generate", side_effect=_fake_generate),
                patch.object(worker, "_is_hissyfilter_ready", return_value=True),
                patch.object(worker, "_compute_track_qa", return_value={"score": 95.0, "grade": "S"}),
            ):
                resp = worker.handle(
                    "track.generate",
                    {
                        "title": "03-8bit-boss-battle",
                        "prompt": "Intense high-energy 8-bit NES boss battle chiptune.",
                        "creation_mode": "instrumental",
                        "genre_key": "game-retro",
                        "template_id": "03-8bit-boss-battle",
                        "duration": 60,
                        "bpm": 154,
                        "keyscale": "E minor",
                        "take_count": 2,
                        "take_strategy": "safe-vs-creative",
                        "plan_caption_prompt": False,
                    },
                )
                job = _wait_job(worker, resp["jobs"][0]["id"])
                self.assertEqual(job["status"], "complete")
                self.assertEqual(len(captured), 2)

                take_a, take_b = captured[0], captured[1]
                # Root Cause 1: abc defaults to False
                self.assertIs(take_a["abc"], False)
                self.assertIs(take_b["abc"], False)
                # Root Cause 3: Take A must NOT force plan_caption_prompt=True on unlocked preset
                self.assertFalse(take_a["plan_caption_prompt"])
                self.assertIsNone(take_a["plan_caption"])
                self.assertAlmostEqual(take_a["sampling"]["music"]["temperature"], 0.95)
                self.assertAlmostEqual(take_a["sampling"]["plan"]["temperature"], 0.95)
                self.assertAlmostEqual(take_b["sampling"]["music"]["temperature"], 1.10)
                self.assertAlmostEqual(take_b["sampling"]["plan"]["temperature"], 1.08)
                # Secondary H3: Chiptune tracks skip auto-hissyfilter
                self.assertIsNone(take_a["hissyfilter"])
                self.assertIsNone(take_b["hissyfilter"])

    def test_worker_safe_vs_creative_preserves_explicit_lock_on_take_a_and_unlocks_take_b(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            worker = StudioWorker(home_dir=Path(td), fixture_mode=False)
            captured: list[dict[str, Any]] = []

            def _fake_generate(**kwargs: Any) -> GenerationResult:
                captured.append(kwargs)
                out = Path(kwargs["output_path"])
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(b"RIFF\x00\x00\x00\x00WAVE")
                return GenerationResult(
                    session_id=f"sess-lock-{len(captured)}",
                    output_path=out,
                    audio_format="mp3",
                    elapsed_seconds=0.1,
                    duration_seconds=60.0,
                    seed=kwargs.get("seed") or 1,
                    caption=kwargs["caption"],
                    plan={"bpm": 150, "keyscale": "E minor", "duration": 60, "caption": kwargs["caption"]},
                )

            with (
                patch.object(worker.manager, "generate", side_effect=_fake_generate),
                patch.object(worker, "_is_hissyfilter_ready", return_value=True),
                patch.object(worker, "_compute_track_qa", return_value={"score": 95.0, "grade": "S"}),
            ):
                resp = worker.handle(
                    "track.generate",
                    {
                        "title": "Locked Safe vs Creative",
                        "prompt": "Pure NES 2A03 8-bit chiptune pulse lead and triangle bass.",
                        "creation_mode": "instrumental",
                        "genre_key": "game-retro",
                        "duration": 60,
                        "bpm": 150,
                        "keyscale": "E minor",
                        "take_count": 2,
                        "take_strategy": "safe-vs-creative",
                        "plan_caption_prompt": True,
                    },
                )
                job = _wait_job(worker, resp["jobs"][0]["id"])
                self.assertEqual(job["status"], "complete")
                self.assertEqual(len(captured), 2)

                take_a, take_b = captured[0], captured[1]
                # Explicit lock is preserved on Take A, while Take B unlocks CoT expansion
                self.assertTrue(take_a["plan_caption_prompt"])
                self.assertEqual(take_a["plan_caption"], take_a["caption"])
                self.assertFalse(take_b["plan_caption_prompt"])
                self.assertIsNone(take_b["plan_caption"])
                self.assertAlmostEqual(take_a["sampling"]["music"]["temperature"], 0.95)
                self.assertAlmostEqual(take_b["sampling"]["music"]["temperature"], 1.10)

    def test_worker_keeps_hissyfilter_for_non_chiptune_and_preserves_explicit_12_penalty(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            worker = StudioWorker(home_dir=Path(td), fixture_mode=False)
            captured: list[dict[str, Any]] = []

            def _fake_generate(**kwargs: Any) -> GenerationResult:
                captured.append(kwargs)
                out = Path(kwargs["output_path"])
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(b"RIFF\x00\x00\x00\x00WAVE")
                return GenerationResult(
                    session_id=f"sess-{len(captured)}",
                    output_path=out,
                    audio_format="mp3",
                    elapsed_seconds=0.1,
                    duration_seconds=60.0,
                    seed=kwargs.get("seed") or 1,
                    caption=kwargs["caption"],
                    plan={"bpm": 120, "keyscale": "C major", "duration": 60, "caption": "Acoustic plan"},
                )

            with (
                patch.object(worker.manager, "generate", side_effect=_fake_generate),
                patch.object(worker, "_is_hissyfilter_ready", return_value=True),
                patch.object(worker, "_compute_track_qa", return_value={"score": 95.0, "grade": "S"}),
            ):
                resp = worker.handle(
                    "track.generate",
                    {
                        "title": "Acoustic Waltz Loop",
                        "prompt": "Warm solo acoustic piano and string quartet waltz.",
                        "creation_mode": "instrumental",
                        "genre_key": "cinematic-orchestral",
                        "duration": 60,
                        "loop_mode": True,
                        "sampling": {"music": {"temperature": 0.95, "penalty": 1.2, "window": 50}},
                        "take_count": 1,
                    },
                )
                job = _wait_job(worker, resp["jobs"][0]["id"])
                self.assertEqual(job["status"], "complete")
                self.assertEqual(len(captured), 1)
                self.assertAlmostEqual(captured[0]["hissyfilter"], DEFAULT_MUSIC_HISSYFILTER)
                self.assertAlmostEqual(captured[0]["sampling"]["music"]["penalty"], 1.2)

    def test_worker_explicit_score_forces_abc_true_when_abc_omitted(self) -> None:
        with tempfile.TemporaryDirectory() as td:
            worker = StudioWorker(home_dir=Path(td), fixture_mode=False)
            captured: list[dict[str, Any]] = []

            def _fake_generate(**kwargs: Any) -> GenerationResult:
                captured.append(kwargs)
                out = Path(kwargs["output_path"])
                out.parent.mkdir(parents=True, exist_ok=True)
                out.write_bytes(b"RIFF\x00\x00\x00\x00WAVE")
                return GenerationResult(
                    session_id="sess-score",
                    output_path=out,
                    audio_format="mp3",
                    elapsed_seconds=0.1,
                    duration_seconds=30.0,
                    seed=1,
                    caption=kwargs["caption"],
                    plan={"bpm": 120, "keyscale": "C major", "duration": 30},
                    score_abc=kwargs.get("score"),
                )

            with (
                patch.object(worker.manager, "generate", side_effect=_fake_generate),
                patch.object(worker, "_is_hissyfilter_ready", return_value=False),
                patch.object(worker, "_compute_track_qa", return_value={"score": 95.0, "grade": "S"}),
            ):
                resp = worker.handle(
                    "track.generate",
                    {
                        "title": "Score Cover",
                        "prompt": "Warm piano cover",
                        "creation_mode": "instrumental",
                        "score": "X:1\nM:4/4\nK:C\nV: Ins\nC4 D4 E4 F4 |]",
                        "take_count": 1,
                    },
                )
                job = _wait_job(worker, resp["jobs"][0]["id"])
                self.assertEqual(job["status"], "complete")
                self.assertIs(captured[0]["abc"], True)

    def test_cli_safe_vs_creative_and_8bit_vs_16bit_hissyfilter_parity(self) -> None:
        import io
        from contextlib import redirect_stdout
        from tape_deck.cli import main as cli_main
        from tape_deck.client import AceMusicManager

        captured: list[dict[str, Any]] = []

        def _fake_gen(self_mgr: AceMusicManager, **kwargs: Any) -> GenerationResult:
            captured.append(dict(kwargs))
            out = Path(kwargs["output_path"])
            out.parent.mkdir(parents=True, exist_ok=True)
            out.write_bytes(b"RIFF\x00\x00\x00\x00WAVE")
            return GenerationResult(
                session_id=f"cli-{len(captured)}",
                output_path=out,
                audio_format="mp3",
                elapsed_seconds=0.1,
                duration_seconds=60.0,
                seed=kwargs.get("seed") or 1,
                caption=kwargs["caption"],
                plan={"bpm": 154, "keyscale": "E minor", "duration": 60},
            )

        with tempfile.TemporaryDirectory() as td:
            out_mp3 = Path(td) / "boss.mp3"
            with (
                patch.object(AceMusicManager, "detect_addons_status", return_value={"hissyfilter_ready": True}),
                patch.object(AceMusicManager, "generate", autospec=True, side_effect=_fake_gen),
                redirect_stdout(io.StringIO()),
            ):
                rc = cli_main(
                    [
                        "musician", "gen",
                        "--preset", "03-8bit-boss-battle",
                        "--takes", "2",
                        "--take-strategy", "safe-vs-creative",
                        "-o", str(out_mp3),
                        "--no-autostart",
                        "--json",
                    ]
                )
                self.assertEqual(rc, 0)
                self.assertEqual(len(captured), 2)
                ta, tb = captured[0], captured[1]
                self.assertFalse(ta["plan_caption_prompt"])
                self.assertAlmostEqual(ta["sampling"]["music"]["temperature"], 0.95)
                self.assertAlmostEqual(ta["sampling"]["plan"]["temperature"], 0.95)
                self.assertAlmostEqual(tb["sampling"]["music"]["temperature"], 1.10)
                self.assertAlmostEqual(tb["sampling"]["plan"]["temperature"], 1.08)
                # 8-bit chiptune skips auto-hissyfilter
                self.assertIsNone(ta["hissyfilter"])

                # 16-bit SNES orchestral is NOT 8-bit chiptune -> keeps auto-hissyfilter 0.25
                captured.clear()
                rc2 = cli_main(
                    [
                        "musician", "gen",
                        "--preset", "04-16bit-snes-fantasy",
                        "-o", str(Path(td) / "snes.mp3"),
                        "--no-autostart",
                        "--json",
                    ]
                )
                self.assertEqual(rc2, 0)
                self.assertAlmostEqual(captured[0]["hissyfilter"], DEFAULT_MUSIC_HISSYFILTER)


if __name__ == "__main__":
    unittest.main()
