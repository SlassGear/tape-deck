"""V7.4 Backend Unit Tests: 3-Tier Quality Presets, Showcase Zero-Bloat & Duration-Structure Adaptation.

Covers:
1. Pillar 1: `midpoint / 16` default solver + `QUALITY_PRESETS` (`fast / default / high`) across
   `constants.py`, `musician.py`, `worker.py`, `cli.py` (`generate` & `musician gen`), and `knowledge.py`,
   with explicit `--sampler` / `--steps` taking precedence and SFX strictly isolated.
2. Pillar 2: Showcase apply zero-bloat (`baseStageCues` + blueprint boilerplate suppression +
   duplicate `"Organic arrangement progression"` / `"自然编排推进"` guard + CJK-in-EN language purity guard),
   while customized stages still append cleanly.
3. Pillar 3: `analyze_structure_duration_fit` 3-tier severity (`ok` / `advisory` / `warning`) across
   Method 2 `draftLyrics` (`warning`, `structure_enforced=True`), Method 1 `advisory` (`30s`/6 stages,
   `180s`/2 stages), `loop_mode` generous window (`50s` ok, `20s` & `150s` advisory), SFX, and all 57
   non-SFX music presets returning `status == "ok"`.
"""

from __future__ import annotations

import io
import json
import re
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

from tape_deck.catalog_v4 import STRUCTURE_BLUEPRINTS, analyze_structure_duration_fit
from tape_deck.catalog_v72 import DRAFT_LYRICS_TEMPLATE_BY_ID
from tape_deck.cli import build_parser, main as cli_main
from tape_deck.client import AceMusicError, AceMusicManager, GenerationResult
from tape_deck.constants import (
    DEFAULT_MUSIC_SAMPLER,
    DEFAULT_MUSIC_STEPS,
    QUALITY_PRESETS,
    resolve_quality_preset,
    resolve_sampler_and_steps,
)
from tape_deck.knowledge import get_knowledge_payload
from tape_deck.musician import (
    MUSICIAN_PRESETS,
    PRESET_BY_ID,
    apply_recipe_overrides,
    compile_modular_composition,
    compile_musician_recipe,
    preset_to_modular,
)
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
        session_id="sess-v74-test",
        output_path=output_path,
        audio_format=kwargs.get("audio_format") or "mp3",
        duration_seconds=float(kwargs.get("duration") or 30.0),
        elapsed_seconds=1.0,
        seed=int(kwargs.get("seed") or 42),
        caption=str(kwargs.get("caption") or "Test caption"),
        plan={"bpm": kwargs.get("bpm") or 120, "keyscale": kwargs.get("keyscale") or "C major", "duration": kwargs.get("duration") or 30},
        score_abc="X:1\nK:C\nV: Ins\nC4D4E4F4|]" if kwargs.get("abc") else None,
        score_path=None,
    )


def _simulate_library_entry_to_modular(entry: dict[str, Any]) -> dict[str, Any]:
    """Mirror desktop `libraryEntryToModular` parsing of a showcase catalog entry with `baseStageCues`."""
    stages: list[dict[str, Any]] = []
    cur: dict[str, Any] | None = None
    for raw_ln in str(entry.get("lyrics") or "").splitlines():
        ln = raw_ln.strip()
        if not ln:
            continue
        m = re.fullmatch(r"\[([^\]]+)\]", ln)
        if m:
            body = m.group(1).strip()
            if " - " in body:
                tag, cue = body.split(" - ", 1)
            else:
                tag, cue = body, ""
            cur = {
                "id": f"stg-{len(stages) + 1}",
                "tag": tag.strip(),
                "enabled": True,
                "blocks": [],
                "customCue": cue.strip(),
                "lyrics": "",
            }
            stages.append(cur)
        elif cur is not None:
            cur["lyrics"] = (cur["lyrics"] + "\n" + ln).strip()

    return {
        "name": entry.get("title", {}).get("en") or entry["id"],
        "basePresetId": None,
        "creationMode": "sfx" if entry.get("variant") == "sfx" else ("instrumental" if entry.get("instrumental", True) else "vocal"),
        "freePrompt": str(entry.get("prompt") or ""),
        "styleEn": "",
        "styleZh": "",
        "globalBlocks": [],
        "stages": stages,
        "baseStageCues": [s["customCue"] for s in stages if s.get("customCue")],
        "bpm": entry.get("bpm"),
        "keyscale": entry.get("keyscale") or "",
        "timesignature": 4,
        "duration": entry.get("duration") or 60,
        "instrumental": bool(entry.get("instrumental", True)),
        "loopMode": bool(entry.get("default_loop", False)),
    }


