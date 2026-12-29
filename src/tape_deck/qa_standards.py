"""Single Source of Truth for Tape Deck V8.7 In-App QA Standards & Empirical Reference Benchmarks.

Zero-external-dependency module exposing:
- ``QA_REFERENCE_BENCHMARKS``: bilingual (``zh-CN`` / ``en``) measured empirical
  baselines for 1990 NES 2A03 hardware, Tape Deck's True 5-ch NES 2A03 synth,
  legacy AI bleed samples, the 45-instrumental-track ABC corpus distribution,
  and 3-domain threshold specs (``standard_music``, ``chiptune_hardware``, ``film_sfx``).
- ``build_qa_inspection_payload(qa_result)``: transforms any evaluated QA dict
  (from ``evaluate_track()`` or ``evaluate_track_record_qa()``) into self-explanatory
  bilingual check cards (``checks``) and normalized spectral band bars (``spectral_bars``).
"""

from __future__ import annotations

from copy import deepcopy
from typing import Any

from .qa_chiptune import PURITY_PROFILES

QA_STANDARDS_VERSION = "8.7"

# ---------------------------------------------------------------------------
# 1. Empirical Reference Benchmarks & 3-Domain Threshold Specs (Bilingual)
# ---------------------------------------------------------------------------
QA_REFERENCE_BENCHMARKS: dict[str, Any] = {
    "version": QA_STANDARDS_VERSION,
    "chiptune_hardware_baselines": [
        {
            "id": "nes-1990-stage1",
            "category": "hardware_reference",
            "label_zh": "真 1990 NES 2A03 · Stage 1 (实测硬件参考)",
            "label_en": "1990 NES 2A03 · Stage 1 (Measured Hardware Ref)",
            "sub_20_75_pct": 2.3,
            "kick_35_95_pct": 2.8,
            "kick_spike": 0.126,
            "side_ratio": 0.000,
            "tri_95_250_pct": 58.4,
            "hf_sfm_burst": 0.393,
            "score": 100.0,
            "grade": "S",
            "status": "ok",
            "passed": True,
            "verdict_zh": "100.0 S · 真机标杆",
            "verdict_en": "100.0 S · Hardware Gold",
        },
        {
            "id": "nes-1990-boss",
            "category": "hardware_reference",
            "label_zh": "真 1990 NES 2A03 · Boss 战 (实测硬件参考)",
            "label_en": "1990 NES 2A03 · Boss Theme (Measured Hardware Ref)",
            "sub_20_75_pct": 2.2,
            "kick_35_95_pct": 3.1,
            "kick_spike": 0.119,
            "side_ratio": 0.000,
            "tri_95_250_pct": 53.3,
            "hf_sfm_burst": 0.336,
            "score": 100.0,
            "grade": "S",
            "status": "ok",
            "passed": True,
            "verdict_zh": "100.0 S · 真机标杆",
            "verdict_en": "100.0 S · Hardware Gold",
        },
        {
            "id": "nes-2a03-synth-stage1",
            "category": "hardware_synth",
            "label_zh": "真 5 通道 NES 2A03 合成 · Stage 1 (Tape Deck)",
            "label_en": "True 5-ch NES 2A03 Synth · Stage 1 (Tape Deck)",
            "sub_20_75_pct": 0.2,
            "kick_35_95_pct": 0.8,
            "kick_spike": 0.090,
            "side_ratio": 0.000,
            "tri_95_250_pct": 64.9,
            "hf_sfm_burst": 0.445,
            "score": 100.0,
            "grade": "S",
            "status": "ok",
            "passed": True,
            "verdict_zh": "100.0 S · 纯净通过",
            "verdict_en": "100.0 S · Pure PASS",
        },
        {
            "id": "old-k1-ai",
            "category": "ai_bleed_example",
            "label_zh": "旧版 AI · K1 样例 (底鼓瞬态 + 立体声渗入)",
            "label_en": "Old K1 AI Sample (Kick Spike & Stereo Bleed)",
            "sub_20_75_pct": 3.1,
            "kick_35_95_pct": 6.5,
            "kick_spike": 0.210,
            "side_ratio": 0.185,
            "tri_95_250_pct": 44.6,
            "hf_sfm_burst": 0.511,
            "score": 76.9,
            "grade": "B",
            "status": "fail",
            "passed": False,
            "verdict_zh": "76.9 B · FAIL (拦截)",
            "verdict_en": "76.9 B · FAIL (Blocked)",
        },
        {
            "id": "old-k2-ai",
            "category": "ai_bleed_example",
            "label_zh": "旧版 AI · K2 样例 (重度现代底鼓 + 宽混响)",
            "label_en": "Old K2 AI Sample (Heavy Modern Kick & Wide Stereo)",
            "sub_20_75_pct": 14.2,
            "kick_35_95_pct": 21.6,
            "kick_spike": 0.227,
            "side_ratio": 0.244,
            "tri_95_250_pct": 30.2,
            "hf_sfm_burst": 0.414,
            "score": 28.0,
            "grade": "F",
            "status": "fail",
            "passed": False,
            "verdict_zh": "28.0 F · FAIL (拦截)",
            "verdict_en": "28.0 F · FAIL (Blocked)",
        },
        {
            "id": "drumless-3ch-baseline",
            "category": "advisory_example",
            "label_zh": "无鼓 3 通道基线 (仅 LFSR 缺失非阻断提醒)",
            "label_en": "Drumless 3-ch Baseline (LFSR Advisory Warning Only)",
            "sub_20_75_pct": 0.1,
            "kick_35_95_pct": 0.6,
            "kick_spike": 0.067,
            "side_ratio": 0.000,
            "tri_95_250_pct": 71.8,
            "hf_sfm_burst": 0.060,
            "score": 100.0,
            "grade": "S",
            "status": "warning",
            "passed": True,
            "verdict_zh": "100.0 S · 仅提醒 (WARNING)",
            "verdict_en": "100.0 S · Advisory WARNING",
        },
    ],
    "abc_corpus_reference": {
        "sample_size": 45,
        "title": {
            "zh-CN": "45 首纯器乐 ABC 总谱语料实测分布",
            "en": "45-Instrumental-Track ABC Corpus Empirical Distribution",
        },
        "summary": {
            "zh-CN": (
                "基于 45 首成品纯器乐 ABC 总谱实测分位数标定；ABC 反单调规则严格为"
                "非阻断 WARNING 提醒（扣分上限 -6.0 分，绝不触发硬否决或压低评级），"
                "并自动豁免 drone / ambient / ritual / zen 与影视 SFX，循环模式放宽至 ≥25% / <6×。"
            ),
            "en": (
                "Calibrated on 45 verified instrumental ABC scores. Anti-monotony checks are strictly "
                "non-blocking WARNING advisories (capped at -6.0 pts, never fatal or grade-capping), "
                "exempt drone/ambient/ritual/zen & SFX, and relax to >=25% unique bars / <6x repeats in loop mode."
            ),
        },
        "metrics": {
            "unique_chords": {
                "label_zh": "和弦种类 (unique_chords)",
                "label_en": "Unique Chords",
                "p10": 1,
                "p25": 3,
                "median": 5,
                "p75": 7,
                "advisory_min": 2,
                "threshold_zh": "提醒 ≥ 2 种（≥12 和弦标记时）",
                "threshold_en": "Advisory ≥ 2 (when ≥12 chord markings)",
            },
            "unique_bar_ratio": {
                "label_zh": "不重复小节率 (unique_bar_ratio)",
                "label_en": "Unique Bar Ratio",
                "p10": 22.9,
                "p25": 41.9,
                "median": 64.4,
                "p75": 86.8,
                "unit": "%",
                "advisory_min": 35.0,
                "loop_advisory_min": 25.0,
                "threshold_zh": "提醒 ≥ 35%（循环模式 ≥ 25%）",
                "threshold_en": "Advisory ≥ 35% (≥ 25% in loop mode)",
            },
            "dead_air_rest_ratio": {
                "label_zh": "空拍小节率 (dead_air_rest_ratio)",
                "label_en": "Dead-Air Rest Ratio",
                "median": 7.5,
                "p90": 20.0,
                "unit": "%",
                "advisory_max": 25.0,
                "threshold_zh": "提醒 ≤ 25%（单小节休止 ≥ 50% 拍）",
                "threshold_en": "Advisory ≤ 25% (bars with ≥ 50% rest)",
            },
            "max_2bar_loop_repeats": {
                "label_zh": "同 2 小节最高重复 (max_2bar_loop_repeats)",
                "label_en": "Max 2-Bar Cell Repeats",
                "advisory_lt": 4,
                "loop_advisory_lt": 6,
                "unit": "×",
                "threshold_zh": "提醒 < 4×（循环模式 < 6×）",
                "threshold_en": "Advisory < 4× (< 6× in loop mode)",
            },
        },
        "examples": [
            {
                "id": "k1-diverse-ref",
                "label_zh": "K1 佳作对比（多和弦递进 · 无警告）",
                "label_en": "K1 Reference (Multi-Chord Progression · Clean)",
                "unique_chords": 5,
                "unique_bar_ratio_pct": 61.1,
                "dead_air_rest_ratio_pct": 0.0,
                "max_2bar_loop_repeats": 2,
                "status": "ok",
                "summary_zh": "5 种和弦 · 61.1% 不重复小节 · 2× 重复",
                "summary_en": "5 chords · 61.1% unique bars · 2× repeat",
            },
            {
                "id": "k2-monotony-ref",
                "label_zh": "K2 单调样例（单和弦循环与空拍偏多 · WARNING）",
                "label_en": "K2 Monotony Sample (Single Chord & Rest-Heavy · WARNING)",
                "unique_chords": 1,
                "unique_bar_ratio_pct": 22.9,
                "dead_air_rest_ratio_pct": 28.6,
                "max_2bar_loop_repeats": 6,
                "status": "warning",
                "summary_zh": "1 种和弦 · 22.9% 不重复小节 · 28.6% 空拍小节",
                "summary_en": "1 chord · 22.9% unique bars · 28.6% dead-air rest",
            },
        ],
    },
    "domain_threshold_specs": {
        "standard_music": {
            "domain": "standard_music",
            "title": {
                "zh-CN": "Domain 1 · 常规音乐 (Standard Music)",
                "en": "Domain 1 · Standard Music",
            },
            "rubric": {
                "zh-CN": "100 分制：乐理与硬参数 (30) + 音频工程保真 (25) + 语义与 ONNX 对齐 (25) + 声学画像 (20)",
                "en": "100-pt rubric: Plan Adherence (30) + Audio Fidelity (25) + Semantic & ONNX Alignment (25) + Acoustic Profile (20)",
            },
            "metrics": [
                {
                    "id": "abc_melody_collapse",
                    "label_zh": "ABC 旋律塌缩检测",
                    "label_en": "ABC Melody Collapse",
                    "threshold_zh": "禁止空轨/≤2音高类/单音连奏塌缩",
                    "threshold_en": "No empty voice, ≤2 pitch classes, or monotone chug collapse",
                    "severity": "hard_gate",
                    "reference_zh": "硬否决红线：触发即扣 12 分并封顶 79.9 C",
                    "reference_en": "Hard veto: -12 pts & capped at 79.9 C",
                },
                {
                    "id": "eng_clipping",
                    "label_zh": "削波率 Clip",
                    "label_en": "Clipping Ratio",
                    "threshold_zh": "0.00%（满分 ≤ 0.20%）",
                    "threshold_en": "0.00% (full credit ≤ 0.20%)",
                    "severity": "hard_gate",
                    "reference_zh": "无失真基准: 0.00%",
                    "reference_en": "Clean Ref: 0.00%",
                },
                {
                    "id": "eng_rms",
                    "label_zh": "响度 RMS",
                    "label_en": "Loudness RMS",
                    "threshold_zh": "-24 ~ -10 dBFS（满分 -26 ~ -6.5 dBFS）",
                    "threshold_en": "-24 to -10 dBFS (full credit -26 to -6.5 dBFS)",
                    "severity": "advisory_warning",
                    "reference_zh": "工作室母带: -18 ~ -14 dBFS",
                    "reference_en": "Studio Master: -18 to -14 dBFS",
                },
                {
                    "id": "eng_crest",
                    "label_zh": "动态峰值 Crest",
                    "label_en": "Crest Factor",
                    "threshold_zh": "≥ 8.0 dB（健康范围 5.5–24.5 dB）",
                    "threshold_en": "≥ 8.0 dB (healthy 5.5–24.5 dB)",
                    "severity": "advisory_warning",
                    "reference_zh": "自然动态: 12–18 dB",
                    "reference_en": "Natural Dynamics: 12–18 dB",
                },
                {
                    "id": "ac_modal_fit",
                    "label_zh": "调式色度贴合",
                    "label_en": "Modal Chroma Fit",
                    "threshold_zh": "≥ 35%（低于此值扣 2.0 分）",
                    "threshold_en": "≥ 35% (-2.0 pts if below on ≥15s tracks)",
                    "severity": "advisory_warning",
                    "reference_zh": "强调性基准: 55–85%",
                    "reference_en": "Strong Tonality: 55–85%",
                },
                {
                    "id": "ac_stereo_width",
                    "label_zh": "声场宽度",
                    "label_en": "Stereo Width",
                    "threshold_zh": "≥ 0.04（宽立体声曲风）",
                    "threshold_en": "≥ 0.04 (stereo-wide genres)",
                    "severity": "advisory_warning",
                    "reference_zh": "自然立体声: 0.12–0.45",
                    "reference_en": "Natural Stereo: 0.12–0.45",
                },
                {
                    "id": "abc_anti_monotony",
                    "label_zh": "ABC 反单调四项检查",
                    "label_en": "ABC Anti-Monotony 4-Metric Check",
                    "threshold_zh": "和弦≥2 · 不重复≥35%(循环25%) · 空拍≤25% · 2小节<4×(循环6×)",
                    "threshold_en": "Chords≥2 · Unique≥35%(25% loop) · Rest≤25% · 2-Bar<4×(6× loop)",
                    "severity": "advisory_warning",
                    "reference_zh": "45首语料中位: 5和弦 / 64.4%不重复 / 7.5%空拍",
                    "reference_en": "45-Track Median: 5 chords / 64.4% unique / 7.5% rest",
                },
            ],
        },
        "chiptune_hardware": {
            "domain": "chiptune_hardware",
            "title": {
                "zh-CN": "Domain 2 · 复古芯片硬件纯净度 (Chiptune Hardware)",
                "en": "Domain 2 · Chiptune Hardware Purity",
            },
            "rubric": {
                "zh-CN": "4 维 100 分纯净度（底鼓能量 30 + 低频瞬态 30 + 单声道纯度 20 + ONNX/Prompt 20）+ 第 5 传感 LFSR 噪声鼓提醒",
                "en": "4-D 100-pt purity (Sub-Kick 30 + Transient 30 + Mono 20 + ONNX/Prompt 20) + 5th HF LFSR percussion advisory",
            },
            "metrics": [
                {
                    "id": "chip_sub_20_75",
                    "label_zh": "20–75 Hz 底鼓能量",
                    "label_en": "20–75 Hz Sub-Kick Energy",
                    "threshold_zh": "≤ 5.0% (NES) · ≤ 6.0% (DMG) · ≤ 12.0% (融合)",
                    "threshold_en": "≤ 5.0% (NES) · ≤ 6.0% (DMG) · ≤ 12.0% (Hybrid)",
                    "severity": "hard_gate",
                    "reference_zh": "真 1990 NES: 2.2–2.3%",
                    "reference_en": "1990 NES Ref: 2.2–2.3%",
                },
                {
                    "id": "chip_kick_35_95",
                    "label_zh": "35–95 Hz 底鼓主体",
                    "label_en": "35–95 Hz Kick Body",
                    "threshold_zh": "≤ 8.0% (NES) · ≤ 10.0% (DMG) · ≤ 18.0% (融合)",
                    "threshold_en": "≤ 8.0% (NES) · ≤ 10.0% (DMG) · ≤ 18.0% (Hybrid)",
                    "severity": "hard_gate",
                    "reference_zh": "真 1990 NES: 2.8–3.1%",
                    "reference_en": "1990 NES Ref: 2.8–3.1%",
                },
                {
                    "id": "chip_kick_spike",
                    "label_zh": "低频底鼓瞬态 spike",
                    "label_en": "Low-Freq Kick Spike",
                    "threshold_zh": "≤ 0.170 (NES) · ≤ 0.190 (DMG) · ≤ 0.280 (融合)",
                    "threshold_en": "≤ 0.170 (NES) · ≤ 0.190 (DMG) · ≤ 0.280 (Hybrid)",
                    "severity": "hard_gate",
                    "reference_zh": "真 1990 NES: 0.119–0.126",
                    "reference_en": "1990 NES Ref: 0.119–0.126",
                },
                {
                    "id": "chip_side_mid",
                    "label_zh": "单声道宽度 side/mid",
                    "label_en": "Mono Purity (side/mid)",
                    "threshold_zh": "≤ 0.050 (严格单声道) · 融合模式放宽 (≤ 0.65)",
                    "threshold_en": "≤ 0.050 (strict mono) · Hybrid relaxed (≤ 0.65)",
                    "severity": "hard_gate",
                    "reference_zh": "真 1990 NES: 0.000",
                    "reference_en": "1990 NES Ref: 0.000",
                },
                {
                    "id": "chip_lfsr_sfm",
                    "label_zh": "LFSR 军鼓/踩镲 sfm_burst",
                    "label_en": "LFSR Noise Perc (sfm_burst)",
                    "threshold_zh": "≥ 0.20 且 hi_spike ≥ 0.045（仅 WARNING，永不拦截）",
                    "threshold_en": "≥ 0.20 & hi_spike ≥ 0.045 (WARNING-only, never fatal)",
                    "severity": "advisory_warning",
                    "reference_zh": "真 1990 NES: 0.34–0.39 · 0鼓: 0.05",
                    "reference_en": "1990 NES: 0.34–0.39 · Drumless: 0.05",
                },
            ],
        },
        "film_sfx": {
            "domain": "film_sfx",
            "title": {
                "zh-CN": "Domain 3 · 影视短音效 (Film SFX)",
                "en": "Domain 3 · Film SFX",
            },
            "rubric": {
                "zh-CN": "100 分制：时长适配 (25) + 信号质量 (25) + 频谱特征 (25) + 包络瞬态 (25)",
                "en": "100-pt rubric: Duration Fit (25) + Signal Quality (25) + Spectral Fit (25) + Envelope Fit (25)",
            },
            "metrics": [
                {
                    "id": "sfx_duration_fit",
                    "label_zh": "SFX 时长适配",
                    "label_en": "SFX Duration Fit",
                    "threshold_zh": "0.25s ~ max(1.25×目标, 目标+0.75s)，强制 abc=False",
                    "threshold_en": "0.25s to max(1.25× target, target+0.75s), abc=False enforced",
                    "severity": "hard_gate",
                    "reference_zh": "影视剪辑窗: 1.5–6.0s（-45 dBFS 静音裁切）",
                    "reference_en": "NLE Cut Window: 1.5–6.0s (-45 dBFS trim)",
                },
                {
                    "id": "sfx_clipping",
                    "label_zh": "削波率与峰值余量",
                    "label_en": "Clipping & Peak Headroom",
                    "threshold_zh": "削波 ≤ 2.0%，自动归一化至 -1.0 dBFS 峰值",
                    "threshold_en": "Clip ≤ 2.0%, auto peak-normalized to -1.0 dBFS",
                    "severity": "hard_gate",
                    "reference_zh": "无失真基准: 0.00% / Peak -1.0 dBFS",
                    "reference_en": "Clean Ref: 0.00% / Peak -1.0 dBFS",
                },
                {
                    "id": "sfx_rms",
                    "label_zh": "有效响度 RMS",
                    "label_en": "Active Loudness RMS",
                    "threshold_zh": "RMS ≥ -34 dBFS 且 Peak ≥ -12 dBFS",
                    "threshold_en": "RMS ≥ -34 dBFS & Peak ≥ -12 dBFS",
                    "severity": "advisory_warning",
                    "reference_zh": "影视 SFX 参考: -24 ~ -10 dBFS",
                    "reference_en": "Film SFX Ref: -24 to -10 dBFS",
                },
                {
                    "id": "sfx_envelope_crest",
                    "label_zh": "瞬态包络 Crest / Swell",
                    "label_en": "Transient Envelope Crest / Swell",
                    "threshold_zh": "撞击类 Crest ≥ 2.0 dB · Riser Swell ≥ -1.0 dB",
                    "threshold_en": "Impact Crest ≥ 2.0 dB · Riser Swell ≥ -1.0 dB",
                    "severity": "advisory_warning",
                    "reference_zh": "自然冲击瞬态: 8–18 dB",
                    "reference_en": "Punchy Impact Ref: 8–18 dB",
                },
                {
                    "id": "sfx_spectral_centroid",
                    "label_zh": "频谱质心匹配",
                    "label_en": "Spectral Centroid Match",
                    "threshold_zh": "sub-boom ≤ 1400 Hz · ui/magic/blade ≥ 350 Hz",
                    "threshold_en": "sub-boom ≤ 1400 Hz · ui/magic/blade ≥ 350 Hz",
                    "severity": "advisory_warning",
                    "reference_zh": "按声学材质分档校准",
                    "reference_en": "Profile-calibrated by foley material",
                },
            ],
        },
    },
}


