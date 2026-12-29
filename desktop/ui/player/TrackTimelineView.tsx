import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  AlertTriangle,
  ArrowLeftRight,
  Cpu,
  Gauge,
  Info,
  Loader2,
  Pause,
  Play,
  RefreshCw,
  Repeat,
  SlidersHorizontal,
} from 'lucide-react';
import { Button, QuietDisclosure, cn } from '../components/ui';
import { sectionLabel, sectionWeight, type Translate } from '../studio/musicianModel';
import { blockLabel, formatClock, parseAbcSections } from '../studio/recipeInfo';
import type {
  Locale,
  ModularStage,
  NesDrumMode,
  StageMarker,
  TrackQaCheckItem,
  TrackQaHardwarePurity,
  TrackQaScore,
  TrackQaSpectralBar,
  TrackRecord,
} from '../types';
import { useAudioAnalysis } from './useAudioAnalysis';

export interface QaScoreBadgeProps {
  qa: TrackQaScore;
  className?: string;
}

/** Crisp 4-theme-native QA score pill (S/A -> action green, B -> neutral secondary, C -> warning). */
export function QaScoreBadge({ qa, className }: QaScoreBadgeProps): React.ReactElement {
  const gradeClass =
    qa.grade === 'S' || qa.grade === 'A'
      ? 'border-action/40 bg-card dark:bg-action/10 text-action-text'
      : qa.grade === 'B'
        ? 'border-border bg-secondary text-secondary-foreground'
        : 'border-warning/40 bg-warning/15 text-warning-foreground';

  return (
    <span
      data-testid="track-qa-badge"
      className={cn(
        'inline-flex shrink-0 items-center gap-1 rounded-md border px-1.5 py-0.5 font-mono text-[11px] font-semibold leading-tight whitespace-nowrap',
        gradeClass,
        className,
      )}
    >
      <span>QA {qa.total_score.toFixed(1)}</span>
      <span aria-hidden="true">·</span>
      <span>{qa.grade}</span>
    </span>
  );
}

export interface TrackTimelineViewProps {
  title?: string;
  audioPath?: string | null;
  duration: number;
  currentTime: number;
  isCurrent: boolean;
  playing: boolean;
  loop?: boolean;
  onTogglePlay: () => void;
  onSeek: (sec: number) => void;
  onToggleLoop?: () => void;
  abLabel?: string;
  onSwapAB?: () => void;
  scoreAbc?: string | null;
  stages?: ModularStage[] | null;
  stageMarkers?: StageMarker[] | null;
  qa?: TrackQaScore | null;
  purityProfile?: string | null;
  initialNesDrumMode?: NesDrumMode | string | null;
  onEvaluateQa?: () => void;
  evaluatingQa?: boolean;
  onRenderNesHardware?: (drumMode: NesDrumMode) => void | Promise<void>;
  nesRendering?: boolean;
  transferStats?: TrackRecord['transfer_stats'];
  arrangementArc?: string;
  locale: Locale;
  t: Translate;
  compact?: boolean;
  /** Keep legacy `track-actual-sections` / `track-actual-section-{i}` testids on Lane A (for TakesPanel). */
  legacySectionTestIds?: boolean;
}

interface ResolvedStageItem {
  tag: string;
  instruments: string[];
  note?: string;
  start_s: number;
  end_s: number;
}

interface BreakdownRow {
  key: string;
  label: string;
  score: number;
  max: number;
}

function buildBreakdownRows(qa: TrackQaScore, t: Translate): BreakdownRow[] {
  const b = qa.breakdown || {};
  if (qa.kind === 'sfx') {
    return [
      {
        key: 'duration',
        label: t('qa.sfx.duration'),
        score: Number(b.duration_fit ?? b.duration_envelope ?? b.plan_adherence ?? 0),
        max: 25,
      },
      {
        key: 'loudness',
        label: t('qa.sfx.loudness'),
        score: Number(b.signal_quality ?? b.loudness_peak ?? b.audio_fidelity ?? 0),
        max: 25,
      },
      {
        key: 'trim',
        label: t('qa.sfx.silenceTrim'),
        score: Number(b.spectral_fit ?? b.silence_trim ?? b.semantic_alignment ?? 0),
        max: 25,
      },
      {
        key: 'purity',
        label: t('qa.sfx.purity'),
        score: Number(b.non_melodic_purity ?? b.envelope_fit ?? b.sfx_purity ?? b.acoustic_profile ?? 0),
        max: 25,
      },
    ];
  }
  return [
    {
      key: 'theory',
      label: t('qa.music.theoryDuration'),
      score: Number(b.plan_adherence ?? b.theory_duration ?? 0),
      max: 30,
    },
    {
      key: 'fidelity',
      label: t('qa.music.engineeringLoudness'),
      score: Number(b.audio_fidelity ?? b.engineering_loudness ?? 0),
      max: 25,
    },
    {
      key: 'semantic',
      label: t('qa.music.semanticArrangement'),
      score: Number(b.semantic_alignment ?? b.semantic_arrangement ?? 0),
      max: 25,
    },
    {
      key: 'acoustic',
      label: t('qa.music.acousticsSpectrum'),
      score: Number(b.acoustic_profile ?? b.acoustics_spectrum ?? 0),
      max: 20,
    },
  ];
}

function formatMetricReadouts(qa: TrackQaScore, t: Translate): Array<{ label: string; value: string }> {
  const m = qa.metrics || {};
  const items: Array<{ label: string; value: string }> = [];
  const num = (v: unknown): number | null =>
    typeof v === 'number' && Number.isFinite(v) ? v : null;

  const rms = num(m.rms_dbfs ?? m.rms_db);
  if (rms !== null) items.push({ label: t('qa.metric.rms'), value: `${rms.toFixed(1)} dBFS` });

  const crest = num(m.crest_db ?? m.crest_factor_db);
  const peak = num(m.peak_db ?? m.peak_dbfs);
  if (crest !== null) items.push({ label: t('qa.metric.crest'), value: `${crest.toFixed(1)} dB` });
  else if (peak !== null) items.push({ label: t('qa.metric.peak'), value: `${peak.toFixed(1)} dBFS` });

  const width = num(m.stereo_width);
  if (width !== null) items.push({ label: t('qa.metric.width'), value: width.toFixed(2) });

  const onset = num(m.onset_density_hz);
  if (onset !== null) items.push({ label: t('qa.metric.density'), value: `${onset.toFixed(2)} Hz` });

  const focus = num(m.scale_chroma_energy ?? m.tonal_focus ?? m.mode_focus ?? m.key_focus ?? m.pitch_focus);
  if (focus !== null) {
    const pct = focus <= 1.01 ? focus * 100 : focus;
    items.push({ label: t('qa.metric.modeFocus'), value: `${pct.toFixed(0)}%` });
  } else {
    const centroid = num(m.spectral_centroid_hz ?? m.centroid_hz);
    if (centroid !== null) {
      items.push({ label: t('qa.metric.centroid'), value: `${Math.round(centroid)} Hz` });
    }
  }
  return items;
}

interface DiagnosticPill {
  id: string;
  label: string;
  tone: 'ok' | 'warn' | 'danger';
  title?: string;
}

function buildDiagnosticPills(qa: TrackQaScore, t: Translate): DiagnosticPill[] {
  const diag = qa.diagnostics;
  if (!diag) return [];
  const pills: DiagnosticPill[] = [];

  if (diag.abc_melody?.checked) {
    const m = diag.abc_melody;
    if (m.collapsed) {
      pills.push({
        id: 'abc-melody',
        label: t('qa.diag.abcCollapsed'),
        tone: 'danger',
        title: m.reason || undefined,
      });
    } else {
      const hintParts = [
        t('qa.diag.abcOkHint', {
          notes: m.total_notes,
          pitches: m.unique_pitches,
        }),
      ];
      if (typeof m.bar_count === 'number' && m.bar_count > 0) {
        hintParts.push(`${m.bar_count} bars`);
      }
      if (typeof m.unique_chords === 'number' && m.unique_chords > 0) {
        hintParts.push(`${m.unique_chords} chords`);
      }
      if (m.warnings && m.warnings.length > 0) {
        hintParts.push(m.warnings.join('; '));
      }
      pills.push({
        id: 'abc-melody',
        label: t('qa.diag.abcOk', { classes: m.unique_pitch_classes }),
        tone: m.warnings && m.warnings.length > 0 ? 'warn' : 'ok',
        title: hintParts.join(' · '),
      });
    }
  }

  if (diag.spectral_bands) {
    const sb = diag.spectral_bands;
    const sum = (sb.low || 0) + (sb.mid || 0) + (sb.high || 0);
    const scale = sum > 0 && sum <= 1.5 ? 100 : 1;
    const low = Math.round((sb.low || 0) * scale);
    const mid = Math.round((sb.mid || 0) * scale);
    const high = Math.round((sb.high || 0) * scale);
    const statusLow = (sb.status || '').toLowerCase();
    const isWarn =
      statusLow === 'sub_bass_bloat' ||
      (statusLow.length > 0 && !['ok', 'balanced', 'clean', 'pass', 'passed'].includes(statusLow));
    pills.push({
      id: 'spectral-bands',
      label: t('qa.diag.spectralBands', { low, mid, high }),
      tone: isWarn ? 'warn' : 'ok',
      title: sb.status || undefined,
    });
  }

  if (diag.onnx_audit?.checked) {
    const ox = diag.onnx_audit;
    const mismatch = (ox.mismatch || '').trim();
    if (mismatch) {
      pills.push({
        id: 'onnx-audit',
        label: t('qa.diag.onnxMismatch', { detail: mismatch }),
        tone: 'warn',
        title: ox.engine || undefined,
      });
    } else {
      const topGenre = ox.genres?.[0] || ox.engine || 'ONNX';
      pills.push({
        id: 'onnx-audit',
        label: t('qa.diag.onnxOk', { tag: topGenre }),
        tone: 'ok',
        title: ox.genres?.length ? ox.genres.join(', ') : ox.engine || undefined,
      });
    }
  }

  if (diag.modal_fit?.expected_mode) {
    const mf = diag.modal_fit;
    const rawEnergy = mf.scale_chroma_energy;
    const pct =
      typeof rawEnergy === 'number' && Number.isFinite(rawEnergy)
        ? Math.round(rawEnergy <= 1.01 ? rawEnergy * 100 : rawEnergy)
        : null;
    const statusLow = (mf.status || '').toLowerCase();
    const isWarn =
      statusLow.length > 0 && !['ok', 'good', 'strong', 'pass', 'passed'].includes(statusLow);
    pills.push({
      id: 'modal-fit',
      label:
        pct !== null
          ? t('qa.diag.modalFit', { pct })
          : t('qa.diag.modalFitMode', { mode: mf.expected_mode || '' }),
      tone: isWarn ? 'warn' : 'ok',
      title: `${mf.expected_mode}${mf.status ? ` (${mf.status})` : ''}`,
    });
  }

  return pills;
}

