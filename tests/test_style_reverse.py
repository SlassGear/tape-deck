"""Unit tests for Tape Deck reference-audio Style Reverse analyzer (Layer 1 MIR + Layer 2 Multimodal)."""

from __future__ import annotations

import array
import base64
import http.server
import json
import math
import os
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any
from unittest import mock
import wave

from tape_deck.audio_tagger import (
    AUDIOSET_INSTRUMENT_INDEX,
    MODEL_FILENAME,
    MODEL_SUBDIR,
    classify_acoustic_instruments,
    get_tagger_status,
    tag_audio_instruments,
)
from tape_deck.musician import ENSEMBLE_BY_ID, MUSICIAN_PALETTES, PRESET_BY_ID
from tape_deck.qa_gate import lint_prompt_and_recipe
from tape_deck.style_reverse import (
    DEFAULT_REVERSE_ENABLED,
    DEFAULT_REVERSE_PRIORITY,
    MAX_MULTIMODAL_SNIPPET_BYTES,
    REVERSE_ENGINE_IDS,
    _SafeHttpRedirectHandler,
    _analyze_temporal_segments,
    _prepare_multimodal_audio_snippet,
    analyze_reference_audio,
    build_reverse_variation_recipe,
    detect_local_ai_clis,
    normalize_reverse_enabled,
    normalize_reverse_priority,
    resolve_style_reverse_pipeline,
    test_openai_compatible_provider,
)

_VALID_BLOCK_IDS: set[str] = (
    set(ENSEMBLE_BY_ID.keys())
    | {m["id"] for m in MUSICIAN_PALETTES["mode_flavors"]}
    | {m["en"] for m in MUSICIAN_PALETTES["mixing_post"]}
)


def setUpModule() -> None:
    """Use an empty home: the optional ONNX tagger installed on this machine changes the results."""
    home = tempfile.TemporaryDirectory(prefix="tape-deck-reverse-home-")
    unittest.addModuleCleanup(home.cleanup)
    env = mock.patch.dict(os.environ, {"TAPE_DECK_HOME": home.name})
    env.start()
    unittest.addModuleCleanup(env.stop)


def _write_stereo_wav(path: Path, sr: int, samples_l: list[float], samples_r: list[float]) -> None:
    n = min(len(samples_l), len(samples_r))
    pcm = array.array("h", [0] * (n * 2))
    for i in range(n):
        lv = max(-1.0, min(1.0, samples_l[i]))
        rv = max(-1.0, min(1.0, samples_r[i]))
        pcm[i * 2] = int(round(lv * 30000.0))
        pcm[i * 2 + 1] = int(round(rv * 30000.0))
    with wave.open(str(path), "wb") as wf:
        wf.setnchannels(2)
        wf.setsampwidth(2)
        wf.setframerate(sr)
        wf.writeframes(pcm.tobytes())


def _make_c_major_120bpm_groove(dest: Path, duration: float = 12.0, sr: int = 22050) -> Path:
    """Synthesize a crisp 120 BPM (2 Hz) C-major triad rhythmic groove."""
    n = int(sr * duration)
    beat_period = 0.5  # 120 BPM
    # C3=130.81, C4=261.63, E4=329.63, G4=392.00, C5=523.25
    left = [0.0] * n
    right = [0.0] * n
    two_pi = 2.0 * math.pi
    for i in range(n):
        t = i / sr
        phase = t % beat_period
        # Sharp attack (6ms) + exponential percussive decay
        attack = min(1.0, phase / 0.006)
        env = attack * math.exp(-phase * 7.5)
        # Add subtle brightness on off-beat / harmonic overtones
        chord = (
            0.34 * math.sin(two_pi * 261.63 * t)
            + 0.28 * math.sin(two_pi * 329.63 * t)
            + 0.28 * math.sin(two_pi * 392.00 * t)
            + 0.18 * math.sin(two_pi * 130.81 * t)
            + 0.14 * math.sin(two_pi * 523.25 * t)
            + 0.08 * math.sin(two_pi * 783.99 * t)
        )
        # Slight L/R phase/timbre difference for studio stereo image
        chord_r = (
            0.34 * math.sin(two_pi * 261.63 * t + 0.35)
            + 0.28 * math.sin(two_pi * 329.63 * t + 0.5)
            + 0.28 * math.sin(two_pi * 392.00 * t + 0.2)
            + 0.18 * math.sin(two_pi * 130.81 * t)
            + 0.14 * math.sin(two_pi * 523.25 * t + 0.7)
            + 0.08 * math.sin(two_pi * 783.99 * t + 0.4)
        )
        left[i] = 0.75 * env * chord
        right[i] = 0.75 * env * chord_r
    _write_stereo_wav(dest, sr, left, right)
    return dest


