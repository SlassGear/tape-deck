"""Curated music style presets and the 8-genre A/B showcase suite."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any


@dataclass(frozen=True)
class StylePreset:
    key: str
    name_zh: str
    name_en: str
    accent: str
    default_bpm: int
    default_key: str
    generic_prompt: str
    ambient_prompt: str
    tags: tuple[str, ...]


STYLE_PRESETS: tuple[StylePreset, ...] = (
    StylePreset(
        key="8bit-bgm",
        name_zh="8-bit 游戏 BGM",
        name_en="8-bit Chiptune Game BGM",
        accent="#22c55e",
        default_bpm=128,
        default_key="C major",
        generic_prompt=(
            "Classic upbeat 8-bit chiptune video game background music with NES square wave "
            "lead melody, bouncy triangle wave bassline, fast arpeggiated chords, and crisp "
            "retro noise percussion, playful adventure energy, instrumental."
        ),
        ambient_prompt=(
            "Nostalgic twilight 8-bit pixel RPG town theme, gentle shimmering pulse-wave "
            "arpeggios drifting over a warm triangle wave bass and soft filtered chiptune pads, "
            "delicate bell-like high chip plucks evoking lantern-lit cobblestone streets at dusk, "
            "spacious subtle retro reverb, calm wistful atmospheric game ambience, instrumental."
        ),
        tags=("Chiptune", "NES", "Retro Game", "Pixel RPG"),
    ),
    StylePreset(
        key="lofi-chill",
        name_zh="Lofi 音乐",
        name_en="Lo-fi Chillhop & Study Beats",
        accent="#f59e0b",
        default_bpm=78,
        default_key="F major",
        generic_prompt=(
            "Chill lo-fi hip hop instrumental beat with warm dusty Rhodes electric piano "
            "jazz chords, mellow boom-bap drums, soft vinyl crackle, and smooth rounded bass, "
            "relaxed study vibe, instrumental."
        ),
        ambient_prompt=(
            "Late-night rain-drenched Tokyo window lo-fi ambient beat, distant muffled Rhodes "
            "maj7 voicings steeped in gentle tape wow-and-flutter and warm spring reverb, "
            "feather-light brushed dusty snare and hushed sub pulse, soft rain-like vinyl hiss "
            "and dreamy nocturnal haze, deeply meditative late-night atmosphere, instrumental."
        ),
        tags=("Lo-fi", "Chillhop", "Rhodes", "Vinyl"),
    ),
    StylePreset(
        key="cyberpunk-synthwave",
        name_zh="赛博朋克合成器波",
        name_en="Cyberpunk Synthwave",
        accent="#ec4899",
        default_bpm=108,
        default_key="D minor",
        generic_prompt=(
            "Retro 1980s synthwave electronic instrumental with analog sawtooth arpeggios, "
            "punchy gated-reverb snare drums, driving pulsing synth bass, and soaring bright "
            "lead synthesizer, energetic neon night drive, instrumental."
        ),
        ambient_prompt=(
            "Rain-slicked neon midnight cyberpunk dreamwave, lush slow-breathing analog Juno "
            "pads drifting through cavernous hall reverb, warm tape-saturated sub bass swells, "
            "distant hypnotic arpeggio pulses and restrained deep electronic kick, hazy "
            "noir sci-fi metropolis atmosphere, cinematic nocturnal ambience, instrumental."
        ),
        tags=("Synthwave", "Cyberpunk", "Analog Synth", "Dreamwave"),
    ),
    StylePreset(
        key="cinematic-orchestral",
        name_zh="史诗电影管弦乐",
        name_en="Cinematic Orchestral Score",
        accent="#6366f1",
        default_bpm=84,
        default_key="A minor",
        generic_prompt=(
            "Epic cinematic orchestral film soundtrack with sweeping string sections, heroic "
            "French horn and brass fanfare, resonant timpani drums, and grand dramatic crescendos, "
            "wide concert hall mix, instrumental."
        ),
        ambient_prompt=(
            "Vast ethereal Nordic mountain-mist orchestral ambience, slowly blooming low cellos "
            "and shimmering sul-tasto high violins, distant solitary French horn calls echoing "
            "across a snow-veiled valley, delicate celesta droplets and expansive warm hall "
            "resonance, serene awe-inspiring atmospheric cinema score, instrumental."
        ),
        tags=("Orchestral", "Film Score", "Strings", "Cinematic"),
    ),
    StylePreset(
        key="cafe-jazz",
        name_zh="爵士咖啡馆",
        name_en="Cool Café Jazz Trio",
        accent="#eab308",
        default_bpm=92,
        default_key="B♭ major",
        generic_prompt=(
            "Smooth café jazz trio instrumental featuring warm acoustic grand piano chords and "
            "melodic improvisation, steady walking upright double bass, and soft brushed snare "
            "drums, cozy swing groove, instrumental."
        ),
        ambient_prompt=(
            "Midnight candlelit rainy bistro ambient cool jazz, sparse introspective felt-piano "
            "and warm Rhodes voicings floating over slow breathing upright bass harmonics, "
            "whisper-soft cymbal swells and gentle brushed ride shimmer, intimate vintage "
            "tube-mic room ambience, smoky tranquil late-night mood, instrumental."
        ),
        tags=("Jazz Trio", "Felt Piano", "Upright Bass", "Nocturnal"),
    ),
    StylePreset(
        key="guofeng-traditional",
        name_zh="国风古韵器乐",
        name_en="Chinese Traditional Guofeng",
        accent="#ef4444",
        default_bpm=76,
        default_key="D major",
        generic_prompt=(
            "Traditional Chinese instrumental guofeng music with expressive plucked guzheng "
            "arpeggios, clear bamboo dizi flute melody, gentle lyrical erhu strings, and light "
            "wooden percussion, graceful classical eastern mood, instrumental."
        ),
        ambient_prompt=(
            "Misty Jiangnan bamboo courtyard ambient guofeng, unhurried resonant guzheng "
            "harmonics decaying naturally into temple hall reverb, breathy airy xiao flute "
            "phrases weaving gently over a warm low cello drone and delicate wind-chime ripples, "
            "serene ink-wash painting atmosphere at dawn, contemplative ambience, instrumental."
        ),
        tags=("Guofeng", "Guzheng", "Xiao Flute", "Zen"),
    ),
    StylePreset(
        key="acoustic-folk",
        name_zh="原声民谣指弹",
        name_en="Acoustic Indie Folk",
        accent="#14b8a6",
        default_bpm=96,
        default_key="G major",
        generic_prompt=(
            "Warm acoustic indie folk instrumental with crisp fingerpicked steel-string guitar, "
            "gentle mandolin counterpoint, soft shaker rhythm, and warm acoustic bass, bright "
            "earthy organic studio mix, instrumental."
        ),
        ambient_prompt=(
            "Golden-hour forest cabin atmospheric acoustic folk, intimate close-miked nylon "
            "and steel fingerstyle guitar bathed in sunlit natural wooden room bloom, soft "
            "swelling ambient pad undertones and distant airy harmonium drone, delicate fret "
            "warmth, peaceful restorative nature atmosphere, instrumental."
        ),
        tags=("Indie Folk", "Fingerstyle Guitar", "Organic", "Warm"),
    ),
    StylePreset(
        key="space-ambient",
        name_zh="深空电子氛围",
        name_en="Deep Space Electronic Ambient",
        accent="#38bdf8",
        default_bpm=68,
        default_key="E minor",
        generic_prompt=(
            "Relaxing ambient electronic instrumental music with soft evolving synthesizer pads, "
            "gentle crystalline melodic chimes, subtle warm bass pulse, and wide dreamy stereo "
            "reverb, calm floating mood, instrumental."
        ),
        ambient_prompt=(
            "Weightless deep-space orbital drift ambient soundscape, glacial granular glass-pad "
            "harmonies slowly morphing over warm analog sub-harmonic drones, crystalline "
            "micro-arpeggio starlight textures suspended in infinite cathedral-like stereo space, "
            "no percussion, pure immersive cosmic stillness, instrumental."
        ),
        tags=("Space Ambient", "Soundscape", "Granular Pads", "Cosmic"),
    ),
)

PRESET_BY_KEY: dict[str, StylePreset] = {p.key: p for p in STYLE_PRESETS}


def build_showcase_manifest(duration: int = 30, audio_format: str = "mp3") -> dict[str, Any]:
    """Build the 8-genre x 2-prompt (generic vs customized ambient) showcase manifest."""
    tracks: list[dict[str, Any]] = []
    base_seed = 4200
    for idx, preset in enumerate(STYLE_PRESETS, start=1):
        # 1. Generic prompt track
        tracks.append(
            {
                "id": f"{idx:02d}-{preset.key}-generic",
                "genre_index": idx,
                "genre_key": preset.key,
                "genre_zh": preset.name_zh,
                "genre_en": preset.name_en,
                "accent": preset.accent,
                "tags": list(preset.tags),
                "variant": "generic",
                "variant_label_zh": "通用提示词",
                "variant_label_en": "Generic Prompt",
                "title": f"{preset.name_zh} · 通用提示词",
                "prompt": preset.generic_prompt,
                "duration": duration,
                "bpm": preset.default_bpm,
                "keyscale": preset.default_key,
                "timesignature": 4,
                "seed": base_seed + idx * 10 + 1,
                "format": audio_format,
                "filename": f"{idx:02d}_{preset.key}_generic.{audio_format}",
            }
        )
        # 2. Customized ambient/atmospheric prompt track
        ambient_bpm = max(60, preset.default_bpm - 14)
        tracks.append(
            {
                "id": f"{idx:02d}-{preset.key}-ambient",
                "genre_index": idx,
                "genre_key": preset.key,
                "genre_zh": preset.name_zh,
                "genre_en": preset.name_en,
                "accent": preset.accent,
                "tags": list(preset.tags) + ["Atmospheric"],
                "variant": "ambient",
                "variant_label_zh": "定制氛围提示词",
                "variant_label_en": "Custom Ambient Prompt",
                "title": f"{preset.name_zh} · 定制氛围提示词",
                "prompt": preset.ambient_prompt,
                "duration": duration,
                "bpm": ambient_bpm,
                "keyscale": preset.default_key,
                "timesignature": 4,
                "seed": base_seed + idx * 10 + 2,
                "format": audio_format,
                "filename": f"{idx:02d}_{preset.key}_ambient.{audio_format}",
            }
        )

    return {
        "title": "ACE Music V1 Flash · 8 大音乐类型双提示词对比评测",
        "model": "ACE-Music/ACE-Music-V1-Flash",
        "duration_default": duration,
        "audio_format": audio_format,
        "tracks": tracks,
    }
