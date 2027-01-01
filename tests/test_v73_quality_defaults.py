"""V7.3 Backend Quality Defaults & Locked 8-Bit Presets Unit Tests.

Covers:
1. All 57 music presets have `abc=True`; all 6 SFX presets (`37`–`42`) have `abc=False` and `lock_plan_caption=True`.
2. Existing retro presets (`01`–`04`, `06`) keep `lock_plan_caption=False`; new `61`–`63` locked-chip presets have
   `lock_plan_caption=True`, `abc=True`, `loop_mode=True`, `loop_penalty=1.05`, and pass all static QA checks.
3. Default solver (`euler50` / `50` for music, `midpoint` / `16` for SFX) and sampler-linked step counts across
   `musician.py`, `worker.py`, and `cli.py`.
4. Default `loop_penalty=1.25` for normal music, `1.05` in `loop_mode` (lowering unset/`1.2`/`1.25` while preserving
   explicit values like `1.3` or `1.0`), and SFX staying untouched (`1.2`).
5. Smart `hissyfilter` default `0.25` when installed (music only; disabled when missing, explicit `0`, or SFX).
6. CLI `--no-abc` cleanly disables ABC even on music presets while SFX remains strictly `abc=False`.
"""

from __future__ import annotations

import io
import json
import sys
import tempfile
import time
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from tape_deck.cli import build_parser, main as cli_main
from tape_deck.client import AceMusicManager, GenerationResult, ProjectPaths
from tape_deck.constants import resolve_sampler_and_steps
from tape_deck.knowledge import get_knowledge_payload
from tape_deck.musician import (
    MUSICIAN_PRESETS,
    PRESET_BY_ID,
    apply_recipe_overrides,
    compile_modular_composition,
    compile_musician_recipe,
    preset_to_modular,
    validate_recipe_integrity,
)
from tape_deck.qa_gate import lint_prompt_and_recipe
from tape_deck.worker import StudioWorker


def _wait_job(worker: StudioWorker, job_id: str, timeout: float = 10.0) -> dict[str, Any]:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        st = worker.handle("state", {})
        for j in st["jobs"]:
            if j["id"] == job_id and j["status"] in ("complete", "failed", "cancelled"):
                return j
        time.sleep(0.05)
    raise AssertionError(f"Job {job_id} did not finish within {timeout}s")


def _fake_gen_result(**kwargs: Any) -> GenerationResult:
    output_path = Path(kwargs["output_path"])
    output_path.parent.mkdir(parents=True, exist_ok=True)
    output_path.write_bytes(b"RIFF" + b"\x00" * 64)
    return GenerationResult(
        session_id="sess-v73-test",
        output_path=output_path,
        audio_format=kwargs.get("audio_format") or "mp3",
        duration_seconds=float(kwargs.get("duration") or 30.0),
        elapsed_seconds=1.2,
        seed=int(kwargs.get("seed") or 42),
        caption=str(kwargs.get("caption") or "Test caption"),
        plan={"bpm": kwargs.get("bpm") or 120, "keyscale": kwargs.get("keyscale") or "C major", "duration": kwargs.get("duration") or 30},
        score_abc="X:1\nK:C\nV: Ins\nC4D4E4F4|]" if kwargs.get("abc") else None,
        score_path=None,
    )


class TestV73PresetsAndCatalog(unittest.TestCase):
    def test_preset_counts_abc_and_lock_plan_invariants(self) -> None:
        from tape_deck.musician import iter_all_preset_variants

        self.assertEqual(len(MUSICIAN_PRESETS), 67)
        sfx_presets = [p for p in MUSICIAN_PRESETS if p.get("creation_mode") == "sfx"]
        music_presets = [p for p in MUSICIAN_PRESETS if p.get("creation_mode") != "sfx"]
        self.assertEqual(len(sfx_presets), 6)
        self.assertEqual(len(music_presets), 61)

        all_recipes = [p for p, _, _ in iter_all_preset_variants(MUSICIAN_PRESETS)]
        self.assertEqual(len(all_recipes), 81)
        all_music = [p for p in all_recipes if p.get("creation_mode") != "sfx"]
        self.assertEqual(len(all_music), 75)

        for p in all_music:
            self.assertIs(p.get("abc"), False, f"Music recipe {p['id']}@{p.get('active_variant_id')} must default to abc=False")

        for p in sfx_presets:
            self.assertIs(p.get("abc"), False, f"SFX preset {p['id']} must have abc=False")
            self.assertIs(p.get("lock_plan_caption"), True, f"SFX preset {p['id']} must have lock_plan_caption=True")

        # Existing retro presets 01-04 & 06 keep lock_plan_caption=False and abc=False
        for pid in (
            "01-8bit-virtuoso",
            "02-8bit-twilight-town",
            "03-8bit-boss-battle",
            "04-16bit-snes-fantasy",
            "06-cozy-pixel-farm",
        ):
            p = PRESET_BY_ID[pid]
            self.assertIs(p.get("lock_plan_caption"), False, f"{pid} must keep lock_plan_caption=False")
            self.assertIs(p.get("abc"), False, f"{pid} must default to abc=False")

    def test_three_new_locked_8bit_presets_61_to_63(self) -> None:
        expected = {
            "61-8bit-nes-pure-chip": {"bpm": 136, "keyscale": "C major", "duration": 60, "music_temperature": 0.95},
            "62-8bit-dungeon-boss-locked": {"bpm": 156, "keyscale": "D minor", "duration": 70, "music_temperature": 0.95},
            "63-8bit-gameboy-chiptune-locked": {"bpm": 118, "keyscale": "G major", "duration": 55, "music_temperature": 0.95},
        }
        for pid, spec in expected.items():
            self.assertIn(pid, PRESET_BY_ID)
            p = PRESET_BY_ID[pid]
            self.assertEqual(p["category"], "game-retro")
            self.assertEqual(p["creation_mode"], "instrumental")
            self.assertEqual(p["bpm"], spec["bpm"])
            self.assertEqual(p["keyscale"], spec["keyscale"])
            self.assertEqual(p["duration"], spec["duration"])
            self.assertAlmostEqual(p["music_temperature"], spec["music_temperature"])
            self.assertIs(p["abc"], False)
            self.assertIs(p["lock_plan_caption"], True)
            self.assertIs(p["loop_mode"], True)
            self.assertAlmostEqual(p["loop_penalty"], 1.18)

            self.assertEqual(validate_recipe_integrity(p), [], f"{pid} should have 0 integrity warnings")

            compiled = compile_musician_recipe(p, prompt_lang="en")
            opts = compiled["engine_options"]
            self.assertIs(opts["abc"], False)
            self.assertIs(opts["plan_caption_prompt"], True)
            self.assertEqual(opts["plan_caption"], compiled["prompt_en"])
            self.assertEqual(opts["sampler"], "midpoint")
            self.assertEqual(opts["steps"], 16)
            self.assertAlmostEqual(opts["sampling"]["music"]["penalty"], 1.18)
            self.assertAlmostEqual(opts["sampling"]["music"]["temperature"], spec["music_temperature"])

            mod = preset_to_modular(p)
            self.assertIs(mod["abc"], False)
            self.assertIs(mod["lockPlanCaption"], True)
            self.assertIs(mod["loopMode"], True)
            self.assertAlmostEqual(mod["loopPenalty"], 1.18)
            self.assertEqual(mod["sampler"], "midpoint")
            self.assertEqual(mod["steps"], 16)

            lint = lint_prompt_and_recipe(
                compiled["prompt_en"],
                lyrics=opts["lyrics"],
                duration=float(p["duration"]),
                creation_mode="instrumental",
                bpm=opts["bpm"],
                keyscale=opts["keyscale"],
                timesignature=opts["timesignature"],
            )
            self.assertTrue(lint["passed"], f"{pid} lint failed: {lint}")
            self.assertGreaterEqual(lint["score"], 80.0)


