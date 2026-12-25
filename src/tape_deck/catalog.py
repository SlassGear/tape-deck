"""Unified bundled + online Prompt Templates & Audio Showcase Library.

Mirrors the H3 Character Studio project-library pattern:
- Ships offline-ready curated templates and real 8-genre A/B audio showcases.
- Optionally syncs updates from https://slassgear.com/music/library/index.json
  with strict schema & SHA-256 verification and local caching.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import tempfile
import threading
import time
import urllib.error
import urllib.request
from pathlib import Path
from typing import Any

from .constants import (
    APP_VERSION,
    LIBRARY_INDEX_PATH,
    LIBRARY_ORIGIN,
    LIBRARY_SCHEMA,
    LIBRARY_SCHEMA_VERSION,
)

MAX_INDEX_BYTES = 2 * 1024 * 1024
MAX_AUDIO_BYTES = 32 * 1024 * 1024
RECHECK_SECONDS = 6 * 3600
ENTRY_ID_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,79}$")
SHA256_RE = re.compile(r"^[a-f0-9]{64}$")


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        while chunk := f.read(1024 * 1024):
            h.update(chunk)
    return h.hexdigest()


def _validate_localized(obj: Any, max_len: int, allow_empty: bool = False) -> dict[str, str]:
    if not isinstance(obj, dict):
        raise ValueError("Localized text must be an object with 'en' and 'zh-CN'")
    out: dict[str, str] = {}
    for locale in ("en", "zh-CN"):
        val = obj.get(locale)
        if not isinstance(val, str):
            raise ValueError(f"Missing localized string for '{locale}'")
        if not allow_empty and not val.strip():
            raise ValueError(f"Empty localized string for '{locale}'")
        if len(val) > max_len:
            raise ValueError(f"Localized string for '{locale}' exceeds {max_len} chars")
        out[locale] = val
    return out


def validate_entry(row: dict[str, Any]) -> dict[str, Any]:
    """Validate and normalize a single template/showcase library entry."""
    if not isinstance(row, dict):
        raise ValueError("Library entry must be a JSON object")
    eid = row.get("id")
    if not isinstance(eid, str) or not ENTRY_ID_RE.match(eid):
        raise ValueError(f"Invalid library entry id: {eid!r}")

    revision = row.get("revision", 1)
    if not isinstance(revision, int) or not (1 <= revision <= 1_000_000):
        raise ValueError(f"Invalid revision for {eid}")

    kind = row.get("kind", "template")
    if kind not in ("showcase", "template"):
        raise ValueError(f"Invalid entry kind for {eid}: {kind!r}")

    variant = row.get("variant", "custom")
    if variant not in ("generic", "ambient", "custom", "vocal", "sfx", "featured", "v72-featured", "loop"):
        raise ValueError(f"Invalid variant for {eid}: {variant!r}")

    genre_key = str(row.get("genre_key", "other")).strip() or "other"
    prompt = row.get("prompt")
    if not isinstance(prompt, str) or not prompt.strip() or len(prompt) > 2500:
        raise ValueError(f"Invalid prompt for {eid}")

    lyrics = row.get("lyrics", "")
    if not isinstance(lyrics, str) or len(lyrics) > 3000:
        raise ValueError(f"Invalid lyrics for {eid}")

    cleaned: dict[str, Any] = {
        "id": eid,
        "revision": revision,
        "kind": kind,
        "genre_index": int(row.get("genre_index", 99)),
        "genre_key": genre_key,
        "genre": _validate_localized(row.get("genre"), 80),
        "title": _validate_localized(row.get("title"), 120),
        "summary": _validate_localized(row.get("summary"), 400, allow_empty=True),
        "accent": str(row.get("accent", "#14b8a6")),
        "variant": variant,
        "tags": [str(t)[:40] for t in (row.get("tags") or [])[:12]],
        "prompt": prompt,
        "lyrics": lyrics,
        "instrumental": bool(row.get("instrumental", not bool(lyrics.strip()))),
        "duration": (
            round(float(row["duration"]), 2)
            if (row.get("duration") is not None and float(row["duration"]) < 15.0)
            else int(round(float(row.get("duration", 30))))
        ),
        "bpm": int(row["bpm"]) if row.get("bpm") is not None else None,
        "keyscale": str(row["keyscale"]) if row.get("keyscale") else None,
        "timesignature": int(row.get("timesignature", 4)),
        "seed": int(row["seed"]) if row.get("seed") is not None else None,
        "elapsed_seconds": (
            float(row["elapsed_seconds"]) if row.get("elapsed_seconds") is not None else None
        ),
        "duration_seconds": (
            float(row["duration_seconds"]) if row.get("duration_seconds") is not None else None
        ),
        "plan": row.get("plan") if isinstance(row.get("plan"), dict) else {},
        "author": str(row.get("author", "SG-03 Tape Deck"))[:120],
        "license": str(row.get("license", "FSL-1.1-MIT / ACE Music Community License"))[:120],
    }

    audio = row.get("audio")
    if audio is not None:
        if not isinstance(audio, dict):
            raise ValueError(f"Invalid audio record for {eid}")
        digest = audio.get("sha256", "")
        size = audio.get("size", 0)
        rel_path = audio.get("path", "")
        if not isinstance(digest, str) or not SHA256_RE.match(digest):
            raise ValueError(f"Invalid audio sha256 for {eid}")
        if not isinstance(size, int) or not (1 <= size <= MAX_AUDIO_BYTES):
            raise ValueError(f"Invalid audio size for {eid}")
        ext = str(audio.get("format", "mp3")).lower()
        if ext not in ("mp3", "flac", "wav"):
            raise ValueError(f"Unsupported audio format for {eid}: {ext}")
        expected_remote = f"/assets/music/{digest}.{ext}"
        if rel_path and rel_path != expected_remote and not rel_path.startswith("audio/"):
            raise ValueError(f"Invalid audio path for {eid}: {rel_path}")
        cleaned["audio"] = {
            "sha256": digest,
            "size": size,
            "format": ext,
            "path": expected_remote,
            "filename": str(audio.get("filename") or f"{eid}.{ext}"),
        }

    # Preserve optional V7.2 rich showcase metadata (score_abc, stage_markers, qa, form_method, etc.)
    score_abc = row.get("score_abc")
    if isinstance(score_abc, str) and score_abc.strip():
        cleaned["score_abc"] = score_abc[:64000]

    stage_markers = row.get("stage_markers")
    if isinstance(stage_markers, list):
        norm_markers: list[dict[str, Any]] = []
        for m in stage_markers[:32]:
            if not isinstance(m, dict):
                continue
            tag = str(m.get("tag") or "").strip()[:80]
            if not tag:
                continue
            raw_inst = m.get("instruments")
            marker: dict[str, Any] = {
                "tag": tag,
                "instruments": [str(x)[:80] for x in raw_inst[:12]] if isinstance(raw_inst, list) else [],
                "note": str(m.get("note") or "")[:240],
            }
            if m.get("start_s") is not None:
                try:
                    marker["start_s"] = round(float(m["start_s"]), 2)
                except (TypeError, ValueError):
                    pass
            if m.get("end_s") is not None:
                try:
                    marker["end_s"] = round(float(m["end_s"]), 2)
                except (TypeError, ValueError):
                    pass
            norm_markers.append(marker)
        if norm_markers:
            cleaned["stage_markers"] = norm_markers

    qa_obj = row.get("qa")
    if isinstance(qa_obj, dict) and qa_obj:
        cleaned["qa"] = qa_obj

    form_method = row.get("form_method")
    if isinstance(form_method, str) and form_method.strip():
        cleaned["form_method"] = form_method.strip()[:40]

    if row.get("default_loop") is not None:
        cleaned["default_loop"] = bool(row["default_loop"])

    preset_id = row.get("preset_id")
    if isinstance(preset_id, str) and preset_id.strip():
        cleaned["preset_id"] = preset_id.strip()[:80]

    transfer_stats = row.get("transfer_stats")
    if isinstance(transfer_stats, dict) and transfer_stats:
        cleaned["transfer_stats"] = transfer_stats

    return cleaned


def parse_library_index(payload: dict[str, Any]) -> list[dict[str, Any]]:
    if (payload.get("schema"), payload.get("version")) != (
        LIBRARY_SCHEMA,
        LIBRARY_SCHEMA_VERSION,
    ):
        raise ValueError("Unsupported online music library schema")
    raw_entries = payload.get("entries")
    if not isinstance(raw_entries, list):
        raise ValueError("Library index missing 'entries' list")
    entries = [validate_entry(item) for item in raw_entries]
    if len(entries) > 512:
        raise ValueError("Too many entries in online music library")
    if len({e["id"] for e in entries}) != len(entries):
        raise ValueError("Duplicate entry IDs in online music library")
    return entries


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kwargs: Any) -> Any:
        return None


class TemplateLibrary:
    """Combines offline bundled showcases/templates with slassgear.com online catalog."""

    def __init__(
        self,
        home_dir: Path,
        bundled_dir: Path | None = None,
        *,
        origin: str | None = None,
        enabled: bool = True,
    ) -> None:
        self.home_dir = home_dir
        self.bundled_dir = bundled_dir
        self.origin = (origin or os.environ.get("TAPE_DECK_LIBRARY_ORIGIN") or LIBRARY_ORIGIN).rstrip("/")
        self.enabled = enabled
        self.cache_root = home_dir / "music-library"
        self.cache_root.mkdir(parents=True, exist_ok=True)
        self.cache_index_path = self.cache_root / "index.json"
        self.cache_audio_dir = self.cache_root / "audio"
        self.cache_audio_dir.mkdir(parents=True, exist_ok=True)

        self._lock = threading.RLock()
        self._refresh_lock = threading.Lock()
        self._bundled_entries: dict[str, dict[str, Any]] = {}
        self._online_entries: dict[str, dict[str, Any]] = {}
        self.status: str = "idle" if enabled else "offline"
        self.last_checked: float = 0.0
        self.last_error: str | None = None

        self._load_bundled()
        self._load_cached_online()

    def _load_bundled(self) -> None:
        if not self.bundled_dir:
            return
        cat_path = self.bundled_dir / "catalog.json"
        if not cat_path.is_file():
            return
        try:
            raw = json.loads(cat_path.read_text(encoding="utf-8"))
            rows = parse_library_index(raw)
            with self._lock:
                self._bundled_entries = {r["id"]: r for r in rows}
        except Exception as exc:
            self.last_error = f"Failed to load bundled catalog: {exc}"

    def _load_cached_online(self) -> None:
        if not self.cache_index_path.is_file():
            return
        try:
            cached = json.loads(self.cache_index_path.read_text(encoding="utf-8"))
            rows = parse_library_index(cached["index"])
            with self._lock:
                self._online_entries = {r["id"]: r for r in rows}
                self.last_checked = float(cached.get("checked", 0.0))
                if self.enabled:
                    self.status = "ready"
        except Exception:
            pass

    def _open_url(self, rel_path: str, timeout: float = 12.0) -> Any:
        url = f"{self.origin}{rel_path}"
        req = urllib.request.Request(
            url,
            headers={"User-Agent": f"Tape-Deck/{APP_VERSION}", "Accept": "application/json, */*"},
        )
        opener = urllib.request.build_opener(_NoRedirect())
        return opener.open(req, timeout=timeout)

    def refresh(self, *, force: bool = False) -> dict[str, Any]:
        """Fetch latest online template & showcase index from configured origin."""
        if not self.enabled:
            return self.snapshot()
        if not self._refresh_lock.acquire(blocking=False):
            return self.snapshot()
        try:
            if not force and self.last_checked and (time.time() - self.last_checked < RECHECK_SECONDS):
                return self.snapshot()
            with self._lock:
                self.status = "refreshing"
                self.last_error = None
            with self._open_url(LIBRARY_INDEX_PATH, timeout=12.0) as resp:
                raw = resp.read(MAX_INDEX_BYTES + 1)
            if len(raw) > MAX_INDEX_BYTES:
                raise ValueError("Online music library index exceeds maximum size")
            parsed_index = json.loads(raw.decode("utf-8"))
            rows = parse_library_index(parsed_index)
            now = time.time()
            tmp = self.cache_index_path.with_suffix(".tmp")
            tmp.write_text(
                json.dumps({"checked": now, "origin": self.origin, "index": parsed_index}, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            tmp.replace(self.cache_index_path)
            with self._lock:
                self._online_entries = {r["id"]: r for r in rows}
                self.last_checked = now
                self.status = "ready"
                self.last_error = None
        except Exception as exc:
            with self._lock:
                self.status = "offline"
                self.last_error = str(exc)
        finally:
            self._refresh_lock.release()
        return self.snapshot()

    def refresh_async(self, *, force: bool = False) -> None:
        if not self.enabled:
            return
        threading.Thread(
            target=self.refresh,
            kwargs={"force": force},
            name="ace-library-refresh",
            daemon=True,
        ).start()

    def resolve_audio_path(self, entry: dict[str, Any]) -> Path | None:
        audio = entry.get("audio")
        if not audio:
            return None
        digest = audio["sha256"]
        ext = audio["format"]
        # 1. Cached downloaded audio
        cached = self.cache_audio_dir / f"{digest}.{ext}"
        if cached.is_file() and cached.stat().st_size == audio["size"]:
            return cached
        # 2. Bundled showcase audio (matched by filename or digest)
        if self.bundled_dir:
            for candidate in (
                self.bundled_dir / "audio" / audio["filename"],
                self.bundled_dir / "audio" / f"{digest}.{ext}",
            ):
                if candidate.is_file() and candidate.stat().st_size == audio["size"]:
                    return candidate
        return None

    def _effective_entry(self, entry_id: str) -> dict[str, Any] | None:
        """Return the winning entry between bundled and online caches by revision."""
        with self._lock:
            bundled = self._bundled_entries.get(entry_id)
            online = self._online_entries.get(entry_id)
            if online is not None and (bundled is None or online["revision"] >= bundled["revision"]):
                return online
            return bundled

    def ensure_audio(self, entry_id: str) -> Path:
        """Return verified local path for a showcase audio entry, downloading if needed."""
        entry = self._effective_entry(entry_id)
        if not entry:
            raise ValueError(f"Unknown template/showcase id: {entry_id}")
        audio = entry.get("audio")
        if not audio:
            raise ValueError(f"Entry '{entry_id}' does not have an audio showcase file")

        existing = self.resolve_audio_path(entry)
        if existing is not None:
            return existing

        dest = self.cache_audio_dir / f"{audio['sha256']}.{audio['format']}"
        with self._open_url(audio["path"], timeout=60.0) as resp:
            with tempfile.NamedTemporaryFile(dir=self.cache_audio_dir, delete=False) as tmp:
                tmp_path = Path(tmp.name)
                total = 0
                h = hashlib.sha256()
                while chunk := resp.read(256 * 1024):
                    total += len(chunk)
                    if total > MAX_AUDIO_BYTES:
                        raise ValueError("Downloaded audio exceeds size limit")
                    tmp.write(chunk)
                    h.update(chunk)
        try:
            if total != audio["size"] or h.hexdigest() != audio["sha256"]:
                raise ValueError("Downloaded audio failed SHA-256 verification")
            tmp_path.replace(dest)
        except Exception:
            tmp_path.unlink(missing_ok=True)
            raise
        return dest

    def snapshot(self) -> dict[str, Any]:
        """Return merged library entries (online revisions override bundled IDs)."""
        with self._lock:
            merged: dict[str, tuple[dict[str, Any], str]] = {}
            for eid, row in self._bundled_entries.items():
                merged[eid] = (row, "bundled")
            for eid, row in self._online_entries.items():
                prev = merged.get(eid)
                if prev is None or row["revision"] >= prev[0]["revision"]:
                    source = "online+bundled" if prev is not None else "online"
                    merged[eid] = (row, source)

            items: list[dict[str, Any]] = []
            for row, source in merged.values():
                item = dict(row)
                item["source"] = source
                local_audio = self.resolve_audio_path(row)
                item["audio_local_path"] = str(local_audio) if local_audio else None
                item["audio_ready"] = local_audio is not None
                items.append(item)

            items.sort(
                key=lambda x: (
                    0 if x["kind"] == "showcase" else 1,
                    x.get("genre_index", 99),
                    0 if x.get("variant") == "generic" else 1,
                    x["id"],
                )
            )
            return {
                "origin": self.origin,
                "status": self.status,
                "last_checked": self.last_checked,
                "last_error": self.last_error,
                "online_count": len(self._online_entries),
                "bundled_count": len(self._bundled_entries),
                "entries": items,
            }


def build_extra_prompt_templates() -> list[dict[str, Any]]:
    """Curated additional prompt templates beyond the 8x2 audio showcase pairs."""
    return [
        {
            "id": "tpl-vocal-synthpop-en",
            "revision": 1,
            "kind": "template",
            "genre_index": 9,
            "genre_key": "vocal-pop",
            "genre": {"zh-CN": "人声流行 / 合成器流行", "en": "Vocal Synth-Pop"},
            "title": {"zh-CN": "霓虹海岸 · 英文女声合成器流行", "en": "Neon Coast · Female Vocal Synth-Pop"},
            "summary": {
                "zh-CN": "带完整 [Verse]/[Chorus] 分段结构的英文人声流行模板，展示 ACE Music 的人声演唱能力。",
                "en": "Structured English vocal pop template with [Verse] and [Chorus] arrangement tags.",
            },
            "accent": "#f43f5e",
            "variant": "vocal",
            "tags": ["Vocal", "Synth-Pop", "Female Voice", "118 BPM"],
            "prompt": (
                "Modern sparkling synth-pop with bright expressive female lead vocals, lush stacked "
                "chorus harmonies, punchy sidechained kick and crisp snare, warm analog bassline, "
                "shimmering arpeggiated synths, polished radio mix."
            ),
            "lyrics": (
                "[Intro - Shimmering Synth Arpeggio, Soft Kick]\n\n"
                "[Verse 1 - Bright Female Vocal, Warm Bass]\n"
                "City lights are melting into silver rain\n"
                "Every midnight echo calls your name\n\n"
                "[Chorus - Full Synth-Pop Arrangement, Stacked Harmonies]\n"
                "Stay with me until the neon fades to gold\n"
                "Dancing on the skyline, never growing old\n\n"
                "[Outro - Synth Tail Fades]"
            ),
            "instrumental": False,
            "duration": 45,
            "bpm": 118,
            "keyscale": "A major",
            "timesignature": 4,
            "seed": 5101,
            "author": "SG-03 Tape Deck",
            "license": "FSL-1.1-MIT",
        },
        {
            "id": "tpl-vocal-guofeng-zh",
            "revision": 1,
            "kind": "template",
            "genre_index": 10,
            "genre_key": "vocal-pop",
            "genre": {"zh-CN": "中文人声 · 国风抒情", "en": "Mandarin Guofeng Ballad"},
            "title": {"zh-CN": "青石小巷 · 中文温柔女声古风", "en": "Rainy Alley · Mandarin Guofeng Vocal"},
            "summary": {
                "zh-CN": "中式古风抒情流行模板，英文声音描述 + 中文歌词分段标签，清晰人声与古筝竹笛交织。",
                "en": "Mandarin vocal guofeng ballad combining English production tags with Chinese lyrics.",
            },
            "accent": "#fb7185",
            "variant": "vocal",
            "tags": ["中文人声", "古风", "Guzheng", "Ballad"],
            "prompt": (
                "Gentle Chinese guofeng pop ballad, clear tender Mandarin female vocal, delicate "
                "guzheng arpeggios, soft bamboo dizi flute fills, warm strings and subtle modern "
                "acoustic drums, cinematic emotional atmosphere."
            ),
            "lyrics": (
                "[Intro - Guzheng and Bamboo Flute]\n\n"
                "[Verse 1 - Tender Female Vocal, Sparse Guzheng]\n"
                "青石小巷细雨轻落屋檐\n"
                "一盏灯火照亮旧日诗篇\n\n"
                "[Chorus - Full Strings, Emotional Female Vocal]\n"
                "风过竹林吹散几度流年\n"
                "清歌一曲留驻山水之间\n\n"
                "[Outro - Solo Flute Fades]"
            ),
            "instrumental": False,
            "duration": 45,
            "bpm": 76,
            "keyscale": "G major",
            "timesignature": 4,
            "seed": 5102,
            "author": "SG-03 Tape Deck",
            "license": "FSL-1.1-MIT",
        },
        {
            "id": "tpl-8bit-boss-battle",
            "revision": 1,
            "kind": "template",
            "genre_index": 1,
            "genre_key": "8bit-bgm",
            "genre": {"zh-CN": "8-bit 游戏 BGM", "en": "8-bit Chiptune Game BGM"},
            "title": {"zh-CN": "像素 Boss 战 · 高燃 8-bit 疾走曲", "en": "Pixel Boss Battle · High-Energy 8-bit"},
            "summary": {
                "zh-CN": "适合动作/RPG 像素游戏 Boss 战的快节奏 152 BPM Chiptune，双声部方波对位与紧张琶音。",
                "en": "High-tempo 152 BPM chiptune boss battle theme with frantic square-wave countermelodies.",
            },
            "accent": "#22c55e",
            "variant": "custom",
            "tags": ["8-bit", "Boss Theme", "152 BPM", "Action RPG"],
            "prompt": (
                "Intense high-energy 8-bit NES boss battle chiptune music, rapid dual square-wave "
                "lead harmonies, driving galloping triangle bass, frantic minor-key arpeggios, "
                "snappy noise channel snare and hi-hat rolls, heroic urgent video game tension, instrumental."
            ),
            "lyrics": "",
            "instrumental": True,
            "duration": 30,
            "bpm": 152,
            "keyscale": "E minor",
            "timesignature": 4,
            "seed": 5103,
            "author": "SG-03 Tape Deck",
            "license": "FSL-1.1-MIT",
        },
        {
            "id": "tpl-bossa-nova-sunset",
            "revision": 1,
            "kind": "template",
            "genre_index": 11,
            "genre_key": "bossa-nova",
            "genre": {"zh-CN": "波萨诺瓦 / 轻爵士", "en": "Bossa Nova Lounge"},
            "title": {"zh-CN": "海风午后 · 尼龙吉他波萨诺瓦", "en": "Coastal Breeze · Nylon Guitar Bossa Nova"},
            "summary": {
                "zh-CN": "慵懒阳光的海边咖啡馆波萨诺瓦，尼龙弦吉他切分和弦、轻柔沙锤与温暖电钢琴。",
                "en": "Sunlit coastal bossa nova with syncopated nylon guitar, soft shaker, and warm Rhodes.",
            },
            "accent": "#06b6d4",
            "variant": "custom",
            "tags": ["Bossa Nova", "Nylon Guitar", "Lounge", "Sunny"],
            "prompt": (
                "Warm sunlit Brazilian bossa nova instrumental, syncopated nylon-string acoustic "
                "guitar chords, soft rim-click percussion and gentle shaker groove, smooth upright "
                "bass, mellow Rhodes electric piano melody, breezy seaside café mood, instrumental."
            ),
            "lyrics": "",
            "instrumental": True,
            "duration": 30,
            "bpm": 112,
            "keyscale": "F major",
            "timesignature": 4,
            "seed": 5104,
            "author": "SG-03 Tape Deck",
            "license": "FSL-1.1-MIT",
        },
        {
            "id": "tpl-felt-piano-minimal",
            "revision": 1,
            "kind": "template",
            "genre_index": 12,
            "genre_key": "minimal-piano",
            "genre": {"zh-CN": "极简独奏钢琴", "en": "Minimalist Felt Piano"},
            "title": {"zh-CN": "晨光微尘 · 近场毛毡钢琴独奏", "en": "Morning Dust · Intimate Felt Piano Solo"},
            "summary": {
                "zh-CN": "治愈系近距离拾音毛毡钢琴独奏，带细腻的机械琴键呼吸感，适合视频配乐与冥想。",
                "en": "Close-miked felt upright piano solo with tender harmonies and intimate room warmth.",
            },
            "accent": "#a78bfa",
            "variant": "ambient",
            "tags": ["Felt Piano", "Minimalist", "Cinematic", "Calm"],
            "prompt": (
                "Intimate minimalist solo felt upright piano, close-miked soft hammer tone with "
                "gentle mechanical warmth, tender melancholic Neo-classical arpeggios and spacious "
                "sustained chords, warm natural wooden room resonance, peaceful cinematic mood, instrumental."
            ),
            "lyrics": "",
            "instrumental": True,
            "duration": 30,
            "bpm": 72,
            "keyscale": "D major",
            "timesignature": 3,
            "seed": 5105,
            "author": "SG-03 Tape Deck",
            "license": "FSL-1.1-MIT",
        },
        {
            "id": "tpl-deep-house-groove",
            "revision": 1,
            "kind": "template",
            "genre_index": 13,
            "genre_key": "electronic-house",
            "genre": {"zh-CN": "电子舞曲 / Deep House", "en": "Melodic Deep House"},
            "title": {"zh-CN": "午夜律动 · 旋律 Deep House", "en": "Midnight Pulse · Melodic Deep House"},
            "summary": {
                "zh-CN": "122 BPM 现代旋律 Deep House，饱满四拍底鼓、温暖拨弦合成器与宽阔氛围铺底。",
                "en": "122 BPM melodic deep house with warm four-on-the-floor kick, plucky synths, and wide pads.",
            },
            "accent": "#3b82f6",
            "variant": "custom",
            "tags": ["Deep House", "Electronic", "122 BPM", "Club"],
            "prompt": (
                "Smooth melodic deep house electronic instrumental, warm punchy four-on-the-floor "
                "kick drum, crisp shuffled hi-hats, deep rolling sub bassline, filtered analog "
                "pluck chords with lush stereo delay and atmospheric pad swells, modern club mix, instrumental."
            ),
            "lyrics": "",
            "instrumental": True,
            "duration": 30,
            "bpm": 122,
            "keyscale": "C minor",
            "timesignature": 4,
            "seed": 5106,
            "author": "SG-03 Tape Deck",
            "license": "FSL-1.1-MIT",
        },
    ]
