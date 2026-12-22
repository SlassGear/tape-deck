import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  Activity,
  AlertTriangle,
  AudioLines,
  Compass,
  Cpu,
  FileMusic,
  Loader2,
  Music2,
  Pause,
  Play,
  Settings2,
  Sparkles,
  Sun,
  Wand2,
  Waves,
  X,
  Zap,
} from 'lucide-react';
import { pickLocalized } from '../../i18n';
import { DawIcon } from '../../icons';
import type {
  ActiveReferenceTape,
  LocalizedText,
  MusicianCatalog,
  MusicianEnsembleKit,
  ReverseCapabilities,
  ReverseVariationMode,
  StyleReverseInstrumentRole,
  StyleReversePresetMatch,
  StyleReverseResult,
  StyleReverseSectionSuggestion,
  StyleReverseVariationResult,
} from '../../types';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { cn } from '../ui/cn';

export interface StyleReverseCardProps {
  result: StyleReverseResult;
  lang: 'zh-CN' | 'en';
  t: (key: string, vars?: Record<string, string | number>) => string;
  catalog?: MusicianCatalog;
  initialMode?: ReverseVariationMode;
  loadingMultimodal?: boolean;
  transcribingCover?: boolean;
  multimodalEnabled?: boolean;
  reverseCapabilities?: ReverseCapabilities | null;
  simpleMode?: boolean;
  isPlayingReference?: boolean;
  onPlayReference?: (audioPath: string, filename: string) => void;
  onApplyStyle: (
    presetId: string,
    promptText: string,
    result: StyleReverseResult,
    variation?: StyleReverseVariationResult | null,
  ) => void;
  onTranscribeCover?: (audioPath: string) => void;
  onReanalyzeMultimodal?: (audioPath: string) => void;
  onReanalyzeWithCli?: (audioPath: string, cliId?: string) => void;
  onOpenReverseSettings?: () => void;
  onDismiss: () => void;
}

export interface ReferenceTapePillProps {
  reference: ActiveReferenceTape;
  lang: 'zh-CN' | 'en';
  t: (key: string, vars?: Record<string, string | number>) => string;
  isPlaying?: boolean;
  onPlayReference?: (audioPath: string, filename: string) => void;
  onReopenReverse?: () => void;
  onClearReference?: () => void;
  className?: string;
}

type ExtendedPresetMatch = StyleReversePresetMatch & {
  name_zh?: string;
  name_en?: string;
  similarity?: number;
};

type BlueprintChoiceId = 'short-clip' | 'default' | 'modern-pop-full';

const BRIDGE_SOLO_OPTIONS: Array<{ id: string; value: string; labelKey: string }> = [
  { id: 'auto', value: '', labelKey: 'reverse.soloAuto' },
  { id: 'alto-sax', value: 'Alto Saxophone', labelKey: 'reverse.soloAltoSax' },
  { id: 'jazz-guitar', value: 'Clean Jazz Guitar', labelKey: 'reverse.soloJazzGuitar' },
  { id: 'acoustic-piano', value: 'Acoustic Piano', labelKey: 'reverse.soloAcousticPiano' },
  { id: 'analog-synth', value: 'Analog Synth Lead', labelKey: 'reverse.soloAnalogSynth' },
];

const BLUEPRINT_QUICK_OPTIONS: Array<{
  id: BlueprintChoiceId;
  duration: number;
  labelKey: string;
}> = [
  { id: 'short-clip', duration: 60, labelKey: 'reverse.bpShortClip' },
  { id: 'default', duration: 95, labelKey: 'reverse.bpDefault' },
  { id: 'modern-pop-full', duration: 120, labelKey: 'reverse.bpModernPop' },
];