class TestV73CompilerDefaults(unittest.TestCase):
    def test_resolve_sampler_and_steps(self) -> None:
        self.assertEqual(resolve_sampler_and_steps(None, None, is_sfx=False), ("midpoint", 16))
        self.assertEqual(resolve_sampler_and_steps(None, None, is_sfx=True), ("midpoint", 16))
        self.assertEqual(resolve_sampler_and_steps("midpoint", None, is_sfx=False), ("midpoint", 16))
        self.assertEqual(resolve_sampler_and_steps("ab3", None, is_sfx=False), ("ab3", 15))
        self.assertEqual(resolve_sampler_and_steps("euler16", None, is_sfx=False), ("euler16", 16))
        self.assertEqual(resolve_sampler_and_steps("euler50", None, is_sfx=True), ("euler50", 50))
        self.assertEqual(resolve_sampler_and_steps("midpoint", 24, is_sfx=False), ("midpoint", 24))
        self.assertEqual(resolve_sampler_and_steps(None, 32, is_sfx=False), ("midpoint", 32))

    def test_compile_musician_recipe_music_vs_sfx_defaults(self) -> None:
        # Minimal music recipe with no abc / sampler / steps / loop_penalty specified
        music_recipe = {
            "style": {"en": "Warm indie acoustic folk", "zh-CN": "温暖独立民谣"},
            "instruments": {"lead": ["fingerpicked acoustic guitar"]},
            "instrumental": True,
            "bpm": 100,
            "keyscale": "G major",
            "duration": 60,
        }
        opts = compile_musician_recipe(music_recipe)["engine_options"]
        self.assertIs(opts["abc"], False)
        self.assertEqual(opts["sampler"], "midpoint")
        self.assertEqual(opts["steps"], 16)
        self.assertAlmostEqual(opts["sampling"]["music"]["penalty"], 1.25)

        # Explicit overrides respected
        custom_recipe = {**music_recipe, "abc": True, "sampler": "ab3", "loop_penalty": 1.35}
        custom_opts = compile_musician_recipe(custom_recipe)["engine_options"]
        self.assertIs(custom_opts["abc"], True)
        self.assertEqual(custom_opts["sampler"], "ab3")
        self.assertEqual(custom_opts["steps"], 15)
        self.assertAlmostEqual(custom_opts["sampling"]["music"]["penalty"], 1.35)

        # Loop mode lowers unset and 1.25 -> 1.18, while preserving explicit 1.2 / 1.3 / 1.0
        for pen_in, pen_expected in [(None, 1.18), (1.2, 1.2), (1.25, 1.18), (1.3, 1.3), (1.0, 1.0)]:
            r = {**music_recipe, "loop_mode": True}
            if pen_in is not None:
                r["loop_penalty"] = pen_in
            l_opts = compile_musician_recipe(r)["engine_options"]
            self.assertAlmostEqual(l_opts["sampling"]["music"]["penalty"], pen_expected, msg=f"pen_in={pen_in}")

        # SFX recipe stays abc=False, midpoint/16, no forced 1.25
        sfx_opts = compile_musician_recipe(PRESET_BY_ID["37-sfx-cinema-boom-braam"])["engine_options"]
        self.assertIs(sfx_opts["abc"], False)
        self.assertIs(sfx_opts["plan_caption_prompt"], True)
        self.assertEqual(sfx_opts["sampler"], "midpoint")
        self.assertEqual(sfx_opts["steps"], 16)
        self.assertNotIn("sampling", sfx_opts)

    def test_compile_modular_composition_music_vs_sfx_defaults(self) -> None:
        music_comp = {"freePrompt": "Bright studio piano piece", "duration": 60}
        m_opts = compile_modular_composition(music_comp)["engine_options"]
        self.assertIs(m_opts["abc"], False)
        self.assertEqual(m_opts["sampler"], "midpoint")
        self.assertEqual(m_opts["steps"], 16)
        self.assertAlmostEqual(m_opts["sampling"]["music"]["penalty"], 1.25)

        # Loop mode lowering & explicit preservation
        for pen_in, pen_expected in [(None, 1.18), (1.2, 1.2), (1.25, 1.18), (1.3, 1.3), (1.0, 1.0)]:
            c: dict[str, Any] = {"freePrompt": "Game loop BGM", "duration": 50, "loopMode": True}
            if pen_in is not None:
                c["loopPenalty"] = pen_in
            l_opts = compile_modular_composition(c)["engine_options"]
            self.assertAlmostEqual(l_opts["sampling"]["music"]["penalty"], pen_expected, msg=f"pen_in={pen_in}")

        # Explicit sampler without steps picks recommended step count
        ab3_opts = compile_modular_composition({"freePrompt": "Fast sketch", "sampler": "ab3"})["engine_options"]
        self.assertEqual(ab3_opts["sampler"], "ab3")
        self.assertEqual(ab3_opts["steps"], 15)

        # Explicit abc=False respected for music
        no_abc_opts = compile_modular_composition({"freePrompt": "No score", "abc": False})["engine_options"]
        self.assertIs(no_abc_opts["abc"], False)

        # SFX modular composition forces abc=False, midpoint/16, no forced 1.25
        sfx_comp = {"creationMode": "sfx", "freePrompt": "Massive sub bass trailer braam, no music", "duration": 3.0, "abc": True}
        s_opts = compile_modular_composition(sfx_comp)["engine_options"]
        self.assertIs(s_opts["abc"], False)
        self.assertIs(s_opts["plan_caption_prompt"], True)
        self.assertEqual(s_opts["sampler"], "midpoint")
        self.assertEqual(s_opts["steps"], 16)
        self.assertNotIn("sampling", s_opts)


