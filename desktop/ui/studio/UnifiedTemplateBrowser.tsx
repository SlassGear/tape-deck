import React, { useMemo, useState } from 'react';
import {
  Activity,
  ArrowLeftRight,
  AudioLines,
  Check,
  ChevronDown,
  Cloud,
  CloudDownload,
  Copy,
  Download,
  Globe,
  Loader2,
  Pause,
  Play,
  Plus,
  RefreshCw,
  Repeat,
  Search,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import { Badge, Button, Card, InfoPopover, QuietDisclosure, cn } from '../components/ui';
import { pickLocalized } from '../i18n';
import { DawIcon } from '../icons';
import { presetAudioKey, resolvePresetVariant } from '../modularUtils';
import { QaScoreBadge, TrackTimelineView } from '../player/TrackTimelineView';
import type {
  CustomModularPreset,
  LibraryEntry,
  LibraryState,
  Locale,
  MoodColor,
  MusicianCatalog,
  MusicianPreset,
  PlayableItem,
  PresetVariant,
  StarterCombo,
} from '../types';
import type { Translate } from './musicianModel';
import { curatedOf, matchesQuery, presetCategories, presetMatches, presetMeta } from './presetCatalog';
import { CURATED_VIBES } from './quickContent';
import { copyTextToClipboard } from './recipeInfo';

export type UnifiedBrowserVariant = 'modal' | 'page';
export type UnifiedBrowserMode = 'quick' | 'musician' | 'library';
export type UnifiedBrowserSource =
  | 'all'
  | 'curated'
  | 'presets'
  | 'examples'
  | 'compare'
  | 'v72'
  | 'combos'
  | 'mine';

const FALLBACK_MOOD_COLORS: MoodColor[] = [
  { id: 'heroic-battle', name: { 'zh-CN': '高燃热血', en: 'Epic & Fierce' }, accent: '#ef4444' },
  { id: 'bright-playful', name: { 'zh-CN': '欢快明快', en: 'Playful & Bright' }, accent: '#f59e0b' },
  { id: 'warm-cozy', name: { 'zh-CN': '温暖治愈', en: 'Warm & Cozy' }, accent: '#fb7185' },
  { id: 'calm-meditative', name: { 'zh-CN': '沉静放松', en: 'Calm & Restorative' }, accent: '#10b981' },
  { id: 'poetic-eastern', name: { 'zh-CN': '东方诗意', en: 'Poetic & Eastern' }, accent: '#14b8a6' },
  { id: 'nostalgic-dreamy', name: { 'zh-CN': '怀旧梦幻', en: 'Nostalgic & Dreamy' }, accent: '#8b5cf6' },
  { id: 'epic-cinematic', name: { 'zh-CN': '史诗宏大', en: 'Grand & Cinematic' }, accent: '#3b82f6' },
  { id: 'dark-tense', name: { 'zh-CN': '暗黑悬疑', en: 'Dark & Suspenseful' }, accent: '#64748b' },
];

const GENRE_TO_CATEGORY_FALLBACK: Record<string, string> = {
  '8bit-bgm': 'game-retro',
  'game-loop-guofeng': 'game-bgm',
  'game-boss-loop': 'game-bgm',
  'guofeng-battle': 'game-bgm',
  'lofi-chill': 'lofi-chill',
  'cyberpunk-synthwave': 'world-electronic-ambient',
  'synthwave-outrun': 'world-electronic-ambient',
  'cinematic-orchestral': 'orchestral-cinema',
  'cafe-jazz': 'jazz-folk-acoustic',
  'bossa-nova': 'jazz-folk-acoustic',
  'acoustic-folk': 'jazz-folk-acoustic',
  'minimal-piano': 'jazz-folk-acoustic',
  'guofeng-traditional': 'world-electronic-ambient',
  'guofeng-wuxia': 'world-electronic-ambient',
  'space-ambient': 'world-electronic-ambient',
  'electronic-house': 'world-electronic-ambient',
  'vocal-synthpop-en': 'pop-rock-vocal',
  'vocal-guofeng-zh': 'pop-rock-vocal',
  'vocal-pop': 'pop-rock-vocal',
  'citypop-urban': 'pop-rock-vocal',
  'retro-funk': 'pop-rock-vocal',
  'sfx-cinema-film': 'sfx-cinema-film',
  'sfx-game-film': 'sfx-cinema-film',
};

function formatDuration(sec?: number | null): string | null {
  if (sec == null || !Number.isFinite(sec) || sec <= 0) return null;
  const rounded = Math.round(sec);
  const m = Math.floor(rounded / 60);
  const s = rounded % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

function formatAudioSize(bytes?: number | null): string {
  if (!bytes || !Number.isFinite(bytes) || bytes <= 0) return '';
  if (bytes < 1024 * 1024) {
    return `${Math.max(1, Math.round(bytes / 1024))} KB`;
  }
  return `${(bytes / (1024 * 1024)).toFixed(1)} MB`;
}

function entryCategory(entry: LibraryEntry): string {
  if (entry.category_key) return entry.category_key;
  if (entry.variant === 'sfx') return 'sfx-cinema-film';
  return GENRE_TO_CATEGORY_FALLBACK[entry.genre_key] || 'world-electronic-ambient';
}

function isV72Entry(e: LibraryEntry): boolean {
  return Boolean(
    e.form_method ||
      e.loop_mode ||
      e.default_loop ||
      e.score_abc ||
      (e.stage_markers && e.stage_markers.length > 0) ||
      e.qa ||
      e.tags?.some(tag => /v7\.?2|loop|form|transfer/i.test(tag)),
  );
}

export interface UnifiedTemplateBrowserProps {
  variant: UnifiedBrowserVariant;
  mode: UnifiedBrowserMode;
  catalog?: MusicianCatalog;
  library: LibraryState;
  locale: Locale;
  t: Translate;
  selectedId?: string | null;
  currentPlayable: PlayableItem | null;
  playing: boolean;
  currentTime?: number;
  playerDuration?: number;
  loop?: boolean;
  onToggleLoop?: () => void;
  searchInputRef?: React.RefObject<HTMLInputElement | null>;
  deletingId?: string | null;
  onDeletingIdChange?: (id: string | null) => void;
  onClose?: () => void;
  onSelectPreset: (preset: MusicianPreset) => void;
  onClearStyle?: () => void;
  onMixPreset?: (preset: MusicianPreset) => void;
  onSelectCustom?: (preset: CustomModularPreset) => void;
  onDeleteCustom?: (id: string) => void;
  onSelectCombo?: (combo: StarterCombo) => void;
  onSelectExample: (entry: LibraryEntry) => void;
  onUseAsStyleRef?: (entry: LibraryEntry) => void;
  onPlayPreset: (preset: MusicianPreset) => void;
  onPlayExample: (entry: LibraryEntry, seekSeconds?: number) => void;
  onDownloadPreset?: (preset: MusicianPreset) => void;
  onDownloadExample?: (entry: LibraryEntry) => void;
  onRefreshLibrary?: () => void;
  onCopyNotice?: (msg: string) => void;
}

/**
 * Single unified Template & Showcase Browser rendered identically inside:
 * 1) Full-page `LibraryView` (`variant="page"`, `mode="library"`)
 * 2) Modal dialog `TemplateBrowserModal` (`variant="modal"`, `mode="quick" | "musician"`)
 *
 * Supports 8 unified categories (including dedicated Game BGM & Retro 8/16-bit Chiptune),
 * 8 semantic mood color filters, full-text search, 100% offline audio audition,
 * 8-genre A/B comparison, V7.2 form/loop showcase timelines, and 1-click Apply / + Mix / Style Ref.
 */
export function UnifiedTemplateBrowser({
  variant,
  mode,
  catalog,
  library,
  locale,
  t,
  selectedId,
  currentPlayable,
  playing,
  currentTime = 0,
  playerDuration = 0,
  loop = false,
  onToggleLoop,
  searchInputRef,
  deletingId,
  onDeletingIdChange,
  onClose,
  onSelectPreset,
  onClearStyle,
  onMixPreset,
  onSelectCustom,
  onDeleteCustom,
  onSelectCombo,
  onSelectExample,
  onUseAsStyleRef,
  onPlayPreset,
  onPlayExample,
  onDownloadPreset,
  onDownloadExample,
  onRefreshLibrary,
  onCopyNotice,
}: UnifiedTemplateBrowserProps): React.ReactElement {
  const defaultSource: UnifiedBrowserSource =
    mode === 'quick' ? 'curated' : mode === 'library' ? 'compare' : 'all';
  const [source, setSource] = useState<UnifiedBrowserSource>(defaultSource);
  const [category, setCategory] = useState<string>('all');
  const [mood, setMood] = useState<string>('all');
  const [query, setQuery] = useState('');
  const [selectedVariants, setSelectedVariants] = useState<Record<string, { variantId: string; query: string }>>({});
  const [copiedId, setCopiedId] = useState<string | null>(null);
  const [expandedTimelines, setExpandedTimelines] = useState<Record<string, boolean>>({});
  const [internalDeleting, setInternalDeleting] = useState<string | null>(null);

  const [selectedBaseId, selectedVariantFromId] = useMemo(() => {
    if (!selectedId) return [null, null];
    const at = selectedId.indexOf('@');
    if (at > 0) return [selectedId.slice(0, at), selectedId.slice(at + 1) || null];
    return [selectedId, null];
  }, [selectedId]);
  const effectiveSelectedVariantId = selectedVariantFromId;

  const deleting = deletingId !== undefined ? deletingId : internalDeleting;
  const setDeleting = onDeletingIdChange ?? setInternalDeleting;

  const playingId = playing ? currentPlayable?.id || null : null;
  const allPresets = catalog?.presets || [];
  const customs = catalog?.custom_presets || [];
  const combos = catalog?.starter_combos || [];
  const allEntries = library.entries || [];
  const moodColors = useMemo(
    () => (catalog?.mood_colors && catalog.mood_colors.length > 0 ? catalog.mood_colors : FALLBACK_MOOD_COLORS),
    [catalog?.mood_colors],
  );
  const moodById = useMemo(
    () => new Map(moodColors.map(m => [m.id, m])),
    [moodColors],
  );

  const curated = useMemo(
    () => CURATED_VIBES.flatMap(v => allPresets.find(p => p.id === v.presetId) || []),
    [allPresets],
  );
  const v72All = useMemo(() => allEntries.filter(isV72Entry), [allEntries]);

  const q = query.trim().toLowerCase();
  const searching = Boolean(q);
  const activeSource: UnifiedBrowserSource =
    source === 'mine' && customs.length === 0 ? defaultSource : source;

  const presetMatchesMood = (p: MusicianPreset) =>
    mood === 'all' || Boolean(p.mood_tags?.includes(mood));
  const entryMatchesMood = (e: LibraryEntry) =>
    mood === 'all' || Boolean(e.mood_tags?.includes(mood));

  const moodQueryTexts = (tags?: string[]) =>
    (tags || []).flatMap(id => {
      const m = moodById.get(id);
      return m ? [id, m.name['zh-CN'], m.name.en] : [id];
    });

  const variantMatchesQuery = (v: PresetVariant) =>
    matchesQuery(
      query,
      v.id,
      v.legacy_preset_id,
      v.tag?.['zh-CN'],
      v.tag?.en,
      v.overrides?.name?.['zh-CN'],
      v.overrides?.name?.en,
      v.overrides?.summary?.['zh-CN'],
      v.overrides?.summary?.en,
      v.overrides?.mode_flavor,
      v.overrides?.keyscale,
      v.overrides?.bpm != null ? String(v.overrides.bpm) : undefined,
      v.overrides?.style?.['zh-CN'],
      v.overrides?.style?.en,
    );

  const defaultPresetMatchesQuery = (p: MusicianPreset) => {
    const defVar = p.variants?.find(v => v.is_default || v.id === 'default') || p.variants?.[0];
    return (
      presetMatches(p, query) ||
      matchesQuery(
        query,
        ...moodQueryTexts(p.mood_tags),
        defVar?.tag?.['zh-CN'],
        defVar?.tag?.en,
        defVar?.legacy_preset_id,
      )
    );
  };

  const presetMatchesQuery = (p: MusicianPreset) =>
    defaultPresetMatchesQuery(p) || Boolean(p.variants?.some(variantMatchesQuery));

  function getActiveVariantId(p: MusicianPreset): string {
    const variants = p.variants;
    if (!variants || variants.length <= 1) {
      return variants?.[0]?.id || 'default';
    }
    const defaultVar = variants.find(v => v.is_default || v.id === 'default') || variants[0];
    const defaultId = defaultVar.id;
    const manual = selectedVariants[p.id];
    if (manual && manual.query === q) {
      return manual.variantId;
    }
    if (q) {
      if (!defaultPresetMatchesQuery(p)) {
        const matchedVariant = variants.find(v => v.id !== defaultId && variantMatchesQuery(v));
        if (matchedVariant) return matchedVariant.id;
      }
    }
    if (selectedBaseId === p.id && effectiveSelectedVariantId) {
      const matchedSelected = variants.find(v => v.id === effectiveSelectedVariantId);
      if (matchedSelected) return matchedSelected.id;
    }
    return defaultId;
  }

  const entryMatchesQuery = (e: LibraryEntry) =>
    matchesQuery(
      query,
      e.id,
      e.title['zh-CN'],
      e.title.en,
      e.genre['zh-CN'],
      e.genre.en,
      e.prompt,
      e.keyscale || undefined,
      e.bpm ? String(e.bpm) : undefined,
      ...(e.tags || []),
      ...moodQueryTexts(e.mood_tags),
    );

  // Determine which pools are active for category counts & mood counts
  const includePresets =
    searching || activeSource === 'all' || activeSource === 'curated' || activeSource === 'presets';
  const includeEntries =
    searching ||
    activeSource === 'all' ||
    activeSource === 'examples' ||
    activeSource === 'compare' ||
    activeSource === 'v72';

  const basePresetPool = useMemo(() => {
    if (!includePresets) return [];
    const list = !searching && activeSource === 'curated' ? curated : allPresets;
    return searching ? list.filter(presetMatchesQuery) : list;
  }, [includePresets, searching, activeSource, curated, allPresets, query, moodById]);

  const baseEntryPool = useMemo(() => {
    if (!includeEntries) return [];
    const list = !searching && activeSource === 'v72' ? v72All : allEntries;
    return searching ? list.filter(entryMatchesQuery) : list;
  }, [includeEntries, searching, activeSource, v72All, allEntries, query, moodById]);

  // Left 8-category sidebar counts (reflecting active mood + active source; when on 'curated',
  // clicking any category switches to 'all', so count against the full catalog to avoid false 0s)
  const categoryCountPresets = !searching && activeSource === 'curated' ? allPresets : basePresetPool;
  const categoryCountEntries = !searching && activeSource === 'curated' ? allEntries : baseEntryPool;

  const categories = useMemo(() => {
    if (!catalog) return [];
    const counts = new Map<string, number>();
    for (const p of categoryCountPresets) {
      if (presetMatchesMood(p)) counts.set(p.category, (counts.get(p.category) || 0) + 1);
    }
    for (const e of categoryCountEntries) {
      if (entryMatchesMood(e)) {
        const ck = entryCategory(e);
        counts.set(ck, (counts.get(ck) || 0) + 1);
      }
    }
    return presetCategories(catalog, locale).map(c => ({
      ...c,
      count: counts.get(c.id) || 0,
    }));
  }, [catalog, categoryCountPresets, categoryCountEntries, mood, locale]);

  // Mood filter pill counts (reflecting active category + active source; ignore hidden category while searching)
  const moodCounts = useMemo(() => {
    const counts = new Map<string, number>();
    for (const p of basePresetPool) {
      if (!searching && category !== 'all' && p.category !== category) continue;
      for (const m of p.mood_tags || []) counts.set(m, (counts.get(m) || 0) + 1);
    }
    for (const e of baseEntryPool) {
      if (!searching && category !== 'all' && entryCategory(e) !== category) continue;
      for (const m of e.mood_tags || []) counts.set(m, (counts.get(m) || 0) + 1);
    }
    return counts;
  }, [basePresetPool, baseEntryPool, searching, category]);

  const filteredPresets = useMemo(
    () =>
      basePresetPool.filter(
        p => (searching || category === 'all' || p.category === category) && presetMatchesMood(p),
      ),
    [basePresetPool, searching, category, mood],
  );

  const filteredEntries = useMemo(
    () =>
      baseEntryPool.filter(
        e => (searching || category === 'all' || entryCategory(e) === category) && entryMatchesMood(e),
      ),
    [baseEntryPool, searching, category, mood],
  );

  const filteredCustoms = useMemo(() => {
    if (searching) return customs.filter(p => matchesQuery(query, p.name, p.summary));
    if (activeSource === 'mine' || (activeSource === 'all' && category === 'all' && mood === 'all')) {
      return customs;
    }
    return [];
  }, [searching, activeSource, customs, query, category, mood]);

  const filteredCombos = useMemo(() => {
    if (searching || activeSource === 'combos') {
      return combos.filter(c =>
        matchesQuery(query, c.name['zh-CN'], c.name.en, c.summary['zh-CN'], c.summary.en),
      );
    }
    return [];
  }, [searching, activeSource, combos, query]);

  // 8-genre paired A/B showcases (for 'compare' tab)
  const showcasePairs = useMemo(() => {
    if (searching || activeSource !== 'compare') return [];
    const byGenre = new Map<
      string,
      {
        genre_key: string;
        genre_index: number;
        genre_label: string;
        genre_sub: string;
        accent: string;
        generic?: LibraryEntry;
        ambient?: LibraryEntry;
      }
    >();
    for (const e of filteredEntries) {
      if (e.kind !== 'showcase') continue;
      if (e.variant !== 'generic' && e.variant !== 'ambient') continue;
      let grp = byGenre.get(e.genre_key);
      if (!grp) {
        grp = {
          genre_key: e.genre_key,
          genre_index: e.genre_index,
          genre_label: pickLocalized(e.genre, locale),
          genre_sub: locale === 'zh-CN' ? e.genre.en : e.genre['zh-CN'],
          accent: e.accent,
        };
        byGenre.set(e.genre_key, grp);
      }
      if (e.variant === 'generic') grp.generic = e;
      if (e.variant === 'ambient') grp.ambient = e;
    }
    return Array.from(byGenre.values()).sort((a, b) => a.genre_index - b.genre_index);
  }, [searching, activeSource, filteredEntries, locale]);

  const extraCompareEntries = useMemo(() => {
    if (searching || activeSource !== 'compare') return [];
    const pairedIds = new Set<string>();
    for (const pair of showcasePairs) {
      if (pair.generic) pairedIds.add(pair.generic.id);
      if (pair.ambient) pairedIds.add(pair.ambient.id);
    }
    return filteredEntries.filter(e => !pairedIds.has(e.id));
  }, [searching, activeSource, filteredEntries, showcasePairs]);

  const isCompareView = !searching && activeSource === 'compare';
  const showEntriesSection =
    !isCompareView && filteredEntries.length > 0;
  const isEmpty = isCompareView
    ? showcasePairs.length === 0 && extraCompareEntries.length === 0
    : filteredPresets.length === 0 &&
      filteredEntries.length === 0 &&
      filteredCustoms.length === 0 &&
      filteredCombos.length === 0;

  const allTotalCount = allPresets.length + allEntries.length + customs.length;
  const catAllCount =
    activeSource === 'curated'
      ? basePresetPool.filter(presetMatchesMood).length
      : categoryCountPresets.filter(presetMatchesMood).length +
        categoryCountEntries.filter(entryMatchesMood).length +
        (activeSource === 'all' && mood === 'all' ? customs.length : 0);

  const sourceItems: Array<{
    id: UnifiedBrowserSource;
    label: string;
    count?: number;
    testId: string;
  }> = [
    ...(mode === 'library'
      ? [
          {
            id: 'compare' as const,
            label: t('library.viewCompare'),
            testId: 'btn-view-compare',
          },
          {
            id: 'all' as const,
            label: t('library.viewAll'),
            count: allTotalCount,
            testId: 'btn-view-all',
          },
          {
            id: 'presets' as const,
            label: t('templates.sourcePresets'),
            count: allPresets.length,
            testId: 'template-source-presets',
          },
          {
            id: 'examples' as const,
            label: t('templates.sourceShowcases'),
            count: allEntries.length,
            testId: 'template-source-examples',
          },
          {
            id: 'v72' as const,
            label: t('library.viewV72'),
            count: v72All.length,
            testId: 'btn-view-v72',
          },
        ]
      : [
          {
            id: 'curated' as const,
            label: t('templates.sourceCurated'),
            count: curated.length,
            testId: 'template-source-curated',
          },
          {
            id: 'all' as const,
            label: t('modules.all'),
            count: allTotalCount,
            testId: 'template-source-all',
          },
          {
            id: 'presets' as const,
            label: t('templates.sourcePresets'),
            count: allPresets.length,
            testId: 'template-source-presets',
          },
          {
            id: 'examples' as const,
            label: t('templates.sourceShowcases'),
            count: allEntries.length,
            testId: 'template-source-examples',
          },
          {
            id: 'compare' as const,
            label: t('library.viewCompare'),
            testId: 'btn-view-compare',
          },
          {
            id: 'v72' as const,
            label: t('library.viewV72'),
            count: v72All.length,
            testId: 'btn-view-v72',
          },
        ]),
    ...(mode !== 'quick' && combos.length > 0
      ? [
          {
            id: 'combos' as const,
            label: t('templates.sourceCombos'),
            count: combos.length,
            testId: 'template-source-combos',
          },
        ]
      : []),
    ...(customs.length > 0
      ? [
          {
            id: 'mine' as const,
            label: t('modules.mine'),
            count: customs.length,
            testId: 'template-source-mine',
          },
        ]
      : []),
  ];

  const showCategorySidebar = !searching && activeSource !== 'combos' && activeSource !== 'mine';
  const showMoodBar = activeSource !== 'combos' && activeSource !== 'mine';

  function copyText(id: string, text: string) {
    void copyTextToClipboard(text).then(ok => {
      if (!ok) return;
      setCopiedId(id);
      onCopyNotice?.(t('library.copiedPrompt'));
      setTimeout(() => setCopiedId(cur => (cur === id ? null : cur)), 1500);
    });
  }

  function copyPrompt(entry: LibraryEntry) {
    copyText(`lib:${entry.id}`, entry.prompt);
  }

  function renderMoodPills(tags?: string[]) {
    if (!tags || tags.length === 0) return null;
    return (
      <div className="flex flex-wrap items-center gap-1">
        {tags.slice(0, 2).map(id => {
          const m = moodById.get(id);
          if (!m) return null;
          return (
            <span
              key={id}
              className="inline-flex items-center gap-1 rounded border border-border/70 bg-muted/40 px-1.5 py-0.5 text-[10px] text-muted-foreground"
            >
              <span
                className="h-1.5 w-1.5 shrink-0 rounded-full ring-1 ring-black/15 dark:ring-white/25"
                style={{ backgroundColor: m.accent }}
                aria-hidden="true"
              />
              <span>{pickLocalized(m.name, locale)}</span>
            </span>
          );
        })}
      </div>
    );
  }

  function renderPresetCard(p: MusicianPreset) {
    const hasVariants = Boolean(p.variants && p.variants.length > 1);
    const activeVid = getActiveVariantId(p);
    const activePreset = hasVariants ? resolvePresetVariant(p, activeVid) : p;
    const activeVariant = hasVariants ? p.variants!.find(v => v.id === activeVid) : undefined;
    const isDefaultVariant = !hasVariants || activeVid === 'default' || Boolean(activeVariant?.is_default);
    const meta = curatedOf(p.id);
    const friendly = mode === 'quick' && !searching && activeSource === 'curated' && meta && isDefaultVariant;
    const name = friendly
      ? locale === 'zh-CN'
        ? meta.labelZh
        : meta.labelEn
      : pickLocalized(activePreset.name, locale);
    const audioKey = presetAudioKey(activePreset);
    const isPlaying = playingId === `musician:${audioKey}`;
    const chosen = selectedBaseId === p.id;
    const exactVariantChosen =
      chosen &&
      (!hasVariants ||
        (effectiveSelectedVariantId || 'default') === activeVid ||
        (isDefaultVariant && !effectiveSelectedVariantId));
    const hasAudio = Boolean(activePreset.sample_audio_path || activePreset.sample_audio);
    const isOnlineOnly = !activePreset.sample_audio_path && Boolean(activePreset.sample_audio);
    const presetPromptText =
      (locale === 'zh-CN' ? activePreset.compiled?.prompt_zh : activePreset.compiled?.prompt_en) ||
      activePreset.compiled?.prompt_en ||
      pickLocalized(activePreset.style, locale);
    const presetCopyId = `preset:${audioKey}`;
    const baseMeta = presetMeta(activePreset, locale, t);
    const durText = hasVariants && activePreset.creation_mode !== 'sfx' ? formatDuration(activePreset.duration) : null;
    const cardMetaLine = durText ? `${baseMeta} · ${durText}` : baseMeta;
    return (
      <div
        key={p.id}
        data-testid={`musician-preset-${p.id}`}
        className={cn(
          'group flex flex-col justify-between gap-2 rounded-lg border p-3 transition-colors',
          chosen
            ? 'border-selected-border bg-selected/60 text-foreground'
            : 'border-border bg-background hover:border-foreground/30',
        )}
      >
        <div className="flex items-center justify-between gap-2">
          <div className="flex min-w-0 flex-wrap items-center gap-1.5">
            <span
              className={cn(
                'rounded border px-1.5 py-0.5 text-[10px] font-medium',
                chosen
                  ? 'border-selected-border/70 bg-selected/80 text-selected-foreground/90'
                  : 'border-border/70 bg-muted/40 text-muted-foreground',
              )}
            >
              {t('templates.badgeModularPatch')}
            </span>
            {hasVariants && activePreset.lock_plan_caption && (
              <span
                data-testid={`preset-lock-badge-${p.id}`}
                title={t('hint.lockPlanCaption')}
                className={cn(
                  'rounded border px-1.5 py-0.5 text-[10px] font-medium',
                  chosen
                    ? 'border-selected-border/70 bg-selected/80 text-selected-foreground/90'
                    : 'border-border/70 bg-muted/40 text-muted-foreground',
                )}
              >
                {t('setting.lockPlanCaption')}
              </span>
            )}
            {isOnlineOnly && activePreset.sample_audio && (
              <span
                data-testid={`preset-cloud-badge-${p.id}`}
                className={cn(
                  'inline-flex items-center gap-0.5 text-[10px]',
                  chosen ? 'text-selected-foreground/90' : 'text-muted-foreground',
                )}
                title={t('templates.onlineAudioHint', { size: formatAudioSize(activePreset.sample_audio.size) })}
              >
                <CloudDownload className="h-3 w-3" />
                <span className="font-mono">{formatAudioSize(activePreset.sample_audio.size)}</span>
              </span>
            )}
          </div>
          <div className="flex shrink-0 items-center gap-1">
            {hasAudio && onDownloadPreset && (
              <button
                type="button"
                data-testid={`btn-download-preset-${p.id}`}
                aria-label={`${t('library.downloadAudio')} ${name}`}
                title={t('library.downloadAudio')}
                onClick={() => onDownloadPreset(activePreset)}
                className="shrink-0 rounded-md border border-border bg-card px-1.5 py-1 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
              >
                <Download className="h-3 w-3" />
              </button>
            )}
            {hasAudio && catalog && (
              <button
                type="button"
                data-testid={`btn-play-style-${p.id}`}
                aria-label={`${t(isPlaying ? 'takes.pause' : 'takes.play')} ${name}`}
                onClick={() => onPlayPreset(activePreset)}
                className={cn(
                  'shrink-0 rounded-md border px-1.5 py-1 transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                  isPlaying
                    ? 'border-action bg-action text-action-foreground'
                    : 'border-border bg-card text-muted-foreground hover:border-action/50 hover:bg-accent hover:text-foreground',
                )}
              >
                {isPlaying ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
              </button>
            )}
          </div>
        </div>

        <div className="flex items-start gap-2.5">
          <span
            className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-white"
            style={{ backgroundColor: activePreset.accent }}
          >
            <DawIcon name={meta?.icon || activePreset.icon} className="h-3.5 w-3.5" />
          </span>
          <div className="min-w-0 flex-1">
            <h4 className="truncate text-xs font-semibold text-foreground">{name}</h4>
            <p
              className={cn(
                'mt-0.5 truncate font-mono text-[11px]',
                chosen ? 'text-selected-foreground/90' : 'text-muted-foreground',
              )}
            >
              {cardMetaLine}
            </p>
            <p
              className={cn(
                'mt-1 line-clamp-2 text-[11px] leading-relaxed',
                chosen ? 'text-selected-foreground/90' : 'text-muted-foreground',
              )}
            >
              {pickLocalized(activePreset.summary, locale)}
            </p>
          </div>
        </div>

        {hasVariants && p.variants && (
          <div
            data-testid={`preset-variant-strip-${p.id}`}
            role="group"
            aria-label={t('templates.variantsLabel')}
            title={t('templates.variantCount', { count: p.variants.length })}
            className="flex flex-wrap items-center gap-1 rounded-md border border-border/70 bg-muted/40 p-1"
          >
            {p.variants.map(v => {
              const isSelectedVariant = activeVid === v.id;
              return (
                <button
                  key={v.id}
                  type="button"
                  data-testid={`preset-variant-pill-${p.id}-${v.id}`}
                  aria-pressed={isSelectedVariant}
                  onClick={() =>
                    setSelectedVariants(prev => ({
                      ...prev,
                      [p.id]: { variantId: v.id, query: q },
                    }))
                  }
                  className={cn(
                    'rounded border px-2 py-0.5 text-[11px] leading-tight transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                    isSelectedVariant
                      ? 'border-selected-border bg-selected font-semibold text-selected-foreground'
                      : 'border-border/80 bg-background text-muted-foreground hover:bg-accent hover:text-foreground',
                  )}
                >
                  {pickLocalized(v.tag, locale)}
                </button>
              );
            })}
          </div>
        )}

        {presetPromptText && (
          <QuietDisclosure
            compact
            title={t('templates.promptPreview')}
            testId={`disclosure-preset-prompt-${p.id}`}
            actions={
              <Button
                type="button"
                variant="ghost"
                size="xs"
                data-testid={`btn-copy-preset-prompt-${p.id}`}
                onClick={() => copyText(presetCopyId, presetPromptText)}
                className="h-6 px-1.5 text-[11px] text-muted-foreground hover:text-foreground"
                title={t('library.copyPrompt')}
              >
                {copiedId === presetCopyId ? (
                  <Check className="h-3 w-3 text-emerald-500" />
                ) : (
                  <Copy className="h-3 w-3" />
                )}
                <span>{t(copiedId === presetCopyId ? 'library.copied' : 'library.copyPrompt')}</span>
              </Button>
            }
          >
            <p className="select-text text-[11px] leading-relaxed text-foreground/90">{presetPromptText}</p>
          </QuietDisclosure>
        )}

        <div className="flex flex-wrap items-center justify-between gap-1.5 border-t border-border/60 pt-2">
          {renderMoodPills(activePreset.mood_tags)}
          <div className="ml-auto flex items-center gap-1.5">
            {mode === 'musician' ? (
              <>
                {onMixPreset && (
                  <Button
                    variant="outline"
                    size="xs"
                    data-testid={`btn-mashup-preset-${p.id}`}
                    title={t('modules.mix')}
                    onClick={() => {
                      onMixPreset(activePreset);
                      onClose?.();
                    }}
                  >
                    <Plus className="h-3 w-3" />
                    <span>{t('templates.mixBtn')}</span>
                  </Button>
                )}
                <Button
                  variant={exactVariantChosen ? 'default' : 'secondary'}
                  size="xs"
                  data-testid={`btn-load-preset-${p.id}`}
                  aria-pressed={exactVariantChosen}
                  onClick={() => {
                    onSelectPreset(activePreset);
                    onClose?.();
                  }}
                >
                  <span>{t('templates.replaceBtn')}</span>
                </Button>
              </>
            ) : mode === 'quick' ? (
              <Button
                variant={exactVariantChosen ? 'default' : 'secondary'}
                size="xs"
                data-testid={`simple-vibe-${p.id}`}
                aria-pressed={exactVariantChosen}
                onClick={() => {
                  if (exactVariantChosen && onClearStyle) onClearStyle();
                  else onSelectPreset(activePreset);
                  onClose?.();
                }}
              >
                <span>{exactVariantChosen ? t('simple.clearStyle') : t('templates.replaceBtn')}</span>
              </Button>
            ) : (
              <Button
                variant="secondary"
                size="xs"
                data-testid={`btn-load-preset-${p.id}`}
                onClick={() => onSelectPreset(activePreset)}
              >
                <Sparkles className="h-3 w-3" />
                <span>{t('library.useTemplate')}</span>
              </Button>
            )}
          </div>
        </div>
      </div>
    );
  }

  function renderShowcaseCard(entry: LibraryEntry, partner?: LibraryEntry) {
    const playId = `lib:${entry.id}`;
    const isSelected = currentPlayable?.id === playId;
    const isThisPlaying = isSelected && playing;
    const badgeLabel =
      entry.variant === 'generic'
        ? t('library.badgeGeneric')
        : entry.variant === 'ambient'
          ? t('library.badgeAmbient')
          : entry.variant === 'vocal'
            ? t('library.badgeVocal')
            : entry.variant === 'sfx'
              ? 'SFX'
              : entry.variant === 'v72-featured' || entry.variant === 'featured'
                ? t('library.badgeFeatured')
                : entry.variant === 'loop'
                  ? t('library.badgeLoop')
                  : t('library.badgeCustom');

    const dur = entry.duration_seconds ?? entry.duration;
    const durFormatted = formatDuration(dur);
    const metaLine = [
      entry.bpm ? `${Math.round(entry.bpm)} BPM` : null,
      entry.keyscale || null,
      durFormatted,
    ]
      .filter(Boolean)
      .join(' · ');
    const rtfValue =
      entry.elapsed_seconds && dur
        ? (dur / entry.elapsed_seconds).toFixed(2)
        : null;
    const genTimeTooltip =
      entry.elapsed_seconds != null
        ? rtfValue
          ? t('library.genTimeTooltip', { sec: entry.elapsed_seconds, rtf: rtfValue })
          : `${t('library.genTime')} ${entry.elapsed_seconds}s`
        : undefined;
    const hasTimelineData = Boolean(
      entry.score_abc ||
        (entry.stage_markers && entry.stage_markers.length > 0) ||
        entry.qa,
    );
    const timelineExpanded = Boolean(expandedTimelines[entry.id]);

    return (
      <Card
        key={entry.id}
        data-testid={`library-card-${entry.id}`}
        className={cn(
          'group flex flex-col gap-2.5 p-3.5 transition-all',
          isSelected
            ? 'border-primary bg-accent/40 ring-1 ring-primary/15'
            : 'hover:border-foreground/25 hover:shadow-sm',
        )}
      >
        <div className="flex items-center justify-between gap-2">
          <div className="flex min-w-0 flex-wrap items-center gap-1.5">
            <span className="truncate text-[11px] font-medium text-muted-foreground">
              {badgeLabel}
            </span>
            {entry.qa && <QaScoreBadge qa={entry.qa} />}
            {(entry.loop_mode || entry.default_loop) && (
              <Badge variant="secondary" className="font-mono text-[10px]">
                <Repeat className="h-3 w-3" />
                <span>{t('library.badgeLoop')}</span>
              </Badge>
            )}
            {entry.audio && !entry.audio_ready && (
              <span
                data-testid={`library-cloud-badge-${entry.id}`}
                className="inline-flex items-center gap-0.5 rounded px-1 py-0.5 text-[10px] text-muted-foreground"
                title={t('templates.onlineAudioHint', { size: formatAudioSize(entry.audio.size) })}
                aria-label={t('library.cloudDownload')}
              >
                <CloudDownload className="h-3 w-3" />
                <span className="font-mono">{formatAudioSize(entry.audio.size)}</span>
              </span>
            )}
          </div>

          <div className="flex shrink-0 items-center gap-1">
            {entry.audio && onDownloadExample && (
              <Button
                variant="ghost"
                size="xs"
                data-testid={`btn-download-lib-${entry.id}`}
                aria-label={`${t('library.downloadAudio')} ${pickLocalized(entry.title, locale)}`}
                title={t('library.downloadAudio')}
                onClick={() => onDownloadExample(entry)}
                className="h-6 px-1.5 text-muted-foreground hover:text-foreground"
              >
                <Download className="h-3 w-3" />
              </Button>
            )}
            {partner && partner.audio && (
              <Button
                variant="outline"
                size="xs"
                data-testid={`btn-swap-${entry.id}`}
                onClick={() => onPlayExample(partner, isSelected ? -1 : 0)}
                className="h-6 px-2 text-[11px]"
              >
                <ArrowLeftRight className="h-3 w-3" />
                <span>A/B</span>
              </Button>
            )}
          </div>
        </div>

        {/* Title, metadata & audio play button */}
        <div className="flex items-center gap-3">
          {entry.audio ? (
            <button
              type="button"
              data-testid={`btn-play-lib-${entry.id}`}
              onClick={() => onPlayExample(entry)}
              aria-label={`${t(isThisPlaying ? 'takes.pause' : 'takes.play')} ${pickLocalized(entry.title, locale)}`}
              className={cn(
                'flex h-9 w-9 shrink-0 items-center justify-center rounded-lg transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                isThisPlaying
                  ? 'bg-action text-action-foreground'
                  : 'bg-secondary text-secondary-foreground hover:bg-action hover:text-action-foreground',
              )}
            >
              {isThisPlaying ? <Pause className="h-4 w-4" /> : <Play className="ml-0.5 h-4 w-4" />}
            </button>
          ) : (
            <div className="flex h-9 w-9 shrink-0 items-center justify-center rounded-lg bg-secondary text-secondary-foreground">
              <Sparkles className="h-4 w-4" />
            </div>
          )}

          <div className="min-w-0 flex-1">
            <h3 className="truncate text-xs font-semibold tracking-tight text-foreground sm:text-sm">
              {pickLocalized(entry.title, locale)}
            </h3>
            {metaLine && (
              <div
                className="mt-0.5 truncate font-mono text-[11px] tabular-nums text-muted-foreground"
                title={genTimeTooltip}
              >
                {metaLine}
              </div>
            )}
          </div>
        </div>

        {renderMoodPills(entry.mood_tags)}

        {/* 2-line clamped prompt preview */}
        <p className="line-clamp-2 text-xs leading-relaxed text-foreground/85">
          {entry.prompt}
        </p>

        {/* Prompt & Model Plan disclosure */}
        <QuietDisclosure
          compact
          title={t('library.promptAndPlan')}
          testId={`disclosure-lib-prompt-${entry.id}`}
          actions={
            <Button
              type="button"
              variant="ghost"
              size="xs"
              onClick={() => copyPrompt(entry)}
              className="h-6 px-1.5 text-[11px] text-muted-foreground hover:text-foreground"
              title={t('library.copyPrompt')}
            >
              {copiedId === `lib:${entry.id}` ? (
                <Check className="h-3 w-3 text-foreground" />
              ) : (
                <Copy className="h-3 w-3" />
              )}
              <span>{t('library.copyPrompt')}</span>
            </Button>
          }
        >
          <div className="space-y-2 text-[11.5px] leading-relaxed">
            <p className="select-text text-foreground/90">{entry.prompt}</p>
            {entry.plan?.caption && (
              <div className="border-t border-border/60 pt-2">
                <div className="mb-1 text-[10.5px] font-medium text-muted-foreground">
                  {t('library.modelPlan')}
                </div>
                <p className="select-text text-muted-foreground">{entry.plan.caption}</p>
              </div>
            )}
          </div>
        </QuietDisclosure>

        {/* Expandable Timeline & QA Details */}
        {hasTimelineData && (
          <div className="space-y-2">
            <Button
              type="button"
              variant="outline"
              size="xs"
              data-testid={`btn-lib-timeline-${entry.id}`}
              aria-expanded={timelineExpanded}
              onClick={() =>
                setExpandedTimelines(prev => ({ ...prev, [entry.id]: !prev[entry.id] }))
              }
              className="w-full justify-between"
            >
              <span className="inline-flex items-center gap-1.5">
                <Activity className="h-3.5 w-3.5 text-muted-foreground" />
                <span>{t('library.timelineQaBtn')}</span>
              </span>
              <ChevronDown
                className={cn(
                  'h-3.5 w-3.5 text-muted-foreground transition-transform',
                  !timelineExpanded && '-rotate-90',
                )}
              />
            </Button>
            {timelineExpanded && (
              <TrackTimelineView
                title={pickLocalized(entry.title, locale)}
                audioPath={entry.audio_local_path}
                duration={isSelected && playerDuration > 0 ? playerDuration : dur || 30}
                currentTime={isSelected ? currentTime : 0}
                isCurrent={isSelected}
                playing={isThisPlaying}
                loop={loop}
                onTogglePlay={() => onPlayExample(entry)}
                onSeek={sec => onPlayExample(entry, sec)}
                onToggleLoop={onToggleLoop}
                onSwapAB={
                  partner && partner.audio
                    ? () => onPlayExample(partner, isSelected ? -1 : 0)
                    : undefined
                }
                scoreAbc={entry.score_abc}
                stageMarkers={entry.stage_markers}
                qa={entry.qa}
                transferStats={entry.transfer_stats}
                locale={locale}
                t={t}
              />
            )}
          </div>
        )}

        {/* Primary Apply + Style Ref buttons */}
        <div className="mt-auto flex items-center gap-2 pt-0.5">
          <Button
            variant="default"
            size="sm"
            data-testid={`btn-use-template-${entry.id}`}
            onClick={() => {
              onSelectExample(entry);
              onClose?.();
            }}
            className="flex-1"
          >
            <Sparkles className="h-3.5 w-3.5" />
            <span>{t('library.useTemplate')}</span>
          </Button>
          {onUseAsStyleRef &&
            Boolean(entry.audio_local_path || entry.audio) &&
            entryCategory(entry) !== 'sfx-cinema-film' && (
              <Button
                variant="outline"
                size="sm"
                data-testid={`btn-library-style-ref-${entry.id}`}
                onClick={() => {
                  onUseAsStyleRef(entry);
                  onClose?.();
                }}
                title={t('reverse.useAsStyleRef')}
                className="shrink-0"
              >
                <AudioLines className="h-3.5 w-3.5" />
                <span>{t('reverse.useAsStyleRef')}</span>
              </Button>
            )}
        </div>
      </Card>
    );
  }

  const presetsSectionNode = filteredPresets.length > 0 && (
    <section className="space-y-2" data-testid="unified-presets-section">
      {(showEntriesSection || filteredCustoms.length > 0) && (
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-xs font-semibold text-muted-foreground">
            {t('templates.sectionPresets')} ({filteredPresets.length})
          </h3>
        </div>
      )}
      <div
        className={cn(
          'grid grid-cols-1 gap-2.5',
          variant === 'page' ? 'md:grid-cols-2 xl:grid-cols-3' : 'sm:grid-cols-2',
        )}
      >
        {filteredPresets.map(renderPresetCard)}
      </div>
    </section>
  );

  const entriesSectionNode = showEntriesSection && (
    <section className="space-y-2" data-testid="unified-showcases-section">
      {(filteredPresets.length > 0 || filteredCustoms.length > 0) && (
        <div className="flex items-center justify-between gap-2">
          <h3 className="text-xs font-semibold text-muted-foreground">
            {t('templates.sectionShowcases')} ({filteredEntries.length})
          </h3>
        </div>
      )}
      <div
        className={cn(
          'grid grid-cols-1 gap-3',
          activeSource === 'v72'
            ? 'md:grid-cols-2'
            : variant === 'page'
              ? 'md:grid-cols-2 xl:grid-cols-3'
              : 'sm:grid-cols-2',
        )}
        data-testid={activeSource === 'v72' ? 'library-v72-grid' : undefined}
      >
        {filteredEntries.map(e => renderShowcaseCard(e))}
      </div>
    </section>
  );

  return (
    <div
      data-testid={variant === 'page' ? 'library-view' : 'unified-template-browser'}
      className={cn(
        'flex min-h-0 flex-1 flex-col',
        variant === 'page' && 'mx-auto w-full max-w-[1440px] overflow-hidden',
      )}
    >
      {/* Header + Search */}
      <div
        className={cn(
          'flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-border',
          variant === 'page' ? 'px-5 py-3.5' : 'px-5 py-3',
        )}
      >
        <div className="flex min-w-0 flex-wrap items-center gap-2">
          {variant === 'page' ? (
            <h1 className="text-lg font-semibold tracking-tight text-foreground">
              {t('templates.unifiedTitle')}
            </h1>
          ) : (
            <div className="min-w-0">
              <h2 className="text-sm font-semibold text-foreground">{t('templates.unifiedTitle')}</h2>
              <p className="text-[11px] text-muted-foreground">{t('templates.unifiedSubtitle')}</p>
            </div>
          )}
          {variant === 'page' && (
            <>
              <span className="font-mono text-xs text-muted-foreground">
                {t('templates.auditionCountLabel', {
                  presets: allPresets.length,
                  showcases: allEntries.length,
                })}
              </span>
              <InfoPopover label={t('info.helpLabel')} align="left" testId="library-header-info">
                <div className="space-y-1.5">
                  <p>{t('library.subtitle')}</p>
                  <p className="flex items-center gap-1.5 font-mono text-[10px] text-muted-foreground">
                    {library.status === 'refreshing' ? (
                      <Loader2 className="h-3 w-3 animate-spin" />
                    ) : library.status === 'ready' ? (
                      <Globe className="h-3 w-3" />
                    ) : (
                      <Cloud className="h-3 w-3" />
                    )}
                    <span>
                      {library.status === 'refreshing'
                        ? t('library.sourceRefreshing')
                        : library.status === 'ready'
                          ? `${t('library.sourceOnline')} · ${library.origin.replace(/^https?:\/\//, '')}`
                          : t('library.sourceOffline')}
                    </span>
                  </p>
                </div>
              </InfoPopover>
            </>
          )}
        </div>

        <div className="flex items-center gap-2">
          <div className="relative">
            <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-muted-foreground" />
            <input
              ref={searchInputRef}
              type="search"
              data-testid="template-modal-search"
              aria-label={t('templates.searchPlaceholder')}
              value={query}
              onChange={e => setQuery(e.target.value)}
              placeholder={t('templates.searchPlaceholder')}
              className="h-8 w-64 max-w-[55vw] rounded-md border border-input bg-background pl-8 pr-2.5 text-xs text-foreground outline-none focus:ring-2 focus:ring-ring"
            />
          </div>
          {variant === 'page' && onRefreshLibrary && (
            <Button
              variant="outline"
              size="sm"
              data-testid="btn-refresh-library"
              onClick={onRefreshLibrary}
            >
              <RefreshCw
                className={cn('h-3.5 w-3.5', library.status === 'refreshing' && 'animate-spin')}
              />
              <span>{t('library.refresh')}</span>
            </Button>
          )}
          {variant === 'modal' && onClose && (
            <button
              type="button"
              data-testid="btn-close-template-modal"
              aria-label={t('notice.close')}
              onClick={onClose}
              className="rounded-md p-1.5 text-muted-foreground hover:bg-accent hover:text-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
            >
              <X className="h-4 w-4" />
            </button>
          )}
        </div>
      </div>

      {/* Source Tabs Row */}
      <div className="flex shrink-0 flex-wrap items-center gap-1.5 border-b border-border bg-muted/25 px-5 py-2">
        {sourceItems.map(item => {
          const active = !searching && activeSource === item.id;
          return (
            <button
              key={item.id}
              type="button"
              data-testid={item.testId}
              aria-pressed={active}
              onClick={() => {
                setQuery('');
                setSource(item.id);
                if (item.id === 'combos' || item.id === 'mine') {
                  setCategory('all');
                  setMood('all');
                }
              }}
              className={cn(
                'inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                active
                  ? 'border-selected-border bg-selected font-medium text-selected-foreground'
                  : 'border-border bg-card text-muted-foreground hover:bg-accent hover:text-foreground',
              )}
            >
              <span>{item.label}</span>
              {item.count !== undefined && (
                <span className="font-mono text-[10px]">{item.count}</span>
              )}
            </button>
          );
        })}
      </div>

      {/* Mood Color Filter Strip (8 semantic emotion colors) */}
      {showMoodBar && (
        <div
          data-testid="mood-color-filter"
          role="group"
          aria-label={t('templates.moodFilterLabel')}
          className="flex shrink-0 flex-wrap items-center gap-1.5 border-b border-border/80 bg-background/60 px-5 py-2"
        >
          <span className="mr-0.5 text-[11px] font-medium text-muted-foreground">
            {t('templates.moodFilterLabel')}
          </span>
          <button
            type="button"
            data-testid="mood-filter-all"
            aria-pressed={mood === 'all'}
            onClick={() => setMood('all')}
            className={cn(
              'rounded-full border px-2 py-0.5 text-[11px] transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
              mood === 'all'
                ? 'border-selected-border bg-selected font-medium text-selected-foreground'
                : 'border-border bg-card text-muted-foreground hover:bg-accent hover:text-foreground',
            )}
          >
            {t('templates.moodAll')}
          </button>
          {moodColors.map(m => {
            const active = mood === m.id;
            const count = moodCounts.get(m.id) || 0;
            return (
              <button
                key={m.id}
                type="button"
                data-testid={`mood-filter-${m.id}`}
                aria-pressed={active}
                onClick={() => setMood(active ? 'all' : m.id)}
                className={cn(
                  'inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-[11px] transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                  active
                    ? 'border-selected-border bg-selected font-medium text-selected-foreground'
                    : 'border-border bg-card text-muted-foreground hover:bg-accent hover:text-foreground',
                  count === 0 && !active && 'opacity-50',
                )}
              >
                <span
                  className="h-2 w-2 shrink-0 rounded-full ring-1 ring-black/15 dark:ring-white/25"
                  style={{ backgroundColor: m.accent }}
                  aria-hidden="true"
                />
                <span>{pickLocalized(m.name, locale)}</span>
                <span className="font-mono text-[10px]">{count}</span>
              </button>
            );
          })}
        </div>
      )}

      {/* Main Body: Left 8-Category Rail + Right Content Grid */}
      <div className="flex min-h-0 flex-1">
        {showCategorySidebar && categories.length > 0 && (
          <nav
            aria-label={t('templates.categoriesLabel')}
            data-testid="template-category-rail"
            className="hidden w-52 shrink-0 flex-col gap-0.5 overflow-y-auto border-r border-border bg-muted/15 p-2.5 sm:flex"
          >
            <button
              type="button"
              data-testid="template-cat-all"
              aria-pressed={category === 'all'}
              onClick={() => setCategory('all')}
              className={cn(
                'flex items-center justify-between rounded-md px-2.5 py-1.5 text-left text-xs transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                category === 'all'
                  ? 'bg-selected font-medium text-selected-foreground'
                  : 'text-muted-foreground hover:bg-accent hover:text-foreground',
              )}
            >
              <span className="truncate">{t('musician.categoryAll')}</span>
              <span className="font-mono text-[10px]">{catAllCount}</span>
            </button>
            {categories.map(c => {
              const active = category === c.id;
              return (
                <button
                  key={c.id}
                  type="button"
                  data-testid={`template-cat-${c.id}`}
                  aria-pressed={active}
                  onClick={() => {
                    if (activeSource === 'curated') setSource('all');
                    setCategory(active ? 'all' : c.id);
                  }}
                  className={cn(
                    'flex items-center justify-between rounded-md px-2.5 py-1.5 text-left text-xs transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring',
                    active
                      ? 'bg-selected font-medium text-selected-foreground'
                      : 'text-muted-foreground hover:bg-accent hover:text-foreground',
                    c.count === 0 && !active && 'opacity-50',
                  )}
                >
                  <span className="truncate">{c.label}</span>
                  <span className="font-mono text-[10px]">{c.count}</span>
                </button>
              );
            })}
          </nav>
        )}

        <div
          className="min-h-0 flex-1 space-y-5 overflow-y-auto p-4"
          data-testid="template-modal-grid"
        >
          {/* Narrow-screen category dropdown */}
          {showCategorySidebar && categories.length > 0 && (
            <div className="sm:hidden">
              <select
                aria-label={t('templates.categoriesLabel')}
                value={category}
                onChange={e => {
                  if (activeSource === 'curated') setSource('all');
                  setCategory(e.target.value);
                }}
                className="h-8 w-full rounded-md border border-input bg-background px-2.5 text-xs text-foreground outline-none focus:ring-2 focus:ring-ring"
              >
                <option value="all">
                  {t('musician.categoryAll')} ({catAllCount})
                </option>
                {categories.map(c => (
                  <option key={c.id} value={c.id}>
                    {c.label} ({c.count})
                  </option>
                ))}
              </select>
            </div>
          )}

          {isEmpty && (
            <p className="py-12 text-center text-xs text-muted-foreground">
              {t(!searching && activeSource === 'mine' ? 'quick.mineEmpty' : 'modules.none')}
            </p>
          )}

          {/* Custom presets */}
          {filteredCustoms.length > 0 && (
            <section className="space-y-2">
              <h3 className="text-xs font-semibold text-muted-foreground">{t('modules.mine')}</h3>
              <div
                className={cn(
                  'grid grid-cols-1 gap-2',
                  variant === 'page' ? 'md:grid-cols-2 xl:grid-cols-3' : 'sm:grid-cols-2',
                )}
              >
                {filteredCustoms.map(p => (
                  <div
                    key={p.id}
                    data-testid={`custom-preset-${p.id}`}
                    className="flex items-center justify-between gap-2 rounded-lg border border-border bg-background px-3 py-2"
                  >
                    {deleting === p.id ? (
                      <div
                        role="alertdialog"
                        className="flex flex-1 items-center justify-between gap-2 text-xs text-destructive"
                      >
                        <span className="truncate">{t('modules.deleteAsk', { name: p.name })}</span>
                        <span className="flex shrink-0 gap-1">
                          <Button
                            variant="destructive"
                            size="xs"
                            data-testid="btn-confirm-delete-preset"
                            onClick={() => {
                              setDeleting(null);
                              onDeleteCustom?.(p.id);
                            }}
                          >
                            {t('studio.delete')}
                          </Button>
                          <Button variant="outline" size="xs" autoFocus onClick={() => setDeleting(null)}>
                            {t('takes.keep')}
                          </Button>
                        </span>
                      </div>
                    ) : (
                      <>
                        <button
                          type="button"
                          data-testid={`simple-custom-${p.id}`}
                          onClick={() => {
                            onSelectCustom?.(p);
                            onClose?.();
                          }}
                          className="flex min-w-0 flex-1 items-center gap-2.5 rounded text-left cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                        >
                          <span className="flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-secondary text-secondary-foreground">
                            <DawIcon name={p.icon || 'sparkles'} className="h-3.5 w-3.5" />
                          </span>
                          <span className="min-w-0">
                            <span className="block truncate text-xs font-medium text-foreground">{p.name}</span>
                            {p.summary && (
                              <span className="block truncate text-[11px] text-muted-foreground">{p.summary}</span>
                            )}
                          </span>
                        </button>
                        {onDeleteCustom && (
                          <button
                            type="button"
                            data-testid={`btn-delete-preset-${p.id}`}
                            aria-label={`${t('studio.delete')} ${p.name}`}
                            onClick={() => setDeleting(p.id)}
                            className="rounded p-1.5 text-muted-foreground hover:text-destructive cursor-pointer"
                          >
                            <Trash2 className="h-3.5 w-3.5" />
                          </button>
                        )}
                      </>
                    )}
                  </div>
                ))}
              </div>
            </section>
          )}

          {/* 8-Genre A/B Compare View */}
          {isCompareView && (
            <div className="space-y-5">
              {showcasePairs.map(pair => (
                <Card
                  key={pair.genre_key}
                  className="relative overflow-hidden bg-muted/30 p-3.5"
                >
                  <div
                    className="absolute inset-y-0 left-0 w-1"
                    style={{ backgroundColor: pair.accent }}
                  />
                  <div className="mb-3 flex items-baseline gap-2 pl-2">
                    <span className="rounded-md bg-secondary px-1.5 py-0.5 font-mono text-[11px] font-semibold text-secondary-foreground">
                      #{String(pair.genre_index).padStart(2, '0')}
                    </span>
                    <h2 className="text-sm font-semibold tracking-tight text-foreground">
                      {pair.genre_label}
                    </h2>
                    <span className="text-xs text-muted-foreground">{pair.genre_sub}</span>
                  </div>
                  <div className="grid grid-cols-1 gap-3.5 lg:grid-cols-2">
                    {pair.generic && renderShowcaseCard(pair.generic, pair.ambient)}
                    {pair.ambient && renderShowcaseCard(pair.ambient, pair.generic)}
                  </div>
                </Card>
              ))}

              {extraCompareEntries.length > 0 && (
                <section className="space-y-2.5 pt-1">
                  <h2 className="text-sm font-semibold tracking-tight text-foreground">
                    {t('library.moreTemplatesHeading')}
                  </h2>
                  <div
                    className={cn(
                      'grid grid-cols-1 gap-3.5',
                      variant === 'page' ? 'md:grid-cols-2 xl:grid-cols-3' : 'sm:grid-cols-2',
                    )}
                  >
                    {extraCompareEntries.map(e => renderShowcaseCard(e))}
                  </div>
                </section>
              )}
            </div>
          )}

          {/* Unified Presets + Showcases sections (order adapts cleanly to page vs creation modal) */}
          {!isCompareView &&
            (mode === 'library' ? (
              <>
                {entriesSectionNode}
                {presetsSectionNode}
              </>
            ) : (
              <>
                {presetsSectionNode}
                {entriesSectionNode}
              </>
            ))}

          {/* Starter Combos */}
          {filteredCombos.length > 0 && (
            <section className="space-y-2">
              <h3 className="text-xs font-semibold text-muted-foreground">{t('modules.combos')}</h3>
              <div
                className={cn(
                  'grid grid-cols-1 gap-2',
                  variant === 'page' ? 'md:grid-cols-2 xl:grid-cols-3' : 'sm:grid-cols-2',
                )}
              >
                {filteredCombos.map(c => (
                  <button
                    key={c.id}
                    type="button"
                    data-testid={`btn-combo-${c.id}`}
                    onClick={() => {
                      onSelectCombo?.(c);
                      onClose?.();
                    }}
                    className="flex items-start gap-2.5 rounded-lg border border-border bg-background p-3 text-left transition-colors hover:border-foreground/30 hover:bg-accent/50 cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                  >
                    <span className="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-md bg-secondary text-secondary-foreground">
                      <DawIcon name={c.icon || 'sparkles'} className="h-3.5 w-3.5" />
                    </span>
                    <span className="min-w-0">
                      <span className="block truncate text-xs font-semibold text-foreground">
                        {pickLocalized(c.name, locale)}
                      </span>
                      <span className="mt-0.5 block line-clamp-2 text-[11px] text-muted-foreground">
                        {pickLocalized(c.summary, locale)}
                      </span>
                    </span>
                  </button>
                ))}
              </div>
            </section>
          )}
        </div>
      </div>
    </div>
  );
}
