"""Pure-CPU lightweight audio instrument tagger (Tier-3 local fallback, 0 GPU VRAM).

Supports two execution modes:
1. Optional ONNX neural inference using PANNs MobileNetV2 (~20 MB CPU-only ONNX model)
   when both `panns_mnv2.onnx` and `onnxruntime` + `numpy` are present.
2. Zero-dependency built-in multi-band DSP acoustic instrument classifier over Layer-1 MIR
   metrics (spectral centroid, flatness, band energy ratios, onset density, stereo width,
   crest factor, and dynamic swell) — instant, 100% offline, and always available.
"""

from __future__ import annotations

import array
import importlib.util
import json
import math
import os
import shutil
import subprocess
import sys
import urllib.error
import urllib.parse
import urllib.request
import wave
from pathlib import Path
from typing import Any

from .client import ProjectPaths, windows_no_window_kwargs

PANNS_MNV2_URL = "https://huggingface.co/minhducjp/webdonhac-models/resolve/main/panns_mnv2.onnx"
MODEL_SUBDIR = "audio-tagger"
MODEL_FILENAME = "panns_mnv2.onnx"
LABELS_FILENAME = "audioset_music_labels.json"

PANNS_SAMPLE_RATE = 32000
PANNS_MAX_SECONDS = 10.0
PANNS_MIN_MODEL_BYTES = 1_000_000
PANNS_PROB_THRESHOLD = 0.12

# Verified AudioSet 527-class music-instrument indices mapped to (clean_phrase, role)
AUDIOSET_INSTRUMENT_INDEX: dict[int, tuple[str, str]] = {
    140: ("acoustic & electric guitar", "harmony"),
    141: ("electric guitar", "lead"),
    142: ("electric bass guitar", "bass"),
    143: ("acoustic guitar", "harmony"),
    144: ("steel slide guitar", "lead"),
    149: ("acoustic banjo", "lead"),
    151: ("warm ukulele", "harmony"),
    152: ("expressive studio keyboard", "harmony"),
    153: ("acoustic grand piano", "lead"),
    154: ("warm electric piano", "harmony"),
    155: ("pipe & tonewheel organ", "harmony"),
    156: ("electronic organ", "harmony"),
    157: ("Hammond B3 organ", "harmony"),
    158: ("analog synthesizer", "lead"),
    159: ("retro synth sampler", "texture"),
    160: ("baroque harpsichord", "harmony"),
    161: ("acoustic drum kit", "rhythm"),
    162: ("electronic drum machine", "rhythm"),
    163: ("percussive drums", "rhythm"),
    164: ("crisp snare drum", "rhythm"),
    167: ("punchy kick drum", "rhythm"),
    168: ("orchestral timpani", "rhythm"),
    170: ("shimmering cymbals", "texture"),
    171: ("tight hi-hat", "rhythm"),
    173: ("percussive tambourine", "texture"),
    176: ("wooden marimba", "lead"),
    177: ("sparkling glockenspiel", "texture"),
    178: ("warm vibraphone", "harmony"),
    185: ("brass horn section", "lead"),
    186: ("orchestral French horn", "lead"),
    187: ("expressive trumpet", "lead"),
    188: ("expressive saxophone", "lead"),
    189: ("warm trombone", "harmony"),
    190: ("bowed orchestral strings", "harmony"),
    191: ("expressive solo violin", "lead"),
    192: ("pizzicato strings", "texture"),
    193: ("warm orchestral cello", "harmony"),
    194: ("acoustic upright double bass", "bass"),
    196: ("airy concert flute", "lead"),
    197: ("warm wooden clarinet", "lead"),
    198: ("folk accordion", "harmony"),
    200: ("concert harp", "texture"),
    201: ("blues harmonica", "lead"),
    203: ("classical sitar", "lead"),
    204: ("plucked mandolin", "harmony"),
    205: ("plucked zither / guzheng", "lead"),
}


def _resolve_models_dir(models_dir: Path | None) -> Path:
    if models_dir is not None:
        return Path(models_dir).expanduser().resolve()
    return ProjectPaths.discover().models_dir