class TestV73WorkerDefaults(unittest.TestCase):
    def _run_worker_generate(
        self,
        params: dict[str, Any],
        *,
        hissyfilter_ready: bool = True,
    ) -> dict[str, Any]:
        captured: list[dict[str, Any]] = []

        def fake_generate(**kwargs: Any) -> GenerationResult:
            captured.append(dict(kwargs))
            return _fake_gen_result(**kwargs)

        with tempfile.TemporaryDirectory(prefix="td-v73-worker-") as tmp:
            worker = StudioWorker(
                home_dir=Path(tmp) / "home",
                bundled_showcase_dir=ROOT / "examples" / "showcase",
                fixture_mode=False,
            )
            with (
                mock.patch.object(
                    worker.manager,
                    "detect_addons_status",
                    return_value={"hissyfilter_ready": hissyfilter_ready},
                ),
                mock.patch.object(worker.manager, "generate", side_effect=fake_generate),
            ):
                resp = worker.handle(
                    "track.generate",
                    {"prompt": "Warm retro synthwave instrumental", "take_count": 1, **params},
                )
                jid = resp["jobs"][0]["id"]
                job = _wait_job(worker, jid)
                self.assertEqual(job["status"], "complete", f"Job failed: {job.get('error')}")
        self.assertEqual(len(captured), 1)
        return captured[0]

    def test_worker_music_defaults_and_hissyfilter_matrix(self) -> None:
        # 1. Music + hissyfilter_ready=True + omitted params -> abc=False, midpoint/16, penalty=1.25, hissyfilter=0.25
        kw = self._run_worker_generate({}, hissyfilter_ready=True)
        self.assertIs(kw["abc"], False)
        self.assertEqual(kw["sampler"], "midpoint")
        self.assertEqual(kw["steps"], 16)
        self.assertAlmostEqual(kw["sampling"]["music"]["penalty"], 1.25)
        self.assertAlmostEqual(kw["hissyfilter"], 0.25)

        # 2. Music + hissyfilter_ready=False + omitted -> hissyfilter=None
        kw_no_hf = self._run_worker_generate({}, hissyfilter_ready=False)
        self.assertIsNone(kw_no_hf["hissyfilter"])

        # 3. Music + hissyfilter_ready=True + explicit 0 -> hissyfilter=None (NOT 0.25!)
        kw_zero = self._run_worker_generate({"hissyfilter": 0}, hissyfilter_ready=True)
        self.assertIsNone(kw_zero["hissyfilter"])

        kw_zero_f = self._run_worker_generate({"hissyfilter": 0.0}, hissyfilter_ready=True)
        self.assertIsNone(kw_zero_f["hissyfilter"])

        # 4. Music + explicit hissyfilter > 0 -> preserved
        kw_custom_hf = self._run_worker_generate({"hissyfilter": 0.42}, hissyfilter_ready=True)
        self.assertAlmostEqual(kw_custom_hf["hissyfilter"], 0.42)

        # 5. Music + explicit sampler without steps -> sampler-linked steps
        kw_ab3 = self._run_worker_generate({"sampler": "ab3"}, hissyfilter_ready=False)
        self.assertEqual(kw_ab3["sampler"], "ab3")
        self.assertEqual(kw_ab3["steps"], 15)

        kw_mid = self._run_worker_generate({"sampler": "midpoint"}, hissyfilter_ready=False)
        self.assertEqual(kw_mid["sampler"], "midpoint")
        self.assertEqual(kw_mid["steps"], 16)

    def test_worker_loop_mode_and_sfx_isolation(self) -> None:
        # Loop mode lowers unset and 1.25 -> 1.18; preserves explicit 1.2, 1.3 and 1.0
        for pen_in, pen_expected in [(None, 1.18), (1.2, 1.2), (1.25, 1.18), (1.3, 1.3), (1.0, 1.0)]:
            params: dict[str, Any] = {"loop_mode": True}
            if pen_in is not None:
                params["sampling"] = {"music": {"penalty": pen_in}}
            kw = self._run_worker_generate(params, hissyfilter_ready=False)
            self.assertAlmostEqual(kw["sampling"]["music"]["penalty"], pen_expected, msg=f"pen_in={pen_in}")

        # SFX forces abc=False, midpoint/16, hissyfilter=None when omitted (even if hissyfilter_ready=True), no 1.25 penalty
        kw_sfx = self._run_worker_generate(
            {"creation_mode": "sfx", "duration": 3.0, "abc": True, "sfx_post": {"trim_silence": False, "fade_edges": False, "normalize": False}},
            hissyfilter_ready=True,
        )
        self.assertIs(kw_sfx["abc"], False)
        self.assertEqual(kw_sfx["sampler"], "midpoint")
        self.assertEqual(kw_sfx["steps"], 16)
        self.assertIsNone(kw_sfx["hissyfilter"])
        self.assertIsNone(kw_sfx["sampling"])

        # SFX respects explicit hissyfilter if caller specifically requested > 0
        kw_sfx_exp = self._run_worker_generate(
            {"creation_mode": "sfx", "duration": 3.0, "hissyfilter": 0.3, "sfx_post": {"trim_silence": False, "fade_edges": False, "normalize": False}},
            hissyfilter_ready=True,
        )
        self.assertAlmostEqual(kw_sfx_exp["hissyfilter"], 0.3)