def get_qa_reference_benchmarks() -> dict[str, Any]:
    """Return a fresh deep copy of ``QA_REFERENCE_BENCHMARKS``."""
    return deepcopy(QA_REFERENCE_BENCHMARKS)


# ---------------------------------------------------------------------------
# 2. Per-Track QA Inspection Payload Builder
# ---------------------------------------------------------------------------
def _pick_num(*candidates: Any) -> float | None:
    """Return the first non-bool numeric value as float, else None."""
    for val in candidates:
        if isinstance(val, bool) or val is None:
            continue
        if isinstance(val, (int, float)):
            return float(val)
    return None


def _make_check_card(
    *,
    check_id: str,
    group: str,
    label_zh: str,
    label_en: str,
    value: float | int | None,
    value_text: str,
    threshold_text_zh: str,
    threshold_text_en: str,
    reference_zh: str,
    reference_en: str,
    status: str,
    is_advisory: bool,
) -> dict[str, Any]:
    return {
        "id": check_id,
        "group": group,
        "label_zh": label_zh,
        "label_en": label_en,
        "value": value,
        "value_text": value_text,
        "threshold_text_zh": threshold_text_zh,
        "threshold_text_en": threshold_text_en,
        "reference_zh": reference_zh,
        "reference_en": reference_en,
        "status": status,
        "is_advisory": is_advisory,
    }


