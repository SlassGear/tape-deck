"""V8.5 Preset Variants tests: 67 top-level archetype presets + 14 sub-variants = 81 recipes."""

from __future__ import annotations

import io
import json
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from copy import deepcopy
from pathlib import Path

from tape_deck.cli import main as cli_main
from tape_deck.client import AceMusicError
from tape_deck.musician import (
    MUSICIAN_PRESETS,
    PRESET_AUDIO_MANIFEST,
    PRESET_BY_ID,
    PRESET_ID_ALIASES,
    compile_musician_recipe,
    get_musician_catalog,
    get_preset_or_variant,
    iter_all_preset_variants,
    preset_to_modular,
    resolve_preset_by_id,
    resolve_preset_variant,
    validate_recipe_integrity,
)
from tape_deck.qa import audit_music_options_catalog
from tape_deck.qa_gate import lint_prompt_and_recipe, run_static_hard_gate
from tape_deck.worker import StudioWorker

ROOT = Path(__file__).resolve().parents[1]
SHA256_RE = re.compile(r"^[a-f0-9]{64}$")

EXPECTED_VARIANT_FAMILIES: dict[str, list[str]] = {
    "01-8bit-virtuoso": ["default", "nes-pure-locked", "gameboy-locked"],
    "03-8bit-boss-battle": ["default", "dungeon-locked"],
    "34-cyberpunk-synthwave": ["default", "outrun-highway"],
    "46-guofeng-wuxia-jianghu": ["default", "jiangnan-sizhu", "zen-courtyard"],
    "48-japanese-koto-hirajoshi": ["default", "zen-shakuhachi", "matsuri-shamisen"],
    "51-nordic-viking-ritual": ["default", "fjord-ballad"],
    "55-guofeng-battle-epic": ["default", "score-transfer", "boss-loop"],
    "57-guofeng-changan-loop": ["default", "wuxia-action"],
    "70-kage-cyber-ninja-8bit": ["default", "boss-phrygian", "hd-stereo"],
}

EXPECTED_LEGACY_ALIASES: dict[str, dict[str, object]] = {
    "61-8bit-nes-pure-chip": {
        "parent_id": "01-8bit-virtuoso",
        "variant_id": "nes-pure-locked",
        "bpm": 136,
        "keyscale": "C major",
        "mode_flavor": "ionian",
        "lock_plan_caption": True,
    },
    "62-8bit-dungeon-boss-locked": {
        "parent_id": "03-8bit-boss-battle",
        "variant_id": "dungeon-locked",
        "bpm": 156,
        "keyscale": "D minor",
        "mode_flavor": "harmonic-minor",
        "lock_plan_caption": True,
    },
    "63-8bit-gameboy-chiptune-locked": {
        "parent_id": "01-8bit-virtuoso",
        "variant_id": "gameboy-locked",
        "bpm": 118,
        "keyscale": "G major",
        "mode_flavor": "lydian",
        "lock_plan_caption": True,
    },
    "56-guofeng-battle-anthem": {
        "parent_id": "55-guofeng-battle-epic",
        "variant_id": "score-transfer",
        "bpm": 136,
        "keyscale": "D minor",
        "mode_flavor": "chinese-shang",
        "lock_plan_caption": False,
    },
    "58-guofeng-wuxia-action-loop": {
        "parent_id": "57-guofeng-changan-loop",
        "variant_id": "wuxia-action",
        "bpm": 128,
        "keyscale": "D minor",
        "mode_flavor": "chinese-shang",
        "lock_plan_caption": False,
    },
    "59-guofeng-boss-demon-loop": {
        "parent_id": "55-guofeng-battle-epic",
        "variant_id": "boss-loop",
        "bpm": 144,
        "keyscale": "D minor",
        "mode_flavor": "chinese-shang",
        "lock_plan_caption": False,
    },
    "47-guofeng-jiangnan-sizhu": {
        "parent_id": "46-guofeng-wuxia-jianghu",
        "variant_id": "jiangnan-sizhu",
        "bpm": 86,
        "keyscale": "G major",
        "mode_flavor": "chinese-zhi",
        "lock_plan_caption": False,
    },
    "32-guofeng-zen-courtyard": {
        "parent_id": "46-guofeng-wuxia-jianghu",
        "variant_id": "zen-courtyard",
        "bpm": 62,
        "keyscale": "D major",
        "mode_flavor": "pentatonic",
        "lock_plan_caption": False,
    },
    "33-japanese-zen-shakuhachi": {
        "parent_id": "48-japanese-koto-hirajoshi",
        "variant_id": "zen-shakuhachi",
        "bpm": 74,
        "keyscale": "A minor",
        "mode_flavor": "pentatonic",
        "lock_plan_caption": False,
    },
    "49-japanese-matsuri-shamisen": {
        "parent_id": "48-japanese-koto-hirajoshi",
        "variant_id": "matsuri-shamisen",
        "bpm": 132,
        "keyscale": "A minor",
        "mode_flavor": "japanese-miyakobushi",
        "lock_plan_caption": False,
    },
    "52-nordic-fjord-ballad": {
        "parent_id": "51-nordic-viking-ritual",
        "variant_id": "fjord-ballad",
        "bpm": 76,
        "keyscale": "A minor",
        "mode_flavor": "nordic-dorian-drone",
        "lock_plan_caption": False,
    },
    "43-synthwave-outrun-highway": {
        "parent_id": "34-cyberpunk-synthwave",
        "variant_id": "outrun-highway",
        "bpm": 116,
        "keyscale": "A minor",
        "mode_flavor": "aeolian",
        "lock_plan_caption": False,
    },
}