function normalizeNesDrumMode(mode?: string | null): NesDrumMode {
  if (mode === 'lfsr_only' || mode === 'none' || mode === 'full_5ch_dpcm') return mode;
  return 'full_5ch_dpcm';
}

function isChiptunePurityProfile(profile?: string | null): boolean {
  const p = (profile || '').trim().toLowerCase();
  return p.startsWith('nes-') || p.startsWith('gameboy-') || p.startsWith('retro-chip');
}

function qaDomainLabel(domain: string, t: Translate): string {
  if (domain === 'chiptune_hardware' || domain === 'standard_music' || domain === 'film_sfx') {
    return t(`qa.domain.${domain}`);
  }
  return domain;
}

function formatHardwarePurityTelemetry(hp: TrackQaHardwarePurity): string {
  const m = hp.metrics;
  const parts: string[] = [];
  if (m) {
    const num = (v: unknown): number | null =>
      typeof v === 'number' && Number.isFinite(v) ? v : null;
    const sub = num(m.sub_20_75_pct);
    if (sub !== null) parts.push(`20-75Hz ${sub.toFixed(1)}%`);
    const spike = num(m.kick_spike);
    if (spike !== null) parts.push(`spike ${spike.toFixed(3)}`);
    const side = num(m.side_ratio);
    if (side !== null) parts.push(`side ${side.toFixed(2)}`);
    const sfm = num(m.hf_sfm_burst ?? m.sfm_burst);
    if (sfm !== null) parts.push(`LFSR sfm ${sfm.toFixed(2)}`);
  }
  return parts.length > 0 ? parts.join(' · ') : hp.profile || hp.purity_profile || '';
}

const CHIPTUNE_PROFILE_LIMITS: Record<
  string,
  {
    strictFatal: boolean;
    strictMono: boolean;
    maxSub: number;
    maxKick: number;
    maxSpike: number;
    maxSide: number;
    minSfm: number;
    minHiSpike: number;
  }
> = {
  'nes-2a03-pure': {
    strictFatal: true,
    strictMono: true,
    maxSub: 5.0,
    maxKick: 8.0,
    maxSpike: 0.17,
    maxSide: 0.05,
    minSfm: 0.2,
    minHiSpike: 0.045,
  },
  'gameboy-dmg-pure': {
    strictFatal: true,
    strictMono: true,
    maxSub: 6.0,
    maxKick: 10.0,
    maxSpike: 0.19,
    maxSide: 0.08,
    minSfm: 0.18,
    minHiSpike: 0.04,
  },
  'retro-chip-hybrid': {
    strictFatal: false,
    strictMono: false,
    maxSub: 12.0,
    maxKick: 18.0,
    maxSpike: 0.28,
    maxSide: 0.65,
    minSfm: 0.15,
    minHiSpike: 0.035,
  },
};

/**
 * Client-side fallback for historical tracks that predate V8.7 backend `qa_checks` / `spectral_bars`.
 * Prefers backend-emitted arrays verbatim when present, otherwise derives the exact 1:1 check cards
 * and 5-band / 3-band spectral bars from `qa.metrics` + `qa.diagnostics`.
 */