class TestV74QualityTiersAndDefaultSolver(unittest.TestCase):
    def test_constants_and_resolve_quality_preset(self) -> None:
        self.assertEqual(DEFAULT_MUSIC_SAMPLER, "midpoint")
        self.assertEqual(DEFAULT_MUSIC_STEPS, 16)
        self.assertEqual(
            QUALITY_PRESETS,
            {"fast": ("ab3", 15), "default": ("midpoint", 16), "high": ("euler50", 50)},
        )
        self.assertEqual(resolve_quality_preset("fast"), ("ab3", 15))
        self.assertEqual(resolve_quality_preset("default"), ("midpoint", 16))
        self.assertEqual(resolve_quality_preset("high"), ("euler50", 50))
        self.assertEqual(resolve_quality_preset("HIGH"), ("euler50", 50))
        self.assertEqual(resolve_quality_preset("unknown"), (None, None))
        self.assertEqual(resolve_quality_preset(None), (None, None))

        # Precedence matrix
        self.assertEqual(resolve_sampler_and_steps(None, None), ("midpoint", 16))
        self.assertEqual(resolve_sampler_and_steps(None, None, quality="fast"), ("ab3", 15))
        self.assertEqual(resolve_sampler_and_steps(None, None, quality="default"), ("midpoint", 16))
        self.assertEqual(resolve_sampler_and_steps(None, None, quality="high"), ("euler50", 50))
        # Explicit sampler / steps override quality
        self.assertEqual(resolve_sampler_and_steps("ab3", None, quality="high"), ("ab3", 15))
        self.assertEqual(resolve_sampler_and_steps(None, 24, quality="high"), ("euler50", 24))
        self.assertEqual(resolve_sampler_and_steps("midpoint", 20, quality="fast"), ("midpoint", 20))
        # SFX ignores quality tier
        self.assertEqual(resolve_sampler_and_steps(None, None, is_sfx=True, quality="high"), ("midpoint", 16))
        self.assertEqual(resolve_sampler_and_steps(None, None, is_sfx=True, quality="fast"), ("midpoint", 16))

    def test_musician_and_worker_quality_tier_support(self) -> None:
        base = PRESET_BY_ID["01-8bit-virtuoso"]
        for q, expected in [("fast", ("ab3", 15)), ("default", ("midpoint", 16)), ("high", ("euler50", 50))]:
            r = apply_recipe_overrides(base, {"quality": q})
            opts = compile_musician_recipe(r)["engine_options"]
            self.assertEqual((opts["sampler"], opts["steps"]), expected)

            m_opts = compile_modular_composition({"freePrompt": "Warm piano solo", "quality": q})["engine_options"]
            self.assertEqual((m_opts["sampler"], m_opts["steps"]), expected)

        # Explicit sampler overrides quality in modular composition
        ov_opts = compile_modular_composition(
            {"freePrompt": "Warm piano solo", "quality": "high", "sampler": "ab3"}
        )["engine_options"]
        self.assertEqual((ov_opts["sampler"], ov_opts["steps"]), ("ab3", 15))

        # apply_recipe_overrides: valid quality overrides explicit euler50/50 -> ab3/15,
        # while invalid/empty quality preserves existing sampler/steps!
        explicit_base = {**base, "sampler": "euler50", "steps": 50}
        r_valid = apply_recipe_overrides(explicit_base, {"quality": "fast"})
        opts_valid = compile_musician_recipe(r_valid)["engine_options"]
        self.assertEqual((opts_valid["sampler"], opts_valid["steps"]), ("ab3", 15))

        for bad_q in ("invalid", "", None):
            r_bad = apply_recipe_overrides(explicit_base, {"quality": bad_q})
            opts_bad = compile_musician_recipe(r_bad)["engine_options"]
            self.assertEqual((opts_bad["sampler"], opts_bad["steps"]), ("euler50", 50), bad_q)

        # compile_modular_composition "engine" globalBlock with valid/invalid quality and sampler=None
        eng_high = compile_modular_composition(
            {
                "freePrompt": "Warm piano solo",
                "sampler": "midpoint",
                "steps": 16,
                "globalBlocks": [
                    {"uid": "e1", "kind": "engine", "value": "engine", "enabled": True, "meta": {"quality": "high"}}
                ],
            }
        )["engine_options"]
        self.assertEqual((eng_high["sampler"], eng_high["steps"]), ("euler50", 50))

        eng_invalid = compile_modular_composition(
            {
                "freePrompt": "Warm piano solo",
                "sampler": "euler50",
                "steps": 50,
                "globalBlocks": [
                    {"uid": "e2", "kind": "engine", "value": "engine", "enabled": True, "meta": {"quality": "invalid"}}
                ],
            }
        )["engine_options"]
        self.assertEqual((eng_invalid["sampler"], eng_invalid["steps"]), ("euler50", 50))

        eng_none_sampler = compile_modular_composition(
            {
                "freePrompt": "Warm piano solo",
                "globalBlocks": [
                    {"uid": "e3", "kind": "engine", "value": "engine", "enabled": True, "meta": {"sampler": None}}
                ],
            }
        )["engine_options"]
        self.assertEqual((eng_none_sampler["sampler"], eng_none_sampler["steps"]), ("midpoint", 16))
        self.assertNotEqual(eng_none_sampler["sampler"], "None")

        # Worker track.generate honors quality & explicit overrides and rejects unknown quality tier
        captured: list[dict[str, Any]] = []

        def fake_generate(**kwargs: Any) -> GenerationResult:
            captured.append(dict(kwargs))
            return _fake_gen_result(**kwargs)

        with tempfile.TemporaryDirectory(prefix="td-v74-worker-q-") as tmp:
            worker = StudioWorker(
                home_dir=Path(tmp) / "home",
                bundled_showcase_dir=ROOT / "examples" / "showcase",
                fixture_mode=False,
            )
            with (
                mock.patch.object(worker.manager, "detect_addons_status", return_value={"hissyfilter_ready": False}),
                mock.patch.object(worker.manager, "generate", side_effect=fake_generate),
            ):
                with self.assertRaises(AceMusicError) as ctx_err:
                    worker.handle(
                        "track.generate",
                        {"prompt": "Warm retro synthwave", "take_count": 1, "quality": "ultra"},
                    )
                self.assertIn("Unsupported quality tier", str(ctx_err.exception))

                cases = [
                    ({}, ("midpoint", 16)),
                    ({"quality": "fast"}, ("ab3", 15)),
                    ({"quality": "high"}, ("euler50", 50)),
                    ({"quality": "high", "sampler": "midpoint"}, ("midpoint", 16)),
                    ({"quality": "fast", "steps": 22}, ("ab3", 22)),
                    (
                        {"creation_mode": "sfx", "duration": 3.0, "quality": "high", "sfx_post": {"trim_silence": False, "fade_edges": False, "normalize": False}},
                        ("midpoint", 16),
                    ),
                ]
                for params, expected in cases:
                    resp = worker.handle(
                        "track.generate",
                        {"prompt": "Warm retro synthwave", "take_count": 1, **params},
                    )
                    job = _wait_job(worker, resp["jobs"][0]["id"])
                    self.assertEqual(job["status"], "complete", job.get("error"))
                    self.assertEqual((captured[-1]["sampler"], captured[-1]["steps"]), expected, params)

    def test_cli_quality_flag_and_precedence(self) -> None:
        parser = build_parser()
        self.assertEqual(parser.parse_args(["gen", "piano", "--quality", "fast"]).quality, "fast")
        self.assertEqual(parser.parse_args(["musician", "gen", "--preset", "01-8bit-virtuoso", "--quality", "high"]).quality, "high")
        err_buf = io.StringIO()
        with redirect_stderr(err_buf), self.assertRaises(SystemExit) as sys_ex:
            parser.parse_args(["gen", "piano", "--quality", "invalid"])
        self.assertEqual(sys_ex.exception.code, 2)
        with redirect_stderr(io.StringIO()), self.assertRaises(SystemExit) as sys_ex2:
            parser.parse_args(["musician", "gen", "--preset", "01-8bit-virtuoso", "--quality", "invalid"])
        self.assertEqual(sys_ex2.exception.code, 2)

        captured: list[dict[str, Any]] = []

        def fake_generate(self_mgr: AceMusicManager, **kwargs: Any) -> GenerationResult:
            captured.append(dict(kwargs))
            return _fake_gen_result(**kwargs)

        with tempfile.TemporaryDirectory(prefix="td-v74-cli-q-") as tmp:
            out_file = Path(tmp) / "out.mp3"
            with (
                mock.patch.object(AceMusicManager, "detect_addons_status", return_value={"hissyfilter_ready": False}),
                mock.patch.object(AceMusicManager, "generate", autospec=True, side_effect=fake_generate),
            ):
                cli_cases = [
                    (["gen", "Warm jazz trio"], ("midpoint", 16)),
                    (["gen", "Warm jazz trio", "--quality", "fast"], ("ab3", 15)),
                    (["gen", "Warm jazz trio", "--quality", "high"], ("euler50", 50)),
                    (["gen", "Warm jazz trio", "--quality", "high", "--sampler", "ab3"], ("ab3", 15)),
                    (["gen", "Warm jazz trio", "--quality", "high", "--steps", "30"], ("euler50", 30)),
                    (["musician", "gen", "--preset", "01-8bit-virtuoso"], ("midpoint", 16)),
                    (["musician", "gen", "--preset", "01-8bit-virtuoso", "--quality", "fast"], ("ab3", 15)),
                    (["musician", "gen", "--preset", "01-8bit-virtuoso", "--quality", "high"], ("euler50", 50)),
                    (["musician", "gen", "--preset", "01-8bit-virtuoso", "--quality", "high", "--sampler", "midpoint"], ("midpoint", 16)),
                    (["musician", "gen", "--preset", "01-8bit-virtuoso", "--quality", "fast", "--steps", "20"], ("ab3", 20)),
                    (["musician", "gen", "--preset", "01-8bit-virtuoso", "--recipe-json", '{"quality": "high"}'], ("euler50", 50)),
                    (["musician", "gen", "--preset", "37-sfx-cinema-boom-braam", "--quality", "high"], ("midpoint", 16)),
                ]
                for argv, expected in cli_cases:
                    buf = io.StringIO()
                    with redirect_stdout(buf):
                        rc = cli_main([*argv, "-o", str(out_file), "--force", "--no-autostart", "--json"])
                    self.assertEqual(rc, 0, argv)
                    self.assertEqual((captured[-1]["sampler"], captured[-1]["steps"]), expected, argv)

    def test_knowledge_cards_reflect_midpoint_default_and_3_tiers(self) -> None:
        params = {p["key"]: p for p in get_knowledge_payload()["ace_params"]}
        sampler_card = json.dumps(params["sampler"], ensure_ascii=False)
        steps_card = json.dumps(params["steps"], ensure_ascii=False)
        for token in ("midpoint", "ab3", "euler50", "fast", "default", "high"):
            self.assertIn(token, sampler_card)
        for token in ("16", "15", "50"):
            self.assertIn(token, steps_card)