class TestV85PresetVariants(unittest.TestCase):
    def test_exact_v85_catalog_structure(self) -> None:
        self.assertEqual(len(MUSICIAN_PRESETS), 67)
        self.assertEqual(len(PRESET_BY_ID), 67)
        self.assertEqual(len(PRESET_ID_ALIASES), 12)

        top_sfx = [p for p in MUSICIAN_PRESETS if p.get("creation_mode") == "sfx"]
        top_music = [p for p in MUSICIAN_PRESETS if p.get("creation_mode") != "sfx"]
        self.assertEqual(len(top_sfx), 6)
        self.assertEqual(len(top_music), 61)

        families = [p for p in MUSICIAN_PRESETS if p.get("variants")]
        self.assertEqual(len(families), 9)
        self.assertEqual(
            {p["id"]: [v["id"] for v in p["variants"]] for p in families},
            EXPECTED_VARIANT_FAMILIES,
        )

        non_default_count = 0
        for p in families:
            variants = p["variants"]
            self.assertEqual(variants[0]["id"], "default")
            self.assertIs(variants[0]["is_default"], True)
            self.assertEqual(variants[0]["audio_key"], p["id"])
            self.assertEqual(variants[0]["overrides"], {})
            for v in variants[1:]:
                non_default_count += 1
                self.assertIs(v["is_default"], False)
                self.assertEqual(v["audio_key"], f"{p['id']}@{v['id']}")
                self.assertTrue(v["tag"].get("zh-CN"), f"Missing zh-CN tag on {p['id']}@{v['id']}")
                self.assertTrue(v["tag"].get("en"), f"Missing en tag on {p['id']}@{v['id']}")
                self.assertTrue(v.get("overrides"), f"Empty overrides on {p['id']}@{v['id']}")
        self.assertEqual(non_default_count, 14)

        all_recipes = iter_all_preset_variants(MUSICIAN_PRESETS)
        self.assertEqual(len(all_recipes), 81)
        all_sfx = [r for r, _, _ in all_recipes if r.get("creation_mode") == "sfx"]
        all_music = [r for r, _, _ in all_recipes if r.get("creation_mode") != "sfx"]
        self.assertEqual(len(all_sfx), 6)
        self.assertEqual(len(all_music), 75)

        seen_keys = [(pid, vid) for _, pid, vid in all_recipes]
        self.assertEqual(len(seen_keys), len(set(seen_keys)))
        seen_audio_keys = [r["audio_key"] for r, _, _ in all_recipes]
        self.assertEqual(len(seen_audio_keys), len(set(seen_audio_keys)))

    def test_all_12_legacy_aliases_resolve_transparently(self) -> None:
        self.assertEqual(set(PRESET_ID_ALIASES.keys()), set(EXPECTED_LEGACY_ALIASES.keys()))

        for old_id, spec in EXPECTED_LEGACY_ALIASES.items():
            self.assertEqual(
                PRESET_ID_ALIASES[old_id],
                (spec["parent_id"], spec["variant_id"]),
                old_id,
            )
            self.assertIn(old_id, PRESET_BY_ID, old_id)

            via_getitem = PRESET_BY_ID[old_id]
            via_get = PRESET_BY_ID.get(old_id)
            via_fn, eff_vid = get_preset_or_variant(old_id)
            via_helper = resolve_preset_by_id(old_id)

            self.assertIsNotNone(via_fn, old_id)
            self.assertEqual(eff_vid, spec["variant_id"], old_id)
            self.assertEqual(via_getitem, via_get, old_id)
            self.assertEqual(via_getitem, via_fn, old_id)
            self.assertEqual(via_getitem, via_helper, old_id)

            self.assertEqual(via_getitem["id"], spec["parent_id"], old_id)
            self.assertEqual(via_getitem["active_variant_id"], spec["variant_id"], old_id)
            self.assertEqual(via_getitem["legacy_preset_id"], old_id, old_id)
            self.assertEqual(
                via_getitem["audio_key"],
                f"{spec['parent_id']}@{spec['variant_id']}",
                old_id,
            )
            self.assertEqual(via_getitem["bpm"], spec["bpm"], old_id)
            self.assertEqual(via_getitem["keyscale"], spec["keyscale"], old_id)
            self.assertEqual(via_getitem.get("mode_flavor"), spec["mode_flavor"], old_id)
            self.assertIs(bool(via_getitem.get("lock_plan_caption", False)), spec["lock_plan_caption"], old_id)

            compiled = compile_musician_recipe(via_getitem, prompt_lang="en")
            self.assertEqual(compiled["warnings"], [], f"Alias {old_id} compiled with warnings")
            self.assertEqual(compiled["engine_options"]["bpm"], spec["bpm"], old_id)
            self.assertEqual(compiled["engine_options"]["keyscale"], spec["keyscale"], old_id)

    def test_kage_70_three_variants_metadata_audio_and_lint(self) -> None:
        base = PRESET_BY_ID["70-kage-cyber-ninja-8bit"]
        variants = base.get("variants") or []
        self.assertEqual([v["id"] for v in variants], ["default", "boss-phrygian", "hd-stereo"])

        expected = {
            "default": {
                "bpm": 156,
                "keyscale": "D minor",
                "mode_flavor": "dorian",
                "lock_plan_caption": True,
                "audio_key": "70-kage-cyber-ninja-8bit",
            },
            "boss-phrygian": {
                "bpm": 150,
                "keyscale": "E minor",
                "mode_flavor": "phrygian",
                "lock_plan_caption": True,
                "audio_key": "70-kage-cyber-ninja-8bit@boss-phrygian",
            },
            "hd-stereo": {
                "bpm": 156,
                "keyscale": "D minor",
                "mode_flavor": "dorian",
                "lock_plan_caption": False,
                "audio_key": "70-kage-cyber-ninja-8bit@hd-stereo",
            },
        }

        cat = get_musician_catalog()
        cat_kage = next(p for p in cat["presets"] if p["id"] == "70-kage-cyber-ninja-8bit")
        cat_variants_by_id = {v["id"]: v for v in cat_kage["variants"]}

        shas: set[str] = set()
        for vid, spec in expected.items():
            rec, eff_vid = get_preset_or_variant("70-kage-cyber-ninja-8bit", vid)
            self.assertIsNotNone(rec)
            assert rec is not None
            self.assertEqual(eff_vid, vid)
            self.assertEqual(rec["bpm"], spec["bpm"], vid)
            self.assertEqual(rec["keyscale"], spec["keyscale"], vid)
            self.assertEqual(rec["mode_flavor"], spec["mode_flavor"], vid)
            self.assertIs(rec["lock_plan_caption"], spec["lock_plan_caption"], vid)
            self.assertEqual(rec["audio_key"], spec["audio_key"], vid)

            # Distinct verified SHA-256 sample_audio in manifest and catalog
            sa_manifest = PRESET_AUDIO_MANIFEST.get(spec["audio_key"])
            sa_catalog = cat_variants_by_id[vid].get("sample_audio")
            self.assertIsInstance(sa_manifest, dict, vid)
            self.assertEqual(sa_catalog, sa_manifest, vid)
            assert isinstance(sa_manifest, dict)
            self.assertRegex(str(sa_manifest.get("sha256") or ""), SHA256_RE)
            self.assertGreater(int(sa_manifest.get("size") or 0), 1024)
            shas.add(str(sa_manifest["sha256"]))

            # Compile, integrity, and lint == 100.0 with 0 warnings
            compiled = compile_musician_recipe(rec, prompt_lang="en")
            self.assertEqual(compiled["warnings"], [], vid)
            self.assertEqual(validate_recipe_integrity(rec), [], vid)

            opts = compiled["engine_options"]
            if spec["lock_plan_caption"]:
                self.assertIs(opts.get("plan_caption_prompt"), True, vid)
            else:
                self.assertNotEqual(opts.get("plan_caption_prompt"), True, vid)

            lint = lint_prompt_and_recipe(
                compiled["prompt_en"],
                lyrics=opts["lyrics"],
                duration=float(rec["duration"]),
                creation_mode=str(rec.get("creation_mode") or "instrumental"),
                bpm=opts.get("bpm"),
                keyscale=opts.get("keyscale"),
                timesignature=opts.get("timesignature"),
                score_abc=str(opts.get("score") or ""),
            )
            self.assertTrue(lint["passed"], f"{vid} failed lint: {lint}")
            self.assertEqual(lint["score"], 100.0, f"{vid} lint score != 100.0: {lint}")
            self.assertEqual(lint["issues"], [], f"{vid} lint issues: {lint['issues']}")

        self.assertEqual(len(shas), 3, "All 3 KAGE variants must have distinct SHA-256 sample_audio")

    def test_resolve_preset_variant_inline_syntax_and_compile_variant_id(self) -> None:
        base = PRESET_BY_ID["70-kage-cyber-ninja-8bit"]
        base_snapshot = deepcopy(base)

        k2 = resolve_preset_variant(base, "boss-phrygian")
        self.assertEqual(k2["id"], "70-kage-cyber-ninja-8bit")
        self.assertEqual(k2["active_variant_id"], "boss-phrygian")
        self.assertEqual(k2["bpm"], 150)
        self.assertEqual(k2["keyscale"], "E minor")
        self.assertEqual(k2["mode_flavor"], "phrygian")
        self.assertIs(k2["lock_plan_caption"], True)
        # Ensure original preset dict was not mutated
        self.assertEqual(base, base_snapshot)

        with self.assertRaises(KeyError):
            resolve_preset_variant(base, "nonexistent-variant")

        # Inline parent@variant lookup on PRESET_BY_ID and get_preset_or_variant
        self.assertIn("70-kage-cyber-ninja-8bit@boss-phrygian", PRESET_BY_ID)
        self.assertNotIn("70-kage-cyber-ninja-8bit@nonexistent", PRESET_BY_ID)
        inline_k2 = PRESET_BY_ID["70-kage-cyber-ninja-8bit@boss-phrygian"]
        self.assertEqual(inline_k2, k2)
        inline_k3 = PRESET_BY_ID.get("70-kage-cyber-ninja-8bit@hd-stereo")
        self.assertIsNotNone(inline_k3)
        assert inline_k3 is not None
        self.assertEqual(inline_k3["active_variant_id"], "hd-stereo")
        self.assertIs(inline_k3["lock_plan_caption"], False)

        missing_rec, missing_vid = get_preset_or_variant("70-kage-cyber-ninja-8bit@nonexistent")
        self.assertIsNone(missing_rec)
        self.assertEqual(missing_vid, "nonexistent")

        # compile_musician_recipe(..., variant_id=...)
        c_k1 = compile_musician_recipe(base, prompt_lang="en", variant_id="default")
        c_k2 = compile_musician_recipe(base, prompt_lang="en", variant_id="boss-phrygian")
        c_k3 = compile_musician_recipe(base, prompt_lang="en", variant_id="hd-stereo")

        self.assertEqual(c_k1["engine_options"]["bpm"], 156)
        self.assertIs(c_k1["engine_options"].get("plan_caption_prompt"), True)
        self.assertEqual(c_k2["engine_options"]["bpm"], 150)
        self.assertEqual(c_k2["engine_options"]["keyscale"], "E minor")
        self.assertIs(c_k2["engine_options"].get("plan_caption_prompt"), True)
        self.assertEqual(c_k3["engine_options"]["bpm"], 156)
        self.assertEqual(c_k3["engine_options"]["keyscale"], "D minor")
        self.assertNotEqual(c_k3["engine_options"].get("plan_caption_prompt"), True)
        self.assertNotEqual(c_k1["prompt_en"], c_k3["prompt_en"])
        self.assertNotEqual(c_k1["prompt_en"], c_k2["prompt_en"])

        # Modular conversion preserves baseVariantId
        mod_k2 = preset_to_modular(inline_k2)
        self.assertEqual(mod_k2["basePresetId"], "70-kage-cyber-ninja-8bit")
        self.assertEqual(mod_k2["baseVariantId"], "boss-phrygian")

    def test_catalog_exports_aliases_and_variant_sample_audio(self) -> None:
        cat = get_musician_catalog()
        self.assertEqual(cat["count"], 67)

        aliases = cat.get("preset_aliases")
        self.assertIsInstance(aliases, dict)
        assert isinstance(aliases, dict)
        self.assertEqual(len(aliases), 12)
        for old_id, (pid, vid) in PRESET_ID_ALIASES.items():
            self.assertEqual(aliases[old_id], {"preset_id": pid, "variant_id": vid})

        variant_families = [p for p in cat["presets"] if p.get("variants")]
        self.assertEqual(len(variant_families), 9)

        total_variant_items = 0
        non_default_items = 0
        for p in variant_families:
            for v in p["variants"]:
                total_variant_items += 1
                if not v.get("is_default"):
                    non_default_items += 1
                sa = v.get("sample_audio")
                v_label = f"{p['id']}@{v['id']}"
                self.assertIsInstance(sa, dict, f"Missing sample_audio on variant {v_label}")
                assert isinstance(sa, dict)
                self.assertRegex(str(sa.get("sha256") or ""), SHA256_RE, v_label)
                self.assertGreater(int(sa.get("size") or 0), 1024, v_label)
                self.assertEqual(
                    sa.get("path"),
                    f"/assets/music/{sa['sha256']}.{sa['format']}",
                    v_label,
                )
                expected_manifest = PRESET_AUDIO_MANIFEST.get(v["audio_key"])
                self.assertEqual(sa, expected_manifest, v_label)
                v_compiled = v.get("compiled")
                self.assertIsInstance(v_compiled, dict, f"Missing compiled prompts on variant {v_label}")
                assert isinstance(v_compiled, dict)
                self.assertTrue(str(v_compiled.get("prompt_en") or "").strip(), v_label)
                self.assertTrue(str(v_compiled.get("prompt_zh") or "").strip(), v_label)
                if not v.get("is_default"):
                    self.assertNotEqual(
                        v_compiled["prompt_en"],
                        p["compiled"]["prompt_en"],
                        f"Variant {v_label} compiled prompt must differ from parent default",
                    )

        self.assertEqual(non_default_items, 14)
        self.assertEqual(total_variant_items, 23)  # 9 defaults + 14 non-defaults

    def test_cli_variant_support_and_legacy_alias(self) -> None:
        # 1. musician compile --preset 70-kage-cyber-ninja-8bit --variant boss-phrygian --json
        buf_k2 = io.StringIO()
        with redirect_stdout(buf_k2):
            rc = cli_main(
                [
                    "musician",
                    "compile",
                    "--preset",
                    "70-kage-cyber-ninja-8bit",
                    "--variant",
                    "boss-phrygian",
                    "--json",
                ]
            )
        self.assertEqual(rc, 0)
        data_k2 = json.loads(buf_k2.getvalue())
        self.assertEqual(data_k2["recipe"]["id"], "70-kage-cyber-ninja-8bit")
        self.assertEqual(data_k2["recipe"]["active_variant_id"], "boss-phrygian")
        self.assertEqual(data_k2["recipe"]["bpm"], 150)
        self.assertEqual(data_k2["recipe"]["keyscale"], "E minor")
        self.assertEqual(data_k2["recipe"]["mode_flavor"], "phrygian")
        self.assertIs(data_k2["compiled"]["engine_options"]["plan_caption_prompt"], True)

        # 2. Inline @variant syntax via CLI
        buf_k3 = io.StringIO()
        with redirect_stdout(buf_k3):
            rc = cli_main(
                [
                    "musician",
                    "compile",
                    "--preset",
                    "70-kage-cyber-ninja-8bit@hd-stereo",
                    "--json",
                ]
            )
        self.assertEqual(rc, 0)
        data_k3 = json.loads(buf_k3.getvalue())
        self.assertEqual(data_k3["recipe"]["active_variant_id"], "hd-stereo")
        self.assertEqual(data_k3["recipe"]["bpm"], 156)
        self.assertIs(data_k3["recipe"]["lock_plan_caption"], False)

        # 3. musician show --variant
        buf_show = io.StringIO()
        with redirect_stdout(buf_show):
            rc = cli_main(
                [
                    "musician",
                    "show",
                    "70-kage-cyber-ninja-8bit",
                    "--variant",
                    "boss-phrygian",
                    "--json",
                ]
            )
        self.assertEqual(rc, 0)
        data_show = json.loads(buf_show.getvalue())
        self.assertEqual(data_show["variant_id"], "boss-phrygian")
        self.assertEqual(data_show["preset"]["bpm"], 150)

        # 4. musician presets lists 67 top-level presets with [variants: ...] markers
        buf_list = io.StringIO()
        with redirect_stdout(buf_list):
            rc = cli_main(["musician", "presets"])
        self.assertEqual(rc, 0)
        out_list = buf_list.getvalue()
        self.assertIn("70-kage-cyber-ninja-8bit", out_list)
        self.assertIn("[variants: default, boss-phrygian, hd-stereo]", out_list)
        self.assertIn("[variants: default, nes-pure-locked, gameboy-locked]", out_list)
        preset_rows = [line for line in out_list.splitlines() if line.startswith("  ")]
        self.assertEqual(len(preset_rows), 67)

        # 5. Legacy alias compile
        buf_alias = io.StringIO()
        with redirect_stdout(buf_alias):
            rc = cli_main(
                [
                    "musician",
                    "compile",
                    "--preset",
                    "61-8bit-nes-pure-chip",
                    "--json",
                ]
            )
        self.assertEqual(rc, 0)
        data_alias = json.loads(buf_alias.getvalue())
        self.assertEqual(data_alias["recipe"]["id"], "01-8bit-virtuoso")
        self.assertEqual(data_alias["recipe"]["active_variant_id"], "nes-pure-locked")
        self.assertEqual(data_alias["recipe"]["bpm"], 136)
        self.assertEqual(data_alias["recipe"]["keyscale"], "C major")
        self.assertIs(data_alias["compiled"]["engine_options"]["plan_caption_prompt"], True)

    def test_worker_download_sample_variants_aliases_and_traversal_guard(self) -> None:
        with tempfile.TemporaryDirectory(prefix="tape-deck-v85-sample-") as tmp:
            tmp_path = Path(tmp)
            home_dir = tmp_path / "home"
            samples_dir = home_dir / "outputs" / "musician_samples"
            samples_dir.mkdir(parents=True, exist_ok=True)

            k2_file = samples_dir / "70-kage-cyber-ninja-8bit@boss-phrygian.mp3"
            k2_file.write_bytes(b"ID3" + b"\x00" * 2048)

            alias_file = samples_dir / "61-8bit-nes-pure-chip.mp3"
            alias_file.write_bytes(b"ID3" + b"\x01" * 2048)

            worker = StudioWorker(
                home_dir=home_dir,
                bundled_showcase_dir=tmp_path / "no-showcase",
                fixture_mode=True,
            )

            # Inline parent@variant key
            res_inline = worker.handle(
                "musician.downloadSample",
                {"id": "70-kage-cyber-ninja-8bit@boss-phrygian"},
            )
            self.assertEqual(res_inline["id"], "70-kage-cyber-ninja-8bit@boss-phrygian")
            self.assertEqual(Path(res_inline["audio_path"]).resolve(), k2_file.resolve())

            # Separate id + variant_id parameter
            res_split = worker.handle(
                "musician.downloadSample",
                {"id": "70-kage-cyber-ninja-8bit", "variant_id": "boss-phrygian"},
            )
            self.assertEqual(res_split["id"], "70-kage-cyber-ninja-8bit@boss-phrygian")
            self.assertEqual(Path(res_split["audio_path"]).resolve(), k2_file.resolve())

            # Legacy alias resolves cleanly and shares the exact same SHA-256 audio asset as parent@variant
            for field in ("sha256", "path", "size", "format"):
                self.assertEqual(
                    PRESET_AUDIO_MANIFEST["61-8bit-nes-pure-chip"][field],
                    PRESET_AUDIO_MANIFEST["01-8bit-virtuoso@nes-pure-locked"][field],
                    field,
                )
            res_alias = worker.handle(
                "musician.downloadSample",
                {"id": "61-8bit-nes-pure-chip"},
            )
            self.assertEqual(res_alias["id"], "61-8bit-nes-pure-chip")
            self.assertEqual(Path(res_alias["audio_path"]).resolve(), alias_file.resolve())

            # Canonical parent@variant also falls back cleanly to legacy local stem when present
            res_canonical_alias = worker.handle(
                "musician.downloadSample",
                {"id": "01-8bit-virtuoso@nes-pure-locked"},
            )
            self.assertEqual(res_canonical_alias["id"], "01-8bit-virtuoso@nes-pure-locked")
            self.assertEqual(Path(res_canonical_alias["audio_path"]).resolve(), alias_file.resolve())

            # Reject path traversal and malformed keys
            bad_payloads = [
                {"id": "../etc/passwd"},
                {"id": "70@../bad"},
                {"id": "70-kage-cyber-ninja-8bit", "variant_id": "../bad"},
                {"id": "70-kage-cyber-ninja-8bit/../../etc/passwd"},
                {"id": ""},
            ]
            for payload in bad_payloads:
                with self.assertRaises(AceMusicError, msg=f"Should reject {payload!r}"):
                    worker.handle("musician.downloadSample", payload)

    def test_catalog_audit_and_static_hard_gate_v85_totals(self) -> None:
        audit = audit_music_options_catalog()
        self.assertTrue(audit["passed"], f"Catalog audit failed: {audit['errors']} | {audit['warnings']}")
        self.assertEqual(audit["score"], 100.0)
        self.assertEqual(audit["preset_count"], 67)
        self.assertEqual(audit["variant_count"], 14)
        self.assertEqual(audit["total_recipe_count"], 81)
        self.assertEqual(audit["errors"], [])

        gate = run_static_hard_gate(ROOT)
        self.assertTrue(gate["passed"], f"Static hard gate failed: {gate['errors']}")
        self.assertEqual(gate["score"], 100.0)
        self.assertEqual(gate["errors"], [])

        checks_by_id = {c["id"]: c for c in gate["checks"]}
        c1 = checks_by_id["tier1_catalog_audit"]
        self.assertTrue(c1["passed"])
        self.assertEqual(c1["details"]["score"], 100.0)
        self.assertEqual(c1["details"]["preset_count"], 67)
        self.assertEqual(c1["details"]["variant_count"], 14)
        self.assertEqual(c1["details"]["total_recipe_count"], 81)

        c2 = checks_by_id["preset_lyrics_and_sfx_rules"]
        self.assertTrue(c2["passed"])
        self.assertEqual(c2["details"]["preset_count"], 67)
        self.assertEqual(c2["details"]["variant_count"], 14)
        self.assertEqual(c2["details"]["total_recipe_count"], 81)
        self.assertEqual(c2["details"]["preset_audio_manifest_coverage"], "81/81")

        c5 = checks_by_id["default_prompt_lint_pass"]
        self.assertTrue(c5["passed"])
        self.assertEqual(c5["details"]["total_recipe_count"], 81)
        self.assertEqual(c5["details"]["min_score"], 100.0)

        c6 = checks_by_id["section_restoration_fidelity_gate"]
        self.assertTrue(c6["passed"])
        self.assertEqual(c6["details"]["preset_count"], 75)
        self.assertEqual(c6["details"]["passed_count"], 75)
        self.assertEqual(c6["details"]["min_score"], 100.0)


if __name__ == "__main__":
    unittest.main()