function formatMmSs(sec?: number | null): string {
  if (sec == null || !Number.isFinite(sec) || sec <= 0) return '0:00';
  const total = Math.round(sec);
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

function resolvePresetId(preset: StyleReversePresetMatch): string {
  return preset.id || preset.preset_id || '';
}

function resolvePresetName(preset: StyleReversePresetMatch, lang: 'zh-CN' | 'en'): string {
  const ext = preset as ExtendedPresetMatch;
  if (lang === 'zh-CN' && ext.name_zh) return ext.name_zh;
  if (lang === 'en' && ext.name_en) return ext.name_en;
  if (typeof preset.name === 'string' && preset.name.trim()) return preset.name;
  if (preset.name && typeof preset.name === 'object') {
    const loc = preset.name as LocalizedText;
    return loc[lang] || loc.en || loc['zh-CN'] || resolvePresetId(preset);
  }
  return ext.name_en || ext.name_zh || resolvePresetId(preset);
}

function resolvePresetSimilarity(preset: StyleReversePresetMatch): number {
  const ext = preset as ExtendedPresetMatch;
  const raw =
    typeof ext.similarity === 'number' && Number.isFinite(ext.similarity)
      ? ext.similarity
      : typeof preset.score === 'number' && Number.isFinite(preset.score)
        ? preset.score
        : 0;
  const pct = raw > 0 && raw <= 1 ? raw * 100 : raw;
  return Math.max(0, Math.min(100, Math.round(pct)));
}

function inferInstrumentRole(
  name: string,
  idx: number,
  existingRoles?: StyleReverseInstrumentRole[],
): StyleReverseInstrumentRole['role'] {
  const low = name.trim().toLowerCase();
  const hit = existingRoles?.find((r) => r.name.trim().toLowerCase() === low);
  if (hit) return hit.role;
  if (/(bass|808|sub|cello|tuba|contrabass)/i.test(low)) return 'bass';
  if (/(drum|kick|snare|hat|percussion|timpani|beat|shaker|cymbal|taiko)/i.test(low)) return 'rhythm';
  if (/(pad|vinyl|rain|crackle|ambient|air|noise|choir|texture|fx|reverb)/i.test(low)) return 'texture';
  if (/(chord|piano|rhodes|keys|organ|harp|strings|guitar|guzheng|pipa)/i.test(low) && idx > 0) {
    return 'harmony';
  }
  return idx === 0 ? 'lead' : 'harmony';
}

function getFallbackSections(
  blueprintId: BlueprintChoiceId,
  result: StyleReverseResult,
  bridgeSolo: string,
  variationMode: ReverseVariationMode,
): StyleReverseSectionSuggestion[] {
  const soloCue =
    variationMode === 'fresh-twist' && bridgeSolo
      ? `stripped-back turn spotlighting expressive ${bridgeSolo} solo`
      : 'stripped-back harmonic contrast and intimate solo spotlight';

  if (blueprintId === 'short-clip') {
    return [
      { tag: 'Intro', cue: 'immediate hook establishment with clean spatial depth' },
      { tag: 'Theme A', cue: 'main groove and lead motif in full pocket' },
      { tag: 'Bridge', cue: soloCue },
      { tag: 'Outro', cue: 'tight cadence and clean tail fade' },
    ];
  }
  if (blueprintId === 'modern-pop-full') {
    return [
      { tag: 'Intro', cue: 'atmospheric intro establishing tempo and signature texture' },
      { tag: 'Verse 1', cue: 'focused pocket with clear lead melody and breathing room' },
      { tag: 'Chorus 1', cue: 'full arrangement lift with wide stereo harmonics' },
      { tag: 'Verse 2', cue: 'evolved counter-melody and tighter rhythmic drive' },
      { tag: 'Bridge', cue: soloCue },
      { tag: 'Final Chorus', cue: 'soaring full-ensemble climax with peak energy' },
      { tag: 'Outro', cue: 'graceful release and clean studio resonance' },
    ];
  }

  const base =
    Array.isArray(result.suggested_sections) && result.suggested_sections.length >= 4
      ? result.suggested_sections.map((s) => ({ ...s }))
      : [
          { tag: 'Intro', cue: 'opening motif establishing groove and timbre' },
          { tag: 'Theme A', cue: 'primary melody with rhythmic foundation' },
          { tag: 'Theme B', cue: 'expanded harmony and secondary counter-line' },
          { tag: 'Bridge', cue: soloCue },
          { tag: 'Theme A Reprise', cue: 'returning motif with elevated intensity' },
          { tag: 'Outro', cue: 'natural resolution and clean decay' },
        ];

  if (variationMode === 'fresh-twist' && bridgeSolo) {
    const idx = base.findIndex((s) => /bridge|solo|break/i.test(s.tag));
    const targetIdx = idx >= 0 ? idx : Math.floor(base.length / 2);
    if (base[targetIdx]) {
      base[targetIdx] = {
        ...base[targetIdx],
        cue: `${base[targetIdx].cue ? `${base[targetIdx].cue}, ` : ''}spotlight ${bridgeSolo} solo`,
      };
    }
  }
  return base;
}

function buildLocalVariation(params: {
  result: StyleReverseResult;
  variationMode: ReverseVariationMode;
  selectedInstruments: string[];
  blueprintId: BlueprintChoiceId;
  targetEnsemble?: MusicianEnsembleKit;
  bridgeSolo: string;
  macroId: string;
  catalog?: MusicianCatalog;
}): StyleReverseVariationResult {
  const {
    result,
    variationMode,
    selectedInstruments,
    blueprintId,
    targetEnsemble,
    bridgeSolo,
    macroId,
    catalog,
  } = params;

  const macro = macroId ? catalog?.macros?.find((m) => m.id === macroId) : undefined;
  let instrumentRoles: StyleReverseInstrumentRole[];

  if (variationMode === 'mashup' && targetEnsemble) {
    const roles: Array<'lead' | 'harmony' | 'bass' | 'rhythm' | 'texture'> = [
      'lead',
      'harmony',
      'bass',
      'rhythm',
      'texture',
    ];
    instrumentRoles = [];
    for (const role of roles) {
      const firstTwo = (targetEnsemble.kit_instruments?.[role] || []).slice(0, role === 'lead' ? 2 : 1);
      for (const instName of firstTwo) {
        if (instName && !instrumentRoles.some((x) => x.name.toLowerCase() === instName.toLowerCase())) {
          instrumentRoles.push({ name: instName, role });
        }
      }
    }
  } else {
    const activeNames =
      selectedInstruments.length > 0
        ? selectedInstruments
        : result.detected_instruments || result.detected_instrument_roles?.map((r) => r.name) || [];
    instrumentRoles = activeNames.map((name, idx) => ({
      name,
      role: inferInstrumentRole(name, idx, result.detected_instrument_roles),
    }));
  }

  const detectedInstruments = instrumentRoles.map((r) => r.name);
  const bpOpt = BLUEPRINT_QUICK_OPTIONS.find((b) => b.id === blueprintId) || BLUEPRINT_QUICK_OPTIONS[1];
  const sections = getFallbackSections(blueprintId, result, bridgeSolo, variationMode);
  const suggestedLyrics = sections
    .map((s) => (s.cue ? `[${s.tag} - ${s.cue}]` : `[${s.tag}]`))
    .join('\n\n');

  const baseEn = (result.prompt_en || '').trim();
  const baseZh = (result.prompt_zh || result.prompt_en || '').trim();
  const instLineEn = detectedInstruments.length > 0 ? detectedInstruments.join(', ') : '';

  let promptEn = baseEn;
  let promptZh = baseZh;

  if (variationMode === 'mashup' && targetEnsemble) {
    const bpmPart = result.bpm > 0 ? `${Math.round(result.bpm)} BPM` : '';
    const keyPart = result.key_label || '';
    const theoryEn = [bpmPart, keyPart].filter(Boolean).join(', ');
    promptEn = `Cross-genre ${targetEnsemble.name.en} re-orchestration keeping the original groove and energy arc${theoryEn ? ` (${theoryEn})` : ''}, featuring ${instLineEn || targetEnsemble.name.en}, crisp studio mix, instrumental.`;
    promptZh = `跨界混搭重编：保留原曲律动与动态起伏${theoryEn ? `（${theoryEn}）` : ''}，整套替换为「${targetEnsemble.name['zh-CN']}」编制（${instLineEn || targetEnsemble.name['zh-CN']}），层次清晰，纯音乐。`;
  } else if (variationMode === 'fresh-twist') {
    const twistPartsEn: string[] = [];
    const twistPartsZh: string[] = [];
    if (instLineEn) {
      twistPartsEn.push(`active lineup: ${instLineEn}`);
      twistPartsZh.push(`保留配器：${instLineEn}`);
    }
    if (bridgeSolo) {
      twistPartsEn.push(`featured ${bridgeSolo} solo in the bridge`);
      twistPartsZh.push(`中段 Bridge 加入「${bridgeSolo}」独奏转折`);
    }
    if (macro) {
      twistPartsEn.push(`mood twist: ${macro.name.en}${macro.emotion?.en ? ` (${macro.emotion.en})` : ''}`);
      twistPartsZh.push(`情绪变体：${macro.name['zh-CN']}`);
    }
    promptEn = [baseEn, twistPartsEn.length ? `Fresh twist variation with ${twistPartsEn.join('; ')}.` : '']
      .filter(Boolean)
      .join(' ');
    promptZh = [baseZh, twistPartsZh.length ? `同风变奏：${twistPartsZh.join('，')}。` : '']
      .filter(Boolean)
      .join(' ');
  } else {
    // faithful
    const origCount = (result.detected_instruments || []).length;
    if (origCount > 0 && detectedInstruments.length > 0 && detectedInstruments.length < origCount) {
      promptEn = `${baseEn} Focused instrumentation: ${instLineEn}.`.trim();
      promptZh = `${baseZh} 精选配器阵容：${instLineEn}。`.trim();
    }
  }

  const suggestedBlocks =
    variationMode === 'mashup' && targetEnsemble
      ? [
          targetEnsemble.id,
          ...(targetEnsemble.recommended_mixing || []).slice(0, 2),
        ]
      : [...(result.suggested_blocks || [])];

  return {
    variation_mode: variationMode,
    prompt_en: promptEn,
    prompt_zh: promptZh,
    detected_instruments: detectedInstruments,
    detected_instrument_roles: instrumentRoles,
    suggested_sections: sections,
    suggested_lyrics: suggestedLyrics,
    recommended_duration: bpOpt.duration,
    recommended_abc: Boolean(result.recommended_abc ?? true),
    take_strategy: variationMode === 'faithful' ? 'twin-seeds' : 'safe-vs-creative',
    loop_penalty: variationMode === 'faithful' ? 1.2 : variationMode === 'fresh-twist' ? 1.28 : 1.3,
    bridge_solo: variationMode === 'fresh-twist' && bridgeSolo ? bridgeSolo : null,
    target_ensemble_id: variationMode === 'mashup' && targetEnsemble ? targetEnsemble.id : null,
    suggested_blocks: suggestedBlocks,
  };
}

function getModeBadgeMeta(
  mode: ReverseVariationMode,
  t: (key: string, vars?: Record<string, string | number>) => string,
): { emoji: string; label: string } {
  if (mode === 'fresh-twist') {
    return { emoji: '✨', label: t('reverse.modeFreshTwist') };
  }
  if (mode === 'mashup') {
    return { emoji: '🔀', label: t('reverse.modeMashup') };
  }
  return { emoji: '🎯', label: t('reverse.modeFaithful') };
}

export function ReferenceTapePill({
  reference,
  lang,
  t,
  isPlaying = false,
  onPlayReference,
  onReopenReverse,
  onClearReference,
  className,
}: ReferenceTapePillProps): React.ReactElement {
  const modeMeta = getModeBadgeMeta(reference.mode, t);
  const curve = Array.isArray(reference.energyCurve) ? reference.energyCurve.slice(0, 16) : [];

  return (
    <div
      data-testid="reference-tape-pill"
      data-lang={lang}
      data-mode={reference.mode}
      className={cn(
        'inline-flex flex-wrap items-center gap-2 rounded-lg border border-primary/35 bg-primary/8 px-2.5 py-1.5 text-xs text-foreground shadow-2xs',
        className,
      )}
    >
      <span className="inline-flex min-w-0 items-center gap-1.5">
        <AudioLines className="h-3.5 w-3.5 shrink-0 text-primary" />
        <span className="font-mono text-[10.5px] font-semibold uppercase tracking-tight text-muted-foreground">
          {t('reverse.refPillPrefix')}:
        </span>
        <span
          className="max-w-[150px] truncate font-medium text-foreground"
          title={reference.filename}
        >
          {reference.filename}
        </span>
      </span>

      <Badge variant="secondary" className="h-5 gap-1 px-1.5 text-[10px] font-medium">
        <span aria-hidden="true">{modeMeta.emoji}</span>
        <span>{modeMeta.label}</span>
      </Badge>

      {curve.length > 0 && (
        <span
          aria-hidden="true"
          className="inline-flex h-4 items-end gap-[1.5px] rounded bg-background/70 px-1 py-0.5 border border-border/60"
        >
          {curve.map((val, idx) => {
            const pct = Math.max(16, Math.min(100, Math.round((Number(val) || 0) * 100)));
            return (
              <span
                key={idx}
                className={cn(
                  'w-[2px] rounded-full',
                  val >= 0.72 ? 'bg-primary' : 'bg-foreground/45',
                )}
                style={{ height: `${pct}%` }}
              />
            );
          })}
        </span>
      )}

      <div className="inline-flex items-center gap-0.5 border-l border-border/70 pl-1.5">
        {onPlayReference && reference.sourcePath && (
          <button
            type="button"
            data-testid="btn-ref-pill-play"
            onClick={() => onPlayReference(reference.sourcePath, reference.filename)}
            aria-label={isPlaying ? t('reverse.pauseOriginal') : t('reverse.refPillPlay')}
            title={isPlaying ? t('reverse.pauseOriginal') : t('reverse.refPillPlay')}
            className={cn(
              'inline-flex h-6 w-6 items-center justify-center rounded-md transition-colors cursor-pointer',
              isPlaying
                ? 'bg-primary text-primary-foreground'
                : 'text-foreground/80 hover:bg-background hover:text-foreground',
            )}
          >
            {isPlaying ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3 translate-x-[0.5px]" />}
          </button>
        )}

        {onReopenReverse && (
          <button
            type="button"
            data-testid="btn-ref-pill-reopen"
            onClick={onReopenReverse}
            aria-label={t('reverse.refPillReopen')}
            title={t('reverse.refPillReopen')}
            className="inline-flex h-6 w-6 items-center justify-center rounded-md text-foreground/80 hover:bg-background hover:text-foreground transition-colors cursor-pointer"
          >
            <Settings2 className="h-3 w-3" />
          </button>
        )}

        {onClearReference && (
          <button
            type="button"
            data-testid="btn-ref-pill-clear"
            onClick={onClearReference}
            aria-label={t('reverse.refPillClear')}
            title={t('reverse.refPillClear')}
            className="inline-flex h-6 w-6 items-center justify-center rounded-md text-muted-foreground hover:bg-destructive/10 hover:text-destructive transition-colors cursor-pointer"
          >
            <X className="h-3 w-3" />
          </button>
        )}
      </div>
    </div>
  );
}

export function StyleReverseCard({
  result,
  lang,
  t,
  catalog,
  initialMode = 'faithful',
  loadingMultimodal = false,
  transcribingCover = false,
  multimodalEnabled = false,
  reverseCapabilities = null,
  simpleMode = false,
  isPlayingReference = false,
  onPlayReference,
  onApplyStyle,
  onTranscribeCover,
  onReanalyzeMultimodal,
  onReanalyzeWithCli,
  onOpenReverseSettings,
  onDismiss,
}: StyleReverseCardProps): React.ReactElement {
  const topPresets = Array.isArray(result.top_presets) ? result.top_presets.slice(0, 3) : [];
  const defaultPresetId =
    result.recommended_preset_id ||
    (topPresets.length > 0 ? resolvePresetId(topPresets[0]) : '');

  const isSfx = result.recommended_mode === 'sfx';

  const detectedInstrumentList = useMemo(() => {
    if (Array.isArray(result.detected_instruments) && result.detected_instruments.length > 0) {
      return result.detected_instruments;
    }
    if (Array.isArray(result.detected_instrument_roles) && result.detected_instrument_roles.length > 0) {
      return result.detected_instrument_roles.map((r) => r.name);
    }
    return [];
  }, [result.detected_instruments, result.detected_instrument_roles]);

  const musicEnsembles = useMemo(
    () =>
      (catalog?.ensembles || []).filter(
        (ens) => !/sfx|foley/i.test(ens.id) && !/sfx|foley/i.test(ens.name.en),
      ),
    [catalog?.ensembles],
  );

  const defaultBlueprintId: BlueprintChoiceId = 'default';

  const [selectedPresetId, setSelectedPresetId] = useState<string>(defaultPresetId);
  const [variationMode, setVariationMode] = useState<ReverseVariationMode>(initialMode || 'faithful');
  const [enabledInstruments, setEnabledInstruments] = useState<string[]>(detectedInstrumentList);
  const [blueprintId, setBlueprintId] = useState<BlueprintChoiceId>(defaultBlueprintId);
  const [bridgeSolo, setBridgeSolo] = useState<string>('');
  const [macroId, setMacroId] = useState<string>('');
  const [targetEnsembleId, setTargetEnsembleId] = useState<string>(
    () => musicEnsembles[0]?.id || '',
  );
  const [resolvedVariation, setResolvedVariation] = useState<StyleReverseVariationResult | null>(null);
  const [recompiling, setRecompiling] = useState(false);
  const [editedPrompt, setEditedPrompt] = useState<string>(
    lang === 'zh-CN' ? result.prompt_zh || result.prompt_en : result.prompt_en || result.prompt_zh,
  );

  const variationSeqRef = useRef(0);
  const lastResultKeyRef = useRef<string>('');
  const resolvedFingerprintRef = useRef<string>('');

  const currentFingerprint = useMemo(
    () =>
      JSON.stringify([
        result.source_path,
        result.analyzer,
        variationMode,
        enabledInstruments,
        blueprintId,
        variationMode === 'mashup' ? targetEnsembleId : '',
        variationMode === 'fresh-twist' ? bridgeSolo : '',
        variationMode === 'fresh-twist' ? macroId : '',
      ]),
    [
      result.source_path,
      result.analyzer,
      variationMode,
      enabledInstruments,
      blueprintId,
      targetEnsembleId,
      bridgeSolo,
      macroId,
    ],
  );

  // Reset controls cleanly when analyzing a new audio file / result
  useEffect(() => {
    const key = `${result.source_path}|${result.analyzer}|${result.bpm}|${result.key_label}`;
    if (lastResultKeyRef.current === key) return;
    lastResultKeyRef.current = key;

    const nextPreset =
      result.recommended_preset_id ||
      (Array.isArray(result.top_presets) && result.top_presets.length > 0
        ? resolvePresetId(result.top_presets[0])
        : '');
    setSelectedPresetId(nextPreset);
    setVariationMode(initialMode || 'faithful');
    setEnabledInstruments(detectedInstrumentList);
    setBlueprintId(defaultBlueprintId);
    setBridgeSolo('');
    setMacroId('');
    setResolvedVariation(null);
    setEditedPrompt(
      lang === 'zh-CN'
        ? result.prompt_zh || result.prompt_en || ''
        : result.prompt_en || result.prompt_zh || '',
    );
  }, [result, initialMode, detectedInstrumentList, defaultBlueprintId, lang]);

  // Ensure a default mashup ensemble is chosen when catalog loads
  useEffect(() => {
    if (!targetEnsembleId && musicEnsembles.length > 0) {
      const currentBlocksLow = new Set((result.suggested_blocks || []).map((b) => b.toLowerCase()));
      const alt = musicEnsembles.find((e) => !currentBlocksLow.has(e.id.toLowerCase()));
      setTargetEnsembleId((alt || musicEnsembles[0]).id);
    }
  }, [musicEnsembles, targetEnsembleId, result.suggested_blocks]);

  // Update prompt preview when language switches
  useEffect(() => {
    if (resolvedVariation) {
      setEditedPrompt(
        lang === 'zh-CN'
          ? resolvedVariation.prompt_zh || resolvedVariation.prompt_en
          : resolvedVariation.prompt_en || resolvedVariation.prompt_zh,
      );
    } else {
      setEditedPrompt(
        lang === 'zh-CN'
          ? result.prompt_zh || result.prompt_en || ''
          : result.prompt_en || result.prompt_zh || '',
      );
    }
  }, [lang, resolvedVariation, result.prompt_en, result.prompt_zh]);

  // Live Variation Re-Compilation via `style.buildVariation` RPC (debounced ~80ms, with graceful local fallback)
  useEffect(() => {
    if (isSfx) {
      variationSeqRef.current += 1;
      resolvedFingerprintRef.current = '';
      setResolvedVariation(null);
      setRecompiling(false);
      return;
    }

    const seq = ++variationSeqRef.current;
    const targetFp = currentFingerprint;
    const chosenEnsemble = musicEnsembles.find((e) => e.id === targetEnsembleId);
    const allInstrumentsEnabled =
      enabledInstruments.length === detectedInstrumentList.length &&
      enabledInstruments.every((x, idx) => x === detectedInstrumentList[idx]);

    const timer = window.setTimeout(() => {
      setRecompiling(true);
      const rpcParams: Record<string, unknown> = {
        reverse_result: result,
        variation_mode: variationMode,
      };
      if (!allInstrumentsEnabled && enabledInstruments.length > 0) {
        rpcParams.selected_instruments = enabledInstruments;
      }
      if (blueprintId !== 'default') {
        rpcParams.blueprint_id = blueprintId;
      }
      if (variationMode === 'mashup' && targetEnsembleId) {
        rpcParams.target_ensemble_id = targetEnsembleId;
      }
      if (variationMode === 'fresh-twist') {
        if (bridgeSolo) rpcParams.bridge_solo = bridgeSolo;
        if (macroId) rpcParams.macro_id = macroId;
      }

      const applyResolved = (nextVar: StyleReverseVariationResult) => {
        if (seq !== variationSeqRef.current) return;
        resolvedFingerprintRef.current = targetFp;
        setResolvedVariation(nextVar);
        setRecompiling(false);
      };

      const callFn = window.aceStudio?.call;
      if (!callFn) {
        applyResolved(
          buildLocalVariation({
            result,
            variationMode,
            selectedInstruments: enabledInstruments,
            blueprintId,
            targetEnsemble: chosenEnsemble,
            bridgeSolo,
            macroId,
            catalog,
          }),
        );
        return;
      }

      callFn<StyleReverseVariationResult>('style.buildVariation', rpcParams)
        .then((res) => {
          if (res && typeof res === 'object' && res.variation_mode) {
            applyResolved(res);
          } else {
            applyResolved(
              buildLocalVariation({
                result,
                variationMode,
                selectedInstruments: enabledInstruments,
                blueprintId,
                targetEnsemble: chosenEnsemble,
                bridgeSolo,
                macroId,
                catalog,
              }),
            );
          }
        })
        .catch(() => {
          applyResolved(
            buildLocalVariation({
              result,
              variationMode,
              selectedInstruments: enabledInstruments,
              blueprintId,
              targetEnsemble: chosenEnsemble,
              bridgeSolo,
              macroId,
              catalog,
            }),
          );
        });
    }, 80);

    return () => {
      variationSeqRef.current += 1;
      window.clearTimeout(timer);
      setRecompiling(false);
    };
  }, [
    isSfx,
    result,
    variationMode,
    enabledInstruments,
    detectedInstrumentList,
    blueprintId,
    targetEnsembleId,
    bridgeSolo,
    macroId,
    musicEnsembles,
    catalog,
    currentFingerprint,
  ]);

  function handleToggleInstrument(instName: string) {
    setEnabledInstruments((prev) => {
      const exists = prev.includes(instName);
      if (exists) {
        if (prev.length <= 1) return prev; // Keep at least 1 instrument enabled
        return prev.filter((item) => item !== instName);
      }
      // Preserve original ordering from detectedInstrumentList
      const nextSet = new Set([...prev, instName]);
      return detectedInstrumentList.filter((item) => nextSet.has(item));
    });
  }

  function handleClickApply() {
    if (isSfx) {
      onApplyStyle(selectedPresetId, editedPrompt.trim(), result, null);
      return;
    }
    const chosenEnsemble = musicEnsembles.find((e) => e.id === targetEnsembleId);
    const finalVariation =
      resolvedVariation && resolvedFingerprintRef.current === currentFingerprint
        ? resolvedVariation
        : buildLocalVariation({
            result,
            variationMode,
            selectedInstruments: enabledInstruments,
            blueprintId,
            targetEnsemble: chosenEnsemble,
            bridgeSolo,
            macroId,
            catalog,
          });
    onApplyStyle(selectedPresetId, editedPrompt.trim(), result, finalVariation);
  }

  const analyzerLower = String(result.analyzer || '').toLowerCase();
  const cliFromAnalyzer = analyzerLower.startsWith('cli:')
    ? analyzerLower.slice(4).split('+')[0]
    : analyzerLower.startsWith('local-cli:')
      ? analyzerLower.slice(10).split('+')[0]
      : '';
  const activeCli = (result.cli_used || cliFromAnalyzer || '').trim().toLowerCase();
  const isCliAnalyzed = Boolean(activeCli) || analyzerLower.includes('local-cli');
  const isMultimodal =
    analyzerLower.includes('multimodal') || analyzerLower.includes('openai');
  const isOnnxTagger =
    !isCliAnalyzed &&
    !isMultimodal &&
    (analyzerLower.includes('onnx') ||
      String(result.tagger_engine || '').toLowerCase().includes('onnx'));
  const isAiEnhanced = isCliAnalyzed || isMultimodal;
  const preferredCli =
    reverseCapabilities?.cli?.preferred ||
    result.detected_clis?.[0]?.id ||
    null;

  const bpmValid = typeof result.bpm === 'number' && Number.isFinite(result.bpm) && result.bpm > 0;
  const keyText = simpleMode
    ? result.key_label || '--'
    : [result.key_label, result.suggested_mode].filter(Boolean).join(' · ') || '--';

  const localizeDescriptor = (raw?: string | null): string => {
    if (!raw || !raw.trim()) return '--';
    const key = `reverse.desc.${raw.trim().toLowerCase()}`;
    const translated = t(key);
    return translated !== key ? translated : raw;
  };

  const localizeArcShape = (raw?: string | null): string => {
    if (!raw || !raw.trim()) return '';
    const norm = raw.trim().toLowerCase().replace(/[\s_]+/g, '-');
    const key = `reverse.arc.${norm}`;
    const translated = t(key);
    return translated !== key ? translated : raw;
  };

  const brightnessText = localizeDescriptor(result.descriptors?.brightness);
  const rhythmText = localizeDescriptor(result.descriptors?.rhythm);
  const spaceText = localizeDescriptor(result.descriptors?.space);
  const localBadgeLabel = simpleMode ? t('reverse.badgeLocalSimple') : t('reverse.badgeLocal');

  const engineBadge = isCliAnalyzed
    ? {
        variant: 'success' as const,
        icon: 'sparkles' as const,
        label:
          activeCli === 'agy'
            ? t('reverse.badgeCliAgy')
            : t('reverse.badgeCliGeneric', { cli: activeCli }),
      }
    : isMultimodal
      ? {
          variant: 'success' as const,
          icon: 'sparkles' as const,
          label: t('reverse.badgeMultimodal'),
        }
      : isOnnxTagger
        ? {
            variant: 'secondary' as const,
            icon: 'cpu' as const,
            label: t('reverse.badgeOnnxTagger'),
          }
        : {
            variant: 'secondary' as const,
            icon: 'none' as const,
            label: localBadgeLabel,
          };

  const energyCurve = Array.isArray(result.energy_curve) ? result.energy_curve.slice(0, 16) : [];
  const arcLabel = localizeArcShape(result.segment_profile?.arc_shape);
  const displayedSections =
    !isSfx && resolvedVariation?.suggested_sections?.length
      ? resolvedVariation.suggested_sections
      : result.suggested_sections || [];

  const modeHintText =
    variationMode === 'faithful'
      ? t('reverse.modeHintFaithful')
      : variationMode === 'fresh-twist'
        ? t('reverse.modeHintFreshTwist')
        : t('reverse.modeHintMashup');

  return (
    <div
      data-testid="style-reverse-card"
      data-lang={lang}
      data-variation-mode={variationMode}
      className="daw-rack-panel daw-stage-enter rounded-xl border border-border bg-card text-card-foreground shadow-xs overflow-hidden"
    >
      {/* Header */}
      <div className="flex items-center justify-between gap-2.5 border-b border-border/80 bg-muted/35 px-4 py-3">
        <div className="flex min-w-0 flex-1 items-center gap-2.5">
          <div className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-border bg-background text-foreground shadow-2xs">
            <AudioLines className="h-4 w-4" />
          </div>
          <div className="min-w-0 flex-1">
            <div className="flex flex-wrap items-center gap-1.5">
              <span
                className="truncate text-xs font-semibold tracking-tight text-foreground max-w-[220px] sm:max-w-[300px]"
                title={result.filename}
              >
                {result.filename}
              </span>
              <Badge variant="outline" className="font-mono text-[10px] tabular-nums">
                {formatMmSs(result.duration_seconds)}
              </Badge>
              <Badge
                data-testid="reverse-engine-badge"
                variant={engineBadge.variant}
                className="text-[10px]"
              >
                {engineBadge.icon === 'sparkles' && <Sparkles className="h-2.5 w-2.5" />}
                {engineBadge.icon === 'cpu' && <Cpu className="h-2.5 w-2.5" />}
                <span>{engineBadge.label}</span>
              </Badge>
            </div>
          </div>
        </div>

        <div className="flex shrink-0 items-center gap-1.5">
          {/* Original Reference Audition Button */}
          {onPlayReference && result.source_path && (
            <Button
              type="button"
              variant={isPlayingReference ? 'default' : 'outline'}
              size="xs"
              data-testid="btn-reverse-play-ref"
              onClick={() => onPlayReference(result.source_path, result.filename)}
              title={isPlayingReference ? t('reverse.pauseOriginal') : t('reverse.auditionOriginal')}
            >
              {isPlayingReference ? (
                <Pause className="h-3 w-3" />
              ) : (
                <Play className="h-3 w-3 translate-x-[0.5px]" />
              )}
              <span>
                {isPlayingReference ? t('reverse.pauseOriginal') : t('reverse.auditionOriginal')}
              </span>
            </Button>
          )}

          <button
            type="button"
            data-testid="btn-dismiss-reverse"
            onClick={onDismiss}
            aria-label={t('reverse.dismiss')}
            title={t('reverse.dismiss')}
            className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-muted-foreground hover:bg-accent hover:text-foreground transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      </div>

      {/* Body */}
      <div className="space-y-3.5 p-4">
        {/* Multimodal Fallback Warning */}
        {result.multimodal_error && (
          <div className="flex items-start gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3 py-2 text-[11px] leading-relaxed text-amber-800 dark:text-amber-300">
            <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
            <span>{t('reverse.fallbackNotice', { reason: result.multimodal_error })}</span>
          </div>
        )}

        {/* Smart Prompt Banner when local CLI (agy / claude / codex) is detected and not yet used */}
        {!isSfx && !isAiEnhanced && preferredCli && onReanalyzeWithCli && (
          <div
            data-testid="reverse-cli-prompt-banner"
            className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-[11px]"
          >
            <span className="inline-flex items-center gap-1.5 font-medium text-emerald-800 dark:text-emerald-300">
              <Sparkles className="h-3.5 w-3.5 shrink-0" />
              <span>{t('reverse.cliPromptBanner', { cli: preferredCli })}</span>
            </span>
            <Button
              type="button"
              variant="outline"
              size="xs"
              data-testid="btn-reverse-use-local-cli"
              disabled={loadingMultimodal || !result.source_path}
              onClick={() => onReanalyzeWithCli(result.source_path, preferredCli)}
              className="border-emerald-500/40 bg-background/80 text-emerald-700 hover:bg-emerald-500/15 dark:text-emerald-300"
            >
              {loadingMultimodal ? (
                <>
                  <Loader2 className="h-3 w-3 animate-spin" />
                  <span>{t('reverse.reanalyzingCliBtn', { cli: preferredCli })}</span>
                </>
              ) : (
                <>
                  <Sparkles className="h-3 w-3" />
                  <span>{t('reverse.useLocalCliBtn', { cli: preferredCli })}</span>
                </>
              )}
            </Button>
          </div>
        )}

        {/* Acoustic Telemetry Strip */}
        <div className="flex flex-wrap items-center gap-1.5 rounded-lg border border-border/70 bg-muted/30 p-2">
          <div className="inline-flex items-center gap-1.5 rounded-md border border-border/80 bg-background px-2.5 py-1 text-[11px]">
            <Activity className="h-3 w-3 text-muted-foreground" />
            <span className="text-muted-foreground">{t('reverse.metricBpm')}</span>
            <span className="font-mono font-semibold text-foreground tabular-nums">
              {bpmValid ? `${Math.round(result.bpm)} BPM` : '--'}
            </span>
          </div>

          <div className="inline-flex items-center gap-1.5 rounded-md border border-border/80 bg-background px-2.5 py-1 text-[11px]">
            <Music2 className="h-3 w-3 text-muted-foreground" />
            <span className="text-muted-foreground">{t('reverse.metricKey')}</span>
            <span className="font-mono font-semibold text-foreground">{keyText}</span>
          </div>

          <div className="inline-flex items-center gap-1.5 rounded-md border border-border/80 bg-background px-2.5 py-1 text-[11px]">
            <Sun className="h-3 w-3 text-muted-foreground" />
            <span className="text-muted-foreground">{t('reverse.metricBrightness')}</span>
            <span className="font-medium text-foreground">{brightnessText}</span>
          </div>

          <div className="inline-flex items-center gap-1.5 rounded-md border border-border/80 bg-background px-2.5 py-1 text-[11px]">
            <Waves className="h-3 w-3 text-muted-foreground" />
            <span className="text-muted-foreground">{t('reverse.metricRhythm')}</span>
            <span className="font-medium text-foreground">{rhythmText}</span>
          </div>

          <div className="inline-flex items-center gap-1.5 rounded-md border border-border/80 bg-background px-2.5 py-1 text-[11px]">
            <Compass className="h-3 w-3 text-muted-foreground" />
            <span className="text-muted-foreground">{t('reverse.metricSpace')}</span>
            <span className="font-medium text-foreground">{spaceText}</span>
          </div>

          <Badge
            variant={isSfx ? 'warning' : 'secondary'}
            className="shrink-0 whitespace-nowrap text-[11px]"
          >
            {isSfx ? <Zap className="h-3 w-3" /> : <Music2 className="h-3 w-3" />}
            <span>{isSfx ? t('reverse.modeSfx') : t('reverse.modeMusic')}</span>
          </Badge>
        </div>

        {/* Mini Energy Curve Sparkline (28px tall DAW bar strip + arc badge) */}
        {energyCurve.length > 0 && (
          <div
            data-testid="reverse-energy-curve"
            className="flex items-center justify-between gap-3 rounded-lg border border-border/70 bg-muted/25 px-3 py-2"
          >
            <div className="flex shrink-0 flex-col gap-0.5">
              <span className="text-[10.5px] font-medium text-muted-foreground">
                {t('reverse.energyCurveLabel')}
              </span>
              <div className="flex flex-wrap items-center gap-1">
                {arcLabel && (
                  <Badge variant="outline" className="h-4.5 px-1.5 text-[10px] font-medium">
                    {arcLabel}
                  </Badge>
                )}
                {result.segment_profile?.has_breakdown && (
                  <Badge variant="secondary" className="h-4.5 px-1.5 text-[10px]">
                    {t('reverse.breakdownBadge')}
                  </Badge>
                )}
              </div>
            </div>

            <div
              className="flex h-7 flex-1 items-end gap-1 rounded-md border border-border/60 bg-background/80 px-2 py-1"
              aria-label={t('reverse.energyCurveLabel')}
            >
              {energyCurve.map((val, idx) => {
                const clamped = Math.max(0, Math.min(1, Number(val) || 0));
                const heightPct = Math.max(14, Math.round(clamped * 100));
                const isPeak = clamped >= 0.72;
                return (
                  <div
                    key={idx}
                    title={`${Math.round(clamped * 100)}%`}
                    className={cn(
                      'flex-1 rounded-t-[2px] transition-all',
                      isPeak
                        ? 'bg-primary'
                        : clamped >= 0.42
                          ? 'bg-foreground/55'
                          : 'bg-muted-foreground/35',
                    )}
                    style={{ height: `${heightPct}%` }}
                  />
                );
              })}
            </div>
          </div>
        )}

        {/* 3-Mode Variation Segmented Selector (non-SFX only; default 'faithful') */}
        {!isSfx && (
          <div className="space-y-2 rounded-lg border border-border/80 bg-muted/20 p-2.5">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11px] font-semibold text-foreground">
                {t('reverse.variationModeLabel')}
              </span>
              {recompiling && (
                <span className="inline-flex items-center gap-1 text-[10.5px] text-muted-foreground">
                  <Loader2 className="h-3 w-3 animate-spin" />
                  <span>{t('reverse.recompiling')}</span>
                </span>
              )}
            </div>

            <div
              data-testid="reverse-variation-selector"
              className="grid grid-cols-3 gap-1 rounded-lg border border-border bg-muted/70 p-0.5"
            >
              {(
                [
                  {
                    id: 'faithful' as const,
                    emoji: '🎯',
                    label: t('reverse.modeFaithful'),
                    testId: 'btn-reverse-mode-faithful',
                  },
                  {
                    id: 'fresh-twist' as const,
                    emoji: '✨',
                    label: t('reverse.modeFreshTwist'),
                    testId: 'btn-reverse-mode-fresh-twist',
                  },
                  {
                    id: 'mashup' as const,
                    emoji: '🔀',
                    label: t('reverse.modeMashup'),
                    testId: 'btn-reverse-mode-mashup',
                  },
                ] as const
              ).map((item) => {
                const active = variationMode === item.id;
                return (
                  <button
                    key={item.id}
                    type="button"
                    data-testid={item.testId}
                    aria-pressed={active}
                    onClick={() => setVariationMode(item.id)}
                    className={cn(
                      'inline-flex items-center justify-center gap-1.5 rounded-md px-2.5 py-1.5 text-xs font-medium transition-all cursor-pointer',
                      'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                      active
                        ? 'bg-background text-foreground shadow-xs ring-1 ring-border'
                        : 'text-muted-foreground hover:text-foreground',
                    )}
                  >
                    <span aria-hidden="true">{item.emoji}</span>
                    <span className="truncate">{item.label}</span>
                  </button>
                );
              })}
            </div>

            <p className="text-[11px] leading-snug text-muted-foreground">{modeHintText}</p>

            {/* Mode-Specific Controls: Fresh Twist -> Bridge Solo + Macro */}
            {variationMode === 'fresh-twist' && (
              <div className="space-y-2 border-t border-border/60 pt-2">
                <div className="space-y-1" data-testid="reverse-bridge-solo-picker">
                  <div className="text-[10.5px] font-medium text-muted-foreground">
                    {t('reverse.bridgeSoloLabel')}
                  </div>
                  <div className="flex flex-wrap items-center gap-1.5">
                    {BRIDGE_SOLO_OPTIONS.map((opt) => {
                      const active = bridgeSolo === opt.value;
                      return (
                        <button
                          key={opt.id}
                          type="button"
                          data-testid={`btn-bridge-solo-${opt.id}`}
                          aria-pressed={active}
                          onClick={() => setBridgeSolo(opt.value)}
                          className={cn(
                            'rounded-md border px-2 py-1 text-[11px] font-medium transition-colors cursor-pointer',
                            active
                              ? 'border-primary bg-primary text-primary-foreground'
                              : 'border-border bg-background text-foreground hover:border-foreground/30 hover:bg-accent/60',
                          )}
                        >
                          {t(opt.labelKey)}
                        </button>
                      );
                    })}
                  </div>
                </div>

                {catalog?.macros && catalog.macros.length > 0 && (
                  <div className="space-y-1">
                    <div className="text-[10.5px] font-medium text-muted-foreground">
                      {t('reverse.macroLabel')}
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {catalog.macros.slice(0, 6).map((macro) => {
                        const active = macroId === macro.id;
                        return (
                          <button
                            key={macro.id}
                            type="button"
                            data-testid={`btn-reverse-macro-${macro.id}`}
                            aria-pressed={active}
                            onClick={() => setMacroId(active ? '' : macro.id)}
                            className={cn(
                              'inline-flex items-center gap-1 rounded-md border px-2 py-1 text-[11px] font-medium transition-colors cursor-pointer',
                              active
                                ? 'border-primary bg-primary/15 text-foreground ring-1 ring-primary/40'
                                : 'border-border bg-background text-muted-foreground hover:border-foreground/30 hover:text-foreground',
                            )}
                          >
                            <DawIcon name={macro.icon || 'sparkles'} className="h-3 w-3" />
                            <span>{pickLocalized(macro.name, lang)}</span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                )}
              </div>
            )}

            {/* Mode-Specific Controls: Mashup -> Target Ensemble Kit Picker */}
            {variationMode === 'mashup' && musicEnsembles.length > 0 && (
              <div
                className="space-y-1.5 border-t border-border/60 pt-2"
                data-testid="reverse-mashup-ensemble-picker"
              >
                <div className="text-[10.5px] font-medium text-muted-foreground">
                  {t('reverse.mashupEnsembleLabel')}
                </div>
                <div className="flex flex-wrap items-center gap-1.5">
                  {musicEnsembles.map((ens) => {
                    const active = targetEnsembleId === ens.id;
                    return (
                      <button
                        key={ens.id}
                        type="button"
                        data-testid={`btn-mashup-ensemble-${ens.id}`}
                        aria-pressed={active}
                        onClick={() => setTargetEnsembleId(ens.id)}
                        className={cn(
                          'inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1 text-[11px] font-medium transition-all cursor-pointer',
                          active
                            ? 'border-primary bg-primary text-primary-foreground shadow-2xs'
                            : 'border-border bg-background text-foreground hover:border-foreground/30 hover:bg-accent/60',
                        )}
                      >
                        <DawIcon name={ens.icon || 'music'} className="h-3 w-3 shrink-0" />
                        <span>{pickLocalized(ens.name, lang)}</span>
                      </button>
                    );
                  })}
                </div>
              </div>
            )}
          </div>
        )}

        {/* Top-3 Closest Built-in Presets Selector */}
        {topPresets.length > 0 && (
          <div className="space-y-1.5" data-testid="reverse-preset-pills">
            <div className="text-[11px] font-medium text-muted-foreground">
              {t('reverse.topPresetsLabel')}
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {topPresets.map((preset, idx) => {
                const pid = resolvePresetId(preset);
                const active = pid === selectedPresetId;
                const label = resolvePresetName(preset, lang);
                const sim = resolvePresetSimilarity(preset);
                return (
                  <button
                    key={pid || idx}
                    type="button"
                    data-testid={`btn-reverse-preset-${pid || idx}`}
                    aria-pressed={active}
                    onClick={() => setSelectedPresetId(pid)}
                    className={cn(
                      'inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition-all cursor-pointer',
                      'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                      active
                        ? 'border-primary bg-primary text-primary-foreground shadow-xs'
                        : 'border-border bg-background text-foreground hover:border-foreground/30 hover:bg-accent/60',
                    )}
                  >
                    <span className="truncate max-w-[180px]">{label}</span>
                    <span
                      className={cn(
                        'rounded px-1.5 py-0.5 font-mono text-[10px] tabular-nums',
                        active
                          ? 'bg-primary-foreground/15 text-primary-foreground'
                          : 'bg-secondary text-muted-foreground',
                      )}
                    >
                      {sim}%
                    </span>
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {/* Interactive Instrument Toggle Pills */}
        {detectedInstrumentList.length > 0 && (
          <div className="space-y-1.5" data-testid="reverse-detected-instruments">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="text-[11px] font-medium text-muted-foreground">
                {t('reverse.instrumentsLabel')}
              </span>
              <span className="text-[10px] text-muted-foreground">
                {t('reverse.instrumentsToggleHint')}
              </span>
            </div>
            <div className="flex flex-wrap items-center gap-1.5">
              {detectedInstrumentList.map((inst, idx) => {
                const isEnabled = enabledInstruments.includes(inst);
                const isLastEnabled = isEnabled && enabledInstruments.length <= 1;
                return (
                  <button
                    key={`${inst}-${idx}`}
                    type="button"
                    data-testid={`btn-reverse-inst-${idx}`}
                    aria-pressed={isEnabled}
                    onClick={() => handleToggleInstrument(inst)}
                    title={isLastEnabled ? t('reverse.instrumentsToggleHint') : inst}
                    className={cn(
                      'inline-flex items-center gap-1.5 rounded-md border px-2 py-0.5 text-[11px] font-medium transition-all cursor-pointer',
                      'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                      isEnabled
                        ? 'border-border bg-background text-foreground hover:border-foreground/35 shadow-2xs'
                        : 'border-border/50 bg-muted/50 text-muted-foreground line-through opacity-55 hover:opacity-80',
                    )}
                  >
                    <span
                      className={cn(
                        'h-1.5 w-1.5 rounded-full',
                        isEnabled ? 'bg-emerald-500' : 'bg-muted-foreground/50',
                      )}
                      aria-hidden="true"
                    />
                    <span>{inst}</span>
                  </button>
                );
              })}
            </div>
          </div>
        )}

        {/* Structure Blueprint Quick Switcher & Arrangement Arc */}
        {!isSfx && (
          <div className="space-y-2">
            <div
              className="flex flex-wrap items-center justify-between gap-2"
              data-testid="reverse-blueprint-switcher"
            >
              <span className="text-[11px] font-medium text-muted-foreground">
                {t('reverse.blueprintLabel')}
              </span>
              <div className="flex flex-wrap items-center gap-1">
                {BLUEPRINT_QUICK_OPTIONS.map((bp) => {
                  const active = blueprintId === bp.id;
                  return (
                    <button
                      key={bp.id}
                      type="button"
                      data-testid={`btn-reverse-bp-${bp.id}`}
                      aria-pressed={active}
                      onClick={() => setBlueprintId(bp.id)}
                      className={cn(
                        'rounded-md border px-2 py-0.5 text-[11px] font-medium transition-colors cursor-pointer',
                        active
                          ? 'border-primary bg-primary text-primary-foreground'
                          : 'border-border bg-background text-muted-foreground hover:border-foreground/30 hover:text-foreground',
                      )}
                    >
                      {t(bp.labelKey)}
                    </button>
                  );
                })}
              </div>
            </div>

            {displayedSections.length > 0 && (
              <div className="space-y-1" data-testid="reverse-suggested-sections">
                <div className="text-[11px] font-medium text-muted-foreground">
                  {t('reverse.sectionsLabel')}
                </div>
                <div className="flex flex-wrap items-center gap-1 rounded-lg border border-border/70 bg-muted/25 p-2">
                  {displayedSections.map((sec, idx) => (
                    <React.Fragment key={`${sec.tag}-${idx}`}>
                      {idx > 0 && (
                        <span className="text-[10px] text-muted-foreground/70 select-none">→</span>
                      )}
                      <span
                        title={sec.cue ? `${sec.tag}: ${sec.cue}` : sec.tag}
                        className="inline-flex items-center rounded-md border border-border/80 bg-background px-2 py-0.5 text-[11px] font-medium text-foreground shadow-2xs"
                      >
                        {sec.tag}
                      </span>
                    </React.Fragment>
                  ))}
                </div>
              </div>
            )}
          </div>
        )}

        {/* Editable Prompt Preview */}
        <div className="space-y-1.5">
          <label
            htmlFor="style-reverse-prompt-textarea"
            className="block text-[11px] font-medium text-muted-foreground"
          >
            {t('reverse.promptLabel')}
          </label>
          <textarea
            id="style-reverse-prompt-textarea"
            data-testid="reverse-prompt-textarea"
            rows={3}
            value={editedPrompt}
            onChange={(e) => setEditedPrompt(e.target.value)}
            placeholder={t('reverse.promptPlaceholder')}
            className={cn(
              'w-full rounded-lg border border-input bg-background px-3 py-2 text-xs leading-relaxed text-foreground',
              'placeholder:text-muted-foreground focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring resize-y',
            )}
          />
        </div>

        {/* Footer Action Bar */}
        <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border/70 pt-3">
          <div className="flex flex-wrap items-center gap-2">
            <Button
              type="button"
              variant="default"
              size="sm"
              data-testid="btn-apply-reverse-style"
              onClick={handleClickApply}
            >
              <Wand2 className="h-3.5 w-3.5" />
              <span>{t('reverse.applyBtn')}</span>
            </Button>

            {onTranscribeCover && (
              <Button
                type="button"
                variant="outline"
                size="sm"
                data-testid="btn-reverse-transcribe-cover"
                disabled={transcribingCover || !result.source_path}
                onClick={() => onTranscribeCover(result.source_path)}
              >
                {transcribingCover ? (
                  <>
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    <span>{t('reverse.transcribingBtn')}</span>
                  </>
                ) : (
                  <>
                    <FileMusic className="h-3.5 w-3.5" />
                    <span>{t('reverse.transcribeBtn')}</span>
                  </>
                )}
              </Button>
            )}
          </div>

          <div className="flex flex-wrap items-center gap-1.5">
            {!isSfx && multimodalEnabled && onReanalyzeMultimodal && (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                disabled={loadingMultimodal}
                onClick={() => onReanalyzeMultimodal(result.source_path)}
              >
                {loadingMultimodal ? (
                  <>
                    <Loader2 className="h-3.5 w-3.5 animate-spin" />
                    <span>{t('reverse.refiningMultimodalBtn')}</span>
                  </>
                ) : (
                  <>
                    <Sparkles className="h-3.5 w-3.5" />
                    <span>{t('reverse.refineMultimodalBtn')}</span>
                  </>
                )}
              </Button>
            )}

            {onOpenReverseSettings && (
              <Button
                type="button"
                variant="ghost"
                size="sm"
                data-testid="btn-reverse-open-settings"
                onClick={onOpenReverseSettings}
                className="text-muted-foreground hover:text-foreground"
              >
                <Settings2 className="h-3.5 w-3.5" />
                <span>{t('reverse.openSettingsBtn')}</span>
              </Button>
            )}
          </div>
        </div>
      </div>
    </div>
  );
}