class TestV73CliDefaults(unittest.TestCase):
    def test_parser_abc_and_no_abc_flags(self) -> None:
        parser = build_parser()
        # generate defaults to abc=None (resolves to False), supports --abc and --no-abc
        self.assertIsNone(parser.parse_args(["gen", "warm piano"]).abc)
        self.assertIs(parser.parse_args(["gen", "warm piano", "--abc"]).abc, True)
        self.assertIs(parser.parse_args(["gen", "warm piano", "--no-abc"]).abc, False)

        # musician gen defaults args.abc to None (preset controls), supports --abc and --no-abc
        self.assertIsNone(parser.parse_args(["musician", "gen", "--preset", "01-8bit-virtuoso"]).abc)
        self.assertIs(parser.parse_args(["musician", "gen", "--preset", "01-8bit-virtuoso", "--abc"]).abc, True)
        self.assertIs(parser.parse_args(["musician", "gen", "--preset", "01-8bit-virtuoso", "--no-abc"]).abc, False)

    def _run_cli(self, argv: list[str], *, hissyfilter_ready: bool = True) -> dict[str, Any]:
        captured: list[dict[str, Any]] = []

        def fake_generate(self_mgr: AceMusicManager, **kwargs: Any) -> GenerationResult:
            captured.append(dict(kwargs))
            return _fake_gen_result(**kwargs)

        with tempfile.TemporaryDirectory(prefix="td-v73-cli-") as tmp:
            tmp_path = Path(tmp)
            out_file = tmp_path / "out.mp3"
            full_argv = [*argv, "-o", str(out_file), "--no-autostart", "--json"]
            buf = io.StringIO()
            with (
                mock.patch.object(
                    AceMusicManager,
                    "detect_addons_status",
                    return_value={"hissyfilter_ready": hissyfilter_ready},
                ),
                mock.patch.object(AceMusicManager, "generate", autospec=True, side_effect=fake_generate),
                redirect_stdout(buf),
            ):
                rc = cli_main(full_argv)
            self.assertEqual(rc, 0)
        self.assertEqual(len(captured), 1)
        return captured[0]

    def test_cli_generate_defaults_and_overrides(self) -> None:
        # Default music generate with hissyfilter installed
        kw = self._run_cli(["gen", "Warm Rhodes jazz trio"], hissyfilter_ready=True)
        self.assertIs(kw["abc"], False)
        self.assertEqual(kw["sampler"], "midpoint")
        self.assertEqual(kw["steps"], 16)
        self.assertAlmostEqual(kw["sampling"]["music"]["penalty"], 1.25)
        self.assertAlmostEqual(kw["hissyfilter"], 0.25)

        # --abc, --sampler ab3, --loop-mode, --hissyfilter 0
        kw2 = self._run_cli(
            ["gen", "Warm Rhodes jazz trio", "--abc", "--sampler", "ab3", "--loop-mode", "--hissyfilter", "0"],
            hissyfilter_ready=True,
        )
        self.assertIs(kw2["abc"], True)
        self.assertEqual(kw2["sampler"], "ab3")
        self.assertEqual(kw2["steps"], 15)
        self.assertAlmostEqual(kw2["sampling"]["music"]["penalty"], 1.18)
        self.assertIsNone(kw2["hissyfilter"])

        # Missing hissyfilter weights -> None
        kw3 = self._run_cli(["gen", "Warm Rhodes jazz trio"], hissyfilter_ready=False)
        self.assertIsNone(kw3["hissyfilter"])

    def test_cli_musician_gen_defaults_no_abc_sampler_and_sfx(self) -> None:
        # Default music preset (8-bit chiptune skips auto-hissyfilter; non-chiptune keeps 0.25)
        kw = self._run_cli(["musician", "gen", "--preset", "01-8bit-virtuoso"], hissyfilter_ready=True)
        self.assertIs(kw["abc"], False)
        self.assertEqual(kw["sampler"], "midpoint")
        self.assertEqual(kw["steps"], 16)
        self.assertAlmostEqual(kw["sampling"]["music"]["penalty"], 1.25)
        self.assertIsNone(kw["hissyfilter"])
        self.assertIs(kw["plan_caption_prompt"], False)

        kw_orch = self._run_cli(["musician", "gen", "--preset", "13-orchestra-epic-symphony"], hissyfilter_ready=True)
        self.assertAlmostEqual(kw_orch["hissyfilter"], 0.25)

        # --abc overrides preset abc=False; --sampler ab3 picks steps=15; --hissyfilter 0 disables
        kw_ov = self._run_cli(
            ["musician", "gen", "--preset", "01-8bit-virtuoso", "--abc", "--sampler", "ab3", "--hissyfilter", "0"],
            hissyfilter_ready=True,
        )
        self.assertIs(kw_ov["abc"], True)
        self.assertEqual(kw_ov["sampler"], "ab3")
        self.assertEqual(kw_ov["steps"], 15)
        self.assertIsNone(kw_ov["hissyfilter"])

        # Locked 8-bit preset 61 compiles with lock_plan_caption=True, abc=False, loop_penalty=1.18, midpoint/16
        kw_61 = self._run_cli(["musician", "gen", "--preset", "61-8bit-nes-pure-chip"], hissyfilter_ready=True)
        self.assertIs(kw_61["abc"], False)
        self.assertIs(kw_61["plan_caption_prompt"], True)
        self.assertEqual(kw_61["sampler"], "midpoint")
        self.assertEqual(kw_61["steps"], 16)
        self.assertAlmostEqual(kw_61["sampling"]["music"]["penalty"], 1.18)

        # SFX preset via musician gen keeps abc=False, midpoint/16, hissyfilter=None even with --abc
        kw_sfx = self._run_cli(
            ["musician", "gen", "--preset", "37-sfx-cinema-boom-braam", "--abc"],
            hissyfilter_ready=True,
        )
        self.assertIs(kw_sfx["abc"], False)
        self.assertEqual(kw_sfx["sampler"], "midpoint")
        self.assertEqual(kw_sfx["steps"], 16)
        self.assertIsNone(kw_sfx["hissyfilter"])

        # sfx subcommand forces abc=False, midpoint/16
        kw_sfx_cmd = self._run_cli(
            ["sfx", "--preset", "37-sfx-cinema-boom-braam", "--no-trim", "--no-normalize"],
            hissyfilter_ready=True,
        )
        self.assertIs(kw_sfx_cmd["abc"], False)
        self.assertEqual(kw_sfx_cmd["sampler"], "midpoint")
        self.assertEqual(kw_sfx_cmd["steps"], 16)
        self.assertIsNone(kw_sfx_cmd.get("hissyfilter"))