class TestV74ShowcaseZeroBloatAndLanguagePurity(unittest.TestCase):
    def setUp(self) -> None:
        raw = json.loads((ROOT / "examples" / "showcase" / "catalog.json").read_text(encoding="utf-8"))
        self.entries = {e["id"]: e for e in raw["entries"]}

    def test_showcase_entries_apply_with_zero_bloat_and_zero_duplication(self) -> None:
        for sid in ("01-8bit-bgm-generic", "01-8bit-bgm-ambient", "60-symphonic-rock-boss-loop"):
            entry = self.entries[sid]
            comp = _simulate_library_entry_to_modular(entry)
            compiled = compile_modular_composition(comp, prompt_lang="en")
            orig_prompt = entry["prompt"]
            if sid == "60-symphonic-rock-boss-loop":
                # default_loop=True; original already mentions loop + no fade out, or at most loop cue; zero duplicate progression!
                self.assertEqual(
                    compiled["prompt_en"].lower().count("organic arrangement progression"),
                    1,
                    compiled["prompt_en"],
                )
                self.assertNotRegex(compiled["prompt_en"], r"[\u4e00-\u9fff]")
                self.assertTrue(compiled["prompt_en"].startswith(orig_prompt))
            else:
                self.assertEqual(compiled["prompt_en"], orig_prompt)
                self.assertEqual(compiled["arrangement_arc"]["en"], "")
                self.assertEqual(compiled["arrangement_arc"]["stage_count"], 0)

    def test_customized_stage_on_showcase_appends_only_the_customization(self) -> None:
        entry = self.entries["01-8bit-bgm-generic"]
        comp = _simulate_library_entry_to_modular(entry)
        # User edits ONLY stage 3 (Bridge) and drops a local instrument block on stage 4
        comp["stages"][3]["customCue"] = "dramatic minor key harp arpeggio breakdown"
        comp["stages"][4]["blocks"].append(
            {
                "uid": "blk-local-1",
                "kind": "instrument",
                "role": "lead",
                "value": "heroic French horn fanfare",
                "labelEn": "heroic French horn fanfare",
                "labelZh": "史诗圆号铜管主奏",
                "enabled": True,
            }
        )
        compiled = compile_modular_composition(comp, prompt_lang="en")
        self.assertIn("Organic arrangement progression:", compiled["prompt_en"])
        self.assertIn("dramatic minor key harp arpeggio breakdown", compiled["prompt_en"])
        self.assertIn("heroic French horn fanfare", compiled["prompt_en"])
        # Unmodified showcase cues MUST NOT appear in the appended progression!
        self.assertNotIn("crisp NES square-wave pickup", compiled["prompt_en"])
        self.assertNotIn("clean loop turnaround", compiled["prompt_en"])
        self.assertEqual(compiled["arrangement_arc"]["stage_count"], 2)

    def test_duplicate_progression_guard_prevents_double_append(self) -> None:
        entry = self.entries["60-symphonic-rock-boss-loop"]
        comp = _simulate_library_entry_to_modular(entry)
        # Even if user adds a brand-new stage cue on a prompt that already has Organic arrangement progression
        comp["stages"][0]["customCue"] = "new blazing timpani roll opening"
        compiled = compile_modular_composition(comp, prompt_lang="en")
        self.assertEqual(
            compiled["prompt_en"].lower().count("organic arrangement progression"),
            1,
        )
        self.assertNotIn("new blazing timpani roll opening", compiled["prompt_en"])
        self.assertTrue(compiled["arrangement_arc"]["en"].lower().startswith("organic arrangement progression:"))

        # Chinese duplicate guard for "自然编排推进"
        zh_comp = {
            "creationMode": "instrumental",
            "freePrompt": "恢宏国风交响乐。自然编排推进：开场以古筝引入。",
            "stages": [{"id": "s1", "tag": "Bridge", "enabled": True, "blocks": [], "customCue": "二胡深情独奏", "lyrics": ""}],
            "duration": 90,
        }
        c_zh = compile_modular_composition(zh_comp, prompt_lang="zh-CN")
        self.assertEqual(c_zh["prompt_zh"], zh_comp["freePrompt"])
        self.assertIn("自然编排推进", c_zh["arrangement_arc"]["zh-CN"])

    def test_blueprint_boilerplate_cues_do_not_bloat_prompt(self) -> None:
        for bp in STRUCTURE_BLUEPRINTS:
            if bp["mode"] == "sfx":
                continue
            comp = {
                "creationMode": bp["mode"],
                "instrumental": bp["mode"] != "vocal",
                "freePrompt": "Warm sunlit acoustic guitar and piano instrumental.",
                "stages": [
                    {
                        "id": f"s-{i}",
                        "tag": st["tag"],
                        "enabled": True,
                        "blocks": [],
                        "customCue": st["cue"],
                        "lyrics": "",
                    }
                    for i, st in enumerate(bp["stages"], 1)
                ],
                "duration": bp["recommended_duration"],
            }
            compiled = compile_modular_composition(comp, prompt_lang="en")
            self.assertEqual(compiled["prompt_en"], comp["freePrompt"], f"Blueprint {bp['id']} bloated prompt")

    def test_cjk_language_purity_guard_keeps_en_clean_and_zh_intact(self) -> None:
        comp = {
            "creationMode": "instrumental",
            "instrumental": True,
            "freePrompt": "Epic symphonic rock battle loop with distorted electric guitar and strings, instrumental.",
            "stages": [
                {
                    "id": "s1",
                    "tag": "交锋起手",
                    "enabled": True,
                    "blocks": [],
                    "customCue": "失真电吉他 Riff, 短弓急弦乐, 双踩重鼓 — 弗里吉亚凶险感起手",
                    "lyrics": "",
                },
                {
                    "id": "s2",
                    "tag": "Bridge",
                    "enabled": True,
                    "blocks": [
                        {
                            "uid": "b1",
                            "kind": "instrument",
                            "role": "lead",
                            "value": "expressive solo violin",
                            "labelEn": "expressive solo violin",
                            "labelZh": "抒情独奏小提琴",
                            "enabled": True,
                        }
                    ],
                    "customCue": "高燃拉满情绪冲刺",
                    "lyrics": "",
                },
            ],
            "duration": 60,
        }
        compiled_en = compile_modular_composition(comp, prompt_lang="en")
        # prompt_en must have ZERO raw Chinese prose injected
        self.assertNotRegex(compiled_en["prompt_en"], r"[\u4e00-\u9fff]")
        # Stage 2's English block STILL appears in prompt_en
        self.assertIn("expressive solo violin", compiled_en["prompt_en"])
        # Chinese cues remain intact in prompt_zh and compiled_lyrics (sections_compiled)
        self.assertIn("失真电吉他 Riff", compiled_en["prompt_zh"])
        self.assertIn("高燃拉满情绪冲刺", compiled_en["prompt_zh"])
        self.assertIn("失真电吉他 Riff", compiled_en["compiled_lyrics"])

    def test_strict_cjk_purity_zh_to_en_hit_snake_case_alias_and_independent_guards(self) -> None:
        # 1. Mixed Latin+CJK cues MUST produce ZERO CJK in prompt_en while keeping ZH intact;
        #    known _ZH_TO_EN cues translate cleanly into prompt_en; base_stage_cues snake_case alias works.
        comp_mixed = {
            "creationMode": "instrumental",
            "instrumental": True,
            "freePrompt": "High-energy anime rock instrumental.",
            "base_stage_cues": ["unmodified boilerplate opening cue"],
            "stages": [
                {"id": "s0", "tag": "Intro", "enabled": True, "blocks": [], "customCue": "unmodified boilerplate opening cue", "lyrics": ""},
                {"id": "s1", "tag": "Verse 1", "enabled": True, "blocks": [], "customCue": "Electric guitar solo 失真独奏", "lyrics": ""},
                {"id": "s2", "tag": "Chorus", "enabled": True, "blocks": [], "customCue": "Distorted electric guitar Riff with 双踩重鼓", "lyrics": ""},
                {"id": "s3", "tag": "Bridge", "enabled": True, "blocks": [], "customCue": "清亮竹笛", "lyrics": ""},
            ],
            "duration": 90,
        }
        res_mixed = compile_modular_composition(comp_mixed, prompt_lang="en")
        self.assertNotRegex(res_mixed["prompt_en"], r"[\u4e00-\u9fff]", res_mixed["prompt_en"])
        self.assertNotIn("unmodified boilerplate opening cue", res_mixed["prompt_en"])
        # _ZH_TO_EN hit ("清亮竹笛" -> "bamboo dizi flute") appears in prompt_en
        self.assertIn("bamboo dizi flute", res_mixed["prompt_en"])
        # Mixed cues are preserved in prompt_zh and sections_compiled (compiled_lyrics)
        self.assertIn("Electric guitar solo 失真独奏", res_mixed["prompt_zh"])
        self.assertIn("Distorted electric guitar Riff with 双踩重鼓", res_mixed["prompt_zh"])
        self.assertIn("Electric guitar solo 失真独奏", res_mixed["compiled_lyrics"])

        # 2. Natural prose WITHOUT colon MUST NOT false-trigger duplicate guard
        comp_prose = {
            "creationMode": "instrumental",
            "instrumental": True,
            "freePrompt": "Cinematic piece with an organic arrangement progression from soft piano to orchestra.",
            "stages": [
                {"id": "p1", "tag": "Climax", "enabled": True, "blocks": [], "customCue": "soaring French horn fanfare", "lyrics": ""},
            ],
            "duration": 90,
        }
        res_prose = compile_modular_composition(comp_prose, prompt_lang="en")
        self.assertIn("Organic arrangement progression: peaks with soaring French horn fanfare.", res_prose["prompt_en"])
        self.assertEqual(res_prose["arrangement_arc"]["stage_count"], 1)

        # 3. Pre-existing EN progression with decimal ("0.5s") is extracted without truncation,
        #    consistent whether candidate_entries is empty or non-empty, NEVER leaks into zh-CN,
        #    and does NOT block ZH stage cues under prompt_lang="zh-CN"!
        en_with_decimal = "Epic rock battle. Organic arrangement progression: opens with 0.5s timpani swell, builds to climax."
        comp_empty_cand = {
            "creationMode": "instrumental",
            "instrumental": True,
            "freePrompt": en_with_decimal,
            "stages": [],
            "duration": 90,
        }
        res_empty = compile_modular_composition(comp_empty_cand, prompt_lang="en")
        self.assertEqual(
            res_empty["arrangement_arc"]["en"],
            "Organic arrangement progression: opens with 0.5s timpani swell, builds to climax.",
        )
        self.assertEqual(res_empty["arrangement_arc"]["zh-CN"], "")
        self.assertEqual(res_empty["arrangement_arc"]["stage_count"], 0)

        comp_zh_with_en_arc = {
            "creationMode": "instrumental",
            "instrumental": True,
            "freePrompt": en_with_decimal,
            "stages": [
                {"id": "z1", "tag": "Bridge", "enabled": True, "blocks": [], "customCue": "二胡深情独奏", "lyrics": ""},
            ],
            "duration": 90,
        }
        res_zh = compile_modular_composition(comp_zh_with_en_arc, prompt_lang="zh-CN")
        self.assertEqual(res_zh["prompt_en"], en_with_decimal)
        self.assertEqual(
            res_zh["arrangement_arc"]["en"],
            "Organic arrangement progression: opens with 0.5s timpani swell, builds to climax.",
        )
        self.assertIn("自然编排走向：中段过渡至二胡深情独奏。", res_zh["prompt_zh"])
        self.assertEqual(res_zh["arrangement_arc"]["zh-CN"], "自然编排走向：中段过渡至二胡深情独奏。")
        self.assertEqual(res_zh["arrangement_arc"]["stage_count"], 1)

        # 4. Independent 480-char EN / ZH stage-summary budgets: long Chinese stage cues never starve EN blocks
        long_zh_cue = "极其恢宏壮丽的史诗级交响战鼓与电吉他失真连复段层叠推进" * 4  # ~108 chars each
        comp_budget = {
            "creationMode": "instrumental",
            "instrumental": True,
            "freePrompt": "Heroic orchestral metal instrumental.",
            "stages": [
                {
                    "id": f"b{i}",
                    "tag": tag,
                    "enabled": True,
                    "blocks": [
                        {
                            "uid": f"blk-{i}",
                            "kind": "instrument",
                            "role": "lead",
                            "value": f"solo violin motif {i}",
                            "labelEn": f"solo violin motif {i}",
                            "labelZh": f"小提琴主题{i}",
                            "enabled": True,
                        }
                    ],
                    "customCue": f"{long_zh_cue}{i}",
                    "lyrics": "",
                }
                for i, tag in enumerate(("Intro", "Verse 1", "Pre-Chorus", "Chorus", "Bridge", "Outro"), 1)
            ],
            "duration": 120,
        }
        res_budget = compile_modular_composition(comp_budget, prompt_lang="en")
        for i in range(1, 7):
            self.assertIn(f"solo violin motif {i}", res_budget["prompt_en"])
        self.assertEqual(res_budget["arrangement_arc"]["stage_count"], 6)
        self.assertLessEqual(len(res_budget["arrangement_arc"]["zh-CN"]), 480)
        self.assertNotRegex(res_budget["prompt_en"], r"[\u4e00-\u9fff]")

    def test_all_52_showcase_entries_sweep(self) -> None:
        self.assertEqual(len(self.entries), 52)
        for sid, entry in self.entries.items():
            comp = _simulate_library_entry_to_modular(entry)
            fit = analyze_structure_duration_fit(comp)
            self.assertEqual(fit["status"], "ok", f"Showcase {sid} failed duration fit: {fit}")
            compiled = compile_modular_composition(comp, prompt_lang="en")
            self.assertNotRegex(compiled["prompt_en"], r"[\u4e00-\u9fff]", f"CJK leaked in {sid}")
            self.assertLessEqual(
                compiled["prompt_en"].lower().count("organic arrangement progression:"),
                1,
                f"Duplicate progression in {sid}: {compiled['prompt_en']}",
            )