def get_tagger_status(models_dir: Path | None = None) -> dict[str, Any]:
    """Return availability status of the optional local CPU ONNX PANNs tagger."""
    base_models = _resolve_models_dir(models_dir)
    onnx_path = base_models / MODEL_SUBDIR / MODEL_FILENAME
    try:
        onnx_ready = onnx_path.is_file() and onnx_path.stat().st_size > PANNS_MIN_MODEL_BYTES
    except OSError:
        onnx_ready = False
    runtime_ready = bool(
        importlib.util.find_spec("onnxruntime") is not None
        and importlib.util.find_spec("numpy") is not None
    )
    return {
        "onnx_ready": onnx_ready,
        "runtime_ready": runtime_ready,
        "model_path": str(onnx_path),
        "provider": "onnx-panns" if (onnx_ready and runtime_ready) else "builtin-acoustic",
        "model_size_mb": 20,
    }


def classify_acoustic_instruments(mir: dict[str, Any]) -> list[dict[str, Any]]:
    """Zero-dependency pure-Python DSP instrument heuristic over Layer-1 MIR metrics."""
    if str(mir.get("recommended_mode") or "").strip().lower() == "sfx":
        return []

    metrics = mir.get("metrics") or {}
    desc = mir.get("descriptors") or {}

    low_r = float(metrics.get("low_band_ratio") or 0.33)
    mid_r = float(metrics.get("mid_band_ratio") or 0.34)
    high_r = float(metrics.get("high_band_ratio") or 0.05)
    centroid = float(metrics.get("spectral_centroid_hz") or 1400.0)
    flatness = float(metrics.get("spectral_flatness") or 0.15)
    onset_hz = float(metrics.get("onset_density_hz") or 2.0)
    width = float(metrics.get("stereo_width") or 0.25)
    crest_db = float(metrics.get("crest_factor_db") or 12.0)
    swell_db = float(metrics.get("dynamic_swell_db") or 0.0)
    duration = float(mir.get("duration_seconds") or 30.0)

    brightness = str(desc.get("brightness") or "balanced").lower()
    rhythm = str(desc.get("rhythm") or "mid-groove").lower()
    dynamics = str(desc.get("dynamics") or "expressive").lower()

    if duration < 10.5 and str(mir.get("recommended_mode") or "") != "instrumental":
        return []

    candidates: list[dict[str, Any]] = []

    def _add(name: str, role: str, conf: float) -> None:
        clamped = round(max(0.05, min(0.99, float(conf))), 3)
        candidates.append({"name": name, "role": role, "confidence": clamped})

    # Profile 1: Dry mono/console chiptune (square/pulse + triangle bass)
    pure_mono_chip = (
        width < 0.02
        and flatness >= 0.50
        and centroid >= 2600.0
        and high_r >= 0.035
        and abs(swell_db) < 2.5
    )
    dry_fast_chip = (
        width < 0.05
        and low_r < 0.65
        and flatness >= 0.35
        and centroid >= 1700.0
        and onset_hz >= 3.5
        and abs(swell_db) < 2.0
    )
    if pure_mono_chip or dry_fast_chip:
        _add("8-bit square-wave pulse lead", "lead", 0.89 if pure_mono_chip else 0.84)
        _add("8-bit triangle-wave bass", "bass", 0.85)
        _add("rapid 8-bit chiptune pulse arpeggios", "harmony", 0.78)
        if onset_hz >= 1.2 and rhythm != "ambient":
            _add("8-bit LFSR noise-channel percussion", "rhythm", 0.81)
        _add("authentic dry console chip texture", "texture", 0.72)

    # Profile 2: High-crest low-heavy tight-pocket funk / slap bass band
    elif crest_db >= 16.5 and onset_hz >= 3.8 and low_r >= 0.50 and width < 0.22:
        _add("bouncy syncopated slap electric bass", "bass", 0.86)
        _add("crisp tight pocket funk drum kit", "rhythm", 0.84)
        _add("clean muted funk rhythm guitar", "harmony", 0.78)
        _add("punchy retro funk brass horn section", "lead", 0.71)
        _add("crisp studio rimshot & hi-hat groove", "texture", 0.62)

    # Profile 3: Warm / wide slow cinematic swell (orchestral / soundtrack)
    elif swell_db >= 4.0 or dynamics == "cinematic-swell":
        _add("lush orchestral string ensemble", "harmony", 0.87)
        _add("warm orchestral French horn & brass", "lead", 0.81)
        _add("warm felt grand piano", "lead", 0.76)
        _add("deep orchestral cello & double bass", "bass", 0.79)
        if onset_hz >= 1.5 and rhythm != "ambient":
            _add("resonant orchestral timpani", "rhythm", 0.69)
        _add("wide concert hall ambient bloom", "texture", 0.66)

    # Profile 4: Wide / studio mid-forward bright groove (CityPop / polished pop)
    elif (
        mid_r >= 0.42
        and low_r <= 0.55
        and width >= 0.16
        and onset_hz >= 1.8
        and (brightness == "bright" or centroid >= 1500.0)
    ):
        _add("sparkling FM electric piano", "lead", 0.82)
        _add("punchy retro brass horn stabs", "lead", 0.76)
        _add("lush studio strings", "harmony", 0.74)
        _add("clean chorus electric guitar", "harmony", 0.72)
        _add("groovy electric bass guitar", "bass", 0.77)
        _add("crisp studio pop drum kit", "rhythm", 0.79)

    # Profile 5: Drumless ambient / pad / contemplative solo
    elif onset_hz < 1.2 or rhythm == "ambient":
        if brightness == "warm":
            _add("warm felt upright piano", "lead", 0.81)
            _add("warm lush analog synth pads", "harmony", 0.76)
            _add("deep warm sub-bass drone", "bass", 0.68)
        else:
            _add("airy ethereal synth lead", "lead", 0.78)
            _add("shimmering atmospheric pad layers", "harmony", 0.75)
            _add("soft sustained synth bass", "bass", 0.66)
        _add("spacious ambient room air texture", "texture", 0.70)

    # Profile 6: Warm organic groove (lo-fi / jazz / acoustic)
    elif brightness == "warm":
        _add("warm mellow Rhodes electric piano", "lead", 0.81)
        _add("warm jazz acoustic guitar", "harmony", 0.74)
        _add("round upright acoustic bass", "bass", 0.77)
        _add("dusty brushed lo-fi drum kit", "rhythm", 0.78)
        _add("subtle vintage tape & vinyl warmth", "texture", 0.67)

    # Profile 7: Bright driving rock / synthwave / electronic
    elif rhythm == "driving" and (brightness == "bright" or high_r >= 0.08):
        if flatness >= 0.25:
            _add("bright overdriven electric guitar", "lead", 0.80)
        else:
            _add("soaring analog synth lead", "lead", 0.80)
        _add("shimmering polyphonic synth chords", "harmony", 0.73)
        _add("driving punchy synth & electric bass", "bass", 0.76)
        _add("energetic driving drum kit", "rhythm", 0.82)
        _add("crisp stereo shimmer accents", "texture", 0.64)

    # Profile 8: Balanced general studio band
    else:
        _add("expressive acoustic grand piano", "lead", 0.76)
        _add("warm studio guitar & pad harmony", "harmony", 0.71)
        _add("balanced electric bass guitar", "bass", 0.72)
        if onset_hz >= 1.2:
            _add("tight studio acoustic drum kit", "rhythm", 0.74)
        _add("clean polished studio room air", "texture", 0.60)

    # Deduplicate and sort descending by confidence
    seen: set[str] = set()
    ranked: list[dict[str, Any]] = []
    for item in sorted(candidates, key=lambda x: (-x["confidence"], x["name"])):
        low = item["name"].lower()
        if low not in seen:
            seen.add(low)
            ranked.append(item)
    return ranked


