"""Comprehensive tests for C2_chord_motif ABC Skeleton Generator and abc_prefix score retake."""

from __future__ import annotations

import gc
import json
import os
import re
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import Any
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from tape_deck.abc_skeleton import (
    DEFAULT_STAGE_TAGS,
    NATIVE_ABC_MARKERS,
    generate_abc_skeleton,
    map_stage_to_abc_marker,
    parse_keyscale,
    validate_abc_bar_ticks,
)
from tape_deck.client import AceMusicError, AceMusicManager, GenerationResult, ProjectPaths
from tape_deck.musician import get_musician_catalog, preset_to_modular
from tape_deck.worker import StudioWorker, _generate_fixture_wav


# Exact replica of acemusic/lm/stages.py:completed_abc_prefix
def _completed_abc_prefix(text: str) -> str:
    header = re.search(r"^K:[^\n]*\n", text, re.M)
    if header is None:
        return ""
    body = text[header.end() :]
    excluded = re.compile(r'^\s*(?:%|[A-Za-z]:).*?$|"[^"\n]*"|%[^\n]*', re.M)
    notation = excluded.sub(lambda match: " " * len(match[0]), body)
    boundary = None
    for match in re.finditer(r"\|(?:\||\]|:)?|:\|", notation):
        boundary = match.end()
    if boundary is None or not re.search(r"[A-Ga-gzZ]", notation[:boundary]):
        return ""
    return text[: header.end() + boundary]


# Exact replica of acemusic/options.py:score_metas header regexes
_ACEMUSIC_KEY_RE = re.compile(r"^K:\s*([A-G])([#b]?)(m|min|minor|maj|major)?\s*$", re.M)
_ACEMUSIC_METER_RE = re.compile(r"^M:\s*(\d+)/(\d+)\s*$", re.M)
_ACEMUSIC_TEMPO_RE = re.compile(r"^Q:\s*(\d+)/(\d+)\s*=\s*(\d+(?:\.\d+)?)\s*$", re.M)

# Token grammar matching desktop/ui/studio/score/abcRoll.ts editable monophonic bars
_ABCROLL_MUSIC_TOKEN_RE = re.compile(
    r'\s+|"[^"]*"|\[[A-Za-z]:[^\]]*\]|\|\]|\||'
    r'(?:\^|_|=)?[A-Ga-g][,\']*\d+|z\d+'
)


def _assert_abcroll_compatible(tc: unittest.TestCase, score_abc: str) -> None:
    in_body = False
    for line_no, raw in enumerate(score_abc.splitlines(), 1):
        line = raw.strip()
        if not line or line.startswith("%"):
            continue
        if re.match(r"^[A-Za-z]:", line):
            if line.startswith("K:"):
                in_body = True
            continue
        tc.assertTrue(in_body, f"Music before K: on line {line_no}: {line!r}")
        # Verify entire line is covered solely by abcRoll.ts editable tokens
        pos = 0
        while pos < len(line):
            m = _ABCROLL_MUSIC_TOKEN_RE.match(line, pos)
            tc.assertIsNotNone(
                m,
                f"Unrecognized abcRoll token at line {line_no} col {pos}: {line[pos:]!r}",
            )
            assert m is not None
            pos = m.end()


