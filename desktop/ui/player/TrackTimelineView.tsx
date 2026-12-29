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
} from 'lucide-react';
import { Button, QuietDisclosure, cn } from '../components/ui';
import { sectionLabel, sectionWeight, type Translate } from '../studio/musicianModel';
import { blockLabel, formatClock, parseAbcSections } from '../studio/recipeInfo';
import type {
  Locale,
  ModularStage,
  NesDrumMode,
  StageMarker,
  TrackQaHardwarePurity,
  TrackQaScore,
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

  useEffect(() => {
    setQaExpanded(qaIssuesCount > 0 || remediations.length > 0);
  }, [audioPath, qaIssuesCount, remediations.length]);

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
