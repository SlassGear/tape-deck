import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  AudioLines,
  Check,
  CheckCircle2,
  Download,
  FileMusic,
  FolderOpen,
  Loader2,
  Pause,
  Play,
  Shuffle,
  SlidersHorizontal,
  Sparkles,
  Target,
  WandSparkles,
} from 'lucide-react';
import { DropZone } from '../components/daw';
import { Button, cn, CollapsibleSection, InfoPopover } from '../components/ui';
import { getDroppedAudioFilePath, hasDraggedAudioFiles } from '../dndUtils';
import { pickLocalized } from '../i18n';
import { DawIcon } from '../icons';
import type {
  AppState,
  JobRecord,
  LibraryEntry,
  Locale,
  ModularComposition,
  ReverseCapabilities,
  ReverseProgressEvent,
  ReverseUpdatedMeta,
  ReverseVariationMode,
  StyleReverseAnalyzeOptions,
  StyleReversePresetMatch,
  StyleReverseResult,
  StyleReverseVariationResult,
  TrackRecord,
} from '../types';
import { buildInstrumentBlock } from './compositionOps';
import { classifyEngineStatus, EngineStatusBanner } from './EngineStatusBanner';
import { pickDiverseShowcases } from './quickContent';
import { blockLabel, compositionSummary, formatClock, keyLabel } from './recipeInfo';
import { applyReverseStyle, KEEP_ALL, trimReversePrompt, type ReverseKeep } from './reverseOps';

type BlueprintId = 'reference' | 'short-clip' | 'modern-pop-full';

/** Everything chosen on this page. Kept by the app, so that switching modes loses nothing. */
export interface ReverseChoices {
  mode: ReverseVariationMode;
  keep: ReverseKeep;
  instruments: string[];
  presetId: string;
  blueprint: BlueprintId;
  bridgeSolo: string;
  macroId: string;
  ensembleId: string;
  /** null: the engine's recommendation. */
  abc: boolean | null;
  /** The prompt as the user rewrote it, or null while it follows the choices. */
  prompt: string | null;
}

const presetIdOf = (p: StyleReversePresetMatch) => p.id || p.preset_id || '';

function instrumentNames(result: StyleReverseResult): string[] {
  if (result.detected_instruments?.length) return result.detected_instruments;
  return (result.detected_instrument_roles || []).map(r => r.name);
}

export function initialChoices(result: StyleReverseResult, mode: ReverseVariationMode = 'faithful'): ReverseChoices {
  return {
    mode,
    keep: KEEP_ALL,
    instruments: instrumentNames(result),
    presetId: result.recommended_preset_id || (result.top_presets?.[0] ? presetIdOf(result.top_presets[0]) : ''),
    blueprint: 'reference',
    bridgeSolo: '',
    macroId: '',
    ensembleId: '',
    abc: null,
    prompt: null,
  };
}

export interface ReverseViewProps {
  state: AppState;
  locale: Locale;
  t: (key: string, vars?: Record<string, string | number>) => string;
  result: StyleReverseResult | null;
  choices: ReverseChoices | null;
  onChoices: (next: ReverseChoices) => void;
  analyzing: boolean;
  analyzeProgress?: ReverseProgressEvent | null;
  analyzeStartedAt?: number | null;
  analyzeTargetEngine?: string | null;
  updatedMeta?: ReverseUpdatedMeta | null;
  transcribing: boolean;
  job?: JobRecord;
  blocked: string | null;
  submitting: boolean;
  playingPath: string | null;
  takes: React.ReactNode;
  onAnalyze: (audioPath: string, options?: StyleReverseAnalyzeOptions) => void;
  onChooseFile: () => void;
  onPlay: (audioPath: string, filename: string) => void;
  onGenerate: (composition: ModularComposition, mode: ReverseVariationMode) => void;
  onSendToMusician: (composition: ModularComposition, mode: ReverseVariationMode) => void;
  onCover: (composition: ModularComposition, mode: ReverseVariationMode) => void;
  onOpenEngineSettings: () => void;
  onOpenSettings: () => void;
  startingEngine?: boolean;
  onStartEngine?: () => void | Promise<void>;
  onNotice: (message: string) => void;
}

const MODES: Array<{ id: ReverseVariationMode; icon: typeof Target; shortKey: string }> = [
  { id: 'faithful', icon: Target, shortKey: 'reverse.faithfulShort' },
  { id: 'fresh-twist', icon: WandSparkles, shortKey: 'reverse.twistShort' },
  { id: 'mashup', icon: Shuffle, shortKey: 'reverse.mashupShort' },
];

const MAX_VISIBLE_CHIPS = 6;

const CHORD_CONFIDENCE_META: Record<'high' | 'medium' | 'low', { badgeClass: string; labelKey: string }> = {
  high: {
    badgeClass: 'border-emerald-500/35 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300',
    labelKey: 'reverse.chordConfHigh',
  },
  medium: {
    badgeClass: 'border-amber-500/35 bg-amber-500/10 text-amber-700 dark:text-amber-300',
    labelKey: 'reverse.chordConfMedium',
  },
  low: {
    badgeClass: 'border-border bg-muted text-muted-foreground',
    labelKey: 'reverse.chordConfLow',
  },
};

const SOLOS = [
  { id: 'auto', value: '', labelKey: 'reverse.soloAuto' },
  { id: 'alto-sax', value: 'Alto Saxophone', labelKey: 'reverse.soloAltoSax' },
  { id: 'jazz-guitar', value: 'Clean Jazz Guitar', labelKey: 'reverse.soloJazzGuitar' },
  { id: 'acoustic-piano', value: 'Acoustic Piano', labelKey: 'reverse.soloAcousticPiano' },
  { id: 'analog-synth', value: 'Analog Synth Lead', labelKey: 'reverse.soloAnalogSynth' },
];

const BLUEPRINTS: Array<{ id: BlueprintId; labelKey: string }> = [
  { id: 'reference', labelKey: 'reverse.bpReference' },
  { id: 'short-clip', labelKey: 'reverse.bpShortClip' },
  { id: 'modern-pop-full', labelKey: 'reverse.bpModernPop' },
];

/** The variation belongs to one set of choices; the key tells whether it is still the current one. */
function variationParams(result: StyleReverseResult, c: ReverseChoices): Record<string, unknown> {
  const all = instrumentNames(result);
  const params: Record<string, unknown> = { reverse_result: result, variation_mode: c.mode };
  if (c.mode === 'mashup') params.target_ensemble_id = c.ensembleId;
  else if (c.keep.instruments && c.instruments.length < all.length) params.selected_instruments = c.instruments;
  if (c.keep.sections && c.blueprint !== 'reference') params.blueprint_id = c.blueprint;
  if (c.mode === 'fresh-twist') {
    if (c.bridgeSolo) params.bridge_solo = c.bridgeSolo;
    if (c.macroId) params.macro_id = c.macroId;
  }
  return params;
}

function Chip({
  active,
  children,
  ...rest
}: { active: boolean } & React.ButtonHTMLAttributes<HTMLButtonElement>): React.ReactElement {
  return (
    <button
      type="button"
      aria-pressed={active}
      {...rest}
      className={cn(
        'inline-flex items-center gap-1.5 rounded-md border px-2 py-1 text-[11px] font-medium cursor-pointer disabled:cursor-not-allowed disabled:opacity-50',
        'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
        active
          ? 'border-selected-border bg-selected font-medium text-selected-foreground'
          : 'border-border bg-background text-foreground hover:border-foreground/30 hover:bg-accent/60',
      )}
    >
      {children}
    </button>
  );
}

export function formatElapsedSec(seconds: number): string {
  const s = Math.max(0, Math.floor(seconds));
  if (s < 60) return `${s}s`;
  const m = Math.floor(s / 60);
  const rem = s % 60;
  return `${m}m ${String(rem).padStart(2, '0')}s`;
}