class AbcSkeletonGeneratorTests(unittest.TestCase):
    def test_default_empty_composition_contract(self) -> None:
        res = generate_abc_skeleton({})
        self.assertEqual(res["bpm"], 118)
        self.assertEqual(res["keyscale"], "D minor")
        self.assertEqual(res["abc_key"], "Dm")
        self.assertEqual(res["timesignature"], 4)
        self.assertEqual(res["mode_flavor"], "aeolian")
        self.assertEqual(len(res["sections"]), 6)
        self.assertEqual(
            [s["stage_tag"] for s in res["sections"]],
            list(DEFAULT_STAGE_TAGS),
        )
        self.assertEqual(
            [s["abc_marker"] for s in res["sections"]],
            ["intro", "verse", "chorus", "interlude", "chorus", "outro"],
        )

        abc = res["score_abc"]
        ok, errs = validate_abc_bar_ticks(abc)
        self.assertTrue(ok, f"Bar tick errors: {errs}")
        _assert_abcroll_compatible(self, abc)
        self.assertEqual(_completed_abc_prefix(abc).strip(), abc.strip())
        self.assertTrue(abc.rstrip().endswith("|]"))

        # Contiguous bar indexing and timing
        bar_cursor = 1
        for sec in res["sections"]:
            self.assertEqual(sec["start_bar"], bar_cursor)
            self.assertGreaterEqual(sec["bar_count"], 2)
            self.assertGreater(sec["end_seconds"], sec["start_seconds"])
            bar_cursor += sec["bar_count"]
        self.assertEqual(bar_cursor - 1, res["total_bars"])
        self.assertEqual(res["sections"][-1]["end_seconds"], res["estimated_seconds"])

    def test_all_79_presets_non_sfx_generate_valid_skeletons(self) -> None:
        from tape_deck.musician import iter_all_preset_variants

        catalog = get_musician_catalog()
        presets = catalog["presets"]
        self.assertEqual(len(presets), 67)

        all_recipes = iter_all_preset_variants(presets)
        self.assertEqual(len(all_recipes), 81)

        checked = 0
        for preset, pid, vid in all_recipes:
            label = pid if vid == "default" else f"{pid}@{vid}"
            if preset.get("creation_mode") == "sfx":
                continue
            comp = preset_to_modular(preset)
            if comp.get("creationMode") == "sfx":
                continue

            res = generate_abc_skeleton(comp)
            abc = res["score_abc"]
            checked += 1

            # Headers accepted by acemusic/options.py:score_metas
            self.assertIsNotNone(_ACEMUSIC_KEY_RE.search(abc), f"Invalid K: for {label}")
            self.assertIsNotNone(_ACEMUSIC_METER_RE.search(abc), f"Invalid M: for {label}")
            self.assertIsNotNone(_ACEMUSIC_TEMPO_RE.search(abc), f"Invalid Q: for {label}")
            self.assertIn("L:1/16\n", abc, f"Missing L:1/16 for {label}")
            self.assertIn('V: Vocal clef=treble name="Vocal Melody" snm="Vocal"', abc)
            self.assertIn('V: Ins clef=treble name="Ins Melody" snm="Inst."', abc)

            # T: header must be pure printable ASCII
            t_match = re.search(r"^T:(.*)$", abc, re.M)
            self.assertIsNotNone(t_match)
            assert t_match is not None
            self.assertTrue(t_match.group(1).isascii(), f"Non-ASCII T: for {label}: {t_match.group(1)!r}")

            # Exact bar tick count on every bar of every voice
            ok, errs = validate_abc_bar_ticks(abc)
            self.assertTrue(ok, f"Recipe {label} failed bar ticks: {errs}")

            # Matches requested enabled stage count
            enabled_stages = [s for s in comp.get("stages", []) if s.get("enabled", True)]
            expected_count = len(enabled_stages) if enabled_stages else 6
            self.assertEqual(len(res["sections"]), expected_count, f"Stage count mismatch for {label}")

            # Every section marker is in ACE-Music's 6-token vocabulary
            section_comments = re.findall(r"^%\s*(\S+)\s*$", abc, re.M)
            self.assertEqual(len(section_comments), expected_count, f"Comment count mismatch for {label}")
            for mk in section_comments:
                self.assertIn(mk, NATIVE_ABC_MARKERS, f"Non-native marker {mk!r} in {label}")

            # Passes acemusic completed_abc_prefix cleanly
            completed = _completed_abc_prefix(abc)
            self.assertEqual(completed.strip(), abc.strip(), f"completed_abc_prefix truncated {label}")

            # Passes abcRoll.ts token grammar
            _assert_abcroll_compatible(self, abc)

        self.assertEqual(checked, 75)

    def test_all_19_catalog_modes_and_aliases_across_all_time_signatures(self) -> None:
        catalog = get_musician_catalog()
        catalog_modes = [m["id"] for m in catalog["palettes"]["mode_flavors"]]
        self.assertEqual(len(catalog_modes), 19)

        alias_modes = [
            "major",
            "minor",
            "chinese-pentatonic-gong",
            "chinese-pentatonic-yu",
            "japanese-insen",
            "ryukyu-okinawan",
            "hijaz-phrygian-dominant",
            "celtic-dorian",
            "scottish-pentatonic",
        ]
        all_modes = catalog_modes + alias_modes

        for mode_id in all_modes:
            for ts in (3, 4, 6):
                comp = {
                    "title": f"Mode {mode_id} {ts}",
                    "bpm": 120,
                    "keyscale": "D minor" if ts != 6 else "C major",
                    "timesignature": ts,
                    "duration": 64.0,
                    "mode_flavor": mode_id,
                    "stages": [
                        {"tag": "Intro", "enabled": True},
                        {"tag": "Verse 1", "enabled": True},
                        {"tag": "Pre-Chorus", "enabled": True},
                        {"tag": "Chorus 1", "enabled": True},
                        {"tag": "Interlude", "enabled": True},
                        {"tag": "Final Chorus", "enabled": True},
                        {"tag": "Outro", "enabled": True},
                    ],
                }
                res = generate_abc_skeleton(comp)
                abc = res["score_abc"]
                self.assertEqual(res["timesignature"], ts)
                expected_meter = "3/4" if ts == 3 else ("6/8" if ts == 6 else "4/4")
                self.assertIn(f"M:{expected_meter}\n", abc)

                ok, errs = validate_abc_bar_ticks(abc)
                self.assertTrue(ok, f"mode={mode_id} ts={ts} errors={errs}")
                self.assertEqual(_completed_abc_prefix(abc).strip(), abc.strip())
                _assert_abcroll_compatible(self, abc)

    def test_modal_accidentals_and_section_contrast(self) -> None:
        # Harmonic minor in D minor must spell raised 7th as ^C (or ^c)
        res_hm = generate_abc_skeleton(
            {"keyscale": "D minor", "mode_flavor": "harmonic-minor", "duration": 90.0}
        )
        self.assertIn("K:Dm\n", res_hm["score_abc"])
        self.assertRegex(res_hm["score_abc"], r"\^[Cc]")
        self.assertIn('"A7"', res_hm["score_abc"])

        # Hijaz in D minor must spell b2 (_E/_e) and major 3rd (^F/^f)
        res_hijaz = generate_abc_skeleton(
            {"keyscale": "D minor", "mode_flavor": "maqam-hijaz", "duration": 90.0}
        )
        self.assertRegex(res_hijaz["score_abc"], r"_[Ee]")
        self.assertRegex(res_hijaz["score_abc"], r"\^[Ff]")
        self.assertIn('"Eb"', res_hijaz["score_abc"])

        # Mixolydian in C major must spell b7 as _B/_b and use Bb chord
        res_mix = generate_abc_skeleton(
            {"keyscale": "C major", "mode_flavor": "mixolydian", "duration": 90.0}
        )
        self.assertIn("K:C\n", res_mix["score_abc"])
        self.assertRegex(res_mix["score_abc"], r"_[Bb]")
        self.assertIn('"Bb"', res_mix["score_abc"])

        # Lydian in C major must spell #4 as ^F/^f and use D chord
        res_lyd = generate_abc_skeleton(
            {"keyscale": "C major", "mode_flavor": "lydian", "duration": 90.0}
        )
        self.assertRegex(res_lyd["score_abc"], r"\^[Ff]")
        self.assertIn('"D"', res_lyd["score_abc"])

        # Dorian in D minor must spell natural 6th as =B/=b and use G major chord
        res_dor = generate_abc_skeleton(
            {"keyscale": "D minor", "mode_flavor": "dorian", "duration": 90.0}
        )
        self.assertRegex(res_dor["score_abc"], r"=[Bb]")
        self.assertIn('"G"', res_dor["score_abc"])

        # Verify climax chorus has faster 8th-note (2-tick) rhythmic momentum than intro
        ins_by_section: dict[str, list[str]] = {}
        cur_sec = ""
        sec_idx = 0
        for line in res_hm["score_abc"].splitlines():
            if line.startswith("% "):
                sec_idx += 1
                cur_sec = f"{sec_idx}:{line[2:].strip()}"
                ins_by_section[cur_sec] = []
            elif line.startswith("[V: Ins]"):
                ins_by_section[cur_sec].append(line)

        intro_text = " ".join(ins_by_section["1:intro"])
        climax_text = " ".join(ins_by_section["5:chorus"])
        self.assertGreater(len(re.findall(r"[A-Ga-g][,']*2\b", climax_text)), 4)
        self.assertIn("z", intro_text)

    def test_mode_extracted_from_blocks_and_clamping(self) -> None:
        comp = {
            "title": "星际远征 Starlight Journey!!",
            "bpm": 999,
            "duration": 5.0,
            "keyscale": "B♭ major",
            "timesignature": "6/8",
            "blocks": [
                {"kind": "mode", "value": "phrygian", "enabled": False},
                {"kind": "mode", "value": "lydian", "enabled": True},
            ],
            "stages": [
                {"tag": "Intro", "enabled": True},
                {"tag": "Skipped", "enabled": False},
                {"tag": "Climax Finale", "enabled": True},
                {"tag": "Outro", "enabled": True},
            ],
        }
        res = generate_abc_skeleton(comp)
        self.assertEqual(res["bpm"], 220)
        self.assertEqual(res["abc_key"], "Bb")
        self.assertEqual(res["timesignature"], 6)
        self.assertEqual(res["mode_flavor"], "lydian")
        self.assertEqual(len(res["sections"]), 3)
        self.assertIn("T:Starlight Journey!!\n", res["score_abc"])
        ok, errs = validate_abc_bar_ticks(res["score_abc"])
        self.assertTrue(ok, str(errs))

        # Low clamp & localized dict name
        res_low = generate_abc_skeleton({"name": {"en": "Wuxia Dawn", "zh-CN": "武侠破晓"}, "bpm": 10, "duration": 500.0})
        self.assertEqual(res_low["bpm"], 50)
        self.assertLessEqual(res_low["total_bars"], 192)
        self.assertIn("T:Wuxia Dawn\n", res_low["score_abc"])

    def test_keyscale_and_stage_marker_helpers(self) -> None:
        self.assertEqual(parse_keyscale("F# minor")[2], "F#m")
        self.assertEqual(parse_keyscale("B♭ major")[2], "Bb")
        self.assertEqual(parse_keyscale("C♯ minor")[2], "C#m")
        self.assertEqual(parse_keyscale("Eb major")[2], "Eb")
        self.assertEqual(parse_keyscale("")[2], "Dm")

        self.assertEqual(map_stage_to_abc_marker("Pre-Chorus"), "pre-chorus")
        self.assertEqual(map_stage_to_abc_marker("Build-Up 1"), "pre-chorus")
        self.assertEqual(map_stage_to_abc_marker("Intro Hook"), "intro")
        self.assertEqual(map_stage_to_abc_marker("Breakdown Bridge"), "interlude")
        self.assertEqual(map_stage_to_abc_marker("Grand Ritual Climax"), "chorus")
        self.assertEqual(map_stage_to_abc_marker("Coda"), "outro")
        self.assertEqual(map_stage_to_abc_marker("Main Theme A"), "verse")

    def test_p2_8_octave_accidental_scope_sharp_minor_chords_and_dorian_keyscale_fallback(self) -> None:
        from tape_deck.abc_skeleton import _format_chord_symbol, _spell_midi_note

        # 1. bar_altered is keyed by (letter, octave), NOT letter alone:
        # altering C4 (MIDI 61 -> ^C) must NOT suppress ^c on C5 (MIDI 73) in the same bar
        bar_altered: dict[tuple[str, int], int] = {}
        c4_sharp = _spell_midi_note(61, root_pc=2, root_letter="D", sharps=-1, bar_altered=bar_altered)
        c5_sharp = _spell_midi_note(73, root_pc=2, root_letter="D", sharps=-1, bar_altered=bar_altered)
        c5_sharp_repeat = _spell_midi_note(73, root_pc=2, root_letter="D", sharps=-1, bar_altered=bar_altered)
        self.assertEqual(c4_sharp, "^C")
        self.assertEqual(c5_sharp, "^c")
        self.assertEqual(c5_sharp_repeat, "c")

        # 2. Sharp minor key (G# minor, sharps=5) spells bVII as "F#" instead of "Gb"
        root_pc, _, abc_key, _, sharps, _ = parse_keyscale("G# minor")
        self.assertEqual(abc_key, "G#m")
        self.assertEqual(sharps, 5)
        self.assertEqual(_format_chord_symbol(root_pc, sharps, (10, "", True)), "F#")
        res_gsharp = generate_abc_skeleton({"keyscale": "G# minor", "duration": 60.0})
        self.assertIn('"F#"', res_gsharp["score_abc"])
        self.assertNotIn('"Gb"', res_gsharp["score_abc"])

        # 3. _extract_mode_flavor falls back to modal token in keyscale (e.g. "D dorian" -> "dorian")
        res_dorian = generate_abc_skeleton({"keyscale": "D dorian", "duration": 60.0})
        self.assertEqual(res_dorian["mode_flavor"], "dorian")
        self.assertIn('"G"', res_dorian["score_abc"])
        self.assertRegex(res_dorian["score_abc"], r"=[Bb]")


class ClientAbcPrefixRetakeTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="tape-deck-abc-client-")
        self.tmp_dir = Path(self._tmp.name)
        self.paths = ProjectPaths.discover(root=self.tmp_dir / "studio")
        self.mgr = AceMusicManager(paths=self.paths, host="http://127.0.0.1:29999", port=29999)

    def tearDown(self) -> None:
        self._tmp.cleanup()
        gc.collect()

    def test_retake_with_abc_prefix_posts_expected_payload_and_metadata(self) -> None:
        skel = generate_abc_skeleton({"keyscale": "D minor", "duration": 45.0})
        full_abc = skel["score_abc"]
        cut_idx = full_abc.index("% verse")
        abc_prefix = full_abc[:cut_idx].rstrip("\n")

        out_path = self.tmp_dir / "out" / "score_retake.mp3"
        http_calls: list[tuple[str, str, dict[str, Any] | None]] = []

        def fake_http_json(method: str, path: str, body: dict[str, Any] | None = None, timeout: float = 30.0) -> dict[str, Any]:
            http_calls.append((method, path, body))
            return {"session_id": "score_retake_sess_01", "status": "running"}

        def fake_poll(
            session_id: str,
            output_path: Path,
            **kwargs: Any,
        ) -> tuple[Path, list[dict[str, Any]], float]:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(b"ID3fake-mp3-data")
            return (
                output_path,
                [
                    {"seq": 1, "event": "status", "seed": 1337},
                    {"seq": 2, "event": "metadata", "metadata": {"bpm": 118, "keyscale": "D minor", "duration": 45}},
                    {"seq": 3, "event": "abc_final", "text": full_abc},
                    {"seq": 4, "event": "audio", "end": 48000 * 45, "sample_rate": 48000},
                ],
                1.25,
            )

        with (
            mock.patch.object(self.mgr, "ensure_ready", return_value={"running": True}),
            mock.patch.object(self.mgr, "_http_json", side_effect=fake_http_json),
            mock.patch.object(self.mgr, "_poll_and_download_session", side_effect=fake_poll),
        ):
            # Test via retake() alias without requiring cut_seconds > 0
            res = self.mgr.retake(
                "orig_sess_abc",
                output_path=out_path,
                abc_prefix=abc_prefix,
                seed=1337,
                audio_format="mp3",
            )

        self.assertEqual(res.session_id, "score_retake_sess_01")
        self.assertEqual(len(http_calls), 1)
        method, path, body = http_calls[0]
        self.assertEqual(method, "POST")
        self.assertEqual(path, "/api/sessions/orig_sess_abc/retake")
        self.assertEqual(
            body,
            {"abc_prefix": abc_prefix, "seed": 1337, "music": True},
        )
        self.assertIsNotNone(res.metadata_path)
        assert res.metadata_path is not None
        meta = json.loads(res.metadata_path.read_text(encoding="utf-8"))
        self.assertEqual(meta["retake_mode"], "abc_prefix")
        self.assertEqual(meta["parent_session_id"], "orig_sess_abc")

    def test_retake_without_abc_prefix_preserves_audio_payload(self) -> None:
        out_path = self.tmp_dir / "out" / "audio_retake.mp3"
        http_calls: list[tuple[str, str, dict[str, Any] | None]] = []

        def fake_http_json(method: str, path: str, body: dict[str, Any] | None = None, timeout: float = 30.0) -> dict[str, Any]:
            http_calls.append((method, path, body))
            return {"session_id": "audio_retake_sess_02", "status": "running"}

        def fake_poll(session_id: str, output_path: Path, **kwargs: Any) -> tuple[Path, list[dict[str, Any]], float]:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(b"ID3fake-mp3-data")
            return output_path, [{"seq": 1, "event": "audio", "end": 48000 * 20, "sample_rate": 48000}], 0.8

        with (
            mock.patch.object(self.mgr, "ensure_ready", return_value={"running": True}),
            mock.patch.object(self.mgr, "_http_json", side_effect=fake_http_json),
            mock.patch.object(self.mgr, "_poll_and_download_session", side_effect=fake_poll),
        ):
            res = self.mgr.retake_session(
                "orig_sess_audio",
                14.5,
                out_path,
                seed=77,
                audio_format="mp3",
            )

        self.assertEqual(http_calls[0][2], {"seconds": 14.5, "seed": 77})
        assert res.metadata_path is not None
        meta = json.loads(res.metadata_path.read_text(encoding="utf-8"))
        self.assertNotIn("retake_mode", meta)

    def test_retake_session_normalizes_crlf_in_abc_prefix(self) -> None:
        skel = generate_abc_skeleton({"keyscale": "D minor", "duration": 45.0})
        full_abc = skel["score_abc"]
        expected_lf = full_abc[: full_abc.index("% verse")].rstrip("\n")
        crlf_prefix = expected_lf.replace("\n", "\r\n")

        out_path = self.tmp_dir / "out" / "crlf_retake.mp3"
        http_calls: list[tuple[str, str, dict[str, Any] | None]] = []

        def fake_http_json(method: str, path: str, body: dict[str, Any] | None = None, timeout: float = 30.0) -> dict[str, Any]:
            http_calls.append((method, path, body))
            return {"session_id": "crlf_retake_sess", "status": "running"}

        def fake_poll(session_id: str, output_path: Path, **kwargs: Any) -> tuple[Path, list[dict[str, Any]], float]:
            output_path.parent.mkdir(parents=True, exist_ok=True)
            output_path.write_bytes(b"ID3fake-mp3")
            return output_path, [{"seq": 1, "event": "audio", "end": 48000 * 20, "sample_rate": 48000}], 0.5

        with (
            mock.patch.object(self.mgr, "ensure_ready", return_value={"running": True}),
            mock.patch.object(self.mgr, "_http_json", side_effect=fake_http_json),
            mock.patch.object(self.mgr, "_poll_and_download_session", side_effect=fake_poll),
        ):
            self.mgr.retake_session(
                "orig_sess_crlf",
                output_path=out_path,
                abc_prefix=crlf_prefix,
                seed=99,
                audio_format="mp3",
            )

        self.assertEqual(len(http_calls), 1)
        sent_prefix = http_calls[0][2]["abc_prefix"]  # type: ignore[index]
        self.assertNotIn("\r", sent_prefix)
        self.assertEqual(sent_prefix, expected_lf)