export function deriveQaChecksAndBars(qa: TrackQaScore): {
  checks: TrackQaCheckItem[];
  spectralBars: TrackQaSpectralBar[];
} {
  const hasBackendChecks = Array.isArray(qa.qa_checks) && qa.qa_checks.length > 0;
  const hasBackendBars = Array.isArray(qa.spectral_bars) && qa.spectral_bars.length > 0;
  if (hasBackendChecks && hasBackendBars) {
    return { checks: qa.qa_checks!, spectralBars: qa.spectral_bars! };
  }

  const pickNum = (...vals: unknown[]): number | null => {
    for (const v of vals) {
      if (typeof v === 'number' && Number.isFinite(v)) return v;
    }
    return null;
  };

  const checks: TrackQaCheckItem[] = [];
  let spectralBars: TrackQaSpectralBar[] = [];

  const isSfx = qa.kind === 'sfx' || qa.analyzer_domain === 'film_sfx';
  const analyzerDomain = qa.analyzer_domain || (isSfx ? 'film_sfx' : 'standard_music');
  const metrics = qa.metrics || {};
  const diag = qa.diagnostics || {};
  const hp = diag.hardware_purity || null;
  const hpMetrics = hp?.metrics || null;

  // Group A: Chiptune Hardware Purity (5 sensors + 5-band spectral bars)
  if (hp && hpMetrics) {
    const profileKey = (hp.purity_profile || hp.profile || qa.purity_profile || 'nes-2a03-pure')
      .trim()
      .toLowerCase();
    const lim = CHIPTUNE_PROFILE_LIMITS[profileKey] || CHIPTUNE_PROFILE_LIMITS['nes-2a03-pure'];
    const sub = pickNum(hpMetrics.sub_20_75_pct);
    const kick = pickNum(hpMetrics.kick_35_95_pct);
    const spike = pickNum(hpMetrics.kick_spike);
    const side = pickNum(hpMetrics.side_ratio);
    const sfm = pickNum(hpMetrics.hf_sfm_burst, hpMetrics.sfm_burst, hp.hf_noise_percussion?.sfm_burst);
    const hiSpike = pickNum(hpMetrics.hf_hi_spike, hp.hf_noise_percussion?.hi_spike);

    if (sub !== null) {
      const over = sub > lim.maxSub;
      checks.push({
        id: 'chip_sub_20_75',
        group: 'hardware_purity',
        label_zh: '20–75 Hz 底鼓能量',
        label_en: '20–75 Hz Sub-Kick Energy',
        value: Number(sub.toFixed(2)),
        value_text: `${sub.toFixed(1)}%`,
        threshold_text_zh: `${lim.strictFatal ? '门禁' : '建议'} ≤ ${lim.maxSub.toFixed(1)}%`,
        threshold_text_en: `${lim.strictFatal ? 'Gate' : 'Target'} ≤ ${lim.maxSub.toFixed(1)}%`,
        reference_zh: '真 1990 NES: 2.2–2.3%',
        reference_en: '1990 NES Ref: 2.2–2.3%',
        status: over ? (lim.strictFatal ? 'fail' : 'warning') : 'ok',
        is_advisory: !lim.strictFatal,
      });
    }
    if (kick !== null) {
      const over = kick > lim.maxKick;
      checks.push({
        id: 'chip_kick_35_95',
        group: 'hardware_purity',
        label_zh: '35–95 Hz 底鼓主体',
        label_en: '35–95 Hz Kick Body',
        value: Number(kick.toFixed(2)),
        value_text: `${kick.toFixed(1)}%`,
        threshold_text_zh: `${lim.strictFatal ? '门禁' : '建议'} ≤ ${lim.maxKick.toFixed(1)}%`,
        threshold_text_en: `${lim.strictFatal ? 'Gate' : 'Target'} ≤ ${lim.maxKick.toFixed(1)}%`,
        reference_zh: '真 1990 NES: 2.8–3.1%',
        reference_en: '1990 NES Ref: 2.8–3.1%',
        status: over ? (lim.strictFatal ? 'fail' : 'warning') : 'ok',
        is_advisory: !lim.strictFatal,
      });
    }
    if (spike !== null) {
      const over = spike > lim.maxSpike;
      checks.push({
        id: 'chip_kick_spike',
        group: 'hardware_purity',
        label_zh: '低频底鼓瞬态 spike',
        label_en: 'Low-Freq Kick Spike',
        value: Number(spike.toFixed(3)),
        value_text: spike.toFixed(3),
        threshold_text_zh: `${lim.strictFatal ? '门禁' : '建议'} ≤ ${lim.maxSpike.toFixed(3)}`,
        threshold_text_en: `${lim.strictFatal ? 'Gate' : 'Target'} ≤ ${lim.maxSpike.toFixed(3)}`,
        reference_zh: '真 1990 NES: 0.119–0.126',
        reference_en: '1990 NES Ref: 0.119–0.126',
        status: over ? (lim.strictFatal ? 'fail' : 'warning') : 'ok',
        is_advisory: !lim.strictFatal,
      });
    }
    if (side !== null) {
      const over = side > lim.maxSide;
      checks.push({
        id: 'chip_side_mid',
        group: 'hardware_purity',
        label_zh: '单声道宽度 side/mid',
        label_en: 'Mono Purity (side/mid)',
        value: Number(side.toFixed(4)),
        value_text: side.toFixed(3),
        threshold_text_zh: lim.strictMono
          ? `门禁 ≤ ${lim.maxSide.toFixed(3)}`
          : `融合模式放宽 (≤ ${lim.maxSide.toFixed(2)})`,
        threshold_text_en: lim.strictMono
          ? `Gate ≤ ${lim.maxSide.toFixed(3)}`
          : `Hybrid relaxed (≤ ${lim.maxSide.toFixed(2)})`,
        reference_zh: '真 1990 NES: 0.000',
        reference_en: '1990 NES Ref: 0.000',
        status: over ? (lim.strictMono && lim.strictFatal ? 'fail' : 'warning') : 'ok',
        is_advisory: !lim.strictMono || !lim.strictFatal,
      });
    }
    if (sfm !== null) {
      const expected = hp.hf_noise_percussion?.expected ?? true;
      const detected =
        hp.hf_noise_percussion?.detected !== undefined
          ? Boolean(hp.hf_noise_percussion.detected)
          : sfm >= lim.minSfm && (hiSpike === null || hiSpike >= lim.minHiSpike);
      checks.push({
        id: 'chip_lfsr_sfm',
        group: 'hardware_purity',
        label_zh: 'LFSR 军鼓/踩镲 sfm_burst',
        label_en: 'LFSR Noise Perc (sfm_burst)',
        value: Number(sfm.toFixed(4)),
        value_text: sfm.toFixed(3),
        threshold_text_zh: `提醒 ≥ ${lim.minSfm.toFixed(2)}`,
        threshold_text_en: `Advisory ≥ ${lim.minSfm.toFixed(2)}`,
        reference_zh: '真 1990 NES: 0.34–0.39 · 0鼓: 0.05',
        reference_en: '1990 NES: 0.34–0.39 · Drumless: 0.05',
        status: expected && !detected ? 'warning' : 'ok',
        is_advisory: true,
      });
    }

    const bass = pickNum(hpMetrics.bass_95_250_pct);
    const mid = pickNum(hpMetrics.mid_250_2k_pct);
    const hi = pickNum(hpMetrics.hi_2k_8k_pct);
    if (sub !== null && kick !== null && bass !== null && mid !== null && hi !== null) {
      spectralBars = [
        {
          id: 'sub_20_75',
          label_zh: '20-75Hz 底鼓',
          label_en: '20-75Hz Sub-Kick',
          pct: Number(sub.toFixed(1)),
          ref_text_zh: 'NES: 2.2–2.3%',
          ref_text_en: 'NES: 2.2–2.3%',
          tone: sub > lim.maxSub ? (lim.strictFatal ? 'fail' : 'warning') : 'ok',
        },
        {
          id: 'kick_35_95',
          label_zh: '35-95Hz 鼓体',
          label_en: '35-95Hz Kick Body',
          pct: Number(kick.toFixed(1)),
          ref_text_zh: 'NES: 2.8–3.1%',
          ref_text_en: 'NES: 2.8–3.1%',
          tone: kick > lim.maxKick ? (lim.strictFatal ? 'fail' : 'warning') : 'ok',
        },
        {
          id: 'bass_95_250',
          label_zh: '95-250Hz 三角波贝斯',
          label_en: '95-250Hz Triangle Bass',
          pct: Number(bass.toFixed(1)),
          ref_text_zh: 'NES: 53–65%',
          ref_text_en: 'NES: 53–65%',
          tone: bass >= 20.0 ? 'ok' : 'neutral',
        },
        {
          id: 'mid_250_2k',
          label_zh: '250-2kHz 脉冲主奏',
          label_en: '250-2kHz Pulse Lead',
          pct: Number(mid.toFixed(1)),
          ref_text_zh: 'NES: 25–45%',
          ref_text_en: 'NES: 25–45%',
          tone: mid >= 15.0 ? 'ok' : 'warning',
        },
        {
          id: 'hi_2k_8k',
          label_zh: '2-8kHz LFSR/泛音',
          label_en: '2-8kHz LFSR / Harmonics',
          pct: Number(hi.toFixed(1)),
          ref_text_zh: 'NES: 5–20%',
          ref_text_en: 'NES: 5–20%',
          tone: hi >= 3.0 ? 'ok' : 'neutral',
        },
      ];
    }
  }

  // Group B: ABC Musicality & Anti-Monotony
  const abc = diag.abc_melody;
  if (abc?.checked && (abc.bar_count ?? 0) >= 1) {
    const abcWarns = abc.warnings || [];
    const isLoop = abcWarns.some(w => w.includes('< 25%') || w.includes('threshold >= 6'));
    const divPct = isLoop ? 25 : 35;
    const loopLim = isLoop ? 6 : 4;

    if (abc.collapsed) {
      checks.push({
        id: 'abc_melody_collapse',
        group: 'abc_musicality',
        label_zh: 'ABC 旋律塌缩',
        label_en: 'ABC Melody Collapse',
        value: 0,
        value_text: 'Collapsed',
        threshold_text_zh: '硬门禁: 禁止空谱/单音卡死',
        threshold_text_en: 'Hard Gate: No empty/1-note collapse',
        reference_zh: '健康基准: ≥ 4 音级且非单音重复',
        reference_en: 'Healthy Ref: >= 4 pitch classes',
        status: 'fail',
        is_advisory: false,
      });
    }
    if (typeof abc.unique_chords === 'number') {
      checks.push({
        id: 'abc_unique_chords',
        group: 'abc_musicality',
        label_zh: '和弦种类',
        label_en: 'Unique Chords',
        value: abc.unique_chords,
        value_text: `${abc.unique_chords}`,
        threshold_text_zh: '提醒 ≥ 2',
        threshold_text_en: 'Advisory ≥ 2',
        reference_zh: '45首语料中位: 5 个',
        reference_en: '45-Track Median: 5',
        status: abcWarns.some(w => w.includes('single_chord_stasis')) ? 'warning' : 'ok',
        is_advisory: true,
      });
    }
    if (typeof abc.unique_bar_ratio === 'number') {
      const pct = Number((abc.unique_bar_ratio * 100).toFixed(1));
      checks.push({
        id: 'abc_unique_bar_ratio',
        group: 'abc_musicality',
        label_zh: '不重复小节率',
        label_en: 'Unique Bar Ratio',
        value: pct,
        value_text: `${pct.toFixed(1)}%`,
        threshold_text_zh: `提醒 ≥ ${divPct}%${isLoop ? ' (循环)' : ''}`,
        threshold_text_en: `Advisory ≥ ${divPct}%${isLoop ? ' (loop)' : ''}`,
        reference_zh: '45首语料中位: 64.4%',
        reference_en: '45-Track Median: 64.4%',
        status: abcWarns.some(w => w.includes('low_bar_diversity')) ? 'warning' : 'ok',
        is_advisory: true,
      });
    }
    if (typeof abc.dead_air_rest_ratio === 'number') {
      const pct = Number((abc.dead_air_rest_ratio * 100).toFixed(1));
      checks.push({
        id: 'abc_dead_air_ratio',
        group: 'abc_musicality',
        label_zh: '空拍小节率',
        label_en: 'Dead-Air Rest Ratio',
        value: pct,
        value_text: `${pct.toFixed(1)}%`,
        threshold_text_zh: '提醒 ≤ 25%',
        threshold_text_en: 'Advisory ≤ 25%',
        reference_zh: '45首语料中位: 7.5%',
        reference_en: '45-Track Median: 7.5%',
        status: abcWarns.some(w => w.includes('excessive_rest_bars')) ? 'warning' : 'ok',
        is_advisory: true,
      });
    }
    if (typeof abc.max_2bar_loop_repeats === 'number') {
      checks.push({
        id: 'abc_2bar_repeats',
        group: 'abc_musicality',
        label_zh: '同2小节最高重复',
        label_en: 'Max 2-Bar Repeats',
        value: abc.max_2bar_loop_repeats,
        value_text: `${abc.max_2bar_loop_repeats}×`,
        threshold_text_zh: `提醒 < ${loopLim}×${isLoop ? ' (循环)' : ''}`,
        threshold_text_en: `Advisory < ${loopLim}×${isLoop ? ' (loop)' : ''}`,
        reference_zh: 'K1 佳作: 2×',
        reference_en: 'K1 Ref: 2×',
        status: abcWarns.some(w => w.includes('copy_paste_2bar_loop')) ? 'warning' : 'ok',
        is_advisory: true,
      });
    }
  }

  // Group C: Engineering Fidelity
  const rms = pickNum(metrics.rms_dbfs, metrics.rms_db);
  const peak = pickNum(metrics.peak_dbfs, metrics.peak_db);
  const clip = pickNum(metrics.clipped_ratio);
  const crest = pickNum(metrics.crest_db, metrics.crest_factor_db) ?? (peak !== null && rms !== null ? peak - rms : null);

  if (rms !== null) {
    const status: TrackQaCheckItem['status'] = isSfx
      ? rms >= -34.0
        ? 'ok'
        : 'warning'
      : rms >= -26.0 && rms <= -6.5
        ? 'ok'
        : 'warning';
    checks.push({
      id: 'eng_rms',
      group: 'engineering',
      label_zh: '响度 RMS',
      label_en: 'Loudness RMS',
      value: Number(rms.toFixed(2)),
      value_text: `${rms.toFixed(1)} dBFS`,
      threshold_text_zh: isSfx ? '目标 ≥ -34 dBFS' : '目标 -24 ~ -10 dBFS',
      threshold_text_en: isSfx ? 'Target ≥ -34 dBFS' : 'Target -24 to -10 dBFS',
      reference_zh: isSfx ? '影视 SFX: -24 ~ -10 dBFS' : '工作室母带: -18 ~ -14 dBFS',
      reference_en: isSfx ? 'Film SFX: -24 to -10 dBFS' : 'Studio Master: -18 to -14 dBFS',
      status,
      is_advisory: true,
    });
  }

  if (clip !== null) {
    const clipPct = Number((clip * 100).toFixed(3));
    const status: TrackQaCheckItem['status'] = isSfx
      ? clip <= 0.005
        ? 'ok'
        : clip <= 0.02
          ? 'warning'
          : 'fail'
      : clip <= 0.002
        ? 'ok'
        : clip <= 0.01
          ? 'warning'
          : 'fail';
    checks.push({
      id: 'eng_clipping',
      group: 'engineering',
      label_zh: '削波率 Clip',
      label_en: 'Clipping Ratio',
      value: clipPct,
      value_text: `${clipPct.toFixed(2)}%`,
      threshold_text_zh: isSfx ? '门禁 0.00% (≤ 2.00%)' : '门禁 0.00%',
      threshold_text_en: isSfx ? 'Gate 0.00% (≤ 2.00%)' : 'Gate 0.00%',
      reference_zh: '无失真基准: 0.00%',
      reference_en: 'Clean Ref: 0.00%',
      status,
      is_advisory: false,
    });
  }

  if (crest !== null) {
    const status: TrackQaCheckItem['status'] = isSfx
      ? crest >= 3.0
        ? 'ok'
        : crest >= 2.0
          ? 'warning'
          : 'fail'
      : crest >= 8.0 && crest <= 24.5
        ? 'ok'
        : crest >= 5.5
          ? 'warning'
          : 'fail';
    checks.push({
      id: 'eng_crest',
      group: 'engineering',
      label_zh: '动态峰值 Crest',
      label_en: 'Crest Factor',
      value: Number(crest.toFixed(2)),
      value_text: `${crest.toFixed(1)} dB`,
      threshold_text_zh: isSfx ? '目标 ≥ 3.0 dB' : '目标 ≥ 8.0 dB',
      threshold_text_en: isSfx ? 'Target ≥ 3.0 dB' : 'Target ≥ 8.0 dB',
      reference_zh: isSfx ? '影视瞬态: 8–18 dB' : '自然动态: 12–18 dB',
      reference_en: isSfx ? 'SFX Punch: 8–18 dB' : 'Natural Dynamics: 12–18 dB',
      status,
      is_advisory: true,
    });
  }

  // Group D: Acoustic Profile
  const rawSce = pickNum(metrics.scale_chroma_energy, diag.modal_fit?.scale_chroma_energy);
  if (rawSce !== null && !isSfx) {
    const scePct = rawSce <= 1.01 ? rawSce * 100 : rawSce;
    checks.push({
      id: 'ac_modal_fit',
      group: 'acoustic',
      label_zh: '调式色度贴合',
      label_en: 'Modal Chroma Fit',
      value: Number(scePct.toFixed(1)),
      value_text: `${scePct.toFixed(1)}%`,
      threshold_text_zh: '目标 ≥ 35%',
      threshold_text_en: 'Target ≥ 35%',
      reference_zh: '强调性基准: 55–85%',
      reference_en: 'Strong Tonality: 55–85%',
      status: diag.modal_fit?.status === 'weak_tonal_center' || scePct < 35 ? 'warning' : 'ok',
      is_advisory: true,
    });
  }

  const stereoW = pickNum(metrics.stereo_width);
  if (analyzerDomain === 'standard_music' && stereoW !== null) {
    checks.push({
      id: 'ac_stereo_width',
      group: 'acoustic',
      label_zh: '声场宽度',
      label_en: 'Stereo Width',
      value: Number(stereoW.toFixed(4)),
      value_text: stereoW.toFixed(3),
      threshold_text_zh: '目标 ≥ 0.04',
      threshold_text_en: 'Target ≥ 0.04',
      reference_zh: '自然立体声: 0.12–0.45',
      reference_en: 'Natural Stereo: 0.12–0.45',
      status: stereoW >= 0.04 ? 'ok' : stereoW >= 0.015 ? 'warning' : 'fail',
      is_advisory: true,
    });
  }

  // Fallback 3-Band Spectral Bars
  if (spectralBars.length === 0) {
    const sb = diag.spectral_bands;
    const lo = pickNum(sb?.low, metrics.spectral_low);
    const mi = pickNum(sb?.mid, metrics.spectral_mid);
    const hi = pickNum(sb?.high, metrics.spectral_high);
    if (lo !== null && mi !== null && hi !== null && lo + mi + hi > 0) {
      const scale = lo + mi + hi <= 1.5 ? 100 : 1;
      const loPct = Number((lo * scale).toFixed(1));
      const miPct = Number((mi * scale).toFixed(1));
      const hiPct = Number((hi * scale).toFixed(1));
      const bloat = sb?.status === 'sub_bass_bloat';
      spectralBars = [
        {
          id: 'low_30_250',
          label_zh: '低频 30–250Hz',
          label_en: 'Low 30–250Hz',
          pct: loPct,
          ref_text_zh: '均衡参考: 20–55%',
          ref_text_en: 'Balanced: 20–55%',
          tone: bloat || loPct > 88.0 ? 'warning' : 'ok',
        },
        {
          id: 'mid_250_2k',
          label_zh: '中频 250–2kHz',
          label_en: 'Mid 250–2kHz',
          pct: miPct,
          ref_text_zh: '均衡参考: 30–65%',
          ref_text_en: 'Balanced: 30–65%',
          tone: bloat || miPct < 12.0 ? 'warning' : 'ok',
        },
        {
          id: 'high_2k_10k',
          label_zh: '高频 2–10kHz',
          label_en: 'High 2–10kHz',
          pct: hiPct,
          ref_text_zh: '均衡参考: 8–30%',
          ref_text_en: 'Balanced: 8–30%',
          tone: hiPct > 55.0 ? 'warning' : 'ok',
        },
      ];
    }
  }

  return {
    checks: hasBackendChecks ? qa.qa_checks! : checks,
    spectralBars: hasBackendBars ? qa.spectral_bars! : spectralBars,
  };
}