def build_qa_inspection_payload(
    qa_result: dict[str, Any],
    *,
    loop_mode: bool | None = None,
) -> dict[str, Any]:
    """Build self-explanatory QA check cards and spectral band bars from an evaluated QA dict.

    Supports outputs from ``evaluate_track()``, ``evaluate_track_record_qa()`` (music & SFX),
    and ``evaluate_sfx_track()`` with zero external dependencies.
    """
    if not isinstance(qa_result, dict):
        return {"checks": [], "spectral_bars": []}

    checks: list[dict[str, Any]] = []
    spectral_bars: list[dict[str, Any]] = []

    analyzer_domain = str(qa_result.get("analyzer_domain") or "").strip().lower()
    kind = str(qa_result.get("kind") or "").strip().lower()
    is_sfx = kind == "sfx" or analyzer_domain == "film_sfx"
    if not analyzer_domain:
        analyzer_domain = "film_sfx" if is_sfx else "standard_music"

    purity_profile = str(qa_result.get("purity_profile") or "none").strip().lower()
    diagnostics = qa_result.get("diagnostics") if isinstance(qa_result.get("diagnostics"), dict) else {}
    metrics = qa_result.get("metrics") if isinstance(qa_result.get("metrics"), dict) else {}
    audio_metrics = qa_result.get("audio_metrics") if isinstance(qa_result.get("audio_metrics"), dict) else {}

    # ------------------------------------------------------------------
    # Group A: Chiptune Hardware Purity (5 sensors)
    # ------------------------------------------------------------------
    hp = diagnostics.get("hardware_purity") if isinstance(diagnostics.get("hardware_purity"), dict) else None
    hp_metrics = hp.get("metrics") if (isinstance(hp, dict) and isinstance(hp.get("metrics"), dict)) else None

    if hp is not None and hp_metrics:
        eff_profile_key = str(hp.get("purity_profile") or hp.get("profile") or purity_profile or "nes-2a03-pure").strip().lower()
        prof = PURITY_PROFILES.get(eff_profile_key) or PURITY_PROFILES["nes-2a03-pure"]
        strict_fatal = bool(prof.get("strict_fatal", True))
        strict_mono = bool(prof.get("strict_mono", True))
        max_sub = float(prof.get("max_sub_20_75_pct", 5.0))
        max_kick = float(prof.get("max_kick_35_95_pct", 8.0))
        max_spike = float(prof.get("max_kick_spike", 0.170))
        max_side = float(prof.get("max_side_mid", 0.050))
        min_sfm = float(prof.get("min_hf_sfm_burst", 0.20))
        min_hi_spike = float(prof.get("min_hf_spike", 0.045))

        sub_20_75 = float(hp_metrics.get("sub_20_75_pct", 0.0))
        kick_35_95 = float(hp_metrics.get("kick_35_95_pct", 0.0))
        kick_spike = float(hp_metrics.get("kick_spike", 0.0))
        side_ratio = float(hp_metrics.get("side_ratio", 0.0))
        hf_sfm_burst = float(hp_metrics.get("hf_sfm_burst", 0.0))
        hf_hi_spike = float(hp_metrics.get("hf_hi_spike", 0.0))

        # 1. 20-75 Hz sub-kick energy
        sub_over = sub_20_75 > max_sub
        checks.append(
            _make_check_card(
                check_id="chip_sub_20_75",
                group="hardware_purity",
                label_zh="20–75 Hz 底鼓能量",
                label_en="20–75 Hz Sub-Kick Energy",
                value=round(sub_20_75, 2),
                value_text=f"{sub_20_75:.1f}%",
                threshold_text_zh=f"{'门禁' if strict_fatal else '建议'} ≤ {max_sub:.1f}%",
                threshold_text_en=f"{'Gate' if strict_fatal else 'Target'} ≤ {max_sub:.1f}%",
                reference_zh="真 1990 NES: 2.2–2.3%",
                reference_en="1990 NES Ref: 2.2–2.3%",
                status=("fail" if strict_fatal else "warning") if sub_over else "ok",
                is_advisory=not strict_fatal,
            )
        )

        # 2. 35-95 Hz kick body energy
        kick_over = kick_35_95 > max_kick
        checks.append(
            _make_check_card(
                check_id="chip_kick_35_95",
                group="hardware_purity",
                label_zh="35–95 Hz 底鼓主体",
                label_en="35–95 Hz Kick Body",
                value=round(kick_35_95, 2),
                value_text=f"{kick_35_95:.1f}%",
                threshold_text_zh=f"{'门禁' if strict_fatal else '建议'} ≤ {max_kick:.1f}%",
                threshold_text_en=f"{'Gate' if strict_fatal else 'Target'} ≤ {max_kick:.1f}%",
                reference_zh="真 1990 NES: 2.8–3.1%",
                reference_en="1990 NES Ref: 2.8–3.1%",
                status=("fail" if strict_fatal else "warning") if kick_over else "ok",
                is_advisory=not strict_fatal,
            )
        )

        # 3. Low-frequency kick transient spike
        spike_over = kick_spike > max_spike
        checks.append(
            _make_check_card(
                check_id="chip_kick_spike",
                group="hardware_purity",
                label_zh="低频底鼓瞬态 spike",
                label_en="Low-Freq Kick Spike",
                value=round(kick_spike, 3),
                value_text=f"{kick_spike:.3f}",
                threshold_text_zh=f"{'门禁' if strict_fatal else '建议'} ≤ {max_spike:.3f}",
                threshold_text_en=f"{'Gate' if strict_fatal else 'Target'} ≤ {max_spike:.3f}",
                reference_zh="真 1990 NES: 0.119–0.126",
                reference_en="1990 NES Ref: 0.119–0.126",
                status=("fail" if strict_fatal else "warning") if spike_over else "ok",
                is_advisory=not strict_fatal,
            )
        )

        # 4. Hardware mono purity (side/mid)
        if strict_mono:
            side_over = side_ratio > max_side
            side_status = ("fail" if strict_fatal else "warning") if side_over else "ok"
            side_thr_zh = f"门禁 ≤ {max_side:.3f}"
            side_thr_en = f"Gate ≤ {max_side:.3f}"
            side_adv = not strict_fatal
        else:
            side_over = side_ratio > max_side
            side_status = "warning" if side_over else "ok"
            side_thr_zh = f"融合模式放宽 (≤ {max_side:.2f})"
            side_thr_en = f"Hybrid relaxed (≤ {max_side:.2f})"
            side_adv = True
        checks.append(
            _make_check_card(
                check_id="chip_side_mid",
                group="hardware_purity",
                label_zh="单声道宽度 side/mid",
                label_en="Mono Purity (side/mid)",
                value=round(side_ratio, 4),
                value_text=f"{side_ratio:.3f}",
                threshold_text_zh=side_thr_zh,
                threshold_text_en=side_thr_en,
                reference_zh="真 1990 NES: 0.000",
                reference_en="1990 NES Ref: 0.000",
                status=side_status,
                is_advisory=side_adv,
            )
        )

        # 5. HF 3-10 kHz LFSR noise percussion (advisory WARNING only — NEVER fail)
        hf_block = hp.get("hf_noise_percussion") if isinstance(hp.get("hf_noise_percussion"), dict) else {}
        expect_perc = bool(hf_block.get("expected", True))
        detected_perc = (
            bool(hf_block.get("detected"))
            if "detected" in hf_block
            else bool(hf_sfm_burst >= min_sfm and hf_hi_spike >= min_hi_spike)
        )
        lfsr_status = "warning" if (expect_perc and not detected_perc) else "ok"
        checks.append(
            _make_check_card(
                check_id="chip_lfsr_sfm",
                group="hardware_purity",
                label_zh="LFSR 军鼓/踩镲 sfm_burst",
                label_en="LFSR Noise Perc (sfm_burst)",
                value=round(hf_sfm_burst, 4),
                value_text=f"{hf_sfm_burst:.3f}",
                threshold_text_zh=f"提醒 ≥ {min_sfm:.2f}",
                threshold_text_en=f"Advisory ≥ {min_sfm:.2f}",
                reference_zh="真 1990 NES: 0.34–0.39 · 0鼓: 0.05",
                reference_en="1990 NES: 0.34–0.39 · Drumless: 0.05",
                status=lfsr_status,
                is_advisory=True,
            )
        )

        # 5-Band Chiptune Spectral Breakdown
        if all(
            k in hp_metrics
            for k in ("sub_20_75_pct", "kick_35_95_pct", "bass_95_250_pct", "mid_250_2k_pct", "hi_2k_8k_pct")
        ):
            bass_95_250 = float(hp_metrics.get("bass_95_250_pct", 0.0))
            mid_250_2k = float(hp_metrics.get("mid_250_2k_pct", 0.0))
            hi_2k_8k = float(hp_metrics.get("hi_2k_8k_pct", 0.0))
            spectral_bars = [
                {
                    "id": "sub_20_75",
                    "label_zh": "20-75Hz 底鼓",
                    "label_en": "20-75Hz Sub-Kick",
                    "pct": round(sub_20_75, 1),
                    "ref_text_zh": "NES: 2.2–2.3%",
                    "ref_text_en": "NES: 2.2–2.3%",
                    "tone": ("fail" if strict_fatal else "warning") if sub_over else "ok",
                },
                {
                    "id": "kick_35_95",
                    "label_zh": "35-95Hz 鼓体",
                    "label_en": "35-95Hz Kick Body",
                    "pct": round(kick_35_95, 1),
                    "ref_text_zh": "NES: 2.8–3.1%",
                    "ref_text_en": "NES: 2.8–3.1%",
                    "tone": ("fail" if strict_fatal else "warning") if kick_over else "ok",
                },
                {
                    "id": "bass_95_250",
                    "label_zh": "95-250Hz 三角波贝斯",
                    "label_en": "95-250Hz Triangle Bass",
                    "pct": round(bass_95_250, 1),
                    "ref_text_zh": "NES: 53–65%",
                    "ref_text_en": "NES: 53–65%",
                    "tone": "ok" if bass_95_250 >= 20.0 else "neutral",
                },
                {
                    "id": "mid_250_2k",
                    "label_zh": "250-2kHz 脉冲主奏",
                    "label_en": "250-2kHz Pulse Lead",
                    "pct": round(mid_250_2k, 1),
                    "ref_text_zh": "NES: 25–45%",
                    "ref_text_en": "NES: 25–45%",
                    "tone": "ok" if mid_250_2k >= 15.0 else "warning",
                },
                {
                    "id": "hi_2k_8k",
                    "label_zh": "2-8kHz LFSR/泛音",
                    "label_en": "2-8kHz LFSR / Harmonics",
                    "pct": round(hi_2k_8k, 1),
                    "ref_text_zh": "NES: 5–20%",
                    "ref_text_en": "NES: 5–20%",
                    "tone": "ok" if hi_2k_8k >= 3.0 else "neutral",
                },
            ]

    # ------------------------------------------------------------------
    # Group B: ABC Musicality & Anti-Monotony (4 advisory cards)
    # ------------------------------------------------------------------
    abc = diagnostics.get("abc_melody") if isinstance(diagnostics.get("abc_melody"), dict) else None
    if abc and bool(abc.get("checked")) and int(abc.get("bar_count") or 0) >= 1:
        collapsed = bool(abc.get("collapsed"))
        abc_warns = [str(w) for w in (abc.get("warnings") or [])]
        req_block = qa_result.get("requested") if isinstance(qa_result.get("requested"), dict) else {}
        is_loop = (
            bool(loop_mode)
            if loop_mode is not None
            else (
                bool(req_block.get("loop_mode"))
                or any(("< 25%" in w or "threshold >= 6" in w) for w in abc_warns)
            )
        )
        div_thresh_pct = 25 if is_loop else 35
        loop_thresh = 6 if is_loop else 4

        unique_chords = int(abc.get("unique_chords") or 0)
        unique_bar_pct = round(float(abc.get("unique_bar_ratio") or 0.0) * 100.0, 1)
        dead_air_pct = round(float(abc.get("dead_air_rest_ratio") or 0.0) * 100.0, 1)
        rep_2bar = int(abc.get("max_2bar_loop_repeats") or 0)

        if collapsed:
            checks.append(
                _make_check_card(
                    check_id="abc_melody_collapse",
                    group="abc_musicality",
                    label_zh="ABC 旋律塌缩",
                    label_en="ABC Melody Collapse",
                    value=0,
                    value_text="塌缩" if True else "Collapsed",
                    threshold_text_zh="硬门禁: 禁止空谱/单音卡死",
                    threshold_text_en="Hard Gate: No empty/1-note collapse",
                    reference_zh="健康基准: ≥ 4 音级且非单音重复",
                    reference_en="Healthy Ref: >= 4 pitch classes",
                    status="fail",
                    is_advisory=False,
                )
            )
        checks.append(
            _make_check_card(
                check_id="abc_unique_chords",
                group="abc_musicality",
                label_zh="和弦种类",
                label_en="Unique Chords",
                value=unique_chords,
                value_text=f"{unique_chords}",
                threshold_text_zh="提醒 ≥ 2",
                threshold_text_en="Advisory ≥ 2",
                reference_zh="45首语料中位: 5 个",
                reference_en="45-Track Median: 5",
                status="warning" if any("single_chord_stasis" in w for w in abc_warns) else "ok",
                is_advisory=True,
            )
        )
        checks.append(
            _make_check_card(
                check_id="abc_unique_bar_ratio",
                group="abc_musicality",
                label_zh="不重复小节率",
                label_en="Unique Bar Ratio",
                value=unique_bar_pct,
                value_text=f"{unique_bar_pct:.1f}%",
                threshold_text_zh=f"提醒 ≥ {div_thresh_pct}%{' (循环)' if is_loop else ''}",
                threshold_text_en=f"Advisory ≥ {div_thresh_pct}%{' (loop)' if is_loop else ''}",
                reference_zh="45首语料中位: 64.4%",
                reference_en="45-Track Median: 64.4%",
                status="warning" if any("low_bar_diversity" in w for w in abc_warns) else "ok",
                is_advisory=True,
            )
        )
        checks.append(
            _make_check_card(
                check_id="abc_dead_air_ratio",
                group="abc_musicality",
                label_zh="空拍小节率",
                label_en="Dead-Air Rest Ratio",
                value=dead_air_pct,
                value_text=f"{dead_air_pct:.1f}%",
                threshold_text_zh="提醒 ≤ 25%",
                threshold_text_en="Advisory ≤ 25%",
                reference_zh="45首语料中位: 7.5%",
                reference_en="45-Track Median: 7.5%",
                status="warning" if any("excessive_rest_bars" in w for w in abc_warns) else "ok",
                is_advisory=True,
            )
        )
        checks.append(
            _make_check_card(
                check_id="abc_2bar_repeats",
                group="abc_musicality",
                label_zh="同2小节最高重复",
                label_en="Max 2-Bar Repeats",
                value=rep_2bar,
                value_text=f"{rep_2bar}×",
                threshold_text_zh=f"提醒 < {loop_thresh}×{' (循环)' if is_loop else ''}",
                threshold_text_en=f"Advisory < {loop_thresh}×{' (loop)' if is_loop else ''}",
                reference_zh="K1 佳作: 2×",
                reference_en="K1 Ref: 2×",
                status="warning" if any("copy_paste_2bar_loop" in w for w in abc_warns) else "ok",
                is_advisory=True,
            )
        )

    # ------------------------------------------------------------------
    # Group C: Engineering Fidelity (ALL music & SFX tracks)
    # ------------------------------------------------------------------
    rms_db = _pick_num(metrics.get("rms_dbfs"), metrics.get("rms_db"), audio_metrics.get("rms_dbfs"))
    peak_db = _pick_num(metrics.get("peak_dbfs"), metrics.get("peak_db"), audio_metrics.get("peak_dbfs"))
    clipped_ratio = _pick_num(metrics.get("clipped_ratio"), audio_metrics.get("clipped_ratio"))
    crest_db = _pick_num(metrics.get("crest_db"), audio_metrics.get("crest_db"))
    if crest_db is None and peak_db is not None and rms_db is not None:
        crest_db = round(peak_db - rms_db, 2)

    if rms_db is not None:
        if is_sfx:
            rms_status = "ok" if rms_db >= -34.0 else "warning"
            rms_thr_zh = "目标 ≥ -34 dBFS"
            rms_thr_en = "Target ≥ -34 dBFS"
            rms_ref_zh = "影视 SFX: -24 ~ -10 dBFS"
            rms_ref_en = "Film SFX: -24 to -10 dBFS"
        else:
            rms_status = "ok" if (-26.0 <= rms_db <= -6.5) else "warning"
            rms_thr_zh = "目标 -24 ~ -10 dBFS"
            rms_thr_en = "Target -24 to -10 dBFS"
            rms_ref_zh = "工作室母带: -18 ~ -14 dBFS"
            rms_ref_en = "Studio Master: -18 to -14 dBFS"
        checks.append(
            _make_check_card(
                check_id="eng_rms",
                group="engineering",
                label_zh="响度 RMS",
                label_en="Loudness RMS",
                value=round(rms_db, 2),
                value_text=f"{rms_db:.1f} dBFS",
                threshold_text_zh=rms_thr_zh,
                threshold_text_en=rms_thr_en,
                reference_zh=rms_ref_zh,
                reference_en=rms_ref_en,
                status=rms_status,
                is_advisory=True,
            )
        )

    if clipped_ratio is not None:
        clip_pct = round(clipped_ratio * 100.0, 3)
        if is_sfx:
            clip_status = "ok" if clipped_ratio <= 0.005 else ("warning" if clipped_ratio <= 0.02 else "fail")
            clip_thr_zh = "门禁 0.00% (≤ 2.00%)"
            clip_thr_en = "Gate 0.00% (≤ 2.00%)"
        else:
            clip_status = "ok" if clipped_ratio <= 0.002 else ("warning" if clipped_ratio <= 0.01 else "fail")
            clip_thr_zh = "门禁 0.00%"
            clip_thr_en = "Gate 0.00%"
        checks.append(
            _make_check_card(
                check_id="eng_clipping",
                group="engineering",
                label_zh="削波率 Clip",
                label_en="Clipping Ratio",
                value=clip_pct,
                value_text=f"{clip_pct:.2f}%",
                threshold_text_zh=clip_thr_zh,
                threshold_text_en=clip_thr_en,
                reference_zh="无失真基准: 0.00%",
                reference_en="Clean Ref: 0.00%",
                status=clip_status,
                is_advisory=False,
            )
        )

    if crest_db is not None:
        if is_sfx:
            crest_status = "ok" if crest_db >= 3.0 else ("warning" if crest_db >= 2.0 else "fail")
            crest_thr_zh = "目标 ≥ 3.0 dB"
            crest_thr_en = "Target ≥ 3.0 dB"
            crest_ref_zh = "影视瞬态: 8–18 dB"
            crest_ref_en = "SFX Punch: 8–18 dB"
        else:
            crest_status = (
                "ok"
                if 8.0 <= crest_db <= 24.5
                else ("warning" if (5.5 <= crest_db < 8.0 or crest_db > 24.5) else "fail")
            )
            crest_thr_zh = "目标 ≥ 8.0 dB"
            crest_thr_en = "Target ≥ 8.0 dB"
            crest_ref_zh = "自然动态: 12–18 dB"
            crest_ref_en = "Natural Dynamics: 12–18 dB"
        checks.append(
            _make_check_card(
                check_id="eng_crest",
                group="engineering",
                label_zh="动态峰值 Crest",
                label_en="Crest Factor",
                value=round(crest_db, 2),
                value_text=f"{crest_db:.1f} dB",
                threshold_text_zh=crest_thr_zh,
                threshold_text_en=crest_thr_en,
                reference_zh=crest_ref_zh,
                reference_en=crest_ref_en,
                status=crest_status,
                is_advisory=True,
            )
        )

    # ------------------------------------------------------------------
    # Group D: Acoustic Profile (Modal Fit + Stereo Width)
    # ------------------------------------------------------------------
    modal_fit = diagnostics.get("modal_fit") if isinstance(diagnostics.get("modal_fit"), dict) else {}
    sce = _pick_num(
        metrics.get("scale_chroma_energy"),
        qa_result.get("scale_chroma_energy"),
        modal_fit.get("scale_chroma_energy"),
    )
    if sce is not None and not is_sfx:
        sce_pct = round(sce * 100.0, 1)
        modal_status = str(modal_fit.get("status") or "")
        checks.append(
            _make_check_card(
                check_id="ac_modal_fit",
                group="acoustic",
                label_zh="调式色度贴合",
                label_en="Modal Chroma Fit",
                value=sce_pct,
                value_text=f"{sce_pct:.1f}%",
                threshold_text_zh="目标 ≥ 35%",
                threshold_text_en="Target ≥ 35%",
                reference_zh="强调性基准: 55–85%",
                reference_en="Strong Tonality: 55–85%",
                status="warning" if (modal_status == "weak_tonal_center" or sce < 0.35) else "ok",
                is_advisory=True,
            )
        )

    stereo_w = _pick_num(metrics.get("stereo_width"), audio_metrics.get("stereo_width"))
    if analyzer_domain == "standard_music" and stereo_w is not None:
        sw_status = "ok" if stereo_w >= 0.04 else ("warning" if stereo_w >= 0.015 else "fail")
        checks.append(
            _make_check_card(
                check_id="ac_stereo_width",
                group="acoustic",
                label_zh="声场宽度",
                label_en="Stereo Width",
                value=round(stereo_w, 4),
                value_text=f"{stereo_w:.3f}",
                threshold_text_zh="目标 ≥ 0.04",
                threshold_text_en="Target ≥ 0.04",
                reference_zh="自然立体声: 0.12–0.45",
                reference_en="Natural Stereo: 0.12–0.45",
                status=sw_status,
                is_advisory=True,
            )
        )

    # ------------------------------------------------------------------
    # Fallback 3-Band Spectral Bars (when 5-band chiptune bars absent)
    # ------------------------------------------------------------------
    if not spectral_bars:
        sb = diagnostics.get("spectral_bands") if isinstance(diagnostics.get("spectral_bands"), dict) else None
        if sb and all(k in sb for k in ("low", "mid", "high")):
            lo = _pick_num(sb.get("low"))
            mi = _pick_num(sb.get("mid"))
            hi = _pick_num(sb.get("high"))
            if lo is not None and mi is not None and hi is not None and (lo + mi + hi) > 0.0:
                lo_pct = round(lo * 100.0, 1)
                mi_pct = round(mi * 100.0, 1)
                hi_pct = round(hi * 100.0, 1)
                sb_status = str(sb.get("status") or "ok")
                spectral_bars = [
                    {
                        "id": "low_30_250",
                        "label_zh": "低频 30–250Hz",
                        "label_en": "Low 30–250Hz",
                        "pct": lo_pct,
                        "ref_text_zh": "均衡参考: 20–55%",
                        "ref_text_en": "Balanced: 20–55%",
                        "tone": "warning" if (sb_status == "sub_bass_bloat" or lo_pct > 88.0) else "ok",
                    },
                    {
                        "id": "mid_250_2k",
                        "label_zh": "中频 250–2kHz",
                        "label_en": "Mid 250–2kHz",
                        "pct": mi_pct,
                        "ref_text_zh": "均衡参考: 30–65%",
                        "ref_text_en": "Balanced: 30–65%",
                        "tone": "warning" if (sb_status == "sub_bass_bloat" or mi_pct < 12.0) else "ok",
                    },
                    {
                        "id": "high_2k_10k",
                        "label_zh": "高频 2–10kHz",
                        "label_en": "High 2–10kHz",
                        "pct": hi_pct,
                        "ref_text_zh": "均衡参考: 8–30%",
                        "ref_text_en": "Balanced: 8–30%",
                        "tone": "warning" if hi_pct > 55.0 else "ok",
                    },
                ]

    return {
        "checks": checks,
        "spectral_bars": spectral_bars,
    }