class WorkerAbcSkeletonAndRetakeRpcTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory(prefix="tape-deck-abc-worker-")
        self.tmp_dir = Path(self._tmp.name)

    def tearDown(self) -> None:
        self._tmp.cleanup()
        gc.collect()

    def test_rpc_generate_abc_skeleton(self) -> None:
        worker = StudioWorker(home_dir=self.tmp_dir / "home_skel", fixture_mode=True)
        try:
            res = worker.handle(
                "musician.generateAbcSkeleton",
                {
                    "composition": {
                        "title": "Dungeon Theme",
                        "bpm": 132,
                        "keyscale": "E minor",
                        "timesignature": 4,
                        "duration": 75,
                        "globalBlocks": [{"kind": "mode", "value": "dorian", "enabled": True}],
                    }
                },
            )
            self.assertEqual(res["bpm"], 132)
            self.assertEqual(res["abc_key"], "Em")
            self.assertEqual(res["mode_flavor"], "dorian")
            ok, errs = validate_abc_bar_ticks(res["score_abc"])
            self.assertTrue(ok, str(errs))

            with self.assertRaises(AceMusicError):
                worker.handle("musician.generateAbcSkeleton", {"composition": "invalid"})
        finally:
            worker.shutdown()

    def test_rpc_track_retake_abc_prefix_validation_and_forwarding(self) -> None:
        with mock.patch.dict(os.environ, {"TAPE_DECK_NO_AUTOSTART": "1"}):
            worker = StudioWorker(home_dir=self.tmp_dir / "home_live", fixture_mode=False)
            try:
                skel = generate_abc_skeleton({"keyscale": "D minor", "duration": 60.0})
                full_abc = skel["score_abc"]
                cut_idx = full_abc.index("% verse")
                valid_prefix = full_abc[:cut_idx].rstrip("\n")

                wav = worker.manager.paths.tracks_dir / "parent_abc.wav"
                _generate_fixture_wav(wav, duration=4.0, bpm=118)
                worker.tracks = [
                    {
                        "id": "tr-abc-1",
                        "session_id": "sess-parent-abc",
                        "title": "Skeleton Song",
                        "audio_path": str(wav),
                        "duration": 60.0,
                        "duration_seconds": 60.0,
                        "bpm": 118,
                        "keyscale": "D minor",
                        "timesignature": 4,
                        "score_abc": full_abc,
                    },
                    {
                        "id": "tr-no-abc",
                        "session_id": "sess-no-abc",
                        "title": "Audio Only",
                        "audio_path": str(wav),
                        "duration": 60.0,
                        "duration_seconds": 60.0,
                        "bpm": 118,
                        "score_abc": None,
                    },
                ]

                # 1. Parent without score_abc rejected
                with self.assertRaises(AceMusicError):
                    worker.handle("track.retake", {"track_id": "tr-no-abc", "abc_prefix": valid_prefix})

                # 2. Non-matching prefix rejected
                with self.assertRaises(AceMusicError):
                    worker.handle(
                        "track.retake",
                        {"track_id": "tr-abc-1", "abc_prefix": valid_prefix.replace("K:Dm", "K:Am")},
                    )

                # 3. Mid-bar prefix (no trailing barline) rejected
                with self.assertRaises(AceMusicError):
                    worker.handle(
                        "track.retake",
                        {"track_id": "tr-abc-1", "abc_prefix": valid_prefix[:-3]},
                    )

                # 4. Valid prefix (with CRLF) forwards abc_prefix and stores retake_mode="abc_prefix"
                captured: list[dict[str, Any]] = []

                def fake_retake_session(session_id: str, **kwargs: Any) -> GenerationResult:
                    captured.append({"session_id": session_id, **kwargs})
                    out_p = Path(kwargs["output_path"])
                    out_p.parent.mkdir(parents=True, exist_ok=True)
                    out_p.write_bytes(b"ID3score-retake")
                    return GenerationResult(
                        session_id="sess-child-abc",
                        output_path=out_p,
                        audio_format="mp3",
                        elapsed_seconds=2.5,
                        duration_seconds=60.0,
                        seed=kwargs.get("seed", 42),
                        caption="Score retake",
                        plan={"bpm": 118, "keyscale": "D minor", "timesignature": 4, "duration": 60},
                        score_abc=full_abc,
                    )

                crlf_prefix = valid_prefix.replace("\n", "\r\n")
                with mock.patch.object(worker.manager, "retake_session", side_effect=fake_retake_session):
                    res = worker.handle(
                        "track.retake",
                        {
                            "track_id": "tr-abc-1",
                            "abc_prefix": crlf_prefix,
                            "seed": 2026,
                        },
                    )
                    job_id = res["job_id"]
                    deadline = time.time() + 10.0
                    job_final = None
                    while time.time() < deadline:
                        st = worker.handle("state", {})
                        job_final = next((j for j in st["jobs"] if j["id"] == job_id), None)
                        if job_final and job_final["status"] not in ("running", "queued"):
                            break
                        time.sleep(0.05)

                self.assertIsNotNone(job_final)
                assert job_final is not None
                self.assertEqual(job_final["status"], "complete", f"Job failed: {job_final}")
                self.assertEqual(len(captured), 1)
                self.assertEqual(captured[0]["session_id"], "sess-parent-abc")
                self.assertEqual(captured[0]["abc_prefix"], valid_prefix)
                self.assertEqual(captured[0]["extra_meta"]["retake_mode"], "abc_prefix")

                new_track = next(t for t in worker.tracks if t.get("parent_track_id") == "tr-abc-1")
                self.assertEqual(new_track["retake_mode"], "abc_prefix")
                self.assertEqual(new_track["session_id"], "sess-child-abc")
                self.assertEqual(new_track["title"], "Skeleton Song (Score Retake)")
                self.assertEqual(new_track["base_title"], "Skeleton Song (Score Retake)")
            finally:
                worker.shutdown()

    def test_rpc_track_retake_abc_prefix_in_fixture_mode(self) -> None:
        worker = StudioWorker(home_dir=self.tmp_dir / "home_fix_abc", fixture_mode=True)
        try:
            skel = generate_abc_skeleton({"keyscale": "C major", "duration": 40.0})
            full_abc = skel["score_abc"]
            valid_prefix = full_abc[: full_abc.index("% verse")].rstrip("\n")
            wav = worker.manager.paths.tracks_dir / "fix_parent.wav"
            _generate_fixture_wav(wav, duration=4.0, bpm=118)
            worker.tracks = [
                {
                    "id": "tr-fix-abc",
                    "session_id": "fixture-abc",
                    "title": "Fixture ABC",
                    "audio_path": str(wav),
                    "duration": 40.0,
                    "duration_seconds": 40.0,
                    "bpm": 118,
                    "score_abc": full_abc,
                }
            ]
            res = worker.handle("track.retake", {"track_id": "tr-fix-abc", "abc_prefix": valid_prefix})
            deadline = time.time() + 10.0
            job_final = None
            while time.time() < deadline:
                st = worker.handle("state", {})
                job_final = next((j for j in st["jobs"] if j["id"] == res["job_id"]), None)
                if job_final and job_final["status"] not in ("running", "queued"):
                    break
                time.sleep(0.05)
            assert job_final is not None
            self.assertEqual(job_final["status"], "complete", f"Fixture job failed: {job_final}")
            child = next(t for t in worker.tracks if t.get("parent_track_id") == "tr-fix-abc")
            self.assertEqual(child["retake_mode"], "abc_prefix")
            self.assertEqual(child["title"], "Fixture ABC (Score Retake)")
            self.assertTrue(Path(child["audio_path"]).is_file())
        finally:
            worker.shutdown()