function Step({
  n,
  title,
  children,
  muted,
  className,
  headerBadge,
}: {
  n: number;
  title: string;
  children?: React.ReactNode;
  muted?: string;
  className?: string;
  headerBadge?: React.ReactNode;
}) {
  return (
    <section
      data-testid={`reverse-step-${n}`}
      className={cn('rounded-xl border border-border bg-card p-4 transition-colors', className)}
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <h2 className="flex items-center gap-2 text-sm font-semibold">
          <span
            className={cn(
              'inline-flex h-5 w-5 items-center justify-center rounded-full text-[11px]',
              muted ? 'bg-muted text-muted-foreground' : 'bg-secondary text-secondary-foreground',
            )}
          >
            {n}
          </span>
          <span className={muted ? 'text-muted-foreground' : undefined}>{title}</span>
          {muted && <span className="text-xs font-normal text-muted-foreground">{muted}</span>}
        </h2>
        {headerBadge}
      </div>
      {children && <div className="mt-3 space-y-3">{children}</div>}
    </section>
  );
}

export function ReverseView({
  state,
  locale,
  t,
  result,
  choices,
  onChoices,
  analyzing,
  analyzeProgress,
  analyzeStartedAt,
  analyzeTargetEngine,
  updatedMeta,
  transcribing,
  job,
  blocked,
  submitting,
  playingPath,
  takes,
  onAnalyze,
  onChooseFile,
  onPlay,
  onGenerate,
  onSendToMusician,
  onCover,
  onOpenEngineSettings,
  onOpenSettings,
  startingEngine = false,
  onStartEngine,
  onNotice,
}: ReverseViewProps): React.ReactElement {
  const engineLifecycle = classifyEngineStatus(state, startingEngine);
  const [dropping, setDropping] = useState(false);
  const [moreOpen, setMoreOpen] = useState(false);
  const [tuneOpen, setTuneOpen] = useState(false);
  const [allInstrumentsOpen, setAllInstrumentsOpen] = useState(false);
  const [allMacrosOpen, setAllMacrosOpen] = useState(false);
  const [allEnsemblesOpen, setAllEnsemblesOpen] = useState(false);
  const [capabilities, setCapabilities] = useState<ReverseCapabilities | null>(
    state.setup.reverse_capabilities ?? null,
  );
  const [installingTagger, setInstallingTagger] = useState(false);
  const [taggerError, setTaggerError] = useState<string | null>(null);
  const [variation, setVariation] = useState<{ key: string; value: StyleReverseVariationResult } | null>(null);
  const [variationError, setVariationError] = useState<{ key: string; message: string } | null>(null);
  const [elapsedSec, setElapsedSec] = useState(0);
  const [flashSeq, setFlashSeq] = useState<number | null>(null);

  useEffect(() => {
    if (!analyzing) {
      setElapsedSec(0);
      return;
    }
    const base = analyzeStartedAt || Date.now();
    const tick = () => setElapsedSec(Math.max(0, Math.floor((Date.now() - base) / 1000)));
    tick();
    const id = window.setInterval(tick, 1000);
    return () => window.clearInterval(id);
  }, [analyzing, analyzeStartedAt]);

  useEffect(() => {
    if (!updatedMeta || analyzing || updatedMeta.hadFallback) return;
    setFlashSeq(updatedMeta.seq);
    const id = window.setTimeout(() => setFlashSeq(cur => (cur === updatedMeta.seq ? null : cur)), 2500);
    return () => window.clearTimeout(id);
  }, [updatedMeta, analyzing]);

  useEffect(() => {
    if (state.setup.reverse_capabilities) {
      setCapabilities(state.setup.reverse_capabilities);
    }
  }, [state.setup.reverse_capabilities]);

  useEffect(() => {
    if (capabilities) return;
    let cancelled = false;
    window.aceStudio
      .call<ReverseCapabilities>('style.capabilities')
      .then(res => {
        if (!cancelled && res && res.cli && res.tagger) {
          setCapabilities(res);
        }
      })
      .catch(() => {});
    return () => {
      cancelled = true;
    };
  }, [capabilities]);

  async function handleInstallOnnx() {
    setInstallingTagger(true);
    setTaggerError(null);
    try {
      const res = await window.aceStudio.call<
        ReverseCapabilities['tagger'] | { tagger: ReverseCapabilities['tagger'] }
      >('style.installTagger');
      const nextTagger =
        res && typeof res === 'object' && 'tagger' in res && res.tagger
          ? res.tagger
          : (res as ReverseCapabilities['tagger']);
      if (nextTagger && typeof nextTagger === 'object' && 'onnx_ready' in nextTagger) {
        setCapabilities(prev => ({
          cli: prev?.cli || { available: [], preferred: null, checked: ['agy', 'claude', 'codex'] },
          tagger: nextTagger,
        }));
      } else {
        const refreshed = await window.aceStudio.call<ReverseCapabilities>('style.capabilities');
        if (refreshed && refreshed.cli && refreshed.tagger) {
          setCapabilities(refreshed);
        }
      }
      onNotice(t('reverse.onnxInstalledToast'));
    } catch (err) {
      setTaggerError(err instanceof Error ? err.message : String(err));
    } finally {
      setInstallingTagger(false);
    }
  }

  useEffect(() => {
    setAllInstrumentsOpen(false);
  }, [result?.source_path]);

  const catalog = state.musician;
  const isSfx = result?.recommended_mode === 'sfx';
  const ensembles = useMemo(
    () => (catalog?.ensembles || []).filter(e => !/sfx|foley/i.test(e.id)),
    [catalog?.ensembles],
  );

  // A mashup needs a target; start from one that is not the reference's own.
  const chosen = useMemo(() => {
    if (!choices || !result || choices.ensembleId) return choices;
    const own = new Set((result.suggested_blocks || []).map(b => b.toLowerCase()));
    const other = ensembles.find(e => !own.has(e.id.toLowerCase())) || ensembles[0];
    return { ...choices, ensembleId: other?.id || '' };
  }, [choices, result, ensembles]);

  const params = result && chosen && !isSfx ? variationParams(result, chosen) : null;
  const paramsKey = params
    ? JSON.stringify({ ...params, reverse_result: [result!.source_path, result!.analyzer, result!.cli_used] })
    : '';
  const paramsRef = useRef(params);
  paramsRef.current = params;

  useEffect(() => {
    if (!paramsKey) return;
    let stale = false;
    const timer = window.setTimeout(() => {
      window.aceStudio
        .call<StyleReverseVariationResult>('style.buildVariation', paramsRef.current!)
        .then(value => {
          if (!stale) setVariation({ key: paramsKey, value });
        })
        .catch(err => {
          if (!stale) setVariationError({ key: paramsKey, message: err instanceof Error ? err.message : String(err) });
        });
    }, 80);
    return () => {
      stale = true;
      window.clearTimeout(timer);
    };
  }, [paramsKey]);

  // Until the new variation arrives the old one is shown, but cannot be sent anywhere.
  const current = isSfx ? null : variation?.value || null;
  const ready = Boolean(result && chosen && (isSfx || variation?.key === paramsKey));
  const failed = variationError?.key === paramsKey && !ready ? variationError.message : null;

  const autoPrompt = useMemo(() => {
    if (!result || !chosen) return '';
    const source = current || result;
    const text = locale === 'zh-CN' ? source.prompt_zh || source.prompt_en : source.prompt_en || source.prompt_zh;
    return isSfx ? text : trimReversePrompt(text || '', chosen.keep, chosen.mode, result.vocal_detection?.profile);
  }, [result, chosen, current, locale, isSfx]);
  const prompt = chosen?.prompt ?? autoPrompt;

  const draft = useMemo(
    () =>
      result && chosen
        ? applyReverseStyle(
            {
              presetId: chosen.presetId,
              prompt: prompt.trim(),
              result,
              variation: current,
              keep: chosen.keep,
              abc: chosen.abc,
            },
            catalog,
            locale,
          )
        : null,
    [result, chosen, prompt, current, catalog, locale],
  );

  /** Any other choice rewrites the prompt; an edited prompt would no longer match it. */
  function choose(patch: Partial<ReverseChoices>) {
    if (!chosen) return;
    const next = { ...chosen, ...patch };
    if (!('prompt' in patch) && chosen.prompt !== null) {
      next.prompt = null;
      onNotice(t('reverse.promptReset'));
    }
    onChoices(next);
  }
  const toggleKeep = (key: keyof ReverseKeep) =>
    chosen && choose({ keep: { ...chosen.keep, [key]: !(chosen.keep[key] ?? true) } });

  const recentTracks = state.tracks.slice(0, 3);
  const examples = useMemo(() => pickDiverseShowcases(state.library.entries).slice(0, 3), [state.library.entries]);

  function sourceRow(id: string, title: string, note: string, audioPath: string) {
    const playing = playingPath === audioPath;
    return (
      <li key={id} className="flex items-center gap-2 rounded-lg border border-border bg-background px-2 py-1.5">
        <Button
          variant="secondary"
          size="icon"
          className="h-7 w-7 shrink-0"
          aria-label={`${t(playing ? 'takes.pause' : 'takes.play')} ${title}`}
          onClick={() => onPlay(audioPath, title)}
        >
          {playing ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
        </Button>
        <span className="min-w-0 flex-1">
          <span className="block truncate text-xs font-medium">{title}</span>
          <span className="block truncate text-[11px] text-muted-foreground">{note}</span>
        </span>
        <Button variant="outline" size="xs" data-testid={`btn-reverse-source-${id}`} onClick={() => onAnalyze(audioPath)}>
          {t('reverse.useThis')}
        </Button>
      </li>
    );
  }

  const curve = (result?.energy_curve || []).slice(0, 16);
  const sections = current?.suggested_sections?.length ? current.suggested_sections : result?.suggested_sections || [];
  const instruments = result ? instrumentNames(result) : [];
  const visibleInstruments = allInstrumentsOpen ? instruments : instruments.slice(0, MAX_VISIBLE_CHIPS);
  const hiddenInstrumentCount = Math.max(0, instruments.length - MAX_VISIBLE_CHIPS);

  const allMacros = catalog?.macros || [];
  const visibleMacros = useMemo(() => {
    if (allMacrosOpen || allMacros.length <= MAX_VISIBLE_CHIPS) return allMacros;
    const top = allMacros.slice(0, MAX_VISIBLE_CHIPS);
    if (chosen?.macroId && !top.some(m => m.id === chosen.macroId)) {
      const selected = allMacros.find(m => m.id === chosen.macroId);
      if (selected) return [...top.slice(0, MAX_VISIBLE_CHIPS - 1), selected];
    }
    return top;
  }, [allMacros, allMacrosOpen, chosen?.macroId]);
  const hiddenMacroCount = Math.max(0, allMacros.length - MAX_VISIBLE_CHIPS);

  const visibleEnsembles = useMemo(() => {
    if (allEnsemblesOpen || ensembles.length <= MAX_VISIBLE_CHIPS) return ensembles;
    const top = ensembles.slice(0, MAX_VISIBLE_CHIPS);
    if (chosen?.ensembleId && !top.some(e => e.id === chosen.ensembleId)) {
      const selected = ensembles.find(e => e.id === chosen.ensembleId);
      if (selected) return [...top.slice(0, MAX_VISIBLE_CHIPS - 1), selected];
    }
    return top;
  }, [ensembles, allEnsemblesOpen, chosen?.ensembleId]);
  const hiddenEnsembleCount = Math.max(0, ensembles.length - MAX_VISIBLE_CHIPS);

  function finding(key: keyof ReverseKeep, value: React.ReactNode, note?: string, help?: string) {
    if (!chosen) return null;
    const moot = key === 'instruments' && chosen.mode === 'mashup';
    const on = (chosen.keep[key] ?? true) && !moot;
    return (
      <div className="flex items-start gap-3 py-2">
        <span className="flex w-24 shrink-0 items-center gap-1 pt-1 text-xs text-muted-foreground">
          <span>{t(`reverse.found.${key}`)}</span>
          {help && (
            <InfoPopover
              label={t('info.helpLabel')}
              align="left"
              testId={`info-reverse-found-${key}`}
            >
              {help}
            </InfoPopover>
          )}
        </span>
        <div className={cn('min-w-0 flex-1 pt-0.5 text-xs', !on && 'opacity-45')}>
          {value}
          {note && <p className="mt-1 text-[11px] text-muted-foreground">{note}</p>}
        </div>
        <label className={cn('inline-flex shrink-0 items-center gap-1.5 pt-1 text-xs', moot ? 'opacity-45' : 'cursor-pointer')}>
          <input
            type="checkbox"
            className="h-3.5 w-3.5 accent-primary"
            data-testid={`reverse-keep-${key}`}
            checked={on}
            disabled={moot}
            onChange={() => toggleKeep(key)}
          />
          {t('reverse.keep')}
        </label>
      </div>
    );
  }

  const describe = (raw?: string) => {
    if (!raw?.trim()) return '—';
    const key = `reverse.desc.${raw.trim().toLowerCase()}`;
    const text = t(key);
    return text === key ? raw : text;
  };
  const vocalTrait = (group: 'ensemble' | 'delivery' | 'space', raw?: string) => {
    if (!raw?.trim()) return '';
    const key = `reverse.vocal.${group}.${raw.trim().toLowerCase()}`;
    const text = t(key);
    return text === key ? raw : text;
  };
  const vocalProfile = result?.vocal_detection?.has_vocals ? result.vocal_detection.profile : null;
  const arcKey = `reverse.arc.${(result?.segment_profile?.arc_shape || '').trim().toLowerCase().replace(/[\s_]+/g, '-')}`;
  const arc = result?.segment_profile?.arc_shape ? (t(arcKey) === arcKey ? result.segment_profile.arc_shape : t(arcKey)) : '';

  const tagger = capabilities?.tagger ?? null;
  const onnxNeedsAttention = Boolean(tagger && (!tagger.onnx_ready || !tagger.runtime_ready));
  const taggerSizeMb = tagger?.model_size_mb || 20;

  const modalProfile = result?.modal_profile ?? null;
  const fallbackModeId = !modalProfile && result?.suggested_mode ? result.suggested_mode.trim().toLowerCase() : '';
  const isGenericMode = !fallbackModeId || ['major', 'minor', 'ionian', 'aeolian', 'auto', 'unknown'].includes(fallbackModeId);
  const fallbackFlavor = !isGenericMode
    ? catalog?.palettes.mode_flavors?.find(m => m.id.toLowerCase() === fallbackModeId)
    : undefined;
  const modeChipLabel = modalProfile
    ? locale === 'zh-CN'
      ? modalProfile.primary_label_zh || modalProfile.primary_label_en
      : modalProfile.primary_label_en || modalProfile.primary_label_zh
    : fallbackFlavor
      ? locale === 'zh-CN'
        ? fallbackFlavor['zh-CN']
        : fallbackFlavor.en
      : !isGenericMode
        ? result?.suggested_mode || ''
        : '';

  const detectedGenres = (result?.detected_genres || [])
    .slice(0, 4)
    .map(g => {
      if (typeof g === 'string') return { key: g, label: g };
      const label = locale === 'zh-CN' ? g.name_zh || g.name || g.key : g.name || g.name_zh || g.key;
      return { key: g.key || label, label };
    })
    .filter(g => g.label.trim().length > 0);

  const spectralLabel = (group: 'balance' | 'density', raw?: string) => {
    if (!raw?.trim()) return '';
    const key = `reverse.spectral.${group}.${raw.trim().toLowerCase()}`;
    const text = t(key);
    return text === key ? raw : text;
  };

  const analyzer = String(result?.analyzer || '').toLowerCase();
  const usedCli = result?.cli_used || (/^(?:local-)?cli:([^+]+)/.exec(analyzer)?.[1] ?? '');
  const usedLlm = /multimodal|openai/.test(analyzer);
  const cli = capabilities?.cli?.preferred || state.setup.reverse_capabilities?.cli?.preferred || result?.detected_clis?.[0]?.id || null;
  const engines = state.settings.style_reverse_enabled;
  const llmReady = Boolean(
    (engines ? engines['openai-compatible'] : true) &&
      state.settings.style_reverse_api_base?.trim() &&
      state.settings.style_reverse_model?.trim(),
  );
  const engineName = usedCli
    ? t('reverse.badgeCliGeneric', { cli: usedCli })
    : usedLlm
      ? t('reverse.badgeMultimodal')
      : /onnx/.test(analyzer) || /onnx/i.test(result?.tagger_engine || '')
        ? t('reverse.badgeOnnxTagger')
        : t('reverse.badgeLocal');

  const stage = analyzeProgress?.stage || 'decode';
  const activeAiEngine =
    analyzeProgress?.engine ||
    (analyzeTargetEngine && analyzeTargetEngine !== 'cli' && analyzeTargetEngine !== 'multimodal'
      ? analyzeTargetEngine
      : analyzeTargetEngine === 'cli'
        ? cli || 'CLI'
        : analyzeTargetEngine === 'multimodal'
          ? state.settings.style_reverse_model?.trim() || 'LLM'
          : '');
  const showAiSteps = Boolean(analyzeTargetEngine || stage === 'cli' || stage === 'multimodal' || stage === 'fuse');
  const stageOrder: Array<{ id: string; label: string; rank: number }> = showAiSteps
    ? [
        { id: 'mir', label: t('reverse.progress.stepMir'), rank: 0 },
        { id: 'onnx', label: t('reverse.progress.stepOnnx'), rank: 1 },
        {
          id: 'ai',
          label: t('reverse.progress.stepAi', { engine: activeAiEngine || cli || 'AI' }),
          rank: 2,
        },
        { id: 'fuse', label: t('reverse.progress.stepFuse'), rank: 3 },
      ]
    : [
        { id: 'mir', label: t('reverse.progress.stepMir'), rank: 0 },
        { id: 'onnx', label: t('reverse.progress.stepOnnx'), rank: 1 },
        { id: 'features', label: t('reverse.progress.stepFuse'), rank: 2 },
      ];
  const currentRank =
    stage === 'decode'
      ? 0
      : stage === 'onnx'
        ? 1
        : stage === 'features'
          ? showAiSteps
            ? 1
            : 2
          : stage === 'cli' || stage === 'multimodal'
            ? 2
            : 3;
  const stageMessage =
    stage === 'cli'
      ? t('reverse.progress.cli', { engine: activeAiEngine || cli || 'CLI' })
      : stage === 'multimodal'
        ? t('reverse.progress.multimodal', { engine: activeAiEngine || 'LLM' })
        : stage === 'onnx'
          ? t('reverse.progress.onnx')
          : stage === 'features'
            ? t('reverse.progress.features')
            : stage === 'fuse'
              ? t('reverse.progress.fuse')
              : t('reverse.progress.decode');
  const elapsedLabel = formatElapsedSec(elapsedSec);
  const isRefiningCli = Boolean(
    analyzing && (analyzeTargetEngine === 'cli' || (cli && analyzeTargetEngine === cli) || stage === 'cli'),
  );
  const isRefiningMultimodal = Boolean(
    analyzing && (analyzeTargetEngine === 'multimodal' || stage === 'multimodal'),
  );
  const progressBanner = analyzing ? (
    <div
      data-testid="reverse-refine-progress"
      role="status"
      aria-live="polite"
      className="rounded-lg border border-selected-border/70 bg-selected/35 px-3 py-2.5 text-xs"
    >
      <div className="flex flex-wrap items-center justify-between gap-2">
        <span className="flex min-w-0 items-center gap-2 font-medium text-foreground">
          <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-primary" aria-hidden="true" />
          <span className="truncate">{stageMessage}</span>
        </span>
        <span
          data-testid="reverse-elapsed-time"
          className="shrink-0 rounded-full border border-border bg-background/80 px-2 py-0.5 font-mono text-[11px] tabular-nums text-muted-foreground"
        >
          {t('reverse.progress.elapsed', { time: elapsedLabel })}
        </span>
      </div>
      <div className="mt-2 flex flex-wrap items-center gap-1.5 text-[11px]">
        {stageOrder.map((stepItem, idx) => {
          const done = stepItem.rank < currentRank;
          const active = stepItem.rank === currentRank;
          return (
            <React.Fragment key={stepItem.id}>
              {idx > 0 && <span className="text-muted-foreground/60">→</span>}
              <span
                className={cn(
                  'inline-flex items-center gap-1 rounded-full border px-2 py-0.5 transition-colors',
                  done
                    ? 'border-action/40 bg-action/10 text-action-text'
                    : active
                      ? 'border-selected-border bg-background font-medium text-foreground'
                      : 'border-border/70 bg-muted/40 text-muted-foreground',
                )}
              >
                {done ? (
                  <Check className="h-2.5 w-2.5 shrink-0" aria-hidden="true" />
                ) : active ? (
                  <Loader2 className="h-2.5 w-2.5 shrink-0 animate-spin" aria-hidden="true" />
                ) : null}
                <span>{stepItem.label}</span>
              </span>
            </React.Fragment>
          );
        })}
      </div>
    </div>
  ) : null;

  const isHighlighted = Boolean(flashSeq !== null && updatedMeta && flashSeq === updatedMeta.seq);
  const step2DoneBadge =
    !analyzing && updatedMeta?.refined && !updatedMeta.hadFallback ? (
      <span
        data-testid="reverse-refine-done-badge"
        className="inline-flex items-center gap-1 rounded-full border border-action/40 bg-action/10 px-2 py-0.5 text-[11px] font-medium text-action-text"
      >
        <CheckCircle2 className="h-3 w-3 shrink-0" aria-hidden="true" />
        <span>
          {t('reverse.refineSuccessBadge', {
            engine: updatedMeta.engine,
            time: formatElapsedSec(updatedMeta.elapsedSec),
          })}
        </span>
      </span>
    ) : undefined;

  return (
    <div className="flex min-h-0 flex-1 flex-col" data-testid="reverse-view">
      <div className="min-h-0 flex-1 overflow-y-auto px-5 py-4">
        <div className="mx-auto grid max-w-7xl grid-cols-1 gap-5 md:grid-cols-[minmax(0,1.25fr)_minmax(320px,0.75fr)]">
          <DropZone
            testId="reverse-drop-zone"
            active={dropping}
            hint={t('quick.drop.audio')}
            className="self-start"
            onDragOver={e => {
              if (!hasDraggedAudioFiles(e)) return;
              e.preventDefault();
              e.dataTransfer.dropEffect = 'copy';
              setDropping(true);
            }}
            onDragLeave={e => {
              if (!e.currentTarget.contains(e.relatedTarget as Node | null)) setDropping(false);
            }}
            onDrop={e => {
              e.preventDefault();
              setDropping(false);
              const path = getDroppedAudioFilePath(e);
              if (path) onAnalyze(path);
              else onNotice(t('reverse.dropUnsupported'));
            }}
          >
            <div className="space-y-4">
              {engineLifecycle.kind !== 'ready' && (
                <EngineStatusBanner
                  state={state}
                  t={t}
                  startingEngine={startingEngine}
                  onStartEngine={onStartEngine}
                  onOpenSettings={onOpenSettings}
                />
              )}
              <Step n={1} title={t('reverse.step1')}>
                {onnxNeedsAttention && tagger && (
                  <div
                    data-testid="reverse-onnx-required-banner"
                    className="rounded-lg border border-warning/40 bg-warning/10 px-3 py-2.5 text-xs"
                  >
                    <div className="flex flex-wrap items-start justify-between gap-2.5">
                      <div className="flex min-w-0 flex-1 items-start gap-2">
                        <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-warning-foreground" aria-hidden="true" />
                        <div className="min-w-0 space-y-0.5">
                          <p className="font-semibold text-warning-foreground">
                            {t('reverse.onnxRequiredTitle', { size: taggerSizeMb })}
                          </p>
                          <p className="text-[11px] leading-snug text-foreground">
                            {tagger.runtime_ready
                              ? t('reverse.onnxRequiredDesc')
                              : t('reverse.onnxRuntimeMissingDesc')}
                          </p>
                        </div>
                      </div>
                      {tagger.runtime_ready && !tagger.onnx_ready ? (
                        <Button
                          type="button"
                          variant="outline"
                          size="xs"
                          data-testid="btn-reverse-install-onnx"
                          disabled={installingTagger}
                          onClick={() => void handleInstallOnnx()}
                          className="shrink-0"
                        >
                          {installingTagger ? (
                            <>
                              <Loader2 className="h-3 w-3 animate-spin" />
                              <span>{t('reverse.onnxInstallingBtn')}</span>
                            </>
                          ) : (
                            <>
                              <Download className="h-3 w-3" />
                              <span>{t('reverse.onnxInstallBtn', { size: taggerSizeMb })}</span>
                            </>
                          )}
                        </Button>
                      ) : (
                        <Button
                          type="button"
                          variant="outline"
                          size="xs"
                          data-testid="btn-reverse-onnx-settings"
                          onClick={onOpenSettings}
                          className="shrink-0"
                        >
                          {t('reverse.onnxOpenSettingsBtn')}
                        </Button>
                      )}
                    </div>
                    {taggerError && (
                      <p className="mt-1.5 text-[11px] text-destructive">{taggerError}</p>
                    )}
                  </div>
                )}
                {analyzing && !result && (
                  <div data-testid="style-reverse-loading" className="space-y-2">
                    {progressBanner}
                  </div>
                )}
                {result ? (
                  <div className="flex items-center gap-3">
                    <Button
                      variant={playingPath === result.source_path ? 'action' : 'secondary'}
                      size="icon"
                      data-testid="btn-reverse-play-ref"
                      aria-label={t(playingPath === result.source_path ? 'reverse.pauseOriginal' : 'reverse.auditionOriginal')}
                      title={t(playingPath === result.source_path ? 'reverse.pauseOriginal' : 'reverse.auditionOriginal')}
                      onClick={() => onPlay(result.source_path, result.filename)}
                    >
                      {playingPath === result.source_path ? <Pause className="h-4 w-4" /> : <Play className="h-4 w-4" />}
                    </Button>
                    <div className="w-40 min-w-0 shrink-0">
                      <p className="truncate text-xs font-semibold" title={result.filename}>{result.filename}</p>
                      <p className="text-[11px] text-muted-foreground">
                        {[formatClock(result.duration_seconds), arc].filter(Boolean).join(' · ')}
                      </p>
                    </div>
                    <div
                      data-testid="reverse-energy-curve"
                      role="img"
                      aria-label={t('reverse.energyCurveLabel')}
                      title={t('reverse.energyCurveLabel')}
                      className="flex h-9 min-w-0 flex-1 items-end gap-1"
                    >
                      {curve.map((v, i) => (
                        <span
                          key={i}
                          className={cn('flex-1 rounded-t-[2px]', v >= 0.72 ? 'bg-primary' : 'bg-muted-foreground/40')}
                          style={{ height: `${Math.max(12, Math.min(100, Math.round((Number(v) || 0) * 100)))}%` }}
                        />
                      ))}
                    </div>
                    <Button variant="ghost" size="xs" data-testid="btn-reverse-choose-file" disabled={analyzing} onClick={onChooseFile}>
                      {t('reverse.changeAudio')}
                    </Button>
                  </div>
                ) : (
                  !analyzing && (
                    <>
                      <button
                        type="button"
                        data-testid="btn-reverse-choose-file"
                        onClick={onChooseFile}
                        className="flex w-full flex-col items-center gap-1.5 rounded-lg border border-dashed border-border px-4 py-7 text-center hover:border-foreground/40 hover:bg-accent/40 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      >
                        <FolderOpen className="h-5 w-5 text-muted-foreground" />
                        <span className="text-sm font-medium">{t('reverse.dropTitle')}</span>
                        <span className="text-xs text-muted-foreground">{t('reverse.dropFormats')}</span>
                      </button>
                      <div>
                        <p className="mb-1.5 text-xs text-muted-foreground">{t('reverse.orStartFrom')}</p>
                        <ul className="grid grid-cols-1 gap-2 lg:grid-cols-2">
                          {recentTracks.map((tr: TrackRecord) =>
                            sourceRow(tr.id, tr.title, t('reverse.fromTracks'), tr.audio_path),
                          )}
                          {examples
                            .filter((e: LibraryEntry) => e.audio_local_path)
                            .map((e: LibraryEntry) =>
                              sourceRow(e.id, pickLocalized(e.title, locale), t('reverse.fromLibrary'), e.audio_local_path!),
                            )}
                        </ul>
                      </div>
                    </>
                  )
                )}
              </Step>

              {!result || !chosen || !draft ? (
                <div
                  data-testid="reverse-steps-overview"
                  className="flex items-center gap-2 rounded-lg border border-border/70 bg-muted/25 px-3.5 py-2 text-xs text-muted-foreground"
                >
                  <AudioLines className="h-3.5 w-3.5 shrink-0 text-muted-foreground" aria-hidden="true" />
                  <span>{t('reverse.stepsOverview')}</span>
                </div>
              ) : (
                <>
                  <Step
                    n={2}
                    title={t('reverse.step2')}
                    className={cn(isHighlighted && 'reverse-updated-flash')}
                    headerBadge={step2DoneBadge}
                  >
                    {analyzing && result && (
                      <div data-testid="style-reverse-loading">{progressBanner}</div>
                    )}
                    {result.multimodal_error && (
                      <p className="flex items-start gap-2 rounded-lg border border-warning/35 bg-warning/10 px-3 py-2 text-[11px] text-warning-foreground">
                        <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                        {t('reverse.fallbackNotice', { reason: result.multimodal_error })}
                      </p>
                    )}
                    {isSfx ? (
                      <p className="text-xs text-muted-foreground">{t('reverse.sfxFound', { seconds: draft.duration ?? 4 })}</p>
                    ) : (
                      <div className="-mt-2 divide-y divide-border/70" data-testid="reverse-findings">
                        {finding('bpm', <strong>{result.bpm > 0 ? `${Math.round(result.bpm)} BPM` : '—'}</strong>)}
                        {finding(
                          'key',
                          <div className="flex flex-wrap items-center gap-1.5">
                            <strong>{result.key_label ? keyLabel(result.key_label, locale, t) : '—'}</strong>
                            {modeChipLabel && (
                              <>
                                <span
                                  data-testid="reverse-detected-mode"
                                  className="inline-flex items-center gap-1 rounded-md border border-border bg-muted px-1.5 py-0.5 text-[11px] font-medium text-foreground"
                                >
                                  <span>{modeChipLabel}</span>
                                  {modalProfile && Number.isFinite(modalProfile.lift_pct) && (
                                    <span className="font-mono text-[10px] text-muted-foreground">
                                      ({modalProfile.lift_pct >= 0 ? '+' : ''}
                                      {modalProfile.lift_pct.toFixed(1)}%)
                                    </span>
                                  )}
                                </span>
                                {modalProfile?.hybrid_traits?.map(trait => (
                                  <span
                                    key={trait.id}
                                    data-testid={`reverse-hybrid-trait-${trait.id}`}
                                    className="inline-flex items-center rounded-md border border-warning/40 bg-card dark:bg-warning/15 px-1.5 py-0.5 text-[10px] font-medium text-warning-foreground"
                                  >
                                    {locale === 'zh-CN' ? trait['zh-CN'] || trait.en : trait.en || trait['zh-CN']}
                                  </span>
                                ))}
                                {modalProfile && (
                                  <InfoPopover
                                    label={t('reverse.modalDetailsLabel')}
                                    align="left"
                                    testId="info-reverse-modal-profile"
                                  >
                                    <div className="space-y-1 text-[11px] text-popover-foreground">
                                      <p className="font-semibold">
                                        {modeChipLabel}
                                        {Number.isFinite(modalProfile.in_scale_pct) && (
                                          <span className="ml-1.5 font-mono font-normal text-muted-foreground">
                                            {t('reverse.modalInScale', { pct: modalProfile.in_scale_pct.toFixed(1) })}
                                          </span>
                                        )}
                                      </p>
                                      {modalProfile.secondary_mode && (
                                        <p className="text-muted-foreground">
                                          {t('reverse.modalSecondary', {
                                            mode:
                                              locale === 'zh-CN'
                                                ? modalProfile.secondary_label_zh ||
                                                  modalProfile.secondary_label_en ||
                                                  modalProfile.secondary_mode
                                                : modalProfile.secondary_label_en ||
                                                  modalProfile.secondary_label_zh ||
                                                  modalProfile.secondary_mode,
                                            lift:
                                              typeof modalProfile.secondary_lift_pct === 'number' &&
                                              Number.isFinite(modalProfile.secondary_lift_pct)
                                                ? `${modalProfile.secondary_lift_pct >= 0 ? '+' : ''}${modalProfile.secondary_lift_pct.toFixed(1)}%`
                                                : '—',
                                          })}
                                        </p>
                                      )}
                                      {modalProfile.characteristic_intervals &&
                                        modalProfile.characteristic_intervals.length > 0 && (
                                          <p className="font-mono text-[10px] text-muted-foreground">
                                            {t('reverse.modalIntervals', {
                                              intervals: modalProfile.characteristic_intervals.join(' · '),
                                            })}
                                          </p>
                                        )}
                                    </div>
                                  </InfoPopover>
                                )}
                              </>
                            )}
                          </div>,
                        )}
                        {result.chord_progression?.available && (
                          <div className="flex items-start gap-3 py-2" data-testid="reverse-chords-row">
                            <span className="flex w-24 shrink-0 items-center gap-1 pt-1 text-xs text-muted-foreground">
                              <span>{t('reverse.found.chords')}</span>
                              <InfoPopover
                                label={t('info.helpLabel')}
                                align="left"
                                testId="info-reverse-found-chords"
                              >
                                {t('reverse.found.chordsHint')}
                              </InfoPopover>
                            </span>
                            <div className="min-w-0 flex-1 pt-0.5 text-xs">
                              <div className="flex flex-wrap items-center gap-1.5" data-testid="reverse-detected-chords">
                                <strong className="font-mono text-xs">{result.chord_progression.summary}</strong>
                                {result.chord_progression.roman_summary && (
                                  <span
                                    data-testid="reverse-detected-chords-roman"
                                    className="inline-flex items-center rounded-md border border-border bg-muted px-1.5 py-0.5 font-mono text-[11px] font-medium text-foreground"
                                  >
                                    {result.chord_progression.roman_summary}
                                  </span>
                                )}
                                {(result.chord_progression.pattern_en || result.chord_progression.pattern_zh) && (
                                  <span
                                    data-testid="reverse-detected-chords-pattern"
                                    className="inline-flex items-center rounded-md border border-border bg-background px-1.5 py-0.5 text-[10px] font-medium text-muted-foreground"
                                  >
                                    {locale === 'zh-CN'
                                      ? result.chord_progression.pattern_zh || result.chord_progression.pattern_en
                                      : result.chord_progression.pattern_en || result.chord_progression.pattern_zh}
                                  </span>
                                )}
                                <span
                                  data-testid="reverse-chord-confidence"
                                  data-confidence-level={result.chord_progression.confidence_level}
                                  className={cn(
                                    'inline-flex items-center rounded-md border px-1.5 py-0.5 font-mono text-[10px] font-medium',
                                    CHORD_CONFIDENCE_META[result.chord_progression.confidence_level].badgeClass,
                                  )}
                                >
                                  {t(CHORD_CONFIDENCE_META[result.chord_progression.confidence_level].labelKey, {
                                    pct: result.chord_progression.confidence_pct,
                                  })}
                                </span>
                                <InfoPopover
                                  label={t('reverse.chordDetailsLabel')}
                                  align="left"
                                  testId="info-reverse-chord-details"
                                >
                                  <div className="space-y-1 text-[11px] text-popover-foreground">
                                    <p className="font-semibold">
                                      {result.chord_progression.summary} ({result.chord_progression.roman_summary})
                                    </p>
                                    {result.chord_progression.metrics && (
                                      <div className="space-y-0.5 font-mono text-[10px] text-muted-foreground">
                                        <p>
                                          {t('reverse.chordFit', {
                                            pct: Math.round(result.chord_progression.metrics.template_fit * 100),
                                          })}
                                          {' · '}
                                          {t('reverse.chordMargin', {
                                            pct: Math.round(result.chord_progression.metrics.template_margin * 100),
                                          })}
                                        </p>
                                        <p>
                                          {t('reverse.chordHarmonicRatio', {
                                            pct: Math.round(result.chord_progression.metrics.harmonic_ratio * 100),
                                          })}
                                          {' · '}
                                          {t('reverse.chordLoopConsistency', {
                                            pct: Math.round(result.chord_progression.metrics.loop_consistency * 100),
                                          })}
                                        </p>
                                      </div>
                                    )}
                                    <p className="text-[10px] text-muted-foreground">{t('reverse.chordAdvisoryNote')}</p>
                                  </div>
                                </InfoPopover>
                              </div>
                            </div>
                            <span
                              data-testid="reverse-chords-reference-tag"
                              className="shrink-0 pt-1 text-[11px] text-muted-foreground"
                            >
                              {t('reverse.referenceOnly')}
                            </span>
                          </div>
                        )}
                        {finding(
                          'sections',
                          <span data-testid="reverse-suggested-sections" className="leading-relaxed">
                            {sections.map((s, i) => (
                              <span key={`${s.tag}-${i}`} title={s.cue || undefined}>
                                {i > 0 && <span className="text-muted-foreground"> → </span>}
                                {s.tag}
                              </span>
                            ))}
                          </span>,
                          undefined,
                          t('reverse.found.sectionsHint'),
                        )}
                        {instruments.length > 0 &&
                          finding(
                            'instruments',
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span data-testid="reverse-detected-instruments" className="flex flex-wrap gap-1.5">
                                {visibleInstruments.map((name, i) => {
                                  const on = chosen.instruments.includes(name);
                                  return (
                                    <button
                                      key={`${name}-${i}`}
                                      type="button"
                                      data-testid={`btn-reverse-inst-${i}`}
                                      aria-pressed={on}
                                      title={t('reverse.instrumentsToggleHint')}
                                      disabled={!chosen.keep.instruments || chosen.mode === 'mashup' || (on && chosen.instruments.length === 1)}
                                      onClick={() =>
                                        choose({
                                          instruments: instruments.filter(x => (x === name ? !on : chosen.instruments.includes(x))),
                                        })
                                      }
                                      className={cn(
                                        'rounded-md border border-border px-2 py-0.5 text-[11px] enabled:cursor-pointer enabled:hover:border-foreground/40',
                                        on ? 'bg-background text-foreground' : 'bg-muted/50 text-muted-foreground line-through',
                                      )}
                                    >
                                      {blockLabel(buildInstrumentBlock(catalog, name, 'lead'), locale)}
                                    </button>
                                  );
                                })}
                              </span>
                              {hiddenInstrumentCount > 0 && (
                                <button
                                  type="button"
                                  data-testid="btn-reverse-instruments-more"
                                  onClick={() => setAllInstrumentsOpen(v => !v)}
                                  className="rounded-md border border-dashed border-border bg-muted/40 px-2 py-0.5 text-[11px] font-medium text-muted-foreground hover:border-foreground/40 hover:text-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                                >
                                  {allInstrumentsOpen
                                    ? t('reverse.showLess')
                                    : t('reverse.showAll', { count: hiddenInstrumentCount })}
                                </button>
                              )}
                            </div>,
                            chosen.mode === 'mashup' ? t('reverse.instrumentsReplaced') : undefined,
                          )}
                        {result.vocal_detection?.has_vocals &&
                          finding(
                            'vocals',
                            <div data-testid="reverse-detected-vocals" className="space-y-0.5">
                              <strong className="block">
                                {vocalProfile
                                  ? [
                                      vocalTrait('ensemble', vocalProfile.ensemble),
                                      vocalTrait('delivery', vocalProfile.delivery),
                                      vocalTrait('space', vocalProfile.space),
                                    ]
                                      .filter(Boolean)
                                      .join(' · ')
                                  : result.vocal_detection.label || t('reverse.found.vocals')}
                              </strong>
                              {vocalProfile && (
                                <span className="block text-[11px] text-muted-foreground">
                                  {locale === 'zh-CN'
                                    ? vocalProfile.prompt_zh || vocalProfile.prompt_en
                                    : vocalProfile.prompt_en || vocalProfile.prompt_zh}
                                </span>
                              )}
                            </div>,
                            undefined,
                            t('reverse.found.vocalsHint'),
                          )}
                      </div>
                    )}
                    <CollapsibleSection
                      title={t('reverse.more')}
                      subtitle={engineName}
                      open={moreOpen}
                      onOpenChange={setMoreOpen}
                      testId="btn-reverse-more"
                    >
                      <div className="space-y-3 text-xs">
                        <dl className="flex flex-wrap gap-x-5 gap-y-1">
                          {[
                            [t('reverse.metricBrightness'), result.descriptors?.brightness],
                            [t('reverse.metricRhythm'), result.descriptors?.rhythm],
                            [t('reverse.metricSpace'), result.descriptors?.space],
                          ].map(([label, value]) => (
                            <div key={label} className="flex gap-1.5">
                              <dt className="text-muted-foreground">{label}</dt>
                              <dd>{describe(value)}</dd>
                            </div>
                          ))}
                          <div className="flex gap-1.5">
                            <dt className="text-muted-foreground">{t('reverse.engine')}</dt>
                            <dd data-testid="reverse-engine-badge">{engineName}</dd>
                          </div>
                          {detectedGenres.length > 0 && (
                            <div className="flex w-full flex-wrap items-center gap-1.5 pt-1">
                              <dt className="text-muted-foreground">{t('reverse.detectedGenres')}</dt>
                              <dd data-testid="reverse-detected-genres" className="flex flex-wrap items-center gap-1">
                                {detectedGenres.map(g => (
                                  <span
                                    key={g.key}
                                    className="inline-flex items-center rounded border border-border bg-muted px-1.5 py-0.5 text-[11px] font-medium text-foreground"
                                  >
                                    {g.label}
                                  </span>
                                ))}
                              </dd>
                            </div>
                          )}
                          {result.spectral_profile && (
                            <div className="flex w-full flex-wrap items-center gap-1.5 pt-1">
                              <dt className="text-muted-foreground">{t('reverse.spectralBalance')}</dt>
                              <dd data-testid="reverse-spectral-balance" className="flex flex-wrap items-center gap-1.5">
                                <span className="inline-flex items-center rounded border border-border bg-muted px-1.5 py-0.5 font-mono text-[11px] text-foreground">
                                  {t('reverse.spectralBandsReadout', {
                                    low: Math.round(result.spectral_profile.low_pct),
                                    mid: Math.round(result.spectral_profile.mid_pct),
                                    high: Math.round(result.spectral_profile.high_pct),
                                  })}
                                </span>
                                <span className="inline-flex items-center rounded border border-border bg-secondary px-1.5 py-0.5 text-[11px] font-medium text-secondary-foreground">
                                  {spectralLabel('balance', result.spectral_profile.balance_label)}
                                </span>
                                <span className="inline-flex items-center gap-1 rounded border border-border bg-muted px-1.5 py-0.5 font-mono text-[11px] text-foreground">
                                  <span>{result.spectral_profile.onset_density_hz.toFixed(1)} Hz</span>
                                  <span className="text-muted-foreground">·</span>
                                  <span className="font-sans">
                                    {spectralLabel('density', result.spectral_profile.note_density_label)}
                                  </span>
                                </span>
                                <span className="inline-flex items-center rounded border border-border bg-muted px-1.5 py-0.5 font-mono text-[11px] text-foreground">
                                  {result.spectral_profile.mono_hardware
                                    ? t('reverse.spectral.monoHardware')
                                    : t('reverse.spectral.stereoWidth', {
                                        width: result.spectral_profile.stereo_width.toFixed(2),
                                      })}
                                </span>
                              </dd>
                            </div>
                          )}
                        </dl>
                        <div className="flex flex-wrap gap-2">
                          {!isSfx && cli && !usedCli && (
                            <Button
                              variant="outline"
                              size="xs"
                              data-testid="btn-reverse-use-local-cli"
                              disabled={analyzing}
                              onClick={() =>
                                onAnalyze(result.source_path, {
                                  providerOverride: 'cli',
                                  cliOverride: cli === 'agy' || cli === 'claude' || cli === 'codex' ? cli : 'auto',
                                })
                              }
                            >
                              {isRefiningCli ? (
                                <>
                                  <Loader2 className="h-3 w-3 animate-spin" />
                                  <span>{t('reverse.refiningCliBtn', { cli, time: elapsedLabel })}</span>
                                </>
                              ) : (
                                <>
                                  <Sparkles className="h-3 w-3" />
                                  <span>{t('reverse.useLocalCliBtn', { cli })}</span>
                                </>
                              )}
                            </Button>
                          )}
                          {!isSfx && llmReady && !usedLlm && (
                            <Button
                              variant="outline"
                              size="xs"
                              data-testid="btn-reverse-refine-multimodal"
                              disabled={analyzing}
                              onClick={() =>
                                onAnalyze(result.source_path, { useMultimodal: true, providerOverride: 'openai-compatible' })
                              }
                            >
                              {isRefiningMultimodal ? (
                                <>
                                  <Loader2 className="h-3 w-3 animate-spin" />
                                  <span>{t('reverse.refiningMultimodalBtn', { time: elapsedLabel })}</span>
                                </>
                              ) : (
                                <>
                                  <Sparkles className="h-3 w-3" />
                                  <span>{t('reverse.refineMultimodalBtn')}</span>
                                </>
                              )}
                            </Button>
                          )}
                          <Button variant="ghost" size="xs" data-testid="btn-reverse-open-settings" onClick={onOpenEngineSettings}>
                            {t('reverse.openSettingsBtn')}
                          </Button>
                        </div>
                      </div>
                    </CollapsibleSection>
                  </Step>

                  <Step
                    n={3}
                    title={t('reverse.step3')}
                    className={cn(isHighlighted && 'reverse-updated-flash')}
                  >
                    {!isSfx && (
                      <div data-testid="reverse-variation-selector" className="grid grid-cols-3 gap-2">
                        {MODES.map(({ id, icon: Icon, shortKey }) => {
                          const isSelected = chosen.mode === id;
                          return (
                            <div key={id} className="relative">
                              <button
                                type="button"
                                data-testid={`btn-reverse-mode-${id}`}
                                aria-pressed={isSelected}
                                onClick={() => choose({ mode: id })}
                                className="flex h-full w-full flex-col rounded-lg border border-border bg-background p-3 pr-8 text-left hover:border-foreground/30 aria-pressed:border-selected-border aria-pressed:bg-selected cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                              >
                                <span
                                  className={cn(
                                    'flex items-center gap-1.5 text-xs font-semibold',
                                    isSelected ? 'text-selected-foreground' : 'text-foreground',
                                  )}
                                >
                                  <Icon className="h-3.5 w-3.5 shrink-0" />
                                  {t(`reverse.mode.${id}`)}
                                </span>
                                <span
                                  className={cn(
                                    'mt-1 block text-[11px] leading-snug',
                                    isSelected ? 'text-selected-foreground' : 'text-muted-foreground',
                                  )}
                                >
                                  {t(shortKey)}
                                </span>
                              </button>
                              <div
                                className="absolute top-2.5 right-2.5 z-10"
                                onClick={e => e.stopPropagation()}
                              >
                                <InfoPopover
                                  label={t('info.helpLabel')}
                                  align={id === 'faithful' ? 'left' : id === 'mashup' ? 'right' : 'center'}
                                  className={
                                    isSelected
                                      ? 'text-selected-foreground/85 hover:bg-background/20 hover:text-selected-foreground'
                                      : undefined
                                  }
                                  testId={`info-reverse-mode-${id}`}
                                >
                                  <p className="font-medium text-popover-foreground">{t(`reverse.mode.${id}`)}</p>
                                  <p className="mt-1 text-popover-foreground">{t(`reverse.keeps.${id}`)}</p>
                                  <p className="mt-0.5 text-popover-foreground">{t(`reverse.changes.${id}`)}</p>
                                </InfoPopover>
                              </div>
                            </div>
                          );
                        })}
                      </div>
                    )}

                    {chosen.mode === 'fresh-twist' && !isSfx && (
                      <div className="space-y-2.5">
                        <div data-testid="reverse-bridge-solo-picker">
                          <p className="mb-1.5 text-xs text-muted-foreground">{t('reverse.bridgeSoloLabel')}</p>
                          <div className="flex flex-wrap gap-1.5">
                            {SOLOS.map(s => (
                              <Chip
                                key={s.id}
                                active={chosen.bridgeSolo === s.value}
                                data-testid={`btn-bridge-solo-${s.id}`}
                                onClick={() => choose({ bridgeSolo: s.value })}
                              >
                                {t(s.labelKey)}
                              </Chip>
                            ))}
                          </div>
                        </div>
                        {allMacros.length > 0 && (
                          <div>
                            <p className="mb-1.5 text-xs text-muted-foreground">{t('reverse.macroLabel')}</p>
                            <div className="flex flex-wrap items-center gap-1.5">
                              {visibleMacros.map(m => (
                                <Chip
                                  key={m.id}
                                  active={chosen.macroId === m.id}
                                  data-testid={`btn-reverse-macro-${m.id}`}
                                  onClick={() => choose({ macroId: chosen.macroId === m.id ? '' : m.id })}
                                >
                                  {pickLocalized(m.name, locale)}
                                </Chip>
                              ))}
                              {hiddenMacroCount > 0 && (
                                <button
                                  type="button"
                                  data-testid="btn-reverse-macros-more"
                                  onClick={() => setAllMacrosOpen(v => !v)}
                                  className="inline-flex items-center rounded-md border border-dashed border-border bg-muted/40 px-2 py-1 text-[11px] font-medium text-muted-foreground hover:border-foreground/40 hover:text-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                                >
                                  {allMacrosOpen
                                    ? t('reverse.showLess')
                                    : t('reverse.showAll', { count: hiddenMacroCount })}
                                </button>
                              )}
                            </div>
                          </div>
                        )}
                      </div>
                    )}

                    {chosen.mode === 'mashup' && !isSfx && (
                      <div data-testid="reverse-mashup-ensemble-picker">
                        <p className="mb-1.5 text-xs text-muted-foreground">{t('reverse.mashupEnsembleLabel')}</p>
                        <div className="flex flex-wrap items-center gap-1.5">
                          {visibleEnsembles.map(e => (
                            <Chip
                              key={e.id}
                              active={chosen.ensembleId === e.id}
                              data-testid={`btn-mashup-ensemble-${e.id}`}
                              onClick={() => choose({ ensembleId: e.id })}
                            >
                              <DawIcon name={e.icon || 'music'} className="h-3 w-3" />
                              {pickLocalized(e.name, locale)}
                            </Chip>
                          ))}
                          {hiddenEnsembleCount > 0 && (
                            <button
                              type="button"
                              data-testid="btn-reverse-ensembles-more"
                              onClick={() => setAllEnsemblesOpen(v => !v)}
                              className="inline-flex items-center rounded-md border border-dashed border-border bg-muted/40 px-2 py-1 text-[11px] font-medium text-muted-foreground hover:border-foreground/40 hover:text-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                            >
                              {allEnsemblesOpen
                                ? t('reverse.showLess')
                                : t('reverse.showAll', { count: hiddenEnsembleCount })}
                            </button>
                          )}
                        </div>
                      </div>
                    )}

                    <CollapsibleSection
                      title={t('reverse.tune')}
                      subtitle={t('reverse.tuneHint')}
                      open={tuneOpen}
                      onOpenChange={setTuneOpen}
                      testId="btn-reverse-tune"
                    >
                      <div className="space-y-3.5">
                        {result.top_presets?.length > 0 && (
                          <div data-testid="reverse-preset-pills">
                            <p className="mb-1.5 text-xs text-muted-foreground">{t('reverse.topPresetsLabel')}</p>
                            <div className="flex flex-wrap gap-1.5">
                              {result.top_presets.slice(0, 3).map(p => {
                                const id = presetIdOf(p);
                                const raw = p.similarity ?? p.score ?? 0;
                                const known = catalog?.presets.find(x => x.id === id);
                                return (
                                  <Chip
                                    key={id}
                                    active={chosen.presetId === id}
                                    data-testid={`btn-reverse-preset-${id}`}
                                    onClick={() => choose({ presetId: id })}
                                  >
                                    {known ? pickLocalized(known.name, locale) : id}
                                    <span className="opacity-70">{Math.round(raw <= 1 ? raw * 100 : raw)}%</span>
                                  </Chip>
                                );
                              })}
                            </div>
                          </div>
                        )}
                        {!isSfx && (
                          <div data-testid="reverse-blueprint-switcher">
                            <p className="mb-1.5 text-xs text-muted-foreground">{t('reverse.blueprintLabel')}</p>
                            <div className="flex flex-wrap items-center gap-1.5">
                              {BLUEPRINTS.map(b => (
                                <Chip
                                  key={b.id}
                                  active={chosen.blueprint === b.id}
                                  disabled={!chosen.keep.sections}
                                  data-testid={`btn-reverse-bp-${b.id}`}
                                  onClick={() => choose({ blueprint: b.id })}
                                >
                                  {t(b.labelKey)}
                                </Chip>
                              ))}
                              {!chosen.keep.sections && (
                                <span className="text-[11px] text-muted-foreground">{t('reverse.blueprintOff')}</span>
                              )}
                            </div>
                          </div>
                        )}
                        {!isSfx && (
                          <label className="flex items-start gap-2 text-xs cursor-pointer">
                            <input
                              type="checkbox"
                              className="mt-0.5 h-3.5 w-3.5 accent-primary"
                              data-testid="reverse-abc"
                              checked={draft.abc}
                              onChange={e => onChoices({ ...chosen, abc: e.target.checked })}
                            />
                            <span>
                              {t('reverse.abc')}
                              <span className="block text-[11px] text-muted-foreground">{t('reverse.abcHint')}</span>
                            </span>
                          </label>
                        )}
                        <div>
                          <div className="mb-1.5 flex min-h-6 items-center justify-between gap-2">
                            <label htmlFor="reverse-prompt" className="text-xs text-muted-foreground">
                              {t('reverse.promptLabel')}
                            </label>
                            {chosen.prompt !== null && (
                              <Button variant="ghost" size="xs" onClick={() => choose({ prompt: null })}>
                                {t('setting.reset')}
                              </Button>
                            )}
                          </div>
                          <textarea
                            id="reverse-prompt"
                            data-testid="reverse-prompt-textarea"
                            rows={5}
                            value={prompt}
                            onChange={e => choose({ prompt: e.target.value })}
                            className="w-full resize-y rounded-lg border border-input bg-background px-3 py-2 text-xs leading-relaxed outline-none focus:ring-2 focus:ring-ring"
                          />
                        </div>
                      </div>
                    </CollapsibleSection>
                  </Step>
                </>
              )}
            </div>
          </DropZone>
          <div className="min-w-0">{takes}</div>
        </div>
      </div>

      {result && chosen && draft && (
        <footer
          data-testid="reverse-actions"
          className="flex shrink-0 flex-wrap items-center gap-x-4 gap-y-2 border-t border-border bg-card px-5 py-3"
        >
          <div className="min-w-0 flex-1 basis-56">
            <p className="flex items-center gap-1.5 text-xs font-semibold">
              <AudioLines className="h-3.5 w-3.5 shrink-0" />
              {t('reverse.willMake')}
              {!ready && !failed && <Loader2 className="h-3 w-3 animate-spin text-muted-foreground" />}
            </p>
            <p
              data-testid="reverse-summary"
              className={cn('truncate text-[11px]', failed ? 'text-destructive' : 'text-muted-foreground')}
              title={failed || compositionSummary(draft, locale, t)}
            >
              {failed || compositionSummary(draft, locale, t)}
            </p>
          </div>
          {!isSfx && (
            <Button
              variant="ghost"
              size="sm"
              data-testid="btn-reverse-transcribe-cover"
              title={t('reverse.coverHint')}
              disabled={!ready || transcribing}
              onClick={() => onCover(draft, chosen.mode)}
            >
              {transcribing ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <FileMusic className="h-3.5 w-3.5" />}
              {t(transcribing ? 'reverse.transcribingBtn' : 'reverse.cover')}
            </Button>
          )}
          <Button
            variant="outline"
            size="sm"
            data-testid="btn-apply-reverse-style"
            disabled={!ready}
            onClick={() => onSendToMusician(draft, chosen.mode)}
          >
            <SlidersHorizontal className="h-3.5 w-3.5" />
            {t('reverse.toMusician')}
          </Button>
          {engineLifecycle.kind === 'ready' ||
          engineLifecycle.kind === 'stopped' ||
          engineLifecycle.kind === 'failed' ? (
            <Button
              variant="action"
              size="sm"
              data-testid="btn-reverse-generate"
              disabled={!ready || submitting || Boolean(blocked)}
              title={blocked || undefined}
              onClick={() => onGenerate(draft, chosen.mode)}
            >
              {submitting ? <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" /> : <Sparkles className="h-3.5 w-3.5" aria-hidden="true" />}
              {job && `${t('quick.enqueue')} · `}
              {t(isSfx ? 'quick.generateSfx' : 'quick.generate', { count: draft.takeCount })}
            </Button>
          ) : engineLifecycle.kind === 'starting' ? (
            <Button variant="outline" size="sm" disabled data-testid="btn-reverse-generate">
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              {t('statusBar.startingEngine')}
            </Button>
          ) : engineLifecycle.kind === 'deploying' ? (
            <Button variant="outline" size="sm" onClick={onOpenSettings}>
              <Loader2 className="h-3.5 w-3.5 animate-spin" aria-hidden="true" />
              {t('engineStatus.viewProgressBtn')}
            </Button>
          ) : (
            <Button size="sm" onClick={onOpenSettings}>
              {engineLifecycle.kind === 'partial'
                ? t('engineStatus.setupBtn')
                : t('engineStatus.deployBtn')}
            </Button>
          )}
        </footer>
      )}
    </div>
  );
}