function partitionQaIssues(qa?: TrackQaScore | null): {
  fatalIssues: string[];
  advisoryWarnings: string[];
  generalIssues: string[];
  totalCount: number;
} {
  if (!qa) {
    return { fatalIssues: [], advisoryWarnings: [], generalIssues: [], totalCount: 0 };
  }
  const seen = new Set<string>();
  const takeUnique = (items?: string[] | null): string[] => {
    const out: string[] = [];
    for (const raw of items || []) {
      const s = String(raw || '').trim();
      if (!s || seen.has(s)) continue;
      seen.add(s);
      out.push(s);
    }
    return out;
  };

  const fatalSource =
    qa.fatal_issues !== undefined
      ? qa.fatal_issues
      : qa.diagnostics?.hardware_purity?.fatal_issues ?? [];
  const warningSource =
    qa.warnings !== undefined
      ? qa.warnings
      : [
          ...(qa.diagnostics?.hardware_purity?.warnings ?? []),
          ...(qa.diagnostics?.abc_melody?.warnings ?? []),
        ];

  const fatalIssues = takeUnique(fatalSource);
  const advisoryWarnings = takeUnique(warningSource);
  const generalIssues = takeUnique(qa.issues);

  return {
    fatalIssues,
    advisoryWarnings,
    generalIssues,
    totalCount: fatalIssues.length + advisoryWarnings.length + generalIssues.length,
  };
}

