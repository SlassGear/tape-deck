"""Unit tests for Tape Deck reference-audio Style Reverse analyzer (Layer 1 MIR + Layer 2 Multimodal)."""

from __future__ import annotations

import array
import base64
import http.server
import json
import math
import tempfile
import threading
import unittest
from pathlib import Path
from typing import Any
from unittest import mock
import wave

from tape_deck.musician import ENSEMBLE_BY_ID, MUSICIAN_PALETTES, PRESET_BY_ID
from tape_deck.qa_gate import lint_prompt_and_recipe
from tape_deck.style_reverse import (
    MAX_MULTIMODAL_SNIPPET_BYTES,
    _SafeHttpRedirectHandler,
    _prepare_multimodal_audio_snippet,
    analyze_reference_audio,
)

_VALID_BLOCK_IDS: set[str] = (
    set(ENSEMBLE_BY_ID.keys())
    | {m["id"] for m in MUSICIAN_PALETTES["mode_flavors"]}
    | {m["en"] for m in MUSICIAN_PALETTES["mixing_post"]}
)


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
            "metrics",
            "descriptors",
            "recommended_mode",
            "top_presets",
            "recommended_preset_id",
            "suggested_blocks",
            "prompt_en",
            "prompt_zh",
        }
        self.assertTrue(required_top_keys.issubset(res.keys()))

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
                self.assertTrue(res["recommended_abc"])
        finally:
            server.shutdown()
            server.server_close()
            _MockMultimodalHandler.mode = "json"


if __name__ == "__main__":
    unittest.main()