def _decode_mono_32k_f32(audio_path: Path, max_seconds: float = PANNS_MAX_SECONDS) -> list[float]:
    """Decode up to `max_seconds` mono 32 kHz float32 PCM via ffmpeg (or stdlib wave fallback)."""
    ffmpeg = shutil.which("ffmpeg")
    if ffmpeg:
        proc = subprocess.run(
            [
                ffmpeg,
                "-v", "error",
                "-i", str(audio_path),
                "-t", f"{max_seconds:.2f}",
                "-ac", "1",
                "-ar", str(PANNS_SAMPLE_RATE),
                "-f", "f32le",
                "-acodec", "pcm_f32le",
                "pipe:1",
            ],
            stdin=subprocess.DEVNULL,
            capture_output=True,
            timeout=20,
            **windows_no_window_kwargs(force=True),
        )
        if proc.returncode == 0 and len(proc.stdout) >= 16:
            n_bytes = len(proc.stdout) - (len(proc.stdout) % 4)
            arr = array.array("f")
            arr.frombytes(proc.stdout[:n_bytes])
            if sys.byteorder != "little":
                arr.byteswap()
            return list(arr)

    if audio_path.suffix.lower() == ".wav":
        with wave.open(str(audio_path), "rb") as wf:
            sr = wf.getframerate()
            ch = wf.getnchannels()
            sw = wf.getsampwidth()
            n_frames = min(wf.getnframes(), int(round(sr * max_seconds)))
            raw = wf.readframes(n_frames)
        if sw == 2 and n_frames > 0 and sr > 0:
            pcm = array.array("h")
            pcm.frombytes(raw[: n_frames * ch * sw])
            if sys.byteorder != "little":
                pcm.byteswap()
            inv = 1.0 / 32768.0
            if ch == 1:
                mono = [v * inv for v in pcm]
            else:
                mono = [
                    sum(pcm[i * ch + c] for c in range(ch)) * (inv / ch)
                    for i in range(n_frames)
                ]
            if sr == PANNS_SAMPLE_RATE:
                return mono
            # Simple linear resampling to 32 kHz for stdlib-only WAV fallback
            target_len = max(1, int(round(len(mono) * PANNS_SAMPLE_RATE / float(sr))))
            ratio = (len(mono) - 1) / float(max(1, target_len - 1))
            out = [0.0] * target_len
            for i in range(target_len):
                pos = i * ratio
                idx = int(pos)
                frac = pos - idx
                nxt = min(len(mono) - 1, idx + 1)
                out[i] = mono[idx] * (1.0 - frac) + mono[nxt] * frac
            return out

    raise RuntimeError(f"Unable to decode '{audio_path.name}' to 32 kHz mono PCM for ONNX tagger.")