export function TrackTimelineView({
  title: _title,
  audioPath,
  duration,
  currentTime,
  isCurrent,
  playing,
  loop = false,
  onTogglePlay,
  onSeek,
  onToggleLoop,
  abLabel,
  onSwapAB,
  scoreAbc,
  stages,
  stageMarkers,
  qa,
  purityProfile,
  initialNesDrumMode,
  onEvaluateQa,
  evaluatingQa = false,
  onRenderNesHardware,
  nesRendering = false,
  transferStats,
  arrangementArc,
  locale,
  t,
  compact = false,
  legacySectionTestIds = false,
}: TrackTimelineViewProps): React.ReactElement {
  const safeDuration = Number.isFinite(duration) && duration > 0 ? duration : 30;
  const effectiveTime = isCurrent ? Math.max(0, Math.min(currentTime, safeDuration)) : 0;
  const playedPct = safeDuration > 0 ? Math.max(0, Math.min(100, (effectiveTime / safeDuration) * 100)) : 0;

  const analysis = useAudioAnalysis(compact ? undefined : audioPath || undefined);
  const waveformPath = useMemo(() => {
    if (compact) return '';
    const peaks = analysis?.peaks;
    if (!peaks || peaks.length < 2) return '';
    const up = Array.from(peaks, (v, i) => `${i},${(50 - Math.max(2, v * 46)).toFixed(1)}`);
    const down = Array.from(peaks, (v, i) => `${i},${(50 + Math.max(2, v * 46)).toFixed(1)}`).reverse();
    return `M${up.join('L')}L${down.join('L')}Z`;
  }, [compact, analysis?.peaks]);

  const abcSections = useMemo(
    () => parseAbcSections(scoreAbc, safeDuration),
    [scoreAbc, safeDuration],
  );

  const resolvedStages = useMemo<ResolvedStageItem[]>(() => {
    if (stageMarkers && stageMarkers.length > 0) {
      return stageMarkers.map(m => ({
        tag: m.tag,
        instruments: Array.isArray(m.instruments) ? m.instruments : [],
        note: m.note,
        start_s: Math.max(0, m.start_s),
        end_s: Math.max(m.start_s, m.end_s),
      }));
    }
    const active = (stages || []).filter(s => s.enabled !== false);
    if (active.length === 0) return [];
    const totalWeight = active.reduce((sum, s) => sum + sectionWeight(s), 0) || 1;
    let acc = 0;
    return active.map(s => {
      const start_s = (acc / totalWeight) * safeDuration;
      acc += sectionWeight(s);
      const end_s = (acc / totalWeight) * safeDuration;
      const insts = s.blocks
        .filter(b => b.enabled !== false)
        .map(b => blockLabel(b, locale));
      return {
        tag: s.tag,
        instruments: insts,
        note: s.customCue?.trim() || undefined,
        start_s,
        end_s,
      };
    });
  }, [stageMarkers, stages, safeDuration, locale]);

  const activeAbcIdx = useMemo(() => {
    if (!isCurrent || abcSections.length === 0) return -1;
    for (let i = abcSections.length - 1; i >= 0; i -= 1) {
      if (effectiveTime + 0.08 >= abcSections[i].atSeconds) return i;
    }
    return 0;
  }, [isCurrent, abcSections, effectiveTime]);

  const activeStageIdx = useMemo(() => {
    if (!isCurrent || resolvedStages.length === 0) return -1;
    for (let i = resolvedStages.length - 1; i >= 0; i -= 1) {
      if (effectiveTime + 0.08 >= resolvedStages[i].start_s) return i;
    }
    return 0;
  }, [isCurrent, resolvedStages, effectiveTime]);

  const activeAbcSec = activeAbcIdx >= 0 ? abcSections[activeAbcIdx] : null;
  const activeStage = activeStageIdx >= 0 ? resolvedStages[activeStageIdx] : null;
  const rulerTicks = useMemo(
    () => [0, 0.25, 0.5, 0.75, 1].map(ratio => ({ ratio, label: formatClock(safeDuration * ratio) })),
    [safeDuration],
  );

  const breakdownRows = useMemo(() => (qa ? buildBreakdownRows(qa, t) : []), [qa, t]);
  const metricReadouts = useMemo(() => (qa ? formatMetricReadouts(qa, t) : []), [qa, t]);
  const diagnosticPills = useMemo(() => (qa ? buildDiagnosticPills(qa, t) : []), [qa, t]);
  const hardwarePurity = qa?.diagnostics?.hardware_purity ?? null;
  const {
    fatalIssues,
    advisoryWarnings,
    generalIssues,
    totalCount: qaIssuesCount,
  } = useMemo(() => partitionQaIssues(qa), [qa]);
  const { checks: qaChecks, spectralBars } = useMemo(
    () => (qa ? deriveQaChecksAndBars(qa) : { checks: [], spectralBars: [] }),
    [qa],
  );
  const remediations = qa?.remediations ?? [];
  const effectivePurityProfile =
    qa?.purity_profile || hardwarePurity?.profile || hardwarePurity?.purity_profile || purityProfile || '';
  const showNesHardwareStrip = Boolean(
    onRenderNesHardware &&
      scoreAbc &&
      scoreAbc.trim() &&
      (qa?.analyzer_domain === 'chiptune_hardware' ||
        remediations.some(r => r.action === 'render_nes_2a03') ||
        isChiptunePurityProfile(effectivePurityProfile)),
  );
  const [nesDrumMode, setNesDrumMode] = useState<NesDrumMode>(() =>
    normalizeNesDrumMode(initialNesDrumMode),
  );
  const [qaExpanded, setQaExpanded] = useState<boolean>(
    () => qaIssuesCount > 0 || remediations.length > 0,
  );
  const shouldAutoExpandStandards = Boolean(
    fatalIssues.length > 0 ||
      advisoryWarnings.length > 0 ||
      qa?.analyzer_domain === 'chiptune_hardware',
  );
  const [standardsOpen, setStandardsOpen] = useState<boolean>(shouldAutoExpandStandards);

  useEffect(() => {
    setQaExpanded(qaIssuesCount > 0 || remediations.length > 0);
  }, [audioPath, qaIssuesCount, remediations.length]);

  useEffect(() => {
    setStandardsOpen(shouldAutoExpandStandards);
  }, [audioPath, shouldAutoExpandStandards]);

  useEffect(() => {
    setNesDrumMode(normalizeNesDrumMode(initialNesDrumMode));
  }, [audioPath, initialNesDrumMode]);

  const gradeTextClass = !qa
    ? 'text-foreground'
    : qa.grade === 'S' || qa.grade === 'A'
      ? 'text-action-text'
      : qa.grade === 'B'
        ? 'text-foreground'
        : 'text-warning-foreground';

  const nesHardwareStrip = showNesHardwareStrip && onRenderNesHardware ? (
    <div
      data-testid="qa-nes-hardware-strip"
      className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-emerald-600/35 bg-emerald-50/70 px-2.5 py-2 text-[11px] text-emerald-950 dark:border-emerald-500/35 dark:bg-emerald-950/35 dark:text-emerald-100"
    >
      <div className="flex min-w-0 items-center gap-1.5 font-medium">
        <Cpu className="h-3.5 w-3.5 shrink-0 text-emerald-700 dark:text-emerald-300" aria-hidden="true" />
        <span className="truncate">{t('qa.nesRender.title')}</span>
      </div>
      <div className="flex flex-wrap items-center gap-1.5">
        <label className="sr-only" htmlFor={`nes-drum-${audioPath || 'track'}`}>
          {t('qa.nesRender.drumModeLabel')}
        </label>
        <select
          id={`nes-drum-${audioPath || 'track'}`}
          data-testid="select-nes-drum-mode"
          aria-label={t('qa.nesRender.drumModeLabel')}
          value={nesDrumMode}
          disabled={nesRendering}
          onChange={e => setNesDrumMode(normalizeNesDrumMode(e.target.value))}
          className="h-7 rounded-md border border-input bg-background px-2 text-[11px] font-medium text-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-50 cursor-pointer"
        >
          <option value="full_5ch_dpcm">{t('qa.nesRender.drumFull')}</option>
          <option value="lfsr_only">{t('qa.nesRender.drumLfsrOnly')}</option>
          <option value="none">{t('qa.nesRender.drumNone')}</option>
        </select>
        <Button
          type="button"
          variant="default"
          size="xs"
          data-testid="btn-render-nes-hardware"
          disabled={nesRendering}
          onClick={() => void onRenderNesHardware(nesDrumMode)}
          className="h-7 bg-action px-2.5 text-[11px] font-semibold text-action-foreground hover:bg-action/90"
        >
          {nesRendering ? (
            <Loader2 className="h-3 w-3 animate-spin" />
          ) : (
            <Cpu className="h-3 w-3" />
          )}
          <span>{t(nesRendering ? 'qa.nesRender.rendering' : 'qa.nesRender.actionBtn')}</span>
        </Button>
      </div>
    </div>
  ) : null;

  const hasCompactHeader = Boolean(
    activeAbcSec || activeStage || transferStats || onSwapAB || onToggleLoop,
  );

  return (
    <div
      data-testid="track-timeline-view"
      className={cn(
        'rounded-lg border border-border bg-raised text-foreground',
        compact ? 'space-y-2 p-2.5' : 'space-y-2.5 p-3',
      )}
    >
      {/* 1. Top Transport & Live Readout Bar (deduplicated slim header when compact above PlayerDock) */}
      {compact ? (
        hasCompactHeader && (
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex min-w-0 flex-wrap items-center gap-1.5">
              {activeAbcSec && (
                <span
                  data-testid="timeline-live-section"
                  className="inline-flex max-w-40 items-center truncate rounded-md border border-action/40 bg-card dark:bg-action/10 px-1.5 py-0.5 text-[11px] font-medium text-action-text"
                >
                  {sectionLabel(activeAbcSec.name, locale)}
                </span>
              )}

              {activeStage && (
                <span
                  data-testid="timeline-live-stage"
                  className="inline-flex max-w-52 items-center gap-1 truncate rounded-md border border-selected-border bg-selected px-1.5 py-0.5 text-[11px] font-medium text-selected-foreground"
                >
                  <span>{sectionLabel(activeStage.tag, locale)}</span>
                  {activeStage.instruments.length > 0 && (
                    <span className="truncate font-normal opacity-85">
                      · {activeStage.instruments.slice(0, 2).join(', ')}
                    </span>
                  )}
                </span>
              )}

              {transferStats && (
                <span
                  data-testid="timeline-transfer-stats"
                  className="inline-flex items-center rounded-md border border-border bg-secondary px-1.5 py-0.5 font-mono text-[10px] text-secondary-foreground"
                >
                  {t('timeline.transferStatsBadge', {
                    moved: transferStats.moved,
                    chords: transferStats.chords_kept,
                  })}
                </span>
              )}
            </div>

            <div className="flex shrink-0 items-center gap-1.5">
              {onSwapAB && (
                <button
                  type="button"
                  data-testid="timeline-btn-ab"
                  onClick={onSwapAB}
                  className="inline-flex h-6 items-center gap-1 rounded-md border border-border bg-card px-2 text-[11px] font-medium text-foreground transition-colors hover:bg-accent hover:text-accent-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <ArrowLeftRight className="h-3 w-3" />
                  <span>{abLabel || t('player.swapAB')}</span>
                </button>
              )}
              {onToggleLoop && (
                <button
                  type="button"
                  data-testid="timeline-btn-loop"
                  aria-pressed={loop}
                  onClick={onToggleLoop}
                  className={cn(
                    'inline-flex h-6 items-center gap-1 rounded-md border px-2 text-[11px] font-medium transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                    loop
                      ? 'border-action/40 bg-card dark:bg-action/10 text-action-text'
                      : 'border-border bg-card text-muted-foreground hover:bg-accent hover:text-foreground',
                  )}
                >
                  <Repeat className="h-3 w-3" />
                  <span>{t(loop ? 'timeline.loopOn' : 'timeline.loopOff')}</span>
                </button>
              )}
            </div>
          </div>
        )
      ) : (
        <>
          <div className="flex flex-wrap items-center justify-between gap-2">
            <div className="flex min-w-0 flex-wrap items-center gap-2">
              <button
                type="button"
                data-testid="timeline-btn-play"
                onClick={onTogglePlay}
                aria-label={t(isCurrent && playing ? 'takes.pause' : 'takes.play')}
                className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-action text-action-foreground shadow-xs transition-colors hover:bg-action/90 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                {isCurrent && playing ? (
                  <Pause className="h-3.5 w-3.5" />
                ) : (
                  <Play className="ml-0.5 h-3.5 w-3.5" />
                )}
              </button>

              <span className="shrink-0 font-mono text-[11px] tabular-nums text-muted-foreground">
                <span className="font-medium text-foreground">{formatClock(effectiveTime)}</span>
                {' / '}
                {formatClock(safeDuration)}
              </span>

              {activeAbcSec && (
                <span
                  data-testid="timeline-live-section"
                  className="inline-flex max-w-40 items-center truncate rounded-md border border-action/40 bg-card dark:bg-action/10 px-1.5 py-0.5 text-[11px] font-medium text-action-text"
                >
                  {sectionLabel(activeAbcSec.name, locale)}
                </span>
              )}

              {activeStage && (
                <span
                  data-testid="timeline-live-stage"
                  className="inline-flex max-w-52 items-center gap-1 truncate rounded-md border border-selected-border bg-selected px-1.5 py-0.5 text-[11px] font-medium text-selected-foreground"
                >
                  <span>{sectionLabel(activeStage.tag, locale)}</span>
                  {activeStage.instruments.length > 0 && (
                    <span className="truncate font-normal opacity-85">
                      · {activeStage.instruments.slice(0, 2).join(', ')}
                    </span>
                  )}
                </span>
              )}

              {transferStats && (
                <span
                  data-testid="timeline-transfer-stats"
                  className="inline-flex items-center rounded-md border border-border bg-secondary px-1.5 py-0.5 font-mono text-[10px] text-secondary-foreground"
                >
                  {t('timeline.transferStatsBadge', {
                    moved: transferStats.moved,
                    chords: transferStats.chords_kept,
                  })}
                </span>
              )}
            </div>

            <div className="flex shrink-0 items-center gap-1.5">
              {onSwapAB && (
                <button
                  type="button"
                  data-testid="timeline-btn-ab"
                  onClick={onSwapAB}
                  className="inline-flex h-7 items-center gap-1 rounded-md border border-border bg-card px-2 text-[11px] font-medium text-foreground transition-colors hover:bg-accent hover:text-accent-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                >
                  <ArrowLeftRight className="h-3 w-3" />
                  <span>{abLabel || t('player.swapAB')}</span>
                </button>
              )}
              {onToggleLoop && (
                <button
                  type="button"
                  data-testid="timeline-btn-loop"
                  aria-pressed={loop}
                  onClick={onToggleLoop}
                  className={cn(
                    'inline-flex h-7 items-center gap-1 rounded-md border px-2 text-[11px] font-medium transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                    loop
                      ? 'border-action/40 bg-card dark:bg-action/10 text-action-text'
                      : 'border-border bg-card text-muted-foreground hover:bg-accent hover:text-foreground',
                  )}
                >
                  <Repeat className="h-3 w-3" />
                  <span>{t(loop ? 'timeline.loopOn' : 'timeline.loopOff')}</span>
                </button>
              )}
            </div>
          </div>

          {/* 2. Real Waveform Scrub Bar + Time Ruler + Live Playhead */}
          <div className="space-y-1">
            <div
              className="relative h-11 w-full overflow-hidden rounded-md border border-border bg-card focus-within:ring-2 focus-within:ring-ring"
              data-testid="timeline-waveform-box"
            >
              {waveformPath && analysis?.peaks ? (
                <>
                  <svg
                    viewBox={`0 0 ${analysis.peaks.length - 1} 100`}
                    preserveAspectRatio="none"
                    className="pointer-events-none absolute inset-0 h-full w-full fill-muted-foreground/35"
                    aria-hidden="true"
                  >
                    <path d={waveformPath} />
                  </svg>
                  <svg
                    viewBox={`0 0 ${analysis.peaks.length - 1} 100`}
                    preserveAspectRatio="none"
                    className="pointer-events-none absolute inset-0 h-full w-full fill-action"
                    style={{ clipPath: `inset(0 ${100 - playedPct}% 0 0)` }}
                    aria-hidden="true"
                  >
                    <path d={waveformPath} />
                  </svg>
                </>
              ) : (
                <div className="pointer-events-none absolute inset-x-2 top-1/2 h-1.5 -translate-y-1/2 overflow-hidden rounded-full bg-muted">
                  <div className="h-full rounded-full bg-action" style={{ width: `${playedPct}%` }} />
                </div>
              )}

              {/* Section boundary markers on waveform */}
              {abcSections.map((sec, idx) =>
                idx > 0 ? (
                  <span
                    key={`wf-mark-${idx}`}
                    aria-hidden="true"
                    className="pointer-events-none absolute inset-y-0 w-px bg-border"
                    style={{ left: `${Math.min(100, (sec.atSeconds / safeDuration) * 100)}%` }}
                  />
                ) : null,
              )}

              {/* Crisp vertical playhead */}
              <span
                aria-hidden="true"
                className="pointer-events-none absolute inset-y-0 w-0.5 bg-action"
                style={{ left: `${playedPct}%` }}
              />

              <input
                type="range"
                data-testid="timeline-scrub"
                aria-label={t('player.seek')}
                min={0}
                max={safeDuration}
                step={0.1}
                value={effectiveTime}
                onChange={e => onSeek(parseFloat(e.target.value))}
                className="absolute inset-0 h-full w-full cursor-pointer opacity-0"
              />
            </div>

            <div className="flex items-center justify-between px-0.5 font-mono text-[10px] tabular-nums text-muted-foreground">
              {rulerTicks.map((tick, idx) => (
                <span key={idx}>{tick.label}</span>
              ))}
            </div>
          </div>
        </>
      )}

      {/* 3. Lane A · Actual ABC Score Sections */}
      {abcSections.length > 0 && (
        <section data-testid="timeline-lane-actual" className="space-y-1">
          <div className="flex items-center justify-between gap-2 text-[11px]">
            <span className="font-medium text-foreground">{t('timeline.laneActual')}</span>
            <span className="font-mono text-[10px] text-muted-foreground">
              {t('timeline.sectionCount', { count: abcSections.length })}
            </span>
          </div>
          <div
            data-testid={legacySectionTestIds ? 'track-actual-sections' : undefined}
            className="flex gap-1 overflow-x-auto p-0.5"
          >
            {abcSections.map((sec, idx) => {
              const segDur = Math.max(1, sec.endSeconds - sec.atSeconds);
              const isActive = isCurrent && idx === activeAbcIdx;
              const label = sectionLabel(sec.name, locale);
              const clock = formatClock(sec.atSeconds);
              return (
                <button
                  key={`${sec.name}-${idx}`}
                  type="button"
                  aria-current={isActive ? 'true' : undefined}
                  data-testid={
                    legacySectionTestIds
                      ? `track-actual-section-${idx}`
                      : `timeline-actual-section-${idx}`
                  }
                  title={t('takes.actualSectionSeekHint', { name: label, time: clock })}
                  onClick={() => onSeek(sec.atSeconds)}
                  style={{ flexGrow: segDur, flexBasis: 0 }}
                  className={cn(
                    'relative flex min-w-24 flex-col gap-0.5 overflow-hidden rounded-md border px-2 py-1.5 text-left transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                    isActive
                      ? 'border-action bg-card dark:bg-action/10 text-foreground'
                      : 'border-border bg-card text-foreground hover:bg-accent/60',
                  )}
                >
                  {isActive && (
                    <span
                      aria-hidden="true"
                      className="pointer-events-none absolute inset-x-0 top-0 h-0.5 bg-action"
                    />
                  )}
                  <span className="flex items-baseline justify-between gap-1">
                    <span className={cn('truncate text-[11px] font-semibold', isActive && 'text-action-text')}>
                      {label}
                    </span>
                    <span
                      className={cn(
                        'shrink-0 font-mono text-[10px] tabular-nums',
                        isActive ? 'text-foreground/85' : 'text-muted-foreground',
                      )}
                    >
                      {clock}
                    </span>
                  </span>
                  <span
                    className={cn(
                      'flex flex-wrap items-center gap-x-1.5 gap-y-0.5 font-mono text-[10px]',
                      isActive ? 'text-foreground/85' : 'text-muted-foreground',
                    )}
                  >
                    {sec.bars > 0 && <span>{t('timeline.bars', { count: sec.bars })}</span>}
                    {sec.chords.length > 0 && (
                      <span
                        className={cn('truncate', isActive ? 'text-foreground' : 'text-foreground/80')}
                        title={sec.chords.join(' → ')}
                      >
                        {sec.chords.slice(0, 4).join(' → ')}
                      </span>
                    )}
                  </span>
                </button>
              );
            })}
          </div>
        </section>
      )}

      {/* 4. Lane B · Stage Instrumentation & Development Reference */}
      {resolvedStages.length > 0 && (
        <section data-testid="timeline-lane-stages" className="space-y-1">
          <div className="flex flex-wrap items-center justify-between gap-2 text-[11px]">
            <span className="font-medium text-foreground">{t('timeline.laneStages')}</span>
            {arrangementArc && !compact && (
              <span className="max-w-md truncate text-[10px] text-muted-foreground" title={arrangementArc}>
                {arrangementArc}
              </span>
            )}
          </div>
          <div className="flex gap-1 overflow-x-auto p-0.5">
            {resolvedStages.map((st, idx) => {
              const segDur = Math.max(1, st.end_s - st.start_s);
              const isActive = isCurrent && idx === activeStageIdx;
              const label = sectionLabel(st.tag, locale);
              const clock = formatClock(st.start_s);
              return (
                <button
                  key={`${st.tag}-${idx}`}
                  type="button"
                  aria-current={isActive ? 'true' : undefined}
                  data-testid={`timeline-stage-section-${idx}`}
                  title={t('takes.actualSectionSeekHint', { name: label, time: clock })}
                  onClick={() => onSeek(st.start_s)}
                  style={{ flexGrow: segDur, flexBasis: 0 }}
                  className={cn(
                    'flex min-w-24 flex-col gap-1 rounded-md border px-2 py-1.5 text-left transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                    isActive
                      ? 'border-selected-border bg-selected text-selected-foreground'
                      : 'border-border bg-muted/60 text-foreground hover:bg-accent/60',
                  )}
                >
                  <span className="flex items-baseline justify-between gap-1">
                    <span className="truncate text-[11px] font-medium">{label}</span>
                    <span
                      className={cn(
                        'shrink-0 font-mono text-[10px] tabular-nums',
                        isActive ? 'text-selected-foreground/85' : 'text-muted-foreground',
                      )}
                    >
                      {clock}
                    </span>
                  </span>
                  {st.instruments.length > 0 ? (
                    <span className="flex flex-wrap gap-1">
                      {st.instruments.slice(0, compact ? 2 : 3).map((inst, j) => (
                        <span
                          key={j}
                          className="max-w-full truncate rounded border border-border bg-secondary px-1 py-0.2 text-[10px] text-secondary-foreground"
                        >
                          {inst}
                        </span>
                      ))}
                    </span>
                  ) : st.note ? (
                    <span
                      className={cn(
                        'line-clamp-1 text-[10px]',
                        isActive ? 'text-selected-foreground/85' : 'text-muted-foreground',
                      )}
                      title={st.note}
                    >
                      {st.note}
                    </span>
                  ) : null}
                </button>
              );
            })}
          </div>
        </section>
      )}

      {/* 5. Integrated Quantitative QA Scorecard (1-line summary at rest; auto-expands on issues) */}
      {(qa || onEvaluateQa || showNesHardwareStrip) && (
        <section
          data-testid="track-qa-card"
          className="rounded-md border border-border bg-card text-foreground"
        >
          {qa ? (
            <QuietDisclosure
              compact
              testId="btn-toggle-qa-breakdown"
              open={qaExpanded}
              onOpenChange={setQaExpanded}
              className="rounded-none border-0 bg-transparent"
              bodyClassName="space-y-2"
              title={
                <span
                  title={t('timeline.qaExpand')}
                  className="inline-flex flex-wrap items-center gap-1.5 font-mono text-xs tabular-nums"
                >
                  <Gauge className="h-3.5 w-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
                  <span className="font-semibold text-foreground">
                    QA {qa.total_score.toFixed(1)} / 100
                  </span>
                  <span aria-hidden="true" className="text-muted-foreground">
                    ·
                  </span>
                  <span className={cn('font-semibold', gradeTextClass)}>{qa.grade}</span>
                  {qa.analyzer_domain && (
                    <span
                      data-testid="qa-domain-badge"
                      className={cn(
                        'inline-flex items-center rounded border px-1.5 py-0.5 font-sans text-[10px] font-medium leading-tight',
                        qa.analyzer_domain === 'chiptune_hardware'
                          ? 'border-emerald-600/40 bg-emerald-50 text-emerald-800 dark:border-emerald-500/40 dark:bg-emerald-950/45 dark:text-emerald-200'
                          : 'border-border bg-secondary text-secondary-foreground',
                      )}
                    >
                      {qaDomainLabel(qa.analyzer_domain, t)}
                    </span>
                  )}
                </span>
              }
              note={
                <span
                  className={cn(
                    'inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[10px] font-medium leading-tight',
                    fatalIssues.length > 0
                      ? 'border-red-600/50 bg-red-50 text-red-800 dark:border-red-400/50 dark:bg-red-950/55 dark:text-red-200'
                      : qaIssuesCount > 0
                        ? 'border-warning/40 bg-card dark:bg-warning/15 text-warning-foreground'
                        : 'border-border bg-card dark:bg-muted/60 text-muted-foreground',
                  )}
                >
                  {fatalIssues.length > 0 ? (
                    <AlertCircle className="h-2.5 w-2.5 shrink-0" aria-hidden="true" />
                  ) : qaIssuesCount > 0 ? (
                    <AlertTriangle className="h-2.5 w-2.5 shrink-0" aria-hidden="true" />
                  ) : null}
                  <span>
                    {qaIssuesCount > 0
                      ? t('timeline.qaSummaryIssues', { count: qaIssuesCount })
                      : t('timeline.qaSummaryClean')}
                  </span>
                </span>
              }
              actions={
                onEvaluateQa ? (
                  <Button
                    type="button"
                    variant="ghost"
                    size="xs"
                    data-testid="btn-evaluate-qa"
                    disabled={evaluatingQa}
                    onClick={e => {
                      e.stopPropagation();
                      onEvaluateQa();
                    }}
                    className="h-6 px-2 text-[11px] text-muted-foreground hover:text-foreground"
                  >
                    {evaluatingQa ? (
                      <Loader2 className="h-3 w-3 animate-spin" />
                    ) : (
                      <RefreshCw className="h-3 w-3" />
                    )}
                    <span>{t('qa.reEvaluate')}</span>
                  </Button>
                ) : undefined
              }
            >
              {/* 4 Breakdown Bars */}
              <div
                data-testid="qa-breakdown-bars"
                className={cn(
                  'grid gap-2',
                  compact ? 'grid-cols-2 sm:grid-cols-4' : 'grid-cols-1 sm:grid-cols-2',
                )}
              >
                {breakdownRows.map(row => {
                  const pct = row.max > 0 ? Math.max(0, Math.min(100, (row.score / row.max) * 100)) : 0;
                  const barColor =
                    pct >= 85 ? 'bg-action' : pct >= 65 ? 'bg-foreground/70' : 'bg-warning';
                  return (
                    <div key={row.key} data-testid="qa-breakdown-bar" className="space-y-1">
                      <div className="flex items-center justify-between gap-1 text-[11px]">
                        <span className="truncate text-muted-foreground">{row.label}</span>
                        <span className="shrink-0 font-mono tabular-nums text-foreground">
                          {row.score.toFixed(1)}/{row.max}
                        </span>
                      </div>
                      <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
                        <div
                          className={cn('h-full rounded-full transition-all', barColor)}
                          style={{ width: `${pct}%` }}
                        />
                      </div>
                    </div>
                  );
                })}
              </div>

              {/* Acoustic Metric Readouts */}
              {metricReadouts.length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                  {metricReadouts.map(m => (
                    <span
                      key={m.label}
                      className="inline-flex items-center gap-1 rounded border border-border bg-muted/60 px-1.5 py-0.5 font-mono text-[10px] text-muted-foreground"
                    >
                      <span>{m.label}</span>
                      <span className="font-medium text-foreground">{m.value}</span>
                    </span>
                  ))}
                </div>
              )}

              {/* V8.4 / V8.6 Compact QA Diagnostics Strip (ABC Melody, Spectral Bands, ONNX Audit, Modal Fit, Hardware Purity) */}
              {(diagnosticPills.length > 0 || hardwarePurity) && (
                <div
                  data-testid="qa-diagnostics-strip"
                  className="flex flex-wrap items-center gap-1.5 pt-0.5"
                >
                  {diagnosticPills.map(pill => (
                    <span
                      key={pill.id}
                      data-testid={`qa-diag-pill-${pill.id}`}
                      title={pill.title}
                      className={cn(
                        'inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[10px] font-medium leading-tight',
                        pill.tone === 'danger'
                          ? 'border-red-600/50 bg-red-50 text-red-800 dark:border-red-400/50 dark:bg-red-950/55 dark:text-red-200'
                          : pill.tone === 'warn'
                            ? 'border-amber-600/45 bg-amber-50 text-amber-900 dark:border-amber-400/45 dark:bg-amber-950/45 dark:text-amber-200'
                            : 'border-border bg-muted/70 text-foreground',
                      )}
                    >
                      {pill.tone !== 'ok' && (
                        <AlertTriangle className="h-2.5 w-2.5 shrink-0" aria-hidden="true" />
                      )}
                      <span>{pill.label}</span>
                    </span>
                  ))}

                  {hardwarePurity && (
                    <span
                      data-testid="qa-hardware-purity"
                      title={`${hardwarePurity.profile || hardwarePurity.purity_profile || 'chiptune'} · ${hardwarePurity.total_score.toFixed(1)} (${hardwarePurity.grade})`}
                      className={cn(
                        'inline-flex items-center gap-1 rounded border px-1.5 py-0.5 font-mono text-[10px] font-medium leading-tight',
                        hardwarePurity.severity === 'fatal'
                          ? 'border-red-600/50 bg-red-50 text-red-800 dark:border-red-400/50 dark:bg-red-950/55 dark:text-red-200'
                          : hardwarePurity.severity === 'warning'
                            ? 'border-amber-600/45 bg-amber-50 text-amber-900 dark:border-amber-400/45 dark:bg-amber-950/45 dark:text-amber-200'
                            : 'border-emerald-600/40 bg-emerald-50 text-emerald-800 dark:border-emerald-500/40 dark:bg-emerald-950/45 dark:text-emerald-200',
                      )}
                    >
                      {hardwarePurity.severity === 'fatal' ? (
                        <AlertCircle className="h-2.5 w-2.5 shrink-0" aria-hidden="true" />
                      ) : hardwarePurity.severity === 'warning' ? (
                        <AlertTriangle className="h-2.5 w-2.5 shrink-0" aria-hidden="true" />
                      ) : (
                        <Cpu className="h-2.5 w-2.5 shrink-0" aria-hidden="true" />
                      )}
                      <span>
                        {t('qa.hardwarePurity.label')} {hardwarePurity.grade} (
                        {hardwarePurity.total_score.toFixed(0)}) ·{' '}
                        {formatHardwarePurityTelemetry(hardwarePurity)}
                      </span>
                    </span>
                  )}
                </div>
              )}

              {/* V8.7 Collapsible QA Standards & Empirical Benchmark Panel */}
              {(qaChecks.length > 0 || spectralBars.length > 0) && (
                <QuietDisclosure
                  compact
                  testId="btn-toggle-qa-standards"
                  open={standardsOpen}
                  onOpenChange={setStandardsOpen}
                  className="rounded-md border border-border bg-card"
                  bodyClassName="space-y-2.5"
                  title={
                    <span className="inline-flex items-center gap-1.5 font-medium text-foreground">
                      <SlidersHorizontal
                        className="h-3 w-3 shrink-0 text-muted-foreground"
                        aria-hidden="true"
                      />
                      <span>{t('qa.standards.title')}</span>
                    </span>
                  }
                  note={
                    <span className="font-mono text-[10px] text-muted-foreground">
                      {spectralBars.length > 0
                        ? t('qa.standards.summary', {
                            checks: qaChecks.length,
                            bands: spectralBars.length,
                          })
                        : t('qa.standards.summaryChecksOnly', { checks: qaChecks.length })}
                    </span>
                  }
                >
                  <div data-testid="qa-standards-panel" className="space-y-2.5">
                    {qaChecks.length > 0 && (
                      <div
                        className={cn(
                          'grid gap-1.5',
                          compact
                            ? 'grid-cols-1 sm:grid-cols-2'
                            : 'grid-cols-1 sm:grid-cols-2 lg:grid-cols-3',
                        )}
                      >
                        {qaChecks.map(c => {
                          const label =
                            locale === 'zh-CN'
                              ? c.label_zh || c.label_en
                              : c.label_en || c.label_zh;
                          const thresholdText =
                            locale === 'zh-CN'
                              ? c.threshold_text_zh || c.threshold_text_en
                              : c.threshold_text_en || c.threshold_text_zh;
                          const referenceText =
                            locale === 'zh-CN'
                              ? c.reference_zh || c.reference_en
                              : c.reference_en || c.reference_zh;
                          const valueColorClass =
                            c.status === 'fail'
                              ? 'text-red-700 dark:text-red-300'
                              : c.status === 'warning'
                                ? 'text-amber-800 dark:text-amber-300'
                                : 'text-action-text';
                          const cardSurfaceClass =
                            c.status === 'fail'
                              ? 'border-red-600/45 bg-red-50/75 dark:border-red-400/45 dark:bg-red-950/35'
                              : c.status === 'warning'
                                ? 'border-amber-600/40 bg-amber-50/70 dark:border-amber-400/40 dark:bg-amber-950/30'
                                : 'border-border bg-card';
                          const tierBadgeClass = c.is_advisory
                            ? 'border-amber-600/40 bg-amber-50 text-amber-900 dark:border-amber-400/40 dark:bg-amber-950/60 dark:text-amber-200'
                            : c.status === 'fail'
                              ? 'border-red-600/50 bg-red-100 text-red-900 dark:border-red-400/50 dark:bg-red-950/70 dark:text-red-200'
                              : 'border-border bg-secondary text-secondary-foreground';

                          return (
                            <div
                              key={c.id}
                              data-testid={`qa-check-card-${c.id}`}
                              className={cn(
                                'flex flex-col justify-between gap-1.5 rounded-md border px-2 py-1.5 text-[11px]',
                                cardSurfaceClass,
                              )}
                            >
                              <div className="flex items-start justify-between gap-1.5">
                                <span
                                  className="min-w-0 truncate font-medium text-foreground"
                                  title={label}
                                >
                                  {label}
                                </span>
                                <span
                                  className={cn(
                                    'shrink-0 rounded border px-1 py-0.5 text-[9px] font-semibold leading-none whitespace-nowrap',
                                    tierBadgeClass,
                                  )}
                                >
                                  {c.is_advisory
                                    ? t('qa.standards.badgeAdvisory')
                                    : t('qa.standards.badgeHardGate')}
                                </span>
                              </div>

                              <div
                                className={cn(
                                  'font-mono text-xs font-semibold tabular-nums leading-snug',
                                  valueColorClass,
                                )}
                              >
                                {c.value_text}
                              </div>

                              <div className="space-y-0.5 border-t border-border/60 pt-1 text-[10px] leading-tight text-muted-foreground">
                                <div className="flex items-baseline justify-between gap-1.5">
                                  <span className="shrink-0">{t('qa.standards.thresholdLabel')}</span>
                                  <span
                                    className="truncate font-mono text-foreground"
                                    title={thresholdText}
                                  >
                                    {thresholdText}
                                  </span>
                                </div>
                                <div className="flex items-baseline justify-between gap-1.5">
                                  <span className="shrink-0">{t('qa.standards.referenceLabel')}</span>
                                  <span className="truncate font-mono" title={referenceText}>
                                    {referenceText}
                                  </span>
                                </div>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}

                    {spectralBars.length > 0 && (
                      <div
                        data-testid="qa-spectral-bars"
                        className="space-y-1.5 rounded-md border border-border bg-card px-2.5 py-2"
                      >
                        <div className="flex items-center justify-between gap-2 text-[10px] font-medium text-muted-foreground">
                          <span>{t('qa.standards.spectralTitle')}</span>
                          <span className="font-mono">
                            {spectralBars.length >= 5
                              ? t('qa.standards.spectralMode5')
                              : t('qa.standards.spectralMode3')}
                          </span>
                        </div>
                        <div className="space-y-1.5">
                          {spectralBars.map(bar => {
                            const barLabel =
                              locale === 'zh-CN'
                                ? bar.label_zh || bar.label_en
                                : bar.label_en || bar.label_zh;
                            const refText =
                              locale === 'zh-CN'
                                ? bar.ref_text_zh || bar.ref_text_en
                                : bar.ref_text_en || bar.ref_text_zh;
                            const pctClamped = Math.max(0, Math.min(100, bar.pct));
                            const fillClass =
                              bar.tone === 'fail'
                                ? 'bg-red-600 dark:bg-red-400'
                                : bar.tone === 'warning'
                                  ? 'bg-amber-600 dark:bg-amber-400'
                                  : bar.tone === 'ok'
                                    ? 'bg-action'
                                    : 'bg-foreground/65';
                            const pctTextClass =
                              bar.tone === 'fail'
                                ? 'text-red-700 dark:text-red-300'
                                : bar.tone === 'warning'
                                  ? 'text-amber-800 dark:text-amber-300'
                                  : bar.tone === 'ok'
                                    ? 'text-action-text'
                                    : 'text-foreground';
                            return (
                              <div key={bar.id} className="space-y-0.5">
                                <div className="flex flex-wrap items-baseline justify-between gap-2 text-[10px]">
                                  <span className="font-medium text-foreground">{barLabel}</span>
                                  <span className="inline-flex items-baseline gap-2 font-mono tabular-nums">
                                    <span className={cn('font-semibold', pctTextClass)}>
                                      {bar.pct.toFixed(1)}%
                                    </span>
                                    {refText && (
                                      <span className="text-muted-foreground">{refText}</span>
                                    )}
                                  </span>
                                </div>
                                <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
                                  <div
                                    className={cn('h-full rounded-full transition-all', fillClass)}
                                    style={{ width: `${pctClamped}%` }}
                                  />
                                </div>
                              </div>
                            );
                          })}
                        </div>
                      </div>
                    )}
                  </div>
                </QuietDisclosure>
              )}

              {/* V8.6 Tier 1: Red Hard Defects */}
              {fatalIssues.length > 0 && (
                <div
                  data-testid="qa-fatal-issues"
                  className="space-y-1 rounded-md border border-red-600/50 bg-red-50 px-2.5 py-2 text-[11px] text-red-900 dark:border-red-400/50 dark:bg-red-950/50 dark:text-red-200"
                >
                  <div className="flex items-center gap-1.5 font-semibold">
                    <AlertCircle className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                    <span>{t('qa.fatalTitle')}</span>
                  </div>
                  <ul className="list-disc space-y-0.5 pl-4 leading-snug">
                    {fatalIssues.map((issue, i) => (
                      <li key={i}>{issue}</li>
                    ))}
                  </ul>
                </div>
              )}

              {/* V8.6 Tier 2: Amber Non-Blocking Advisory Warnings */}
              {advisoryWarnings.length > 0 && (
                <div
                  data-testid="qa-advisory-warnings"
                  className="space-y-1 rounded-md border border-amber-600/45 bg-amber-50/90 px-2.5 py-2 text-[11px] text-amber-900 dark:border-amber-400/40 dark:bg-amber-950/40 dark:text-amber-200"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 font-semibold">
                      <Info className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
                      <span>{t('qa.advisoryTitle')}</span>
                    </span>
                    <span className="rounded border border-amber-600/35 bg-amber-100/80 px-1.5 py-0.5 text-[10px] font-medium leading-none text-amber-900 dark:border-amber-400/35 dark:bg-amber-900/45 dark:text-amber-200">
                      {t('qa.advisoryBadge')}
                    </span>
                  </div>
                  <ul className="list-disc space-y-0.5 pl-4 leading-snug">
                    {advisoryWarnings.map((warn, i) => (
                      <li key={i}>{warn}</li>
                    ))}
                  </ul>
                </div>
              )}

              {/* Remaining Deduplicated General QA Diagnostics Issues */}
              {generalIssues.length > 0 && (
                <div
                  data-testid="qa-issues-box"
                  className="space-y-1 rounded-md border border-warning/40 bg-card dark:bg-warning/10 px-2.5 py-2 text-[11px] text-warning-foreground"
                >
                  <div className="flex items-center gap-1.5 font-semibold">
                    <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                    <span>{t('qa.issuesTitle')}</span>
                  </div>
                  <ul className="list-disc space-y-0.5 pl-4 leading-snug">
                    {generalIssues.map((issue, i) => (
                      <li key={i}>{issue}</li>
                    ))}
                  </ul>
                </div>
              )}

              {/* V8.6 Structured Remediation Action Pills */}
              {remediations.length > 0 && (
                <div className="flex flex-wrap items-center gap-1.5 pt-0.5">
                  {remediations.map(r => {
                    const label =
                      locale === 'zh-CN'
                        ? r.label_zh || r.label_en
                        : r.label_en || r.label_zh;
                    const isNesAction = r.action === 'render_nes_2a03';
                    const canInvoke = isNesAction && Boolean(onRenderNesHardware);
                    return (
                      <button
                        key={r.id}
                        type="button"
                        data-testid={`btn-qa-remediation-${r.id}`}
                        disabled={nesRendering || !canInvoke}
                        onClick={() => {
                          if (isNesAction && onRenderNesHardware) {
                            void onRenderNesHardware(nesDrumMode);
                          }
                        }}
                        className={cn(
                          'inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-[11px] font-medium transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:opacity-60',
                          canInvoke ? 'cursor-pointer' : 'cursor-default',
                          r.severity === 'fatal'
                            ? 'border-red-600/50 bg-red-50 text-red-900 hover:bg-red-100 dark:border-red-400/50 dark:bg-red-950/60 dark:text-red-100 dark:hover:bg-red-900/60'
                            : 'border-amber-600/45 bg-amber-50 text-amber-900 hover:bg-amber-100 dark:border-amber-400/45 dark:bg-amber-950/50 dark:text-amber-100 dark:hover:bg-amber-900/50',
                        )}
                      >
                        {isNesAction && nesRendering ? (
                          <Loader2 className="h-3 w-3 shrink-0 animate-spin" />
                        ) : isNesAction ? (
                          <Cpu className="h-3 w-3 shrink-0" />
                        ) : (
                          <AlertTriangle className="h-3 w-3 shrink-0" />
                        )}
                        <span>{label}</span>
                      </button>
                    );
                  })}
                </div>
              )}

              {/* V8.6 1-Click True 5-Channel NES 2A03 Hardware Re-Render Strip */}
              {nesHardwareStrip}
            </QuietDisclosure>
          ) : (
            <div className="space-y-2 px-2.5 py-2">
              {onEvaluateQa && (
                <div className="flex items-center justify-between gap-2">
                  <div className="flex items-center gap-2 text-xs text-muted-foreground">
                    <Gauge className="h-3.5 w-3.5 shrink-0" />
                    <span>{t('qa.notEvaluatedYet')}</span>
                  </div>
                  <Button
                    type="button"
                    variant="outline"
                    size="xs"
                    data-testid="btn-evaluate-qa"
                    disabled={evaluatingQa}
                    onClick={onEvaluateQa}
                  >
                    {evaluatingQa ? (
                      <Loader2 className="h-3 w-3 animate-spin" />
                    ) : (
                      <Gauge className="h-3 w-3" />
                    )}
                    <span>{t(evaluatingQa ? 'qa.evaluating' : 'qa.evaluateBtn')}</span>
                  </Button>
                </div>
              )}
              {nesHardwareStrip}
            </div>
          )}
        </section>
      )}
    </div>
  );
}