def _make_a_minor_72bpm_warm_arp(dest: Path, duration: float = 12.5, sr: int = 22050) -> Path:
    """Synthesize a warm 72 BPM (1.2 Hz) A-minor pad/arpeggio."""
    n = int(sr * duration)
    beat_period = 60.0 / 72.0  # 0.8333s
    # A minor notes: A2=110.0, A3=220.0, C4=261.63, E4=329.63, A4=440.0
    arp_notes = (220.0, 261.63, 329.63, 261.63)
    left = [0.0] * n
    right = [0.0] * n
    two_pi = 2.0 * math.pi
    for i in range(n):
        t = i / sr
        beat_idx = int(t // beat_period)
        phase = t - beat_idx * beat_period
        attack = min(1.0, phase / 0.015)
        pulse_env = attack * math.exp(-phase * 3.8)
        lead_f = arp_notes[beat_idx % len(arp_notes)]
        # Warm low-centroid blend (dominant fundamentals in 110–440 Hz)
        pad = (
            0.34 * math.sin(two_pi * 220.0 * t)
            + 0.24 * math.sin(two_pi * 261.63 * t)
            + 0.22 * math.sin(two_pi * 329.63 * t)
            + 0.18 * math.sin(two_pi * 110.0 * t)
        )
        arp = 0.42 * pulse_env * math.sin(two_pi * lead_f * t)
        arp_r = 0.42 * pulse_env * math.sin(two_pi * lead_f * t + 0.8)
        left[i] = 0.45 * pad + arp
        right[i] = 0.45 * pad + arp_r
    _write_stereo_wav(dest, sr, left, right)
    return dest


def _make_sfx_impact_3s(dest: Path, duration: float = 3.0, sr: int = 22050) -> Path:
    """Synthesize a deterministic 3.0s cinematic sub-bass impact SFX."""
    n = int(sr * duration)
    left = [0.0] * n
    right = [0.0] * n
    two_pi = 2.0 * math.pi
    lcg = 123456789
    for i in range(n):
        t = i / sr
        lcg = (1103515245 * lcg + 12345) & 0x7FFFFFFF
        noise = (lcg / 0x3FFFFFFF) - 1.0
        # Pitch-dropping sub-boom (110 Hz -> 42 Hz) + short broadband hit burst
        freq = 42.0 + 68.0 * math.exp(-t * 4.5)
        sub_env = min(1.0, t / 0.005) * math.exp(-t * 2.2)
        hit_env = min(1.0, t / 0.003) * math.exp(-t * 14.0)
        sig_l = 0.65 * sub_env * math.sin(two_pi * freq * t) + 0.30 * hit_env * noise
        sig_r = 0.65 * sub_env * math.sin(two_pi * freq * t + 0.12) + 0.28 * hit_env * (-noise)
        left[i] = sig_l
        right[i] = sig_r
    _write_stereo_wav(dest, sr, left, right)
    return dest


def _make_70bpm_with_eighth_subdivisions(dest: Path, duration: float = 14.0, sr: int = 22050) -> Path:
    """Synthesize a 70 BPM groove with accented quarter beats and softer 8th-note subdivisions."""
    n = int(sr * duration)
    beat_period = 60.0 / 70.0
    eighth_period = beat_period * 0.5
    left = [0.0] * n
    right = [0.0] * n
    two_pi = 2.0 * math.pi
    for i in range(n):
        t = i / sr
        eighth_idx = int(t // eighth_period)
        phase = t - eighth_idx * eighth_period
        is_downbeat = (eighth_idx % 2) == 0
        amp = 0.85 if is_downbeat else 0.34
        attack = min(1.0, phase / 0.008)
        env = amp * attack * math.exp(-phase * (6.5 if is_downbeat else 11.0))
        chord = (
            0.40 * math.sin(two_pi * 220.0 * t)
            + 0.30 * math.sin(two_pi * 261.63 * t)
            + 0.25 * math.sin(two_pi * 329.63 * t)
            + 0.20 * math.sin(two_pi * 110.0 * t)
        )
        left[i] = env * chord
        right[i] = env * chord
    _write_stereo_wav(dest, sr, left, right)
    return dest


def _make_smooth_drumless_ambient_pad(dest: Path, duration: float = 14.0, sr: int = 22050) -> Path:
    """Synthesize a smooth drumless ambient pad with slow breathing LFO and zero percussive hits."""
    n = int(sr * duration)
    left = [0.0] * n
    right = [0.0] * n
    two_pi = 2.0 * math.pi
    for i in range(n):
        t = i / sr
        fade_in = min(1.0, t / 1.5)
        lfo = 0.72 + 0.14 * math.sin(two_pi * 0.12 * t)
        pad_l = (
            0.35 * math.sin(two_pi * 110.0 * t)
            + 0.28 * math.sin(two_pi * 220.0 * t)
            + 0.22 * math.sin(two_pi * 261.63 * t)
            + 0.18 * math.sin(two_pi * 329.63 * t)
        )
        pad_r = (
            0.35 * math.sin(two_pi * 110.0 * t + 0.6)
            + 0.28 * math.sin(two_pi * 220.0 * t + 1.1)
            + 0.22 * math.sin(two_pi * 261.63 * t + 0.8)
            + 0.18 * math.sin(two_pi * 329.63 * t + 1.4)
        )
        left[i] = 0.65 * fade_in * lfo * pad_l
        right[i] = 0.65 * fade_in * lfo * pad_r
    _write_stereo_wav(dest, sr, left, right)
    return dest


def _make_warm_cinematic_swell_orchestral(dest: Path, duration: float = 15.0, sr: int = 22050) -> Path:
    """Synthesize a warm, low-heavy A-minor cinematic swell (> +6 dB climax vs intro)."""
    n = int(sr * duration)
    left = [0.0] * n
    right = [0.0] * n
    two_pi = 2.0 * math.pi
    for i in range(n):
        t = i / sr
        frac = t / duration
        # Smooth crescendo from quiet intro (~0.18) to full orchestral climax (~0.85)
        swell = 0.16 + 0.70 * (0.5 - 0.5 * math.cos(math.pi * min(1.0, frac / 0.82)))
        # Low-heavy cello/contrabass/organ voicing in A minor (55, 110, 164.8, 220, 261.63 Hz)
        sig_l = (
            0.32 * math.sin(two_pi * 55.0 * t)
            + 0.34 * math.sin(two_pi * 110.0 * t)
            + 0.22 * math.sin(two_pi * 164.81 * t)
            + 0.18 * math.sin(two_pi * 220.0 * t)
            + 0.12 * math.sin(two_pi * 261.63 * t)
        )
        sig_r = (
            0.32 * math.sin(two_pi * 55.0 * t + 0.4)
            + 0.34 * math.sin(two_pi * 110.0 * t + 0.9)
            + 0.22 * math.sin(two_pi * 164.81 * t + 1.3)
            + 0.18 * math.sin(two_pi * 220.0 * t + 0.7)
            + 0.12 * math.sin(two_pi * 261.63 * t + 1.5)
        )
        left[i] = 0.75 * swell * sig_l
        right[i] = 0.75 * swell * sig_r
    _write_stereo_wav(dest, sr, left, right)
    return dest


def _bpm_matches_with_octave(detected: int, expected: int, tol: int = 6) -> bool:
    return (
        abs(detected - expected) <= tol
        or abs(detected - expected * 2) <= tol * 2
        or abs(detected * 2 - expected) <= tol * 2
    )


class _MockMultimodalHandler(http.server.BaseHTTPRequestHandler):
    recorded_requests: list[dict[str, Any]] = []
    mode: str = "json"

    def log_message(self, format: str, *args: Any) -> None:  # noqa: A002
        return

    def do_POST(self) -> None:  # noqa: N802
        length = int(self.headers.get("Content-Length") or 0)
        raw = self.rfile.read(length) if length > 0 else b"{}"
        try:
            body = json.loads(raw.decode("utf-8"))
        except Exception:
            body = {}
        self.__class__.recorded_requests.append({
            "path": self.path,
            "authorization": self.headers.get("Authorization"),
            "body": body,
        })

        if self.__class__.mode == "error500":
            payload = json.dumps({"error": {"message": "simulated upstream failure"}}).encode("utf-8")
            self.send_response(500)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)
            return

        if self.__class__.mode == "plain":
            content = "Warm analog Rhodes electric piano with intimate vinyl crackle and brushed drums."
        elif self.__class__.mode == "rich_json":
            content = json.dumps({
                "prompt_en": "Golden-era 1980s CityPop groove at 112 BPM in F major with sparkling Yamaha DX7, punchy brass stabs, soaring alto saxophone solo, lush strings, and bouncy slap bass, instrumental.",
                "prompt_zh": "112 BPM F 大调 80 年代东京 CityPop 律动，清亮 DX7 电钢、铜管重音、萨克斯独奏、华丽弦乐与 Slap 贝斯，纯音乐。",
                "caption": "Glossy 1980s Japanese CityPop arrangement with brass, strings, and sax solo contrast.",
                "instruments": [
                    "sparkling Yamaha DX7 FM electric piano",
                    "punchy synth-pop brass horn stabs",
                    "expressive soaring alto saxophone solo",
                    "lush 1980s studio strings",
                    "bouncy syncopated slap electric bass",
                ],
                "sections": [
                    {"tag": "Intro", "cue": "airy DX7 chimes and clean chorus guitar pickup"},
                    {"tag": "Verse 1", "cue": "restrained sparse groove with soft DX7 and muted guitar"},
                    {"tag": "Chorus 1", "cue": "full brass stabs, soaring strings, active slap bass, handclaps"},
                    {"tag": "Bridge", "cue": "drums drop to hi-hat as soaring alto saxophone plays a jazz solo"},
                    {"tag": "Final Chorus", "cue": "full-band bright finale with brass, sax counter-melody, and tambourine"},
                    {"tag": "Outro", "cue": "shimmering DX7 fade"},
                ],
            })
        else:
            content = json.dumps({
                "prompt_en": "Crisp 120 BPM C major bright indie synth-pop groove with tight punchy drums and sparkling chords, instrumental.",
                "prompt_zh": "120 BPM C 大调明亮合成流行律动，清脆紧致鼓组搭配闪耀和弦铺底，纯音乐。",
                "caption": "Bright rhythmic C-major synth groove with crisp percussive attack.",
            })

        resp = {
            "id": "chatcmpl-test-001",
            "object": "chat.completion",
            "choices": [
                {
                    "index": 0,
                    "message": {"role": "assistant", "content": content},
                    "finish_reason": "stop",
                }
            ],
        }
        payload = json.dumps(resp).encode("utf-8")
        self.send_response(200)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        self.end_headers()
        self.wfile.write(payload)


class StyleReverseTests(unittest.TestCase):
    def _assert_base_schema(self, res: dict[str, Any]) -> None:
        required_top_keys = {
            "analyzer",
            "audio_path",
            "duration_seconds",
            "analyzed_seconds",
            "bpm",
            "bpm_confidence",
            "key_root",
            "key_scale",
            "key_label",
            "suggested_mode",
            "key_confidence",
            "chroma",
            "energy_curve",
            "segment_profile",
            "metrics",
            "descriptors",
            "recommended_mode",
            "top_presets",
            "recommended_preset_id",
            "detected_instrument_roles",
            "suggested_blocks",
            "prompt_en",
            "prompt_zh",
        }
        self.assertTrue(required_top_keys.issubset(res.keys()))

        curve = res["energy_curve"]
        self.assertIsInstance(curve, list)
        self.assertGreaterEqual(len(curve), 12)
        self.assertLessEqual(len(curve), 16)
        for pt in curve:
            self.assertIsInstance(pt, (int, float))
            self.assertGreaterEqual(pt, 0.0)
            self.assertLessEqual(pt, 1.0)

        seg_prof = res["segment_profile"]
        self.assertIsInstance(seg_prof["has_breakdown"], bool)
        self.assertGreaterEqual(seg_prof["breakdown_position"], 0.0)
        self.assertLessEqual(seg_prof["breakdown_position"], 1.0)
        self.assertGreaterEqual(seg_prof["dynamic_contrast_db"], 0.0)
        self.assertIn(
            seg_prof["arc_shape"],
            ("steady", "gradual-build", "verse-chorus-bridge", "explosive"),
        )

        for role_item in res["detected_instrument_roles"]:
            self.assertIn("name", role_item)
            self.assertIn(role_item["role"], ("lead", "harmony", "bass", "rhythm", "texture"))

        metrics = res["metrics"]
        for mk in (
            "spectral_centroid_hz",
            "spectral_flatness",
            "low_band_ratio",
            "mid_band_ratio",
            "high_band_ratio",
            "onset_density_hz",
            "stereo_width",
            "rms_dbfs",
            "crest_factor_db",
            "dynamic_swell_db",
        ):
            self.assertIn(mk, metrics)
            self.assertIsInstance(metrics[mk], (int, float))

        desc = res["descriptors"]
        self.assertIn(desc["brightness"], ("warm", "balanced", "bright"))
        self.assertIn(desc["rhythm"], ("ambient", "mid-groove", "driving"))
        self.assertIn(desc["space"], ("dry", "studio", "wide"))
        self.assertIn(desc["dynamics"], ("compressed", "expressive", "cinematic-swell"))

        self.assertIn(res["key_scale"], ("major", "minor"))
        self.assertIn(
            res["suggested_mode"],
            ("ionian", "aeolian", "dorian", "lydian", "phrygian", "mixolydian"),
        )
        self.assertEqual(len(res["chroma"]), 12)
        self.assertEqual(len(res["top_presets"]), 3)
        self.assertEqual(res["recommended_preset_id"], res["top_presets"][0]["preset_id"])

        for tp in res["top_presets"]:
            self.assertIn(tp["preset_id"], PRESET_BY_ID)
            self.assertIsInstance(tp["similarity"], int)
            self.assertGreaterEqual(tp["similarity"], 0)
            self.assertLessEqual(tp["similarity"], 100)
            self.assertTrue(tp["name_zh"])
            self.assertTrue(tp["name_en"])
            self.assertTrue(tp["reason_zh"])
            self.assertTrue(tp["reason_en"])

        self.assertGreaterEqual(len(res["suggested_blocks"]), 2)
        for blk_id in res["suggested_blocks"]:
            self.assertIn(blk_id, _VALID_BLOCK_IDS, f"Invalid block id: {blk_id}")

        self.assertGreater(len(res["prompt_en"].strip()), 24)
        self.assertGreater(len(res["prompt_zh"].strip()), 16)

    def test_c_major_120bpm_groove(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ace-sr-cmaj-") as tmpdir:
            wav_path = _make_c_major_120bpm_groove(Path(tmpdir) / "cmaj_120.wav")
            res = analyze_reference_audio(wav_path)
            self._assert_base_schema(res)
            self.assertEqual(res["analyzer"], "local-mir")
            self.assertEqual(res["recommended_mode"], "instrumental")
            self.assertAlmostEqual(res["duration_seconds"], 12.0, delta=0.2)
            self.assertTrue(
                _bpm_matches_with_octave(res["bpm"], 120, tol=5),
                f"Expected ~120 BPM (or octave), got {res['bpm']}",
            )
            self.assertEqual(res["key_label"], "C major")
            self.assertEqual(res["suggested_mode"], "ionian")
            self.assertGreater(res["key_confidence"], 0.45)

            lint = lint_prompt_and_recipe(
                res["prompt_en"],
                duration=30.0,
                creation_mode="instrumental",
                bpm=res["bpm"],
                keyscale=res["key_label"],
            )
            self.assertTrue(lint["passed"], f"Generated music prompt failed lint: {lint}")

    def test_a_minor_72bpm_warm_pad_arp(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ace-sr-amin-") as tmpdir:
            wav_path = _make_a_minor_72bpm_warm_arp(Path(tmpdir) / "amin_72.wav")
            res = analyze_reference_audio(wav_path)
            self._assert_base_schema(res)
            self.assertEqual(res["analyzer"], "local-mir")
            self.assertEqual(res["recommended_mode"], "instrumental")
            self.assertTrue(
                _bpm_matches_with_octave(res["bpm"], 72, tol=5),
                f"Expected ~72 BPM (or octave), got {res['bpm']}",
            )
            self.assertEqual(res["key_label"], "A minor")
            self.assertEqual(res["descriptors"]["brightness"], "warm")

    def test_sfx_3s_impact_detection(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ace-sr-sfx-") as tmpdir:
            wav_path = _make_sfx_impact_3s(Path(tmpdir) / "impact_3s.wav")
            res = analyze_reference_audio(wav_path)
            self._assert_base_schema(res)
            self.assertEqual(res["recommended_mode"], "sfx")
            self.assertAlmostEqual(res["duration_seconds"], 3.0, delta=0.2)
            for tp in res["top_presets"]:
                preset = PRESET_BY_ID[tp["preset_id"]]
                self.assertEqual(preset.get("creation_mode"), "sfx")
            self.assertEqual(res["top_presets"][0]["mode"], "sfx")

            lint = lint_prompt_and_recipe(
                res["prompt_en"],
                duration=res["duration_seconds"],
                creation_mode="sfx",
            )
            self.assertTrue(lint["passed"], f"Generated SFX prompt failed lint: {lint}")

    def test_stdlib_wave_fallback_without_ffmpeg(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ace-sr-nofm-") as tmpdir:
            wav_path = _make_c_major_120bpm_groove(Path(tmpdir) / "cmaj_fallback.wav")
            with mock.patch("tape_deck.style_reverse.shutil.which", return_value=None):
                res = analyze_reference_audio(wav_path)
            self._assert_base_schema(res)
            self.assertEqual(res["key_label"], "C major")
            self.assertTrue(_bpm_matches_with_octave(res["bpm"], 120, tol=5))

    def test_layer2_multimodal_success_and_error_fallback(self) -> None:
        _MockMultimodalHandler.recorded_requests = []
        _MockMultimodalHandler.mode = "json"
        server = http.server.HTTPServer(("127.0.0.1", 0), _MockMultimodalHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory(prefix="ace-sr-mm-") as tmpdir:
                wav_path = _make_c_major_120bpm_groove(Path(tmpdir) / "mm_test.wav")
                api_base = f"http://127.0.0.1:{port}/v1"

                # 1. JSON multimodal enrichment success
                res = analyze_reference_audio(
                    wav_path,
                    multimodal_config={
                        "enabled": True,
                        "provider": "openai-compatible",
                        "api_base": api_base,
                        "api_key": "test-secret-key",
                        "model": "Qwen/Qwen2.5-Omni-7B",
                        "timeout": 10.0,
                    },
                )
                self._assert_base_schema(res)
                self.assertEqual(res["analyzer"], "multimodal+mir")
                self.assertIsNone(res["multimodal_error"])
                self.assertIn("synth-pop", res["prompt_en"])
                self.assertIn("合成流行", res["prompt_zh"])
                self.assertTrue(res["multimodal_caption"])

                self.assertEqual(len(_MockMultimodalHandler.recorded_requests), 1)
                rec = _MockMultimodalHandler.recorded_requests[0]
                self.assertEqual(rec["path"], "/v1/chat/completions")
                self.assertEqual(rec["authorization"], "Bearer test-secret-key")
                user_content = rec["body"]["messages"][1]["content"]
                text_parts = [p for p in user_content if p.get("type") == "text"]
                audio_parts = [p for p in user_content if p.get("type") == "input_audio"]
                self.assertEqual(len(text_parts), 1)
                self.assertIn("C major", text_parts[0]["text"])
                self.assertEqual(len(audio_parts), 1)
                audio_obj = audio_parts[0]["input_audio"]
                self.assertIn(audio_obj["format"], ("mp3", "wav"))
                decoded_bytes = base64.b64decode(audio_obj["data"])
                self.assertGreater(len(decoded_bytes), 128)

                # 2. Plain-text multimodal caption handling
                _MockMultimodalHandler.mode = "plain"
                res_plain = analyze_reference_audio(
                    wav_path,
                    multimodal_config={
                        "enabled": True,
                        "api_base": api_base,
                        "model": "audio-flamingo-3",
                    },
                )
                self.assertEqual(res_plain["analyzer"], "multimodal+mir")
                self.assertIn("Rhodes", res_plain["multimodal_caption"])
                self.assertIn("Rhodes", res_plain["prompt_en"])

                # 3. HTTP 500 graceful fallback to Layer 1 with zero ResourceWarning
                _MockMultimodalHandler.mode = "error500"
                res_err = analyze_reference_audio(
                    wav_path,
                    multimodal_config={
                        "enabled": True,
                        "api_base": api_base,
                        "model": "Qwen/Qwen2.5-Omni-7B",
                        "timeout": 10.0,
                    },
                )
                self._assert_base_schema(res_err)
                self.assertEqual(res_err["analyzer"], "local-mir")
                self.assertIsNone(res_err["multimodal_caption"])
                self.assertIsNotNone(res_err["multimodal_error"])
                self.assertIn("500", res_err["multimodal_error"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2.0)

    def test_ssrf_url_rejection_and_wav_snippet_byte_cap(self) -> None:
        import io

        with tempfile.TemporaryDirectory(prefix="ace-sr-ssrf-") as tmpdir:
            wav_path = _make_c_major_120bpm_groove(Path(tmpdir) / "ssrf_probe.wav", duration=12.0)

            for bad_url in ("file:///etc/passwd", "ftp://example.com/v1", "http:///v1/chat/completions"):
                res = analyze_reference_audio(
                    wav_path,
                    multimodal_config={
                        "enabled": True,
                        "api_base": bad_url,
                        "model": "Qwen/Qwen2.5-Omni-7B",
                    },
                )
                self._assert_base_schema(res)
                self.assertEqual(res["analyzer"], "local-mir")
                self.assertIsNotNone(res["multimodal_error"])
                self.assertIn("http://", res["multimodal_error"])

            # Safe redirect handler rejects non-http/https or hostless redirects
            import urllib.request
            redir_handler = _SafeHttpRedirectHandler()
            dummy_req = urllib.request.Request("http://127.0.0.1:8090/v1/chat/completions")
            for bad_redir in ("file:///etc/passwd", "ftp://example.com/x", "http:///missing-host"):
                with self.assertRaises(ValueError):
                    redir_handler.redirect_request(dummy_req, None, 302, "Found", {}, bad_redir)

            # Non-finite timeout also falls back cleanly
            res_nan = analyze_reference_audio(
                wav_path,
                multimodal_config={
                    "enabled": True,
                    "api_base": "http://127.0.0.1:9/v1",
                    "model": "Qwen/Qwen2.5-Omni-7B",
                    "timeout": float("nan"),
                },
            )
            self.assertEqual(res_nan["analyzer"], "local-mir")
            self.assertIsNotNone(res_nan["multimodal_error"])
            self.assertIn("finite", res_nan["multimodal_error"])

            # Large 44.1 kHz stereo WAV (>3.5 MB) without ffmpeg must be byte-capped <= MAX_MULTIMODAL_SNIPPET_BYTES
            big_wav = Path(tmpdir) / "large_44k.wav"
            sr = 44100
            n_samples = sr * 22  # ~3.88 MB raw stereo int16 PCM
            pcm_bytes = bytes(n_samples * 4)
            with wave.open(str(big_wav), "wb") as wf:
                wf.setnchannels(2)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(pcm_bytes)
            self.assertGreater(big_wav.stat().st_size, MAX_MULTIMODAL_SNIPPET_BYTES)

            with mock.patch("tape_deck.style_reverse.shutil.which", return_value=None):
                b64_data, fmt = _prepare_multimodal_audio_snippet(big_wav)
            raw_snippet = base64.b64decode(b64_data)
            self.assertEqual(fmt, "wav")
            self.assertLessEqual(len(raw_snippet), MAX_MULTIMODAL_SNIPPET_BYTES)
            with wave.open(io.BytesIO(raw_snippet), "rb") as check_wf:
                self.assertGreater(check_wf.getnframes(), 0)

            # Unsupported non-mp3/wav format without ffmpeg raises clear error
            fake_flac = Path(tmpdir) / "track.flac"
            fake_flac.write_bytes(b"fLaC" + b"\x00" * 256)
            with mock.patch("tape_deck.style_reverse.shutil.which", return_value=None):
                with self.assertRaises(RuntimeError) as ctx:
                    _prepare_multimodal_audio_snippet(fake_flac)
                self.assertIn("ffmpeg", str(ctx.exception).lower())

    def test_70bpm_eighth_subdivisions_no_doubling_and_ambient_pad_detection(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ace-sr-bpm-amb-") as tmpdir:
            slow_wav = _make_70bpm_with_eighth_subdivisions(Path(tmpdir) / "slow_70.wav")
            res_slow = analyze_reference_audio(slow_wav)
            self._assert_base_schema(res_slow)
            self.assertGreaterEqual(res_slow["bpm"], 66, f"Expected ~70 BPM, got {res_slow['bpm']}")
            self.assertLessEqual(res_slow["bpm"], 74, f"Expected ~70 BPM (not 140), got {res_slow['bpm']}")

            amb_wav = _make_smooth_drumless_ambient_pad(Path(tmpdir) / "ambient_pad.wav")
            res_amb = analyze_reference_audio(amb_wav)
            self._assert_base_schema(res_amb)
            self.assertEqual(res_amb["descriptors"]["rhythm"], "ambient")
            self.assertLess(res_amb["metrics"]["onset_density_hz"], 1.2)

    def test_instrumental_excludes_vocal_and_cinematic_swell_ranks_orchestral(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ace-sr-orch-") as tmpdir:
            groove_wav = _make_c_major_120bpm_groove(Path(tmpdir) / "groove_inst.wav")
            res_groove = analyze_reference_audio(groove_wav)
            self.assertEqual(res_groove["recommended_mode"], "instrumental")
            for tp in res_groove["top_presets"]:
                preset = PRESET_BY_ID[tp["preset_id"]]
                self.assertNotEqual(str(preset.get("creation_mode") or "").lower(), "vocal")
                self.assertFalse(bool((preset.get("expected_profile") or {}).get("vocal")))

            orch_wav = _make_warm_cinematic_swell_orchestral(Path(tmpdir) / "cinematic_swell.wav")
            res_orch = analyze_reference_audio(orch_wav)
            self._assert_base_schema(res_orch)
            self.assertEqual(res_orch["recommended_mode"], "instrumental")
            self.assertEqual(res_orch["descriptors"]["dynamics"], "cinematic-swell")
            self.assertEqual(res_orch["descriptors"]["brightness"], "warm")
            self.assertIn("natural uncompressed concert dynamic range", res_orch["suggested_blocks"])

            top_cats = [PRESET_BY_ID[tp["preset_id"]].get("category") for tp in res_orch["top_presets"]]
            self.assertIn(
                "orchestral-cinema",
                top_cats,
                f"Expected an orchestral-cinema preset in Top-3, got {res_orch['top_presets']}",
            )
            for tp in res_orch["top_presets"]:
                preset = PRESET_BY_ID[tp["preset_id"]]
                self.assertNotEqual(str(preset.get("creation_mode") or "").lower(), "vocal")
                self.assertFalse(bool((preset.get("expected_profile") or {}).get("vocal")))

    def test_fast_152bpm_dry_vrc6_chiptune_no_subharmonic_fold(self) -> None:
        """Fast 152 BPM syncopated dry VRC6/8-bit chiptune must stay ~152 BPM and rank game-retro chip #1."""
        with tempfile.TemporaryDirectory(prefix="ace-sr-vrc6-") as tmpdir:
            wav_path = Path(tmpdir) / "vrc6_152_amin.wav"
            sr = 22050
            bpm = 152.0
            step_sec = 60.0 / bpm / 4.0
            total_steps = 128  # 8 bars (~12.6s)
            n = int(round(total_steps * step_sec * sr))
            buf = array.array("h", [0] * (n * 2))
            chords = [
                (220.0, 261.63, 329.63),  # Am
                (174.61, 220.0, 261.63),  # F
                (146.83, 174.61, 220.0),  # Dm
                (220.0, 261.63, 329.63),  # Am
            ]
            lead_pattern = [440.0, 0.0, 523.25, 0.0, 440.0, 659.25, 880.0, 0.0, 659.25, 0.0, 523.25, 440.0, 440.0, 0.0, 523.25, 0.0]
            lfsr = 0x4000
            noise_val = 1.0
            ph_lead = ph_arp = ph_saw = ph_kick = 0.0
            for i in range(n):
                t = i / float(sr)
                sf = t / step_sec
                si = min(total_steps - 1, int(sf))
                frac = sf - si
                bar = si // 16
                in_bar = si % 16
                chord = chords[bar % len(chords)]

                lf = lead_pattern[in_bar]
                if lf > 0.0:
                    ph_lead += lf / sr
                    s_lead = (1.0 if (ph_lead % 1.0) < 0.25 else -1.0) * 0.24 * max(0.3, 1.0 - 0.6 * frac)
                else:
                    s_lead = 0.0

                arp_f = chord[in_bar % 3] * (2.0 if (in_bar % 4 == 3) else 1.0)
                ph_arp += arp_f / sr
                s_arp = (1.0 if (ph_arp % 1.0) < 0.125 else -1.0) * 0.14 * max(0.0, 1.0 - 1.3 * frac)

                saw_f = chord[0] * (0.5 if (in_bar % 4 != 2) else 1.0)
                ph_saw += saw_f / sr
                s_saw = (2.0 * ((int((ph_saw % 1.0) * 14.0)) / 13.0) - 1.0) * 0.24

                s_kick = 0.0
                if in_bar in (0, 6, 8, 10) and frac < 0.65:
                    ph_kick += (150.0 * (0.3 ** (frac / 0.65)) + 42.0) / sr
                    s_kick = math.sin(2.0 * math.pi * ph_kick) * 0.28 * (1.0 - frac / 0.65)
                elif in_bar in (0, 6, 8, 10):
                    ph_kick = 0.0

                if (i & 1) == 0:
                    bit = (lfsr ^ (lfsr >> 1)) & 1
                    lfsr = (lfsr >> 1) | (bit << 14)
                    noise_val = 1.0 if (lfsr & 1) else -1.0
                s_noise = 0.0
                if in_bar in (4, 12) and frac < 0.7:
                    s_noise = noise_val * 0.22 * (1.0 - frac / 0.7)
                elif (in_bar % 2 == 1) and frac < 0.28:
                    s_noise = noise_val * 0.08 * (1.0 - frac / 0.28)

                left = max(-0.92, min(0.92, (s_lead + s_arp * 0.85 + s_saw + s_kick + s_noise) * 0.85))
                right = max(-0.92, min(0.92, (s_lead + s_arp * 1.15 + s_saw + s_kick + s_noise) * 0.85))
                buf[i * 2] = int(left * 32767)
                buf[i * 2 + 1] = int(right * 32767)

            with wave.open(str(wav_path), "wb") as wf:
                wf.setnchannels(2)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(buf.tobytes())

            res = analyze_reference_audio(wav_path)
            self._assert_base_schema(res)
            self.assertGreaterEqual(res["bpm"], 148, f"Expected ~152 BPM (no 2/3 or 1/2 fold), got {res['bpm']}")
            self.assertLessEqual(res["bpm"], 156, f"Expected ~152 BPM, got {res['bpm']}")
            self.assertEqual(res["key_label"], "A minor")
            self.assertEqual(res["descriptors"]["brightness"], "bright")
            self.assertEqual(res["descriptors"]["rhythm"], "driving")
            self.assertEqual(res["descriptors"]["space"], "dry")
            self.assertEqual(res["top_presets"][0]["category"], "game-retro")
            self.assertIn("nes-2a03-chip", res["suggested_blocks"])
            self.assertIn("authentic dry console chip acoustics", res["suggested_blocks"])
            self.assertIn("authentic dry console chip acoustics", res["prompt_en"])

    def test_quiet_pure_mono_8bit_ballad_maps_to_gentle_chip_and_explicit_drumless(self) -> None:
        """Quiet pure-mono 8-bit campfire ballad (low onset, high flatness) must map to gentle 8-bit chip + explicit drumless."""
        with tempfile.TemporaryDirectory(prefix="ace-sr-quiet-chip-") as tmpdir:
            wav_path = Path(tmpdir) / "quiet_chip_90_fsharp_minor.wav"
            sr = 22050
            dur = 12.0
            n = int(sr * dur)
            buf = array.array("h", [0] * (n * 2))
            # Slow 90 BPM gentle pure-mono pulse-wave arpeggio in F# minor (F#4=369.99, A4=440, C#5=554.37)
            notes = [369.99, 440.0, 554.37, 440.0, 329.63, 369.99, 440.0, 369.99]
            ph_lead = ph_bass = 0.0
            step_sec = 60.0 / 90.0 * 2.0  # slow half-note phrasing -> low onset density (<1.2 Hz)
            lfsr = 0x4000
            nv = 1.0
            for i in range(n):
                t = i / float(sr)
                idx = int(t / step_sec) % len(notes)
                f = notes[idx]
                ph_lead += f / sr
                ph_bass += (f * 0.25) / sr
                # 12.5% narrow duty pulse + subtle chip shimmer gives authentic bright mono chip harmonics
                s_lead = (1.0 if (ph_lead % 1.0) < 0.125 else -1.0) * 0.22
                s_bass = (2.0 * abs(2.0 * ((ph_bass % 1.0) - 0.5)) - 1.0) * 0.24
                if (i & 1) == 0:
                    bit = (lfsr ^ (lfsr >> 1)) & 1
                    lfsr = (lfsr >> 1) | (bit << 14)
                    nv = 1.0 if (lfsr & 1) else -1.0
                # Soft chip breath texture (mono)
                s = max(-0.9, min(0.9, s_lead + s_bass + nv * 0.045))
                iv = int(s * 32767)
                buf[i * 2] = iv
                buf[i * 2 + 1] = iv  # pure mono (width == 0.0)

            with wave.open(str(wav_path), "wb") as wf:
                wf.setnchannels(2)
                wf.setsampwidth(2)
                wf.setframerate(sr)
                wf.writeframes(buf.tobytes())

            res = analyze_reference_audio(wav_path)
            self._assert_base_schema(res)
            self.assertEqual(res["descriptors"]["rhythm"], "ambient")
            self.assertEqual(res["top_presets"][0]["preset_id"], "02-8bit-twilight-town")
            self.assertIn("nes-2a03-chip", res["suggested_blocks"])
            self.assertIn("drumless", res["prompt_en"].lower())

    def test_dry_pocket_funk_does_not_false_trigger_chiptune(self) -> None:
        """Tight-pocket funk (width ~0.08, heavy sub/slap low-end >= 0.65) must not match dry 8-bit chiptune."""
        from tape_deck.style_reverse import _is_dry_chip_signature

        funk_mir = {
            "metrics": {
                "stereo_width": 0.076,
                "low_band_ratio": 0.70,
                "mid_band_ratio": 0.26,
                "high_band_ratio": 0.04,
                "spectral_flatness": 0.61,
                "spectral_centroid_hz": 2573.0,
                "onset_density_hz": 5.33,
                "dynamic_swell_db": -1.7,
                "crest_factor_db": 18.65,
            },
            "descriptors": {"rhythm": "driving", "brightness": "bright", "space": "dry", "dynamics": "expressive"},
        }
        self.assertFalse(_is_dry_chip_signature(funk_mir))

    def test_glossy_mid_forward_citypop_ranks_citypop_above_synthwave(self) -> None:
        """Glossy mid-forward stereo CityPop (even if relative minor detected) must rank CityPop #1, not Synthwave."""
        from tape_deck.style_reverse import _match_top_presets

        citypop_mir = {
            "recommended_mode": "instrumental",
            "duration_seconds": 90.0,
            "bpm": 114,
            "bpm_confidence": 0.78,
            "key_scale": "minor",
            "key_confidence": 0.76,
            "suggested_mode": "aeolian",
            "metrics": {
                "spectral_centroid_hz": 2322.0,
                "spectral_flatness": 0.51,
                "low_band_ratio": 0.466,
                "mid_band_ratio": 0.501,
                "high_band_ratio": 0.033,
                "onset_density_hz": 3.62,
                "stereo_width": 0.260,
                "rms_dbfs": -19.1,
                "crest_factor_db": 17.6,
                "dynamic_swell_db": 0.33,
            },
            "descriptors": {"rhythm": "driving", "brightness": "bright", "space": "studio", "dynamics": "expressive"},
        }
        top3 = _match_top_presets(citypop_mir)
        self.assertEqual(top3[0]["preset_id"], "44-citypop-tokyo-sunset", f"Expected CityPop #1, got {top3}")
        self.assertNotIn("synthwave", top3[0]["preset_id"])

    def test_full_instrument_diversity_and_multi_section_arc_for_citypop(self) -> None:
        """Upgraded Layer 1 MIR must preserve multi-instrument lineup (no [:1] drop) and emit multi-section lyrics."""
        from tape_deck.style_reverse import (
            _build_suggested_sections,
            _extract_preset_instruments,
            _synthesize_mir_prompts,
        )

        citypop_preset = PRESET_BY_ID["44-citypop-tokyo-sunset"]
        by_role, instruments = _extract_preset_instruments(citypop_preset, "driving")
        self.assertGreaterEqual(len(by_role.get("lead") or []), 3)
        self.assertGreaterEqual(len(instruments), 6, f"Expected full multi-instrument lineup, got {instruments}")
        joined = " ".join(instruments).lower()
        for expected_kw in ("dx7", "brass", "saxophone", "guitar", "strings", "slap", "handclaps"):
            self.assertIn(expected_kw, joined, f"Missing '{expected_kw}' in preserved instruments: {instruments}")

        mir = {
            "recommended_mode": "instrumental",
            "duration_seconds": 95.0,
            "bpm": 112,
            "key_label": "F major",
            "suggested_mode": "ionian",
            "metrics": {"stereo_width": 0.28, "low_band_ratio": 0.45, "mid_band_ratio": 0.50, "high_band_ratio": 0.05},
            "descriptors": {"rhythm": "driving", "brightness": "bright", "space": "studio", "dynamics": "expressive"},
        }
        top_presets = [{"preset_id": "44-citypop-tokyo-sunset", "category": "pop-electronic", "similarity": 97}]
        prompt_en, prompt_zh, detected = _synthesize_mir_prompts(mir, top_presets)
        self.assertGreaterEqual(len(detected), 6)
        self.assertIn("brass", prompt_en.lower())
        self.assertIn("saxophone", prompt_en.lower())
        self.assertIn("strings", prompt_en.lower())
        self.assertIn("handclaps", prompt_en.lower())
        self.assertGreater(len(prompt_zh), 24)

        sections, lyrics = _build_suggested_sections(mir, top_presets)
        self.assertGreaterEqual(len(sections), 6)
        self.assertIn("[Bridge", lyrics)
        self.assertIn("saxophone", lyrics.lower())

        # SFX must NOT emit musical sections or ABC recommendation
        with tempfile.TemporaryDirectory(prefix="ace-sr-sfx-sec-") as tmpdir:
            sfx_wav = _make_sfx_impact_3s(Path(tmpdir) / "boom.wav")
            sfx_res = analyze_reference_audio(sfx_wav)
            self.assertEqual(sfx_res["suggested_sections"], [])
            self.assertEqual(sfx_res["suggested_lyrics"], "")
            self.assertFalse(sfx_res["recommended_abc"])

    def test_layer2_multimodal_structured_instruments_and_sections(self) -> None:
        """Layer 2 multimodal structured instruments & sections must fuse cleanly into Style Reverse output."""
        _MockMultimodalHandler.recorded_requests = []
        _MockMultimodalHandler.mode = "rich_json"
        server = http.server.HTTPServer(("127.0.0.1", 0), _MockMultimodalHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            with tempfile.TemporaryDirectory(prefix="ace-sr-mm-rich-") as tmpdir:
                wav_path = _make_c_major_120bpm_groove(Path(tmpdir) / "mm_rich.wav")
                res = analyze_reference_audio(
                    wav_path,
                    multimodal_config={
                        "enabled": True,
                        "provider": "openai-compatible",
                        "api_base": f"http://127.0.0.1:{port}/v1",
                        "api_key": "test-secret-key",
                        "model": "gpt-4o-audio-preview",
                        "timeout": 10.0,
                    },
                )
                self._assert_base_schema(res)
                self.assertEqual(res["analyzer"], "multimodal+mir")
                self.assertGreaterEqual(len(res["detected_instruments"]), 5)
                self.assertTrue(any("saxophone" in i.lower() for i in res["detected_instruments"]))
                self.assertEqual(len(res["suggested_sections"]), 6)
                self.assertIn("[Bridge - drums drop to hi-hat", res["suggested_lyrics"])
                self.assertFalse(res["recommended_abc"])
                roles_by_name = {r["name"].lower(): r["role"] for r in res["detected_instrument_roles"]}
                self.assertEqual(len(roles_by_name), len(res["detected_instruments"]))
                self.assertTrue(any("slap electric bass" in k and v == "bass" for k, v in roles_by_name.items()))
                self.assertTrue(any("studio strings" in k and v == "harmony" for k, v in roles_by_name.items()))
                self.assertTrue(any("saxophone" in k and v == "lead" for k, v in roles_by_name.items()))
        finally:
            server.shutdown()
            server.server_close()
            _MockMultimodalHandler.mode = "json"

    def test_segmented_energy_mir_flat_vs_breakdown_and_generic_sections(self) -> None:
        """Segmented MIR distinguishes steady flat tracks from dramatic breakdown tracks and modulates sections."""
        from tape_deck.style_reverse import _build_suggested_sections

        sr = 22050
        dur = 16.0
        n = int(sr * dur)
        two_pi = 2.0 * math.pi

        # 1. Flat steady 120 BPM groove
        with tempfile.TemporaryDirectory(prefix="ace-sr-seg-") as tmpdir:
            flat_wav = _make_c_major_120bpm_groove(Path(tmpdir) / "flat_16s.wav", duration=dur, sr=sr)
            res_flat = analyze_reference_audio(flat_wav)
            self._assert_base_schema(res_flat)
            sp_flat = res_flat["segment_profile"]
            self.assertFalse(sp_flat["has_breakdown"])
            self.assertEqual(sp_flat["arc_shape"], "steady")
            self.assertLess(sp_flat["dynamic_contrast_db"], 3.5)

            # 2. Dramatic Verse-Chorus-Breakdown-Chorus audio (loud 0..8s, quiet breakdown 8..11.5s, loud finale 11.5..16s)
            left = [0.0] * n
            right = [0.0] * n
            beat_period = 0.5
            for i in range(n):
                t = i / sr
                phase = t % beat_period
                attack = min(1.0, phase / 0.006)
                if 8.0 <= t < 11.5:
                    gain = 0.14  # -15 dB stripped-back breakdown
                    env = 0.75  # smooth quiet pad
                else:
                    gain = 0.85
                    env = attack * math.exp(-phase * 7.0)
                chord = (
                    0.42 * math.sin(two_pi * 261.63 * t)
                    + 0.32 * math.sin(two_pi * 329.63 * t)
                    + 0.26 * math.sin(two_pi * 392.00 * t)
                )
                left[i] = gain * env * chord
                right[i] = gain * env * chord
            bd_wav = Path(tmpdir) / "breakdown_16s.wav"
            _write_stereo_wav(bd_wav, sr, left, right)

            res_bd = analyze_reference_audio(bd_wav)
            self._assert_base_schema(res_bd)
            sp_bd = res_bd["segment_profile"]
            self.assertTrue(sp_bd["has_breakdown"], f"Expected breakdown detection, got {sp_bd} / {res_bd['energy_curve']}")
            self.assertGreaterEqual(sp_bd["breakdown_position"], 0.40)
            self.assertLessEqual(sp_bd["breakdown_position"], 0.80)
            self.assertGreaterEqual(sp_bd["dynamic_contrast_db"], 8.0)
            self.assertEqual(sp_bd["arc_shape"], "verse-chorus-bridge")
            self.assertLess(min(res_bd["energy_curve"]), 0.35)

            # Fallback without confident BPM (bpm=None) still returns 12..16 points
            fb = _analyze_temporal_segments(left, right, sr, None, dur)
            self.assertGreaterEqual(len(fb["energy_curve"]), 12)
            self.assertLessEqual(len(fb["energy_curve"]), 16)
            self.assertTrue(fb["segment_profile"]["has_breakdown"])

            # Generic/unknown preset sections adapt to arc_shape & breakdown
            for shape in ("steady", "gradual-build", "verse-chorus-bridge", "explosive"):
                mir_gen = {
                    "recommended_mode": "instrumental",
                    "descriptors": {"rhythm": "driving", "brightness": "balanced", "space": "studio", "dynamics": "expressive"},
                    "segment_profile": {
                        "has_breakdown": shape == "verse-chorus-bridge",
                        "breakdown_position": 0.62 if shape == "verse-chorus-bridge" else 0.0,
                        "dynamic_contrast_db": 12.0 if shape != "steady" else 1.5,
                        "arc_shape": shape,
                    },
                }
                secs, lyr = _build_suggested_sections(mir_gen, [])
                self.assertGreaterEqual(len(secs), 5)
                if shape == "verse-chorus-bridge":
                    self.assertIn("[Bridge - drums drop back", lyr)
                elif shape == "gradual-build":
                    self.assertIn("Rising Build", lyr)
                elif shape == "explosive":
                    self.assertIn("Explosive Peak", lyr)

    def test_build_reverse_variation_recipe_three_modes_and_lint(self) -> None:
        """All 3 variation modes (faithful, fresh-twist, mashup) & SFX obey contract and pass prompt lint >= 85."""
        with tempfile.TemporaryDirectory(prefix="ace-sr-var-") as tmpdir:
            wav_path = _make_c_major_120bpm_groove(Path(tmpdir) / "var_120.wav")
            rev = analyze_reference_audio(wav_path)

            required_keys = {
                "variation_mode",
                "prompt_en",
                "prompt_zh",
                "detected_instruments",
                "detected_instrument_roles",
                "suggested_sections",
                "suggested_lyrics",
                "recommended_duration",
                "recommended_abc",
                "take_strategy",
                "loop_penalty",
                "bridge_solo",
                "target_ensemble_id",
                "suggested_blocks",
            }

            # 1. Default is faithful; unknown mode falls back to faithful
            v_default = build_reverse_variation_recipe(rev)
            self.assertEqual(set(v_default.keys()), required_keys)
            self.assertEqual(v_default["variation_mode"], "faithful")
            self.assertEqual(v_default["take_strategy"], "twin-seeds")
            self.assertAlmostEqual(v_default["loop_penalty"], 1.28)
            self.assertFalse(v_default["recommended_abc"])
            self.assertIsNone(v_default["bridge_solo"])
            self.assertIsNone(v_default["target_ensemble_id"])

            v_fallback = build_reverse_variation_recipe(rev, variation_mode="invalid-mode")
            self.assertEqual(v_fallback["variation_mode"], "faithful")

            # 2. Fresh Twist: injects contrasting bridge solo + safe-vs-creative + optional macro
            v_twist = build_reverse_variation_recipe(
                rev,
                variation_mode="fresh-twist",
                macro_id="night-lofi",
            )
            self.assertEqual(set(v_twist.keys()), required_keys)
            self.assertEqual(v_twist["variation_mode"], "fresh-twist")
            self.assertEqual(v_twist["take_strategy"], "safe-vs-creative")
            self.assertAlmostEqual(v_twist["loop_penalty"], 1.32)
            self.assertFalse(v_twist["recommended_abc"])
            self.assertTrue(v_twist["bridge_solo"])
            self.assertIn(v_twist["bridge_solo"].lower(), v_twist["suggested_lyrics"].lower())
            self.assertIn("warm analog tape saturation", v_twist["suggested_blocks"])

            # Custom user bridge_solo override
            v_twist_custom = build_reverse_variation_recipe(
                rev,
                variation_mode="fresh-twist",
                bridge_solo="expressive solo concert cello",
            )
            self.assertEqual(v_twist_custom["bridge_solo"], "expressive solo concert cello")
            self.assertIn("expressive solo concert cello", v_twist_custom["suggested_lyrics"])

            # 3. Mashup: swaps instrumentation to target_ensemble_id with zero mixing conflict
            v_chip = build_reverse_variation_recipe(
                rev,
                variation_mode="mashup",
                target_ensemble_id="nes-2a03-chip",
            )
            self.assertEqual(set(v_chip.keys()), required_keys)
            self.assertEqual(v_chip["variation_mode"], "mashup")
            self.assertEqual(v_chip["target_ensemble_id"], "nes-2a03-chip")
            self.assertEqual(v_chip["take_strategy"], "safe-vs-creative")
            self.assertAlmostEqual(v_chip["loop_penalty"], 1.30)
            self.assertFalse(v_chip["recommended_abc"])
            self.assertIn("nes-2a03-chip", v_chip["suggested_blocks"])
            self.assertIn("authentic dry console chip acoustics", v_chip["suggested_blocks"])
            self.assertNotIn("cavernous cathedral hall reverb", v_chip["suggested_blocks"])
            self.assertTrue(any("square-wave" in i.lower() for i in v_chip["detected_instruments"]))
            self.assertIn("square-wave", v_chip["suggested_lyrics"].lower())

            v_orch = build_reverse_variation_recipe(
                rev,
                variation_mode="mashup",
                target_ensemble_id="symphony-orchestra",
            )
            self.assertEqual(v_orch["target_ensemble_id"], "symphony-orchestra")
            self.assertIn("symphony-orchestra", v_orch["suggested_blocks"])
            self.assertNotIn("authentic dry console chip acoustics", v_orch["suggested_blocks"])
            self.assertTrue(any("french horn" in i.lower() or "violin" in i.lower() for i in v_orch["detected_instruments"]))

            # Lint >= 85 across ALL 3 modes!
            for label, rec in (
                ("faithful", v_default),
                ("fresh-twist", v_twist),
                ("mashup-chip", v_chip),
                ("mashup-orch", v_orch),
            ):
                lint = lint_prompt_and_recipe(
                    rec["prompt_en"],
                    lyrics=rec["suggested_lyrics"],
                    duration=float(rec["recommended_duration"]),
                    creation_mode="instrumental",
                    bpm=rev["bpm"],
                    keyscale=rev["key_label"],
                )
                self.assertGreaterEqual(
                    lint["score"],
                    85.0,
                    f"Mode {label} prompt lint < 85: {lint}",
                )

            # 4. SFX preserves strict SFX discipline regardless of variation mode
            sfx_wav = _make_sfx_impact_3s(Path(tmpdir) / "sfx_var.wav")
            sfx_rev = analyze_reference_audio(sfx_wav)
            v_sfx = build_reverse_variation_recipe(sfx_rev, variation_mode="mashup", target_ensemble_id="nes-2a03-chip")
            self.assertFalse(v_sfx["recommended_abc"])
            self.assertEqual(v_sfx["suggested_sections"], [])
            self.assertEqual(v_sfx["suggested_lyrics"], "")
            self.assertEqual(v_sfx["take_strategy"], "twin-seeds")
            sfx_lint = lint_prompt_and_recipe(
                v_sfx["prompt_en"],
                duration=float(v_sfx["recommended_duration"]),
                creation_mode="sfx",
            )
            self.assertGreaterEqual(sfx_lint["score"], 85.0, f"SFX variation lint < 85: {sfx_lint}")

    def test_build_reverse_variation_instrument_filtering_and_blueprints(self) -> None:
        """Selected instrument filtering and blueprint switching adapt prompts, roles, duration, and pass lint."""
        citypop_rev = {
            "recommended_mode": "instrumental",
            "recommended_preset_id": "44-citypop-tokyo-sunset",
            "bpm": 112,
            "key_label": "F major",
            "key_scale": "major",
            "suggested_mode": "ionian",
            "recommended_duration": 95,
            "descriptors": {"rhythm": "driving", "brightness": "bright", "space": "studio", "dynamics": "expressive"},
            "segment_profile": {"has_breakdown": True, "breakdown_position": 0.65, "dynamic_contrast_db": 9.5, "arc_shape": "verse-chorus-bridge"},
            "detected_instruments": [
                "sparkling 1980s Yamaha DX7 FM electric piano",
                "punchy retro funk brass horn section",
                "bouncy syncopated slap electric bass",
                "crisp tight 1980s studio pop-funk drums",
            ],
            "detected_instrument_roles": [
                {"name": "sparkling 1980s Yamaha DX7 FM electric piano", "role": "lead"},
                {"name": "punchy retro funk brass horn section", "role": "lead"},
                {"name": "bouncy syncopated slap electric bass", "role": "bass"},
                {"name": "crisp tight 1980s studio pop-funk drums", "role": "rhythm"},
            ],
            "suggested_blocks": ["pop-rock-band", "ionian", "lush studio plate reverb"],
            "prompt_en": "Original CityPop prompt with brass and DX7.",
            "prompt_zh": "原始 CityPop 提示词。",
        }

        # Filter to only DX7 + slap bass (drop brass horns)
        v_filtered = build_reverse_variation_recipe(
            citypop_rev,
            variation_mode="faithful",
            selected_instruments=[
                "sparkling 1980s Yamaha DX7 FM electric piano",
                "bouncy syncopated slap electric bass",
            ],
        )
        self.assertEqual(len(v_filtered["detected_instruments"]), 2)
        self.assertEqual(
            {r["name"]: r["role"] for r in v_filtered["detected_instrument_roles"]},
            {
                "sparkling 1980s Yamaha DX7 FM electric piano": "lead",
                "bouncy syncopated slap electric bass": "bass",
            },
        )
        self.assertIn("dx7", v_filtered["prompt_en"].lower())
        self.assertNotIn("brass horn", v_filtered["prompt_en"].lower())

        # Empty selected_instruments falls back to full list
        v_empty_sel = build_reverse_variation_recipe(citypop_rev, selected_instruments=[])
        self.assertEqual(len(v_empty_sel["detected_instruments"]), 4)

        # Blueprint switching: short-clip, game-bgm-loop, modern-pop-full
        for bp_id, expected_min_secs, expected_max_dur in (
            ("short-clip", 4, 50),
            ("game-bgm-loop", 6, 105),
            ("modern-pop-full", 9, 180),
        ):
            v_bp = build_reverse_variation_recipe(
                citypop_rev,
                variation_mode="fresh-twist",
                blueprint_id=bp_id,
            )
            self.assertGreaterEqual(len(v_bp["suggested_sections"]), expected_min_secs)
            self.assertLessEqual(v_bp["recommended_duration"], expected_max_dur)
            # Instrumental recipe must never leak "lead vocal" into adapted cues
            self.assertNotIn("lead vocal", v_bp["suggested_lyrics"].lower())
            lint = lint_prompt_and_recipe(
                v_bp["prompt_en"],
                lyrics=v_bp["suggested_lyrics"],
                duration=float(v_bp["recommended_duration"]),
                creation_mode="instrumental",
                bpm=112,
                keyscale="F major",
            )
            self.assertGreaterEqual(lint["score"], 85.0, f"Blueprint {bp_id} lint < 85: {lint}")

        # Instrumental reverse preserves reference musical duration (30..180s) without clamping to fake stage bounds
        long_sparse_rev = {
            **citypop_rev,
            "recommended_duration": 150,
            "suggested_sections": [
                {"tag": "Intro", "cue": "DX7 shimmer", "lyrics": ""},
                {"tag": "Main Groove", "cue": "full CityPop funk groove", "lyrics": ""},
                {"tag": "Outro", "cue": "warm fade", "lyrics": ""},
            ],
        }
        v_long = build_reverse_variation_recipe(long_sparse_rev, variation_mode="faithful")
        self.assertEqual(v_long["recommended_duration"], 150)
        lint_long = lint_prompt_and_recipe(
            v_long["prompt_en"],
            lyrics=v_long["suggested_lyrics"],
            duration=float(v_long["recommended_duration"]),
            creation_mode="instrumental",
            bpm=112,
            keyscale="F major",
        )
        self.assertGreaterEqual(lint_long["score"], 85.0, lint_long)


class V63ZeroConfigCliAndTaggerTests(unittest.TestCase):
    def test_detect_local_ai_clis_priority_order(self) -> None:
        def _which_all(name: str) -> str | None:
            return {
                "agy": "/usr/local/bin/agy",
                "claude": "/usr/local/bin/claude",
                "codex": "/usr/local/bin/codex",
            }.get(name)

        with mock.patch("tape_deck.style_reverse.shutil.which", side_effect=_which_all):
            info = detect_local_ai_clis()
        self.assertEqual(info["checked"], ["agy", "claude", "codex"])
        self.assertEqual(info["preferred"], "agy")
        self.assertEqual([c["id"] for c in info["available"]], ["agy", "claude", "codex"])
        self.assertTrue(info["available"][0]["native_audio"])
        self.assertFalse(info["available"][1]["native_audio"])
        self.assertFalse(info["available"][2]["native_audio"])

        def _which_no_agy(name: str) -> str | None:
            return {"claude": "/opt/bin/claude", "codex": "/opt/bin/codex"}.get(name)

        with tempfile.TemporaryDirectory(prefix="ace-empty-home-") as empty_home:
            with (
                mock.patch("tape_deck.style_reverse.shutil.which", side_effect=_which_no_agy),
                mock.patch("tape_deck.style_reverse.Path.home", return_value=Path(empty_home)),
            ):
                info2 = detect_local_ai_clis()
            self.assertEqual(info2["preferred"], "claude")
            self.assertEqual([c["id"] for c in info2["available"]], ["claude", "codex"])

            with (
                mock.patch("tape_deck.style_reverse.shutil.which", return_value=None),
                mock.patch("tape_deck.style_reverse.Path.home", return_value=Path(empty_home)),
            ):
                info3 = detect_local_ai_clis()
            self.assertIsNone(info3["preferred"])
            self.assertEqual(info3["available"], [])

    def test_agy_cli_json_envelope_and_native_audio_prompt(self) -> None:
        captured_cmds: list[list[str]] = []

        inner_payload = {
            "prompt_en": "Crisp 120 BPM C major funk-pop instrumental with sparkling Rhodes, slap bass, brass stabs, and tight live drums.",
            "prompt_zh": "120 BPM C 大调放克流行纯音乐，温暖 Rhodes 电钢、Slap 贝斯、铜管重音与紧致实鼓。",
            "caption": "Bright C-major funk-pop groove heard directly by agy.",
            "instruments": [
                "sparkling Rhodes electric piano",
                "punchy brass horn stabs",
                "bouncy slap electric bass",
                "tight live studio drum kit",
            ],
            "sections": [
                {"tag": "Intro", "cue": "Rhodes pickup and crisp hi-hat count-in"},
                {"tag": "Verse 1", "cue": "tight slap bass pocket with muted rhythm chords"},
                {"tag": "Chorus 1", "cue": "full brass stabs and energetic funk groove"},
                {"tag": "Bridge", "cue": "stripped-back Rhodes solo over half-time drums"},
                {"tag": "Outro", "cue": "crisp brass hit turnaround"},
            ],
        }
        agy_envelope = {
            "status": "SUCCESS",
            "response": "```json\n" + json.dumps(inner_payload) + "\n```",
        }

        def _fake_run(cmd: list[str], **_kwargs: Any) -> mock.Mock:
            captured_cmds.append(list(cmd))
            return mock.Mock(returncode=0, stdout=json.dumps(agy_envelope), stderr="")

        with tempfile.TemporaryDirectory(prefix="ace-cli-agy-") as tmpdir:
            wav_path = _make_c_major_120bpm_groove(Path(tmpdir) / "agy_ref.wav")
            fake_clis = {
                "available": [
                    {
                        "id": "agy",
                        "binary": "/fake/bin/agy",
                        "native_audio": True,
                        "label": "Antigravity CLI (agy)",
                    }
                ],
                "preferred": "agy",
                "checked": ["agy", "claude", "codex"],
            }
            with (
                mock.patch("tape_deck.style_reverse.detect_local_ai_clis", return_value=fake_clis),
                mock.patch("tape_deck.style_reverse.subprocess.run", side_effect=_fake_run),
            ):
                res = analyze_reference_audio(
                    wav_path,
                    cli_config={"enabled": True, "cli_id": "auto", "timeout": 40.0},
                )

        self.assertEqual(res["analyzer"], "cli:agy+mir")
        self.assertEqual(res["cli_used"], "agy")
        self.assertIsNone(res["multimodal_error"])
        self.assertIn("Rhodes", res["prompt_en"])
        self.assertIn("Rhodes", res["prompt_zh"])
        self.assertEqual(len(res["detected_instruments"]), 4)
        self.assertEqual(len(res["suggested_sections"]), 5)
        self.assertIn("[Bridge - stripped-back Rhodes solo", res["suggested_lyrics"])

        # Verify agy CLI invocation syntax: flags BEFORE `-p <prompt>` and native audio `read_file` instruction
        agy_calls = [c for c in captured_cmds if c and c[0] == "/fake/bin/agy"]
        self.assertEqual(len(agy_calls), 1)
        cmd = agy_calls[0]
        p_idx = cmd.index("-p")
        self.assertEqual(p_idx, len(cmd) - 2, f"-p must be immediately followed by prompt at end: {cmd}")
        for required_flag in (
            "--output-format",
            "--disable-slash-commands",
            "--effort",
            "--print-timeout",
            "--dangerously-skip-permissions",
            "--add-dir",
        ):
            self.assertIn(required_flag, cmd[:p_idx])
        prompt_arg = cmd[p_idx + 1]
        self.assertIn("read_file", prompt_arg)
        self.assertIn("AudioOptions", prompt_arg)
        self.assertIn("35000", prompt_arg)
        self.assertIn(str(wav_path.resolve()), prompt_arg)

    def test_claude_codex_and_timeout_error_fallback_to_tier3(self) -> None:
        import os
        import subprocess

        with tempfile.TemporaryDirectory(prefix="ace-cli-multi-") as tmpdir:
            wav_path = _make_c_major_120bpm_groove(Path(tmpdir) / "multi_ref.wav")
            fake_clis = {
                "available": [
                    {"id": "claude", "binary": "/fake/claude", "native_audio": False, "label": "Claude Code CLI (claude)"},
                    {"id": "codex", "binary": "/fake/codex", "native_audio": False, "label": "OpenAI Codex CLI (codex)"},
                ],
                "preferred": "claude",
                "checked": ["agy", "claude", "codex"],
            }

            # 1. Claude CLI JSON stdout (`result` key)
            claude_out = json.dumps({
                "result": json.dumps({
                    "prompt_en": "120 BPM C major bright indie pop synthesized via claude CLI, instrumental.",
                    "prompt_zh": "120 BPM C 大调明亮独立流行纯音乐（Claude CLI）。",
                    "caption": "Bright indie pop arrangement",
                    "instruments": ["bright indie electric guitar", "punchy bass guitar", "crisp indie drums"],
                    "sections": [{"tag": "Intro", "cue": "clean guitar riff"}, {"tag": "Chorus 1", "cue": "full band"}],
                })
            })
            claude_cmds: list[list[str]] = []

            def _run_claude(cmd: list[str], **_kw: Any) -> mock.Mock:
                claude_cmds.append(list(cmd))
                return mock.Mock(returncode=0, stdout=claude_out, stderr="")

            with (
                mock.patch("tape_deck.style_reverse.detect_local_ai_clis", return_value=fake_clis),
                mock.patch("tape_deck.style_reverse.subprocess.run", side_effect=_run_claude),
            ):
                res_cl = analyze_reference_audio(wav_path, cli_config={"enabled": True, "cli_id": "claude"})
            self.assertEqual(res_cl["analyzer"], "cli:claude+mir")
            self.assertEqual(res_cl["cli_used"], "claude")
            self.assertIsNone(res_cl["multimodal_error"])
            self.assertIn("claude CLI", res_cl["prompt_en"])
            cl_call = [c for c in claude_cmds if c and c[0] == "/fake/claude"][0]
            self.assertEqual(cl_call[1], "-p")
            self.assertIn("--output-format", cl_call)

            # 2. Codex CLI (`codex exec <prompt>`) with log preamble around JSON
            codex_stdout = (
                "codex exec starting...\n"
                + json.dumps({
                    "prompt_en": "120 BPM C major crisp synth-rock crafted via codex CLI, instrumental.",
                    "prompt_zh": "120 BPM C 大调清脆合成摇滚（Codex CLI）。",
                    "caption": "Crisp synth-rock groove",
                    "instruments": ["analog synth lead", "driving electric bass", "tight rock drums"],
                })
            )
            codex_cmds: list[list[str]] = []

            def _run_codex(cmd: list[str], **_kw: Any) -> mock.Mock:
                codex_cmds.append(list(cmd))
                return mock.Mock(returncode=0, stdout=codex_stdout, stderr="")

            with (
                mock.patch("tape_deck.style_reverse.detect_local_ai_clis", return_value=fake_clis),
                mock.patch("tape_deck.style_reverse.subprocess.run", side_effect=_run_codex),
            ):
                res_cx = analyze_reference_audio(wav_path, cli_config={"enabled": True, "cli_id": "codex"})
            self.assertEqual(res_cx["analyzer"], "cli:codex+mir")
            self.assertEqual(res_cx["cli_used"], "codex")
            self.assertIn("codex CLI", res_cx["prompt_en"])
            cx_call = [c for c in codex_cmds if c and c[0] == "/fake/codex"][0]
            self.assertEqual(cx_call[:2], ["/fake/codex", "exec"])

            # 3. Timeout falls back cleanly to Tier 3 without raising
            def _run_timeout(cmd: list[str], **_kw: Any) -> mock.Mock:
                if cmd and cmd[0] == "/fake/claude":
                    raise subprocess.TimeoutExpired(cmd, 55)
                return mock.Mock(returncode=1, stdout="", stderr="")

            with (
                mock.patch("tape_deck.style_reverse.detect_local_ai_clis", return_value=fake_clis),
                mock.patch("tape_deck.style_reverse.subprocess.run", side_effect=_run_timeout),
            ):
                res_to = analyze_reference_audio(wav_path, cli_config={"enabled": True, "cli_id": "auto"})
            self.assertEqual(res_to["analyzer"], "local-mir")
            self.assertIsNone(res_to["cli_used"])
            self.assertIsNotNone(res_to["multimodal_error"])
            self.assertIn("Local CLI (claude) fallback", res_to["multimodal_error"])

            # 4. TAPE_DECK_DISABLE_CLI_REVERSE=1 disables CLI execution
            with (
                mock.patch.dict(os.environ, {"TAPE_DECK_DISABLE_CLI_REVERSE": "1"}),
                mock.patch("tape_deck.style_reverse.detect_local_ai_clis", return_value=fake_clis),
                mock.patch("tape_deck.style_reverse._call_local_ai_cli") as cli_mock,
            ):
                res_dis = analyze_reference_audio(wav_path, cli_config={"enabled": True, "cli_id": "auto"})
            cli_mock.assert_not_called()
            self.assertEqual(res_dis["analyzer"], "local-mir")
            self.assertIsNone(res_dis["cli_used"])

    def test_audio_tagger_builtin_acoustic_and_mocked_onnx_inference(self) -> None:
        import sys
        import types

        # 1. Built-in zero-dependency acoustic profiles
        chip_tags = classify_acoustic_instruments({
            "recommended_mode": "instrumental",
            "duration_seconds": 30.0,
            "metrics": {
                "low_band_ratio": 0.30,
                "mid_band_ratio": 0.58,
                "high_band_ratio": 0.12,
                "spectral_centroid_hz": 2850.0,
                "spectral_flatness": 0.55,
                "onset_density_hz": 4.8,
                "stereo_width": 0.01,
                "crest_factor_db": 10.0,
                "dynamic_swell_db": 0.3,
            },
            "descriptors": {"brightness": "bright", "rhythm": "driving", "space": "dry", "dynamics": "expressive"},
        })
        chip_names = " ".join(t["name"].lower() for t in chip_tags)
        self.assertIn("square-wave", chip_names)
        self.assertIn("triangle-wave", chip_names)

        funk_tags = classify_acoustic_instruments({
            "recommended_mode": "instrumental",
            "duration_seconds": 60.0,
            "metrics": {
                "low_band_ratio": 0.62,
                "mid_band_ratio": 0.32,
                "high_band_ratio": 0.06,
                "spectral_centroid_hz": 1950.0,
                "spectral_flatness": 0.28,
                "onset_density_hz": 5.0,
                "stereo_width": 0.12,
                "crest_factor_db": 18.2,
                "dynamic_swell_db": -0.5,
            },
            "descriptors": {"brightness": "balanced", "rhythm": "driving", "space": "dry", "dynamics": "expressive"},
        })
        funk_names = " ".join(t["name"].lower() for t in funk_tags)
        self.assertIn("slap", funk_names)
        self.assertIn("funk", funk_names)

        orch_tags = classify_acoustic_instruments({
            "recommended_mode": "instrumental",
            "duration_seconds": 90.0,
            "metrics": {
                "low_band_ratio": 0.55,
                "mid_band_ratio": 0.40,
                "high_band_ratio": 0.05,
                "spectral_centroid_hz": 980.0,
                "spectral_flatness": 0.08,
                "onset_density_hz": 1.1,
                "stereo_width": 0.52,
                "crest_factor_db": 14.0,
                "dynamic_swell_db": 6.5,
            },
            "descriptors": {"brightness": "warm", "rhythm": "ambient", "space": "wide", "dynamics": "cinematic-swell"},
        })
        orch_names = " ".join(t["name"].lower() for t in orch_tags)
        self.assertIn("orchestral string", orch_names)
        self.assertIn("brass", orch_names)
        self.assertIn("piano", orch_names)

        self.assertEqual(classify_acoustic_instruments({"recommended_mode": "sfx", "duration_seconds": 3.0}), [])

        # 2. Missing ONNX model reports builtin-acoustic
        with tempfile.TemporaryDirectory(prefix="ace-tagger-") as tmpdir:
            models_dir = Path(tmpdir) / "models"
            st0 = get_tagger_status(models_dir)
            self.assertFalse(st0["onnx_ready"])
            self.assertEqual(st0["provider"], "builtin-acoustic")
            self.assertEqual(st0["model_size_mb"], 20)

            # 3. Mocked ONNX model + mocked onnxruntime & numpy (pure CPU execution)
            onnx_file = models_dir / MODEL_SUBDIR / MODEL_FILENAME
            onnx_file.parent.mkdir(parents=True, exist_ok=True)
            onnx_file.write_bytes(b"ONNX" + b"\x00" * 1_050_000)

            wav_path = _make_c_major_120bpm_groove(Path(tmpdir) / "onnx_probe.wav")
            providers_seen: list[list[str]] = []

            class _FakeArr:
                def __init__(self, data: list[float], shape: tuple[int, ...] | None = None) -> None:
                    self._data = list(data)
                    self.shape = shape if shape is not None else (len(self._data),)
                    self.ndim = len(self.shape)
                    self.size = len(self._data)

                def reshape(self, *dims: int) -> "_FakeArr":
                    if len(dims) == 2 and dims[0] == 1:
                        return _FakeArr(self._data, (1, len(self._data)))
                    if len(dims) == 1 and dims[0] == -1:
                        return _FakeArr(self._data, (len(self._data),))
                    return _FakeArr(self._data, (1, self.shape[-1]))

                def mean(self, axis: int | None = None) -> "_FakeArr":
                    return _FakeArr(self._data, (len(self._data),))

                def min(self) -> float:
                    return min(self._data) if self._data else 0.0

                def max(self, axis: int | None = None) -> Any:
                    if axis is not None:
                        return _FakeArr(self._data, (len(self._data),))
                    return max(self._data) if self._data else 0.0

                def __mul__(self, scalar: float) -> "_FakeArr":
                    return _FakeArr([v * scalar for v in self._data], self.shape)

                def __rmul__(self, scalar: float) -> "_FakeArr":
                    return self.__mul__(scalar)

                def __add__(self, other: "_FakeArr") -> "_FakeArr":
                    return _FakeArr([a + b for a, b in zip(self._data, other._data)], self.shape)

                def __getitem__(self, idx: Any) -> Any:
                    if isinstance(idx, slice):
                        sliced = self._data[idx]
                        return _FakeArr(sliced, (len(sliced),))
                    if self.ndim >= 2 and idx == 0:
                        return _FakeArr(self._data, (len(self._data),))
                    return self._data[idx]

            fake_np = types.ModuleType("numpy")
            fake_np.float32 = float  # type: ignore[attr-defined]
            fake_np.asarray = lambda x, dtype=None: x if isinstance(x, _FakeArr) else _FakeArr(list(x))  # type: ignore[attr-defined]
            fake_np.pad = lambda a, pad_width, mode="constant": _FakeArr(a._data + [0.0] * pad_width[1])  # type: ignore[attr-defined]
            fake_np.stack = lambda arrs, axis=0: _FakeArr(arrs[0]._data, (len(arrs), arrs[0].size))  # type: ignore[attr-defined]

            probs_vec = [0.01] * 527
            probs_vec[153] = 0.88  # Piano (verified AudioSet 153)
            probs_vec[197] = 0.64  # Saxophone (verified AudioSet 197)
            probs_vec[142] = 0.52  # Bass guitar (verified AudioSet 142)
            probs_vec[162] = 0.41  # Drum kit (verified AudioSet 162)
            probs_vec[235] = 0.31  # Jazz genre (verified AudioSet 235)
            probs_vec[276] = 0.22  # Happy mood (verified AudioSet 276)

            class _FakeSession:
                def __init__(self, _path: str, providers: list[str] | None = None) -> None:
                    providers_seen.append(list(providers or []))

                def get_inputs(self) -> list[Any]:
                    return [types.SimpleNamespace(name="wave", shape=["B", 160000])]

                def run(self, _out: Any, _feed: dict[str, Any]) -> list[Any]:
                    return [_FakeArr(probs_vec, (1, 527))]

            fake_ort = types.ModuleType("onnxruntime")
            fake_ort.InferenceSession = _FakeSession  # type: ignore[attr-defined]

            with (
                mock.patch("tape_deck.audio_tagger.importlib.util.find_spec", return_value=object()),
                mock.patch.dict(sys.modules, {"numpy": fake_np, "onnxruntime": fake_ort}),
            ):
                st1 = get_tagger_status(models_dir)
                self.assertTrue(st1["onnx_ready"])
                self.assertTrue(st1["runtime_ready"])
                self.assertEqual(st1["provider"], "onnx-panns")

                tag_res = tag_audio_instruments(wav_path, {"recommended_mode": "instrumental"}, models_dir=models_dir)
                self.assertEqual(tag_res["engine"], "onnx-panns")
                self.assertEqual(providers_seen[0], ["CPUExecutionProvider"])
                tag_names = [t["name"] for t in tag_res["tags"]]
                self.assertEqual(tag_names[0], AUDIOSET_INSTRUMENT_INDEX[153][0])
                self.assertIn(AUDIOSET_INSTRUMENT_INDEX[197][0], tag_names)
                self.assertTrue(any(g["key"] == "jazz" for g in tag_res["genres"]))
                self.assertTrue(any(m["key"] == "happy" for m in tag_res["moods"]))
                self.assertFalse(tag_res["vocals"]["has_vocals"])

                # analyze_reference_audio merges ONNX tags into detected instruments, prompt_en & analyzer='onnx-tagger+mir'
                rev = analyze_reference_audio(wav_path, models_dir=models_dir)
                self.assertEqual(rev["analyzer"], "onnx-tagger+mir")
                self.assertEqual(rev["tagger_engine"], "onnx-panns")
                self.assertIn(AUDIOSET_INSTRUMENT_INDEX[197][0], rev["detected_instruments"])
                self.assertIn("saxophone", rev["prompt_en"].lower())
                self.assertTrue(any(g["key"] == "jazz" for g in rev["detected_genres"]))

    def test_openai_compatible_provider_connectivity_and_ssrf(self) -> None:
        _MockMultimodalHandler.recorded_requests = []
        _MockMultimodalHandler.mode = "plain"
        server = http.server.HTTPServer(("127.0.0.1", 0), _MockMultimodalHandler)
        port = server.server_address[1]
        thread = threading.Thread(target=server.serve_forever, daemon=True)
        thread.start()
        try:
            ok_res = test_openai_compatible_provider(
                api_base=f"http://127.0.0.1:{port}/v1",
                api_key="sk-probe-123",
                model="Qwen/Qwen2.5-Omni-7B",
                timeout=10.0,
            )
            self.assertTrue(ok_res["ok"])
            self.assertGreaterEqual(ok_res["latency_ms"], 0)
            self.assertEqual(ok_res["model"], "Qwen/Qwen2.5-Omni-7B")

            _MockMultimodalHandler.mode = "error500"
            err_res = test_openai_compatible_provider(
                api_base=f"http://127.0.0.1:{port}/v1",
                api_key="sk-probe-123",
                model="Qwen/Qwen2.5-Omni-7B",
                timeout=10.0,
            )
            self.assertFalse(err_res["ok"])
            self.assertIn("500", err_res["message"])

            ssrf_res = test_openai_compatible_provider(
                api_base="file:///etc/passwd",
                api_key="",
                model="gpt-4o-audio-preview",
            )
            self.assertFalse(ssrf_res["ok"])
            self.assertIn("http://", ssrf_res["message"])

            no_model_res = test_openai_compatible_provider(
                api_base=f"http://127.0.0.1:{port}/v1",
                api_key="",
                model="",
            )
            self.assertFalse(no_model_res["ok"])
        finally:
            server.shutdown()
            server.server_close()
            thread.join(timeout=2.0)
            _MockMultimodalHandler.mode = "json"

    def test_normalize_and_resolve_reverse_pipeline(self) -> None:
        self.assertEqual(REVERSE_ENGINE_IDS, ("local-tagger", "local-cli", "openai-compatible"))
        self.assertEqual(DEFAULT_REVERSE_PRIORITY, ["local-tagger", "local-cli", "openai-compatible"])
        self.assertEqual(
            DEFAULT_REVERSE_ENABLED,
            {"local-tagger": True, "local-cli": False, "openai-compatible": False},
        )

        # Deduplicates, ignores invalid IDs, appends missing in default order
        self.assertEqual(
            normalize_reverse_priority(["openai-compatible", "bogus", "openai-compatible", "local-cli"]),
            ["openai-compatible", "local-cli", "local-tagger"],
        )
        self.assertEqual(normalize_reverse_priority(None), ["local-tagger", "local-cli", "openai-compatible"])

        # local-tagger is ALWAYS forced True
        self.assertEqual(
            normalize_reverse_enabled({"local-tagger": False, "local-cli": True}),
            {"local-tagger": True, "local-cli": True, "openai-compatible": False},
        )

        # Default pipeline resolves to ["local-tagger"]
        self.assertEqual(resolve_style_reverse_pipeline(None, None), ["local-tagger"])
        self.assertEqual(
            resolve_style_reverse_pipeline(
                ["local-cli", "openai-compatible", "local-tagger"],
                {"local-tagger": False, "local-cli": True, "openai-compatible": True},
            ),
            ["local-cli", "openai-compatible", "local-tagger"],
        )

    def test_pipeline_default_local_tagger_first_never_calls_cli_or_api(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ace-pipe-def-") as tmpdir:
            wav_path = _make_c_major_120bpm_groove(Path(tmpdir) / "pipe_def.wav")
            fake_clis = {
                "available": [
                    {"id": "agy", "binary": "/fake/agy", "native_audio": True, "label": "Antigravity CLI (agy)"}
                ],
                "preferred": "agy",
                "checked": ["agy", "claude", "codex"],
            }
            with (
                mock.patch("tape_deck.style_reverse.detect_local_ai_clis", return_value=fake_clis),
                mock.patch("tape_deck.style_reverse._call_local_ai_cli") as cli_mock,
                mock.patch("tape_deck.style_reverse._call_multimodal_llm") as api_mock,
            ):
                # 1. Default priority & enabled (only local-tagger enabled)
                res = analyze_reference_audio(
                    wav_path,
                    pipeline_config={
                        "priority": list(DEFAULT_REVERSE_PRIORITY),
                        "enabled": dict(DEFAULT_REVERSE_ENABLED),
                        "cli_id": "auto",
                        "multimodal_config": {
                            "api_base": "http://127.0.0.1:9999/v1",
                            "api_key": "sk-unused",
                            "model": "Qwen/Qwen2.5-Omni-7B",
                        },
                    },
                )
                self.assertEqual(res["analyzer"], "local-mir")
                self.assertEqual(res["pipeline_order"], ["local-tagger"])
                self.assertIsNone(res["cli_used"])
                self.assertIsNone(res["multimodal_error"])
                cli_mock.assert_not_called()
                api_mock.assert_not_called()

                # 2. Even if all 3 are enabled, local-tagger at Priority #1 stops immediately
                res2 = analyze_reference_audio(
                    wav_path,
                    pipeline_config={
                        "priority": ["local-tagger", "local-cli", "openai-compatible"],
                        "enabled": {"local-tagger": True, "local-cli": True, "openai-compatible": True},
                        "cli_id": "auto",
                        "multimodal_config": {
                            "api_base": "http://127.0.0.1:9999/v1",
                            "model": "Qwen/Qwen2.5-Omni-7B",
                        },
                    },
                )
                self.assertEqual(res2["analyzer"], "local-mir")
                self.assertEqual(res2["pipeline_order"], ["local-tagger", "local-cli", "openai-compatible"])
                cli_mock.assert_not_called()
                api_mock.assert_not_called()

    def test_pipeline_reordered_cli_then_api_then_tagger_fallthrough(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ace-pipe-cli-api-") as tmpdir:
            wav_path = _make_c_major_120bpm_groove(Path(tmpdir) / "pipe_cli_api.wav")
            fake_clis = {
                "available": [
                    {"id": "agy", "binary": "/fake/agy", "native_audio": True, "label": "Antigravity CLI (agy)"}
                ],
                "preferred": "agy",
                "checked": ["agy", "claude", "codex"],
            }
            pipe_cfg = {
                "priority": ["local-cli", "openai-compatible", "local-tagger"],
                "enabled": {"local-tagger": True, "local-cli": True, "openai-compatible": True},
                "cli_id": "auto",
                "multimodal_config": {
                    "api_base": "http://127.0.0.1:9999/v1",
                    "api_key": "sk-test",
                    "model": "Qwen/Qwen2.5-Omni-7B",
                },
            }

            # Case 1: CLI succeeds -> API never called
            with (
                mock.patch("tape_deck.style_reverse.detect_local_ai_clis", return_value=fake_clis),
                mock.patch(
                    "tape_deck.style_reverse._call_local_ai_cli",
                    return_value={
                        "prompt_en": "CLI priority #1 prompt",
                        "prompt_zh": "CLI 优先提示词",
                        "caption": "Heard by agy",
                        "instruments": ["electric piano"],
                        "instrument_roles": [{"name": "electric piano", "role": "lead"}],
                        "sections": [],
                    },
                ) as cli_mock,
                mock.patch("tape_deck.style_reverse._call_multimodal_llm") as api_mock,
            ):
                res1 = analyze_reference_audio(wav_path, pipeline_config=pipe_cfg)
            self.assertEqual(res1["analyzer"], "cli:agy+mir")
            self.assertEqual(res1["cli_used"], "agy")
            self.assertEqual(res1["pipeline_order"], ["local-cli", "openai-compatible", "local-tagger"])
            self.assertIsNone(res1["multimodal_error"])
            cli_mock.assert_called_once()
            api_mock.assert_not_called()

            # Case 2: CLI fails -> falls through to API #2 which succeeds
            with (
                mock.patch("tape_deck.style_reverse.detect_local_ai_clis", return_value=fake_clis),
                mock.patch("tape_deck.style_reverse._call_local_ai_cli", side_effect=RuntimeError("agy timed out")),
                mock.patch(
                    "tape_deck.style_reverse._call_multimodal_llm",
                    return_value={
                        "prompt_en": "API fallback #2 prompt",
                        "prompt_zh": "API 回退提示词",
                        "caption": "Heard by Qwen",
                        "instruments": ["analog synth"],
                        "instrument_roles": [{"name": "analog synth", "role": "lead"}],
                        "sections": [],
                    },
                ) as api_mock2,
            ):
                res2 = analyze_reference_audio(wav_path, pipeline_config=pipe_cfg)
            self.assertEqual(res2["analyzer"], "multimodal+mir")
            self.assertIsNone(res2["cli_used"])
            self.assertEqual(res2["multimodal_model"], "Qwen/Qwen2.5-Omni-7B")
            self.assertIn("agy timed out", res2["multimodal_error"] or "")
            api_mock2.assert_called_once()

            # Case 3: CLI fails AND API fails -> falls through cleanly to local-tagger #3
            with (
                mock.patch("tape_deck.style_reverse.detect_local_ai_clis", return_value=fake_clis),
                mock.patch("tape_deck.style_reverse._call_local_ai_cli", side_effect=RuntimeError("cli broken")),
                mock.patch("tape_deck.style_reverse._call_multimodal_llm", side_effect=RuntimeError("api 502")),
            ):
                res3 = analyze_reference_audio(wav_path, pipeline_config=pipe_cfg)
            self.assertEqual(res3["analyzer"], "local-mir")
            self.assertIsNone(res3["cli_used"])
            self.assertIn("cli broken", res3["multimodal_error"] or "")
            self.assertIn("api 502", res3["multimodal_error"] or "")

    def test_pipeline_reordered_api_then_cli_then_tagger_fallthrough(self) -> None:
        with tempfile.TemporaryDirectory(prefix="ace-pipe-api-cli-") as tmpdir:
            wav_path = _make_c_major_120bpm_groove(Path(tmpdir) / "pipe_api_cli.wav")
            fake_clis = {
                "available": [
                    {"id": "agy", "binary": "/fake/agy", "native_audio": True, "label": "Antigravity CLI (agy)"}
                ],
                "preferred": "agy",
                "checked": ["agy", "claude", "codex"],
            }
            pipe_cfg = {
                "priority": ["openai-compatible", "local-cli", "local-tagger"],
                "enabled": {"local-tagger": True, "local-cli": True, "openai-compatible": True},
                "cli_id": "auto",
                "multimodal_config": {
                    "api_base": "http://127.0.0.1:9999/v1",
                    "api_key": "sk-test",
                    "model": "gpt-4o-audio-preview",
                },
            }

            # API #1 fails -> falls through to CLI #2 which succeeds
            with (
                mock.patch("tape_deck.style_reverse.detect_local_ai_clis", return_value=fake_clis),
                mock.patch("tape_deck.style_reverse._call_multimodal_llm", side_effect=RuntimeError("rate limited")) as api_mock,
                mock.patch(
                    "tape_deck.style_reverse._call_local_ai_cli",
                    return_value={
                        "prompt_en": "CLI #2 recovered prompt",
                        "prompt_zh": "CLI 接管提示词",
                        "caption": "Recovered by agy",
                        "instruments": ["rhodes piano"],
                        "instrument_roles": [{"name": "rhodes piano", "role": "lead"}],
                        "sections": [],
                    },
                ) as cli_mock,
            ):
                res = analyze_reference_audio(wav_path, pipeline_config=pipe_cfg)
            api_mock.assert_called_once()
            cli_mock.assert_called_once()
            self.assertEqual(res["analyzer"], "cli:agy+mir")
            self.assertEqual(res["cli_used"], "agy")
            self.assertEqual(res["pipeline_order"], ["openai-compatible", "local-cli", "local-tagger"])
            self.assertIn("rate limited", res["multimodal_error"] or "")

    def test_analyze_reference_audio_emits_ordered_progress_events(self) -> None:
        """analyze_reference_audio emits ordered progress stages including local CLI refinement."""
        with tempfile.TemporaryDirectory() as tmpdir:
            wav_path = _make_c_major_120bpm_groove(Path(tmpdir) / "progress_ref.wav")
            fake_clis = {
                "available": [{"id": "agy", "name": "Antigravity CLI", "binary": "/usr/bin/agy"}],
                "preferred": "agy",
                "checked": ["agy", "claude", "codex"],
            }
            pipe_cfg = {
                "priority": ["local-cli", "local-tagger"],
                "enabled": {"local-cli": True, "local-tagger": True, "openai-compatible": False},
                "cli_id": "agy",
            }
            events: list[dict[str, str]] = []
            with (
                mock.patch("tape_deck.style_reverse.detect_local_ai_clis", return_value=fake_clis),
                mock.patch(
                    "tape_deck.style_reverse._call_local_ai_cli",
                    return_value={
                        "prompt_en": "Refined by agy",
                        "prompt_zh": "由 agy 精析",
                        "caption": "Refined",
                        "instruments": ["electric piano"],
                        "instrument_roles": [{"name": "electric piano", "role": "lead"}],
                        "sections": [],
                    },
                ),
            ):
                res = analyze_reference_audio(
                    wav_path,
                    pipeline_config=pipe_cfg,
                    progress_cb=events.append,
                )
            self.assertEqual(res["cli_used"], "agy")
            stages = [e.get("stage") for e in events]
            self.assertEqual(stages, ["decode", "onnx", "features", "cli", "fuse"])
            self.assertEqual(events[3].get("engine"), "agy")


if __name__ == "__main__":
    unittest.main()