def _extract_audioset_probs(raw_outputs: list[Any], np_mod: Any) -> Any:
    """Locate the 527-class AudioSet output vector from ONNX session outputs and ensure [0, 1] probs."""
    selected = None
    for out in raw_outputs:
        arr = np_mod.asarray(out, dtype=np_mod.float32)
        if arr.size >= 527 and arr.shape[-1] == 527:
            selected = arr
            break
    if selected is None and raw_outputs:
        selected = np_mod.asarray(raw_outputs[0], dtype=np_mod.float32)
    if selected is None:
        raise RuntimeError("ONNX audio tagger returned no outputs")

    vec = selected.reshape(-1, selected.shape[-1]).mean(axis=0) if selected.ndim >= 2 else selected.reshape(-1)
    if vec.size < 206:
        raise RuntimeError(f"Unexpected ONNX output vector length: {vec.size}")

    # Convert logits to probabilities when output lies outside [0, 1]
    v_min = float(vec.min())
    v_max = float(vec.max())
    if v_min < -0.05 or v_max > 1.05:
        vec = 1.0 / (1.0 + np_mod.exp(-np_mod.clip(vec, -30.0, 30.0)))
    return vec


def tag_audio_instruments(
    audio_path: Path,
    mir: dict[str, Any],
    *,
    models_dir: Path | None = None,
) -> dict[str, Any]:
    """Tag instruments on pure CPU via optional PANNs ONNX model with automatic DSP fallback."""
    status = get_tagger_status(models_dir)
    model_path = status["model_path"]

    if status["onnx_ready"] and status["runtime_ready"]:
        try:
            import numpy as np
            import onnxruntime as ort

            samples = _decode_mono_32k_f32(Path(audio_path), max_seconds=PANNS_MAX_SECONDS)
            if not samples:
                raise RuntimeError("Decoded 0 PCM samples")

            session = ort.InferenceSession(model_path, providers=["CPUExecutionProvider"])
            inp_meta = session.get_inputs()[0]
            inp_name = inp_meta.name
            target_len = int(PANNS_SAMPLE_RATE * PANNS_MAX_SECONDS)
            shape = getattr(inp_meta, "shape", None)
            if isinstance(shape, (list, tuple)) and len(shape) >= 2 and isinstance(shape[1], int) and shape[1] > 0:
                target_len = shape[1]

            wav_arr = np.asarray(samples[:target_len], dtype=np.float32)
            if wav_arr.size < target_len:
                wav_arr = np.pad(wav_arr, (0, target_len - wav_arr.size), mode="constant")
            if isinstance(shape, (list, tuple)) and len(shape) == 1:
                feed = wav_arr
            else:
                feed = wav_arr.reshape(1, -1)

            outputs = session.run(None, {inp_name: feed})
            probs = _extract_audioset_probs(outputs, np)

            tags: list[dict[str, Any]] = []
            seen: set[str] = set()
            for idx, (phrase, role) in AUDIOSET_INSTRUMENT_INDEX.items():
                if idx < int(probs.size):
                    p = float(probs[idx])
                    if math.isfinite(p) and p >= PANNS_PROB_THRESHOLD:
                        low = phrase.lower()
                        if low not in seen:
                            seen.add(low)
                            tags.append({
                                "name": phrase,
                                "role": role,
                                "confidence": round(min(1.0, p), 3),
                            })
            tags.sort(key=lambda item: (-item["confidence"], item["name"]))
            if tags:
                return {
                    "engine": "onnx-panns",
                    "tags": tags[:10],
                    "model_path": model_path,
                }
        except Exception:
            pass

    return {
        "engine": "builtin-acoustic",
        "tags": classify_acoustic_instruments(mir),
        "model_path": model_path,
    }