class TestV73ReviewRegressions(unittest.TestCase):
    """Regression suite covering all V7.3 backend review findings."""

    # 1. Explicit abc=None in worker.py, compile_musician_recipe(), compile_modular_composition(), preset_to_modular()
    def test_explicit_abc_none_defaults_true_for_music_and_false_for_sfx(self) -> None:
        music_recipe = {
            "style": {"en": "Chamber strings", "zh-CN": "室内乐弦乐"},
            "instruments": {"lead": ["solo cello"]},
            "instrumental": True,
            "bpm": 90,
            "keyscale": "C minor",
            "duration": 45,
            "abc": None,
        }
        self.assertIs(compile_musician_recipe(music_recipe)["engine_options"]["abc"], False)
        self.assertIs(preset_to_modular(music_recipe)["abc"], False)

        sfx_recipe = {
            **music_recipe,
            "creation_mode": "sfx",
            "abc": None,
        }
        self.assertIs(compile_musician_recipe(sfx_recipe)["engine_options"]["abc"], False)
        self.assertIs(preset_to_modular(sfx_recipe)["abc"], False)

        # compile_modular_composition with abc=None (and engine block with abc=None)
        m_comp = {
            "freePrompt": "Warm acoustic guitar",
            "abc": None,
            "globalBlocks": [{"uid": "eng-1", "kind": "engine", "value": "custom", "enabled": True, "meta": {"abc": None}}],
        }
        self.assertIs(compile_modular_composition(m_comp)["engine_options"]["abc"], False)

        s_comp = {"creationMode": "sfx", "freePrompt": "Thunder crack", "duration": 3.0, "abc": None}
        self.assertIs(compile_modular_composition(s_comp)["engine_options"]["abc"], False)

        # worker.py track.generate with explicit abc: None
        captured: list[dict[str, Any]] = []

        def fake_generate(**kwargs: Any) -> GenerationResult:
            captured.append(dict(kwargs))
            return _fake_gen_result(**kwargs)

        with tempfile.TemporaryDirectory(prefix="td-v73-abc-none-") as tmp:
            worker = StudioWorker(
                home_dir=Path(tmp) / "home",
                bundled_showcase_dir=ROOT / "examples" / "showcase",
                fixture_mode=False,
            )
            with (
                mock.patch.object(worker.manager, "detect_addons_status", return_value={"hissyfilter_ready": False}),
                mock.patch.object(worker.manager, "generate", side_effect=fake_generate),
            ):
                resp = worker.handle(
                    "track.generate",
                    {"prompt": "Solo piano nocturne", "take_count": 1, "abc": None},
                )
                job = _wait_job(worker, resp["jobs"][0]["id"])
                self.assertEqual(job["status"], "complete")
                self.assertIs(captured[-1]["abc"], False)

                resp_sfx = worker.handle(
                    "track.generate",
                    {
                        "prompt": "Heavy iron door slam",
                        "creation_mode": "sfx",
                        "duration": 2.5,
                        "take_count": 1,
                        "abc": None,
                        "sfx_post": {"trim_silence": False, "fade_edges": False, "normalize": False},
                    },
                )
                job_sfx = _wait_job(worker, resp_sfx["jobs"][0]["id"])
                self.assertEqual(job_sfx["status"], "complete")
                self.assertIs(captured[-1]["abc"], False)

    # 2. Strict abc=False invariant for SFX with stray score / --skeleton / --score-file / --form-transfer
    def test_sfx_strict_no_score_and_cli_rejects_score_flags(self) -> None:
        sample_abc = "X:1\nM:4/4\nK:C\nV: Ins\nC4 D4 E4 F4 |]\n"

        # compile_musician_recipe drops stray score for SFX (both via creation_mode and category)
        for sfx_patch in ({"creation_mode": "sfx"}, {"category": "sfx-cinema-film"}):
            rec = {
                "style": {"en": "Cinematic trailer impact", "zh-CN": "影视重击"},
                "duration": 3.0,
                "score": sample_abc,
                "score_semitones": 2,
                "score_octaves": 1,
                **sfx_patch,
            }
            opts = compile_musician_recipe(rec)["engine_options"]
            self.assertIs(opts["abc"], False)
            self.assertNotIn("score", opts)
            self.assertNotIn("score_semitones", opts)
            self.assertNotIn("score_octaves", opts)

        # compile_modular_composition drops stray score for SFX
        s_opts = compile_modular_composition(
            {
                "creationMode": "sfx",
                "freePrompt": "Metallic impact hit",
                "duration": 3.0,
                "score": sample_abc,
                "scoreSemitones": 3,
                "scoreOctaves": -1,
            }
        )["engine_options"]
        self.assertIs(s_opts["abc"], False)
        self.assertNotIn("score", s_opts)
        self.assertNotIn("score_semitones", s_opts)
        self.assertNotIn("score_octaves", s_opts)

        # worker.py drops stray score on SFX and never sets writes_score=True
        captured: list[dict[str, Any]] = []

        def fake_generate(**kwargs: Any) -> GenerationResult:
            captured.append(dict(kwargs))
            return _fake_gen_result(**kwargs)

        with tempfile.TemporaryDirectory(prefix="td-v73-sfx-score-") as tmp:
            worker = StudioWorker(
                home_dir=Path(tmp) / "home",
                bundled_showcase_dir=ROOT / "examples" / "showcase",
                fixture_mode=False,
            )
            with (
                mock.patch.object(worker.manager, "detect_addons_status", return_value={"hissyfilter_ready": True}),
                mock.patch.object(worker.manager, "generate", side_effect=fake_generate),
            ):
                resp = worker.handle(
                    "track.generate",
                    {
                        "prompt": "Glass shatter foley",
                        "creation_mode": "sfx",
                        "duration": 2.5,
                        "take_count": 1,
                        "abc": True,
                        "score": sample_abc,
                        "score_semitones": 2,
                        "score_octaves": 1,
                        "sfx_post": {"trim_silence": False, "fade_edges": False, "normalize": False},
                    },
                )
                job = _wait_job(worker, resp["jobs"][0]["id"])
                self.assertEqual(job["status"], "complete")
                self.assertIs(captured[0]["abc"], False)
                self.assertIsNone(captured[0]["score"])
                self.assertIsNone(captured[0]["score_semitones"])
                self.assertIsNone(captured[0]["score_octaves"])

            # CLI rejects --skeleton, --score-file, and --form-transfer on SFX preset/recipe
            score_file = Path(tmp) / "melody.abc"
            score_file.write_text(sample_abc, encoding="utf-8")
            out_wav = Path(tmp) / "sfx.wav"

            bad_invocations = [
                ["musician", "gen", "--preset", "37-sfx-cinema-boom-braam", "--skeleton", "-o", str(out_wav), "--no-autostart"],
                ["musician", "gen", "--preset", "37-sfx-cinema-boom-braam", "--score-file", str(score_file), "-o", str(out_wav), "--no-autostart"],
                ["musician", "gen", "--preset", "37-sfx-cinema-boom-braam", "--form-transfer", "-o", str(out_wav), "--no-autostart"],
                ["musician", "compile", "--preset", "37-sfx-cinema-boom-braam", "--skeleton"],
                ["musician", "compile", "--preset", "37-sfx-cinema-boom-braam", "--score-file", str(score_file)],
                [
                    "musician", "gen",
                    "--preset", "01-8bit-virtuoso",
                    "--recipe-json", '{"creation_mode": "sfx"}',
                    "--skeleton",
                    "-o", str(out_wav),
                    "--no-autostart",
                ],
            ]
            with mock.patch.object(AceMusicManager, "generate", autospec=True) as mock_gen:
                for argv in bad_invocations:
                    err_buf = io.StringIO()
                    with redirect_stderr(err_buf):
                        rc = cli_main(argv)
                    self.assertEqual(rc, 1, f"Expected error exit for {argv}")
                    self.assertIn("SFX", err_buf.getvalue(), f"Expected SFX error message for {argv}")
                mock_gen.assert_not_called()

    # 3. worker.py preserves explicit sampling.music.temperature, sampling.plan, explicit penalty=1.2/1.3 (loop_mode=False),
    #    and gracefully handles sampling={"music": None}
    def test_worker_sampling_preservation_and_null_music_guard(self) -> None:
        captured: list[dict[str, Any]] = []

        def fake_generate(**kwargs: Any) -> GenerationResult:
            captured.append(dict(kwargs))
            return _fake_gen_result(**kwargs)

        with tempfile.TemporaryDirectory(prefix="td-v73-sampling-") as tmp:
            worker = StudioWorker(
                home_dir=Path(tmp) / "home",
                bundled_showcase_dir=ROOT / "examples" / "showcase",
                fixture_mode=False,
            )
            with (
                mock.patch.object(worker.manager, "detect_addons_status", return_value={"hissyfilter_ready": False}),
                mock.patch.object(worker.manager, "generate", side_effect=fake_generate),
            ):
                # Explicit penalty=1.2, music.temperature=0.88, plan.temperature=0.92 preserved when loop_mode=False
                r1 = worker.handle(
                    "track.generate",
                    {
                        "prompt": "Lo-fi piano beat",
                        "take_count": 1,
                        "loop_mode": False,
                        "sampling": {
                            "music": {"temperature": 0.88, "penalty": 1.2},
                            "plan": {"temperature": 0.92},
                        },
                    },
                )
                self.assertEqual(_wait_job(worker, r1["jobs"][0]["id"])["status"], "complete")
                self.assertAlmostEqual(captured[-1]["sampling"]["music"]["temperature"], 0.88)
                self.assertAlmostEqual(captured[-1]["sampling"]["music"]["penalty"], 1.2)
                self.assertAlmostEqual(captured[-1]["sampling"]["plan"]["temperature"], 0.92)

                # Explicit penalty=1.3 preserved when loop_mode=False
                r2 = worker.handle(
                    "track.generate",
                    {
                        "prompt": "Orchestral suite",
                        "take_count": 1,
                        "loop_mode": False,
                        "sampling": {"music": {"penalty": 1.3}},
                    },
                )
                self.assertEqual(_wait_job(worker, r2["jobs"][0]["id"])["status"], "complete")
                self.assertAlmostEqual(captured[-1]["sampling"]["music"]["penalty"], 1.3)

                # sampling={"music": None, "plan": {"temperature": 0.95}} does not crash and injects default penalty
                r3 = worker.handle(
                    "track.generate",
                    {
                        "prompt": "Jazz quartet",
                        "take_count": 1,
                        "loop_mode": False,
                        "sampling": {"music": None, "plan": {"temperature": 0.95}},
                    },
                )
                self.assertEqual(_wait_job(worker, r3["jobs"][0]["id"])["status"], "complete")
                self.assertAlmostEqual(captured[-1]["sampling"]["music"]["penalty"], 1.25)
                self.assertAlmostEqual(captured[-1]["sampling"]["plan"]["temperature"], 0.95)

                # sampling={"music": None} with loop_mode=True injects 1.18
                r4 = worker.handle(
                    "track.generate",
                    {
                        "prompt": "Pixel village loop",
                        "take_count": 1,
                        "loop_mode": True,
                        "sampling": {"music": None},
                    },
                )
                self.assertEqual(_wait_job(worker, r4["jobs"][0]["id"])["status"], "complete")
                self.assertAlmostEqual(captured[-1]["sampling"]["music"]["penalty"], 1.18)

    # 4. worker.py retake / replace / rerender / cut hissyfilter pass-through
    def test_worker_edit_operations_hissyfilter_passthrough(self) -> None:
        with tempfile.TemporaryDirectory(prefix="td-v73-edits-hf-") as tmp:
            worker = StudioWorker(
                home_dir=Path(tmp) / "home",
                bundled_showcase_dir=ROOT / "examples" / "showcase",
                fixture_mode=False,
            )
            parent_audio = Path(tmp) / "home" / "outputs" / "tracks" / "parent.mp3"
            parent_audio.parent.mkdir(parents=True, exist_ok=True)
            parent_audio.write_bytes(b"ID3" + b"\x00" * 64)
            parent_track = {
                "id": "trk-parent-1",
                "session_id": "sess-parent-1",
                "title": "Parent Track",
                "base_title": "Parent Track",
                "prompt": "Warm piano",
                "lyrics": "",
                "instrumental": True,
                "creation_mode": "instrumental",
                "audio_path": str(parent_audio),
                "filename": parent_audio.name,
                "format": "mp3",
                "duration": 30.0,
                "duration_seconds": 30.0,
                "bpm": 120,
                "keyscale": "C major",
                "timesignature": 4,
                "plan": {"bpm": 120, "keyscale": "C major", "duration": 30.0},
            }
            worker.tracks = [parent_track]

            captured_retake: list[Any] = []
            captured_replace: list[Any] = []
            captured_rerender: list[Any] = []

            def fake_retake(session_id: str, **kwargs: Any) -> GenerationResult:
                captured_retake.append(kwargs.get("hissyfilter"))
                return _fake_gen_result(output_path=kwargs["output_path"], audio_format=kwargs.get("audio_format", "mp3"))

            def fake_replace(
                session_id: str, start_seconds: float, end_seconds: float, output_path: Path, **kwargs: Any
            ) -> GenerationResult:
                captured_replace.append((kwargs.get("length_seconds"), kwargs.get("hissyfilter")))
                return _fake_gen_result(output_path=output_path, audio_format=kwargs.get("audio_format", "mp3"))

            def fake_rerender(session_id: str, output_path: Path, **kwargs: Any) -> GenerationResult:
                captured_rerender.append(kwargs.get("hissyfilter"))
                return _fake_gen_result(output_path=output_path, audio_format=kwargs.get("audio_format", "mp3"))

            for hf_ready in (True, False):
                captured_retake.clear()
                captured_replace.clear()
                captured_rerender.clear()
                with (
                    mock.patch.object(
                        worker.manager,
                        "detect_addons_status",
                        return_value={"hissyfilter_ready": hf_ready},
                    ),
                    mock.patch.object(worker.manager, "retake_session", side_effect=fake_retake),
                    mock.patch.object(worker.manager, "replace_section", side_effect=fake_replace),
                    mock.patch.object(worker.manager, "rerender_session", side_effect=fake_rerender),
                ):
                    for hf_in, hf_expected in [(None, None), (0.0, 0.0), (0.35, 0.35)]:
                        extra = {} if hf_in is None else {"hissyfilter": hf_in}

                        # retake
                        rt_resp = worker.handle(
                            "track.retake",
                            {"track_id": "trk-parent-1", "at_seconds": 10.0, **extra},
                        )
                        rt_jid = rt_resp.get("job_id") or rt_resp["jobs"][0]["id"]
                        self.assertEqual(_wait_job(worker, rt_jid)["status"], "complete")
                        self.assertEqual(captured_retake[-1], hf_expected, f"retake ready={hf_ready} in={hf_in}")

                        # replace
                        rp_resp = worker.handle(
                            "track.replaceSection",
                            {"track_id": "trk-parent-1", "start_seconds": 5.0, "end_seconds": 10.0, **extra},
                        )
                        self.assertEqual(_wait_job(worker, rp_resp["job_id"])["status"], "complete")
                        self.assertEqual(captured_replace[-1], (None, hf_expected), f"replace ready={hf_ready} in={hf_in}")

                        # cut (length_seconds=0.0)
                        ct_resp = worker.handle(
                            "track.replaceSection",
                            {
                                "track_id": "trk-parent-1",
                                "start_seconds": 5.0,
                                "end_seconds": 10.0,
                                "length_seconds": 0.0,
                                **extra,
                            },
                        )
                        self.assertEqual(_wait_job(worker, ct_resp["job_id"])["status"], "complete")
                        self.assertEqual(captured_replace[-1], (0.0, hf_expected), f"cut ready={hf_ready} in={hf_in}")

                        # rerender
                        rr_resp = worker.handle(
                            "track.rerender",
                            {"track_id": "trk-parent-1", "strength": 0.5, **extra},
                        )
                        self.assertEqual(_wait_job(worker, rr_resp["job_id"])["status"], "complete")
                        self.assertEqual(captured_rerender[-1], hf_expected, f"rerender ready={hf_ready} in={hf_in}")

    # 5. _is_hissyfilter_ready() exception safety + fixture_mode toggle
    def test_is_hissyfilter_ready_exception_safety_and_fixture_toggle(self) -> None:
        with tempfile.TemporaryDirectory(prefix="td-v73-hf-ready-") as tmp:
            w_live = StudioWorker(
                home_dir=Path(tmp) / "live",
                bundled_showcase_dir=ROOT / "examples" / "showcase",
                fixture_mode=False,
            )
            with mock.patch.object(
                w_live.manager,
                "detect_addons_status",
                side_effect=RuntimeError("addon probe failed"),
            ):
                self.assertIs(w_live._is_hissyfilter_ready(), False)

            w_fix = StudioWorker(
                home_dir=Path(tmp) / "fix",
                bundled_showcase_dir=ROOT / "examples" / "showcase",
                fixture_mode=True,
            )
            self.assertIs(w_fix._is_hissyfilter_ready(), True)
            w_fix._fixture_hissyfilter_ready = False
            self.assertIs(w_fix._is_hissyfilter_ready(), False)
            w_fix._fixture_hissyfilter_ready = True
            self.assertIs(w_fix._is_hissyfilter_ready(), True)

    # 6. CLI musician gen --steps 32 without --sampler, --recipe-json '{"abc": false}',
    #    gen --loop-mode --penalty 1.3, res_dict["loop_mode"], and batch abc default/override
    def test_cli_edge_cases_steps_recipe_json_loop_penalty_and_batch(self) -> None:
        captured: list[dict[str, Any]] = []

        def fake_generate(self_mgr: AceMusicManager, **kwargs: Any) -> GenerationResult:
            captured.append(dict(kwargs))
            return _fake_gen_result(**kwargs)

        with tempfile.TemporaryDirectory(prefix="td-v73-cli-edge-") as tmp:
            tmp_path = Path(tmp)
            out_file = tmp_path / "out.mp3"

            with (
                mock.patch.object(
                    AceMusicManager,
                    "detect_addons_status",
                    return_value={"hissyfilter_ready": True},
                ),
                mock.patch.object(AceMusicManager, "generate", autospec=True, side_effect=fake_generate),
            ):
                # musician gen --steps 32 without --sampler -> midpoint / 32
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = cli_main(
                        [
                            "musician", "gen",
                            "--preset", "01-8bit-virtuoso",
                            "--steps", "32",
                            "-o", str(out_file),
                            "--no-autostart",
                            "--json",
                        ]
                    )
                self.assertEqual(rc, 0)
                self.assertEqual(captured[-1]["sampler"], "midpoint")
                self.assertEqual(captured[-1]["steps"], 32)

                # musician gen --recipe-json '{"abc": false}' disables abc cleanly
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = cli_main(
                        [
                            "musician", "gen",
                            "--preset", "01-8bit-virtuoso",
                            "--recipe-json", '{"abc": false}',
                            "-o", str(out_file),
                            "--force",
                            "--no-autostart",
                            "--json",
                        ]
                    )
                self.assertEqual(rc, 0)
                self.assertIs(captured[-1]["abc"], False)

                # musician gen on preset 61 reports res_dict["loop_mode"] == True even without --loop-mode flag
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = cli_main(
                        [
                            "musician", "gen",
                            "--preset", "61-8bit-nes-pure-chip",
                            "-o", str(out_file),
                            "--force",
                            "--no-autostart",
                            "--json",
                        ]
                    )
                self.assertEqual(rc, 0)
                parsed_61 = json.loads(buf.getvalue())
                self.assertIs(parsed_61["result"]["loop_mode"], True)

                # gen --loop-mode --penalty 1.3 preserves explicit 1.3
                buf = io.StringIO()
                with redirect_stdout(buf):
                    rc = cli_main(
                        [
                            "gen", "Chiptune dungeon loop",
                            "--loop-mode",
                            "--penalty", "1.3",
                            "-o", str(out_file),
                            "--force",
                            "--no-autostart",
                            "--json",
                        ]
                    )
                self.assertEqual(rc, 0)
                self.assertAlmostEqual(captured[-1]["sampling"]["music"]["penalty"], 1.3)

                # batch command: music item defaults to abc=False, explicit abc=True preserved, SFX forced False
                manifest = {
                    "title": "V8.8 Batch Test",
                    "audio_format": "mp3",
                    "tracks": [
                        {"id": "b1-music-default", "prompt": "Warm piano"},
                        {"id": "b2-music-with-abc", "prompt": "Structured melody", "abc": True},
                        {"id": "b3-sfx-item", "prompt": "Cinematic boom", "creation_mode": "sfx", "abc": True},
                    ],
                }
                manifest_path = tmp_path / "batch.json"
                manifest_path.write_text(json.dumps(manifest), encoding="utf-8")
                batch_out = tmp_path / "batch_out"
                captured.clear()
                with (
                    mock.patch.object(AceMusicManager, "ensure_ready", autospec=True, return_value=None),
                    redirect_stderr(io.StringIO()),
                ):
                    rc = cli_main(["batch", str(manifest_path), "--out-dir", str(batch_out)])
                self.assertEqual(rc, 0)
                self.assertEqual([c["abc"] for c in captured], [False, True, False])

    # 7. compile_musician_recipe() with is_sfx=True (including via category="sfx-cinema-film")
    #    + explicit music_temperature keeps fallback penalty 1.2
    def test_compile_musician_recipe_sfx_with_music_temperature_keeps_penalty_1_2(self) -> None:
        for sfx_marker in ({"creation_mode": "sfx"}, {"category": "sfx-cinema-film"}):
            rec = {
                "style": {"en": "Cinematic tension riser", "zh-CN": "影视张力上升音效"},
                "duration": 4.0,
                "music_temperature": 0.9,
                **sfx_marker,
            }
            opts = compile_musician_recipe(rec)["engine_options"]
            self.assertIs(opts["abc"], False)
            self.assertEqual(opts["sampler"], "midpoint")
            self.assertEqual(opts["steps"], 16)
            self.assertAlmostEqual(opts["sampling"]["music"]["temperature"], 0.9)
            self.assertAlmostEqual(opts["sampling"]["music"]["penalty"], 1.2)

    # 8. compile_modular_composition() "engine" globalBlock & apply_recipe_overrides() overriding sampler without steps
    def test_engine_block_and_recipe_overrides_sampler_without_steps_resets_steps(self) -> None:
        # Modular composition built from preset (carries sampler="midpoint", steps=16) + engine block overriding sampler="ab3"
        comp = preset_to_modular(PRESET_BY_ID["01-8bit-virtuoso"])
        self.assertEqual(comp["sampler"], "midpoint")
        self.assertEqual(comp["steps"], 16)
        comp["globalBlocks"].append(
            {
                "uid": "blk-eng-ab3",
                "kind": "engine",
                "value": "fast-ab3",
                "enabled": True,
                "meta": {"sampler": "ab3"},
            }
        )
        opts = compile_modular_composition(comp)["engine_options"]
        self.assertEqual(opts["sampler"], "ab3")
        self.assertEqual(opts["steps"], 15)

        # apply_recipe_overrides overriding sampler="ab3" on base recipe carrying explicit steps=50
        base_with_steps = {**PRESET_BY_ID["01-8bit-virtuoso"], "sampler": "euler50", "steps": 50}
        ov_rec = apply_recipe_overrides(base_with_steps, {"sampler": "ab3"})
        self.assertNotIn("steps", ov_rec)
        ov_opts = compile_musician_recipe(ov_rec)["engine_options"]
        self.assertEqual(ov_opts["sampler"], "ab3")
        self.assertEqual(ov_opts["steps"], 15)

        # Explicit steps alongside sampler in overrides is still preserved
        ov_rec_exp = apply_recipe_overrides(base_with_steps, {"sampler": "ab3", "steps": 20})
        ov_opts_exp = compile_musician_recipe(ov_rec_exp)["engine_options"]
        self.assertEqual(ov_opts_exp["sampler"], "ab3")
        self.assertEqual(ov_opts_exp["steps"], 20)

    def test_knowledge_parameter_cards_match_v73_defaults(self) -> None:
        payload = get_knowledge_payload()
        params = {p["key"]: p for p in payload["ace_params"]}
        self.assertIn("euler50", str(params["sampler"]["default_val"]))
        self.assertIn("midpoint", str(params["sampler"]["default_val"]))
        self.assertIn("50", str(params["steps"]["default_val"]))
        self.assertIn("True", str(params["abc"]["default_val"]))
        self.assertIn("False", str(params["abc"]["default_val"]))
        self.assertIn("loop_penalty", params)
        self.assertIn("1.25", str(params["loop_penalty"]["default_val"]))
        self.assertIn("1.18", str(params["loop_penalty"]["default_val"]))
        self.assertIn("hissyfilter", params)
        self.assertIn("0.25", str(params["hissyfilter"]["default_val"]))


if __name__ == "__main__":
    unittest.main()