class TestV74DurationStructureFit(unittest.TestCase):
    def test_method2_vocal_score_transfer_strict_enforcement(self) -> None:
        battle_lyrics = DRAFT_LYRICS_TEMPLATE_BY_ID["guofeng-battle-6"]["lyrics"]
        for key_strat, key_lyrics in [
            ("instrumentalStrategy", "draftLyrics"),
            ("form_method", "draft_lyrics"),
        ]:
            # Too short at 30s and 60s -> warning + structure_enforced=True
            for short_dur in (30, 60):
                fit = analyze_structure_duration_fit(
                    {
                        "creationMode": "instrumental",
                        key_strat: "vocal-score-transfer",
                        key_lyrics: battle_lyrics,
                        "duration": short_dur,
                    }
                )
                self.assertEqual(fit["status"], "too_short_for_structure", (key_strat, short_dur, fit))
                self.assertEqual(fit["severity"], "warning")
                self.assertTrue(fit["structure_enforced"])
                self.assertEqual(fit["recommended_min"], 85)
                self.assertEqual(fit["recommended_max"], 135)
                self.assertEqual(fit["recommended_duration"], 100)

            # Matching at 100s -> ok + severity="ok" + structure_enforced=True
            fit_ok = analyze_structure_duration_fit(
                {
                    "creationMode": "instrumental",
                    key_strat: "vocal-score-transfer",
                    key_lyrics: battle_lyrics,
                    "duration": 100,
                }
            )
            self.assertEqual(fit_ok["status"], "ok")
            self.assertEqual(fit_ok["severity"], "ok")
            self.assertTrue(fit_ok["structure_enforced"])

            # Too long at 180s -> warning + structure_enforced=True
            fit_long = analyze_structure_duration_fit(
                {
                    "creationMode": "instrumental",
                    key_strat: "vocal-score-transfer",
                    key_lyrics: battle_lyrics,
                    "duration": 180,
                }
            )
            self.assertEqual(fit_long["status"], "too_long_for_structure")
            self.assertEqual(fit_long["severity"], "warning")
            self.assertTrue(fit_long["structure_enforced"])

            # Auto duration -> ok + structure_enforced=True
            fit_auto = analyze_structure_duration_fit(
                {
                    "creationMode": "instrumental",
                    key_strat: "vocal-score-transfer",
                    key_lyrics: battle_lyrics,
                    "duration": None,
                }
            )
            self.assertEqual(fit_auto["status"], "ok")
            self.assertEqual(fit_auto["severity"], "ok")
            self.assertTrue(fit_auto["structure_enforced"])

    def test_method2_edge_cases_and_method1_blueprint_suggestion(self) -> None:
        # 1. Headerless plain lyric lines -> Method 2 still enforced (estimates stages from line count)
        plain_lyrics = "\n".join(
            [
                "Line one of battle song",
                "Line two rising higher",
                "Line three crashing steel",
                "Line four banners flying",
                "Line five thunder rolls",
                "Line six victory dawn",
            ]
        )
        fit_plain = analyze_structure_duration_fit(
            {
                "creationMode": "instrumental",
                "instrumentalStrategy": "vocal-score-transfer",
                "draftLyrics": plain_lyrics,
                "duration": 40,
            }
        )
        self.assertEqual(fit_plain["status"], "ok")
        self.assertTrue(fit_plain["structure_enforced"])

        # 2. Single section -> singular grammar ("1 draft-lyric section")
        fit_single = analyze_structure_duration_fit(
            {
                "creationMode": "instrumental",
                "instrumentalStrategy": "vocal-score-transfer",
                "draftLyrics": "[Chorus]\nShine into the morning light",
                "duration": 120,
            }
        )
        self.assertEqual(fit_single["status"], "too_long_for_structure")
        self.assertEqual(fit_single["severity"], "warning")
        self.assertTrue(fit_single["structure_enforced"])
        self.assertIn("1 draft-lyric section (1 line)", fit_single["en"])

        # 3. Bracket-only draftLyrics (0 singable lines) -> falls back cleanly to Method 1 (not enforced)
        fit_brackets_only = analyze_structure_duration_fit(
            {
                "creationMode": "instrumental",
                "instrumentalStrategy": "vocal-score-transfer",
                "draftLyrics": "[Intro]\n\n[Chorus]\n\n[Outro]",
                "duration": 60,
            }
        )
        self.assertFalse(fit_brackets_only["structure_enforced"])
        self.assertEqual(fit_brackets_only["status"], "ok")

        # 4. Empty draftLyrics -> falls back cleanly to Method 1
        fit_empty_draft = analyze_structure_duration_fit(
            {
                "creationMode": "instrumental",
                "instrumentalStrategy": "vocal-score-transfer",
                "draftLyrics": "   ",
                "duration": 60,
            }
        )
        self.assertFalse(fit_empty_draft["structure_enforced"])
        self.assertEqual(fit_empty_draft["status"], "ok")

        # 5. Method 2 + locked ABC score -> locked score takes precedence (bar-based)
        score_16_bars = "X:1\nM:4/4\nQ:1/4=120\nK:C\n" + "|CDEF GABc" * 16 + "|]"
        fit_score_prec = analyze_structure_duration_fit(
            {
                "creationMode": "instrumental",
                "instrumentalStrategy": "vocal-score-transfer",
                "draftLyrics": DRAFT_LYRICS_TEMPLATE_BY_ID["guofeng-battle-6"]["lyrics"],
                "score": score_16_bars,
                "bpm": 120,
                "duration": 32,
            }
        )
        self.assertTrue(fit_score_prec["structure_enforced"])
        self.assertEqual(fit_score_prec["status"], "ok")
        self.assertIn("16 bars", fit_score_prec["en"])

        # 6. Method 1 too_long_for_structure when stage_cnt >= 6 suggests "rock-anime-op" (8 stages)
        fit_6_long = analyze_structure_duration_fit(
            {
                "creationMode": "instrumental",
                "duration": 200,
                "stages": [{"tag": f"Stage {i}", "enabled": True, "lyrics": ""} for i in range(1, 7)],
            }
        )
        self.assertEqual(fit_6_long["status"], "too_long_for_structure")
        self.assertEqual(fit_6_long["severity"], "advisory")
        self.assertEqual(fit_6_long["suggested_blueprint_id"], "rock-anime-op")

    def test_method1_advisory_and_loop_mode_generous_window(self) -> None:
        # 6 stages at 30s -> advisory too_short_for_structure
        fit_dense = analyze_structure_duration_fit(
            {
                "creationMode": "instrumental",
                "duration": 30,
                "stages": [{"tag": f"Stage {i}", "enabled": True, "lyrics": ""} for i in range(1, 7)],
            }
        )
        self.assertEqual(fit_dense["status"], "too_short_for_structure")
        self.assertEqual(fit_dense["severity"], "advisory")
        self.assertFalse(fit_dense["structure_enforced"])

        # 2 stages at 180s -> advisory too_long_for_structure
        fit_sparse = analyze_structure_duration_fit(
            {
                "creationMode": "instrumental",
                "duration": 180,
                "stages": [
                    {"tag": "Intro", "enabled": True, "lyrics": ""},
                    {"tag": "Outro", "enabled": True, "lyrics": ""},
                ],
            }
        )
        self.assertEqual(fit_sparse["status"], "too_long_for_structure")
        self.assertEqual(fit_sparse["severity"], "advisory")
        self.assertFalse(fit_sparse["structure_enforced"])

        # 0 stages freestyle at 120s -> ok (no false advisory)
        fit_freestyle = analyze_structure_duration_fit(
            {"creationMode": "instrumental", "duration": 120, "stages": []}
        )
        self.assertEqual(fit_freestyle["status"], "ok")
        self.assertEqual(fit_freestyle["severity"], "ok")

        # Hard bounds still severity="warning"
        self.assertEqual(
            analyze_structure_duration_fit({"creationMode": "instrumental", "duration": 8})["severity"],
            "warning",
        )
        self.assertEqual(
            analyze_structure_duration_fit({"creationMode": "instrumental", "duration": 650})["severity"],
            "warning",
        )

        # loop_mode generous window: 50s ok, 20s advisory (rec_dur=45), 150s advisory (rec_dur=60)
        loop_ok = analyze_structure_duration_fit({"creationMode": "instrumental", "loopMode": True, "duration": 50})
        self.assertEqual(loop_ok["status"], "ok")
        self.assertEqual(loop_ok["severity"], "ok")
        self.assertFalse(loop_ok["structure_enforced"])

        loop_short = analyze_structure_duration_fit({"creationMode": "instrumental", "loop_mode": True, "duration": 20})
        self.assertEqual(loop_short["status"], "too_short_for_structure")
        self.assertEqual(loop_short["severity"], "advisory")
        self.assertEqual(loop_short["recommended_duration"], 45)
        self.assertFalse(loop_short["structure_enforced"])

        loop_long = analyze_structure_duration_fit({"creationMode": "instrumental", "loopMode": True, "duration": 150})
        self.assertEqual(loop_long["status"], "too_long_for_structure")
        self.assertEqual(loop_long["severity"], "advisory")
        self.assertEqual(loop_long["recommended_duration"], 60)
        self.assertEqual(loop_long["suggested_blueprint_id"], "game-earworm-loop")
        self.assertFalse(loop_long["structure_enforced"])

        # SFX severity checks
        sfx_ok = analyze_structure_duration_fit({"creationMode": "sfx", "duration": 4.0})
        self.assertEqual(sfx_ok["status"], "ok")
        self.assertEqual(sfx_ok["severity"], "ok")
        sfx_long = analyze_structure_duration_fit({"creationMode": "sfx", "duration": 16.0})
        self.assertEqual(sfx_long["status"], "sfx_too_long")
        self.assertEqual(sfx_long["severity"], "warning")

    def test_all_73_music_presets_and_6_sfx_presets_return_status_ok(self) -> None:
        from tape_deck.musician import iter_all_preset_variants

        music_presets = [p for p in MUSICIAN_PRESETS if p.get("creation_mode") != "sfx"]
        self.assertEqual(len(music_presets), 61)
        all_recipes = iter_all_preset_variants(MUSICIAN_PRESETS)
        self.assertEqual(len(all_recipes), 81)
        all_music = [p for p, _, _ in all_recipes if p.get("creation_mode") != "sfx"]
        self.assertEqual(len(all_music), 75)
        for p, pid, vid in all_recipes:
            fit = analyze_structure_duration_fit(preset_to_modular(p))
            self.assertEqual(fit["status"], "ok", f"Recipe {pid}@{vid} failed duration fit: {fit}")
            self.assertEqual(fit["severity"], "ok", f"Recipe {pid}@{vid} non-ok severity: {fit}")


if __name__ == "__main__":
    unittest.main()