PANNS_MAX_MODEL_BYTES = 100 * 1024 * 1024


class _HttpsOnlyRedirectHandler(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):  # type: ignore[override]
        parsed = urllib.parse.urlparse(newurl)
        if parsed.scheme.lower() != "https" or not parsed.hostname:
            raise urllib.error.URLError(f"Refused non-HTTPS redirect during model download: {newurl!r}")
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def install_local_audio_tagger(
    models_dir: Path,
    *,
    url: str = PANNS_MNV2_URL,
    timeout: float = 120.0,
) -> dict[str, Any]:
    """Download PANNs MobileNetV2 ONNX (~20 MB) atomically to `<models_dir>/audio-tagger/`."""
    import tempfile as _tempfile

    parsed = urllib.parse.urlparse(url)
    if parsed.scheme.lower() != "https" or not parsed.hostname:
        raise ValueError("Invalid audio tagger model URL: only https:// URLs with a hostname are allowed")

    base_models = _resolve_models_dir(models_dir)
    target_dir = base_models / MODEL_SUBDIR
    target_dir.mkdir(parents=True, exist_ok=True)
    onnx_path = target_dir / MODEL_FILENAME
    labels_path = target_dir / LABELS_FILENAME

    fd_part, tmp_part_str = _tempfile.mkstemp(prefix=f".{MODEL_FILENAME}.", suffix=".part", dir=str(target_dir))
    os.close(fd_part)
    part_path = Path(tmp_part_str)

    req = urllib.request.Request(
        url,
        headers={"User-Agent": "Tape-Deck-AudioTagger/1.0"},
        method="GET",
    )
    opener = urllib.request.build_opener(_HttpsOnlyRedirectHandler())

    try:
        try:
            with opener.open(req, timeout=timeout) as resp:
                written = 0
                with part_path.open("wb") as out_fh:
                    while True:
                        chunk = resp.read(256 * 1024)
                        if not chunk:
                            break
                        written += len(chunk)
                        if written > PANNS_MAX_MODEL_BYTES:
                            raise RuntimeError(
                                f"Downloaded audio tagger file exceeded safety limit ({PANNS_MAX_MODEL_BYTES} bytes)."
                            )
                        out_fh.write(chunk)
        except urllib.error.HTTPError as exc:
            try:
                detail = exc.read(1024).decode("utf-8", errors="replace")[:200]
            finally:
                exc.close()
            raise RuntimeError(f"Failed to download audio tagger model (HTTP {exc.code}): {detail}") from exc

        if written <= PANNS_MIN_MODEL_BYTES:
            raise RuntimeError(
                f"Downloaded audio tagger file is unexpectedly small ({written} bytes); aborting install."
            )
        part_path.replace(onnx_path)
    except Exception:
        part_path.unlink(missing_ok=True)
        raise

    labels_payload = {
        str(idx): {"name": phrase, "role": role}
        for idx, (phrase, role) in sorted(AUDIOSET_INSTRUMENT_INDEX.items())
    }
    fd_lbl, tmp_lbl_str = _tempfile.mkstemp(prefix=f".{LABELS_FILENAME}.", suffix=".tmp", dir=str(target_dir))
    os.close(fd_lbl)
    tmp_labels = Path(tmp_lbl_str)
    try:
        tmp_labels.write_text(json.dumps(labels_payload, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        tmp_labels.replace(labels_path)
    except Exception:
        tmp_labels.unlink(missing_ok=True)
        raise

    return get_tagger_status(base_models)