class CliMusicianSkeletonTests(unittest.TestCase):
    def test_cli_musician_skeleton_and_compile_with_skeleton(self) -> None:
        import io
        from contextlib import redirect_stdout
        from tape_deck.cli import main as cli_main

        with tempfile.TemporaryDirectory(prefix="tape-deck-cli-skel-") as tmp:
            out_abc = Path(tmp) / "wuxia.abc"
            buf = io.StringIO()
            with redirect_stdout(buf):
                rc = cli_main([
                    "musician", "skeleton",
                    "--preset", "46-guofeng-wuxia-jianghu",
                    "-o", str(out_abc),
                    "--json",
                ])
            self.assertEqual(rc, 0)
            data = json.loads(buf.getvalue())
            self.assertEqual(data["abc_key"], "Dm")
            self.assertEqual(len(data["sections"]), 6)
            self.assertTrue(out_abc.is_file())
            self.assertEqual(out_abc.read_text(encoding="utf-8"), data["score_abc"])
            ticks_ok, tick_errs = validate_abc_bar_ticks(data["score_abc"])
            self.assertTrue(ticks_ok, tick_errs)

            buf2 = io.StringIO()
            with redirect_stdout(buf2):
                rc2 = cli_main([
                    "musician", "compile",
                    "--preset", "46-guofeng-wuxia-jianghu",
                    "--skeleton",
                    "--json",
                ])
            self.assertEqual(rc2, 0)
            comp_out = json.loads(buf2.getvalue())
            eng = comp_out["compiled"]["engine_options"]
            self.assertTrue(eng["abc"])
            self.assertIn("% intro", eng["score"])
            self.assertIn("% outro", eng["score"])
            self.assertEqual(len(comp_out["skeleton"]["sections"]), 6)


if __name__ == "__main__":
    unittest.main()
