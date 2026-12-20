import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  Check,
  CheckCircle2,
  ChevronLeft,
  ChevronRight,
  Copy,
  Link2,
  Loader2,
  Music2,
  Pause,
  Play,
  Plus,
  RotateCcw,
  Search,
  Send,
  Sliders,
  Sparkles,
  Trash2,
  Wand2,
  X,
} from 'lucide-react';
import { pickLocalized } from './i18n';
import { DawIcon } from './icons';
import type {
  AppState,
  ComposerDraft,
  Locale,
  MusicianCompiledResult,
  MusicianEnsembleKit,
  MusicianPaletteOption,
  MusicianPreset,
  MusicianSection,
  MusicianVariationMacro,
  PlayableItem,
} from './types';

interface MusicianModeViewProps {
  state: AppState;
  locale: Locale;
  t: (key: string, vars?: Record<string, string | number>) => string;
  currentPlayable: PlayableItem | null;
  playing: boolean;
  onPlayItem: (item: PlayableItem, queue?: PlayableItem[]) => void;
  onGenerateRecipe: (payload: Record<string, unknown>, title: string) => Promise<void>;
  onSendToStudio: (draft: ComposerDraft, title: string) => void;
  onCopyNotice: (msg: string) => void;
}

const KEY_OPTIONS = [
  'C major', 'G major', 'D major', 'A major', 'E major', 'F major', 'B♭ major', 'E♭ major',
  'A minor', 'E minor', 'D minor', 'C minor', 'G minor', 'F# minor', 'B minor', 'C# minor',
];

const TEMPO_CHIPS = [
  { bpm: 64, zh: '64 禅意', en: '64 Zen' },
  { bpm: 78, zh: '78 Lofi', en: '78 Lo-fi' },
  { bpm: 96, zh: '96 爵士', en: '96 Groove' },
  { bpm: 118, zh: '118 流行', en: '118 Pop' },
  { bpm: 132, zh: '132 像素', en: '132 Retro' },
  { bpm: 154, zh: '154 Boss', en: '154 Boss' },
];

const DURATION_CHIPS = [
  { sec: 30, zh: '30s 单窗无接缝', en: '30s (1-Win)' },
  { sec: 45, zh: '45s 标准', en: '45s' },
  { sec: 60, zh: '60s 双窗', en: '60s' },
  { sec: 90, zh: '90s 完整', en: '90s' },
];

const TIMELINE_COLORS = ['#38bdf8', '#22c55e', '#a855f7', '#f59e0b', '#f43f5e', '#14b8a6'];

type RoleKey = 'lead' | 'harmony' | 'bass' | 'rhythm' | 'texture';

function clonePreset(p: MusicianPreset): MusicianPreset {
  return JSON.parse(JSON.stringify(p)) as MusicianPreset;
}

export function MusicianModeView({
  state,
  locale,
  t,
  currentPlayable,
  playing,
  onPlayItem,
  onGenerateRecipe,
  onSendToStudio,
  onCopyNotice,
}: MusicianModeViewProps) {
  const catalog = state.musician;
  const presets = catalog?.presets || [];
  const categories = catalog?.categories || [];
  const ensembles = catalog?.ensembles || [];
  const macros = catalog?.macros || [];
  const palettes = catalog?.palettes;

  const [step, setStep] = useState<number>(1);
  const [activeCategory, setActiveCategory] = useState<string>('all');
  const [search, setSearch] = useState<string>('');
  const [recipe, setRecipe] = useState<MusicianPreset | null>(() => (presets[0] ? clonePreset(presets[0]) : null));
  const [promptLang, setPromptLang] = useState<'en' | 'zh-CN'>('en');
  const [format, setFormat] = useState<'mp3' | 'flac' | 'wav'>('mp3');
  const [sampler, setSampler] = useState<string>('midpoint');
  const [ditSteps, setDitSteps] = useState<number>(16);
  const [takeCount, setTakeCount] = useState<1 | 2 | 4>(2);
  const [takeStrategy, setTakeStrategy] = useState<'twin-seeds' | 'safe-vs-creative'>('safe-vs-creative');
  const [nativeFilter, setNativeFilter] = useState<boolean>(false);
  const [customInputs, setCustomInputs] = useState<Record<string, string>>({});
  const [compiled, setCompiled] = useState<MusicianCompiledResult | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!recipe && presets[0]) {
      setRecipe(clonePreset(presets[0]));
    }
  }, [presets, recipe]);

  useEffect(() => {
    if (!recipe) return;
    let alive = true;
    const timer = setTimeout(() => {
      window.aceStudio
        .call<MusicianCompiledResult>('musician.compile', {
          recipe,
          prompt_lang: promptLang,
        })
        .then(res => {
          if (alive) setCompiled(res);
        })
        .catch(() => {});
    }, 80);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [recipe, promptLang]);

  const ensembleById = useMemo(() => {
    const map = new Map<string, MusicianEnsembleKit>();
    for (const e of ensembles) map.set(e.id, e);
    return map;
  }, [ensembles]);

  const filteredPresets = useMemo(() => {
    const q = search.trim().toLowerCase();
    return presets.filter(p => {
      if (activeCategory !== 'all' && p.category !== activeCategory) return false;
      if (!q) return true;
      const hay = `${p.id} ${p.name['zh-CN']} ${p.name.en} ${p.summary['zh-CN']} ${p.summary.en} ${p.style['zh-CN']} ${p.style.en} ${p.keyscale} ${p.bpm} ${p.mode_flavor || ''}`.toLowerCase();
      return hay.includes(q);
    });
  }, [presets, activeCategory, search]);

  const sampleQueue = useMemo<PlayableItem[]>(() => {
    return presets
      .filter(p => Boolean(p.sample_audio_path))
      .map(p => ({
        id: `musician:${p.id}`,
        title: pickLocalized(p.name, locale),
        subtitle: `${p.bpm} BPM · ${p.keyscale}${p.qa_score ? ` · QA ${p.qa_score}` : ''}`,
        audioPath: p.sample_audio_path!,
        accent: p.accent,
      }));
  }, [presets, locale]);

  if (!catalog || !recipe) {
    return (
      <div className="flex flex-1 items-center justify-center text-sm text-slate-500">
        <Loader2 className="mr-2 h-4 w-4 animate-spin text-sky-500" />
        <span>Loading Game-Audio DAW…</span>
      </div>
    );
  }

  const activeEnsemble =
    (recipe.ensemble_id && ensembleById.get(recipe.ensemble_id)) || ensembles[0] || null;
  const activeAccent = activeEnsemble?.accent || recipe.accent || '#38bdf8';
  const beatDurationSec = Math.max(0.3, Math.min(1.5, 60 / Math.max(40, recipe.bpm || 100)));
  const warnings = compiled?.warnings || [];

  const steps = [
    { id: 1, label: t('musician.step1') },
    { id: 2, label: t('musician.step2') },
    { id: 3, label: t('musician.step3') },
    { id: 4, label: t('musician.step4') },
    { id: 5, label: t('musician.step5') },
  ];

  const activePromptEn = compiled?.prompt_en || recipe.compiled?.prompt_en || '';
  const activePromptZh = compiled?.prompt_zh || recipe.compiled?.prompt_zh || '';
  const activePrompt = promptLang === 'zh-CN' ? activePromptZh : activePromptEn;
  const activeLyrics = compiled?.compiled_lyrics ?? recipe.compiled?.compiled_lyrics ?? '';

  function selectPreset(p: MusicianPreset, goNext = false) {
    setRecipe(clonePreset(p));
    if (goNext) setStep(2);
  }

  function applyEnsembleKit(kit: MusicianEnsembleKit) {
    setRecipe(prev => {
      if (!prev) return prev;
      return {
        ...prev,
        ensemble_id: kit.id,
        accent: kit.accent,
        instruments: {
          lead: [...kit.kit_instruments.lead],
          harmony: [...kit.kit_instruments.harmony],
          bass: [...kit.kit_instruments.bass],
          rhythm: [...kit.kit_instruments.rhythm],
          texture: [...kit.kit_instruments.texture],
        },
        mixing_post: [...kit.recommended_mixing],
      };
    });
  }

  function isNativeToEnsemble(opt: MusicianPaletteOption, ensId?: string): boolean {
    if (!ensId || !opt.ensembles || opt.ensembles.length === 0) return false;
    return opt.ensembles.includes(ensId);
  }

  function toggleRoleTag(role: RoleKey, tag: string) {
    setRecipe(prev => {
      if (!prev) return prev;
      const cur = prev.instruments[role];
      const next = cur.includes(tag) ? cur.filter(x => x !== tag) : [...cur, tag];
      return { ...prev, instruments: { ...prev.instruments, [role]: next } };
    });
  }

  function addCustomRoleTag(role: RoleKey) {
    const val = (customInputs[role] || '').trim();
    if (!val) return;
    setRecipe(prev => {
      if (!prev) return prev;
      if (prev.instruments[role].includes(val)) return prev;
      return { ...prev, instruments: { ...prev.instruments, [role]: [...prev.instruments[role], val] } };
    });
    setCustomInputs(prev => ({ ...prev, [role]: '' }));
  }

  function toggleMixingTag(tag: string) {
    setRecipe(prev => {
      if (!prev) return prev;
      const cur = prev.mixing_post;
      const next = cur.includes(tag) ? cur.filter(x => x !== tag) : [...cur, tag];
      return { ...prev, mixing_post: next };
    });
  }

  function addCustomMixingTag() {
    const val = (customInputs.mixing || '').trim();
    if (!val) return;
    setRecipe(prev => {
      if (!prev) return prev;
      if (prev.mixing_post.includes(val)) return prev;
      return { ...prev, mixing_post: [...prev.mixing_post, val] };
    });
    setCustomInputs(prev => ({ ...prev, mixing: '' }));
  }

  function updateSection(idx: number, patch: Partial<MusicianSection>) {
    setRecipe(prev => {
      if (!prev) return prev;
      const next = prev.sections.map((s, i) => (i === idx ? { ...s, ...patch } : s));
      return { ...prev, sections: next };
    });
  }

  function addSection() {
    setRecipe(prev => {
      if (!prev) return prev;
      return {
        ...prev,
        sections: [...prev.sections, { tag: 'Bridge', cue: 'dynamic shift, expressive solo', lyrics: '' }],
      };
    });
  }

  function removeSection(idx: number) {
    setRecipe(prev => {
      if (!prev || prev.sections.length <= 1) return prev;
      return { ...prev, sections: prev.sections.filter((_, i) => i !== idx) };
    });
  }

  function applyMacro(macro: MusicianVariationMacro) {
    setRecipe(prev => {
      if (!prev) return prev;
      const nextBpm = Math.max(55, Math.min(185, (prev.bpm || 100) + (macro.bpm_delta || 0)));
      const tonic = (prev.keyscale || 'C major').split(' ')[0];
      let nextKey = prev.keyscale;
      if (macro.force_minor) nextKey = `${tonic} minor`;
      else if (macro.force_major) nextKey = `${tonic} major`;
      const nextMix = [...prev.mixing_post];
      for (const mx of macro.add_mixing || []) {
        if (!nextMix.includes(mx)) nextMix.push(mx);
      }
      return {
        ...prev,
        bpm: nextBpm,
        keyscale: nextKey,
        mode_flavor: macro.mode_flavor || prev.mode_flavor,
        emotion: macro.emotion ? { ...macro.emotion } : prev.emotion,
        dynamic_arc: macro.dynamic_arc ? { ...macro.dynamic_arc } : prev.dynamic_arc,
        atmosphere: macro.atmosphere ? { ...macro.atmosphere } : prev.atmosphere,
        mixing_post: nextMix,
      };
    });
  }

  function handleSend() {
    const title = pickLocalized(recipe!.name, locale);
    onSendToStudio(
      {
        title,
        prompt: activePrompt,
        lyrics: activeLyrics,
        instrumental: recipe!.instrumental,
        language: recipe!.instrumental ? '' : (recipe!.language || (promptLang === 'zh-CN' ? 'zh' : 'en')),
        duration: recipe!.duration,
        bpm: String(recipe!.bpm || ''),
        keyscale: recipe!.keyscale || '',
        timesignature: recipe!.timesignature || 4,
        format,
        seed: recipe!.seed ? String(recipe!.seed) : '',
        abc: recipe!.abc,
        take_count: takeCount,
        take_strategy: takeStrategy,
        genre_key: recipe!.category,
        template_id: recipe!.id,
      },
      title
    );
  }

  async function handleDirectGenerate() {
    if (!recipe || submitting) return;
    setSubmitting(true);
    try {
      const title = pickLocalized(recipe.name, locale);
      const musicTemp = recipe.music_temperature ?? 1.0;
      const loopPen = recipe.loop_penalty ?? 1.2;
      const payload: Record<string, unknown> = {
        title,
        prompt: activePrompt,
        lyrics: activeLyrics,
        duration: recipe.duration,
        bpm: recipe.bpm || null,
        keyscale: recipe.keyscale || null,
        timesignature: recipe.timesignature || 4,
        language: recipe.instrumental ? null : recipe.language || (promptLang === 'zh-CN' ? 'zh' : 'en'),
        format,
        seed: recipe.seed || null,
        abc: recipe.abc,
        sampler,
        steps: ditSteps,
        sampling: {
          music: { temperature: musicTemp, penalty: loopPen, window: 50 },
          plan: { temperature: Math.max(0.5, Math.min(1.4, musicTemp)) },
        },
        cfg_scale: recipe.cfg_scale && recipe.cfg_scale > 1.0 ? recipe.cfg_scale : null,
        score: recipe.score?.trim() || null,
        score_semitones: recipe.score_semitones || null,
        score_octaves: recipe.score_octaves || null,
        user_direction: recipe.user_direction?.trim() || '',
        take_count: takeCount,
        take_strategy: takeStrategy,
        genre_key: recipe.category,
        template_id: recipe.id,
      };
      if (recipe.lock_plan_caption) {
        payload.plan_caption = activePrompt;
        payload.plan_caption_prompt = true;
      }
      await onGenerateRecipe(payload, title);
    } finally {
      setSubmitting(false);
    }
  }

  const roleDefs: Array<{ key: RoleKey; fallbackLabel: string; color: string }> = [
    { key: 'lead', fallbackLabel: t('musician.roleLead'), color: '#38bdf8' },
    { key: 'harmony', fallbackLabel: t('musician.roleHarmony'), color: '#a855f7' },
    { key: 'bass', fallbackLabel: t('musician.roleBass'), color: '#22c55e' },
    { key: 'rhythm', fallbackLabel: t('musician.roleRhythm'), color: '#f59e0b' },
    { key: 'texture', fallbackLabel: t('musician.roleTexture'), color: '#f43f5e' },
  ];

  const activeModeLabel =
    palettes?.mode_flavors?.find(m => m.id === recipe.mode_flavor)?.id.toUpperCase() || 'IONIAN';

  return (
    <div
      className="daw-grid-bg flex min-h-0 flex-1 flex-col overflow-hidden"
      data-testid="musician-view"
      style={{
        backgroundImage: `radial-gradient(ellipse 68% 36% at 24% 0%, ${activeAccent}1a, transparent 70%)`,
      }}
    >
      {/* Top Game-Audio DAW Hardware Console Header */}
      <div className="shrink-0 border-b border-slate-200/80 bg-white/90 px-5 py-3 backdrop-blur dark:border-slate-800 dark:bg-slate-950/90">
        <div className="flex flex-wrap items-center justify-between gap-3">
          {/* Left: Active Preset & Linked Ensemble Identity */}
          <div className="flex items-center gap-3 min-w-0">
            <div
              className="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl text-white shadow-md ring-1 ring-white/20"
              style={{
                background: `linear-gradient(135deg, ${activeAccent}, #1e293b)`,
                boxShadow: `0 0 18px ${activeAccent}44`,
              }}
            >
              <DawIcon name={recipe.icon || activeEnsemble?.icon || 'music'} className="h-5 w-5" />
            </div>
            <div className="min-w-0">
              <div className="flex flex-wrap items-center gap-2">
                <h1 className="text-sm font-extrabold tracking-tight">{t('musician.title')}</h1>
                {activeEnsemble && (
                  <span
                    className="inline-flex items-center gap-1 rounded-md border px-2 py-0.5 font-mono text-[10.5px] font-bold"
                    style={{
                      borderColor: `${activeAccent}55`,
                      backgroundColor: `${activeAccent}18`,
                      color: activeAccent,
                    }}
                  >
                    <Link2 className="h-3 w-3" />
                    <span>{pickLocalized(activeEnsemble.name, locale)}</span>
                  </span>
                )}
              </div>
              <p className="mt-0.5 truncate text-[11.5px] text-slate-500 dark:text-slate-400">
                {t('musician.subtitle')}
              </p>
            </div>
          </div>

          {/* Center-Right: Hardware LCD Telemetry Strip (Pulsing at exact BPM!) */}
          <div className="daw-lcd flex items-center gap-3 rounded-xl px-3.5 py-1.5 font-mono text-[11px] text-slate-200">
            <div className="flex items-center gap-1.5">
              <span
                className="daw-beat-led h-2.5 w-2.5 rounded-full"
                style={{
                  backgroundColor: activeAccent,
                  boxShadow: `0 0 8px ${activeAccent}`,
                  animationDuration: `${beatDurationSec}s`,
                }}
              />
              <span className="font-bold text-white">{recipe.bpm}</span>
              <span className="text-[9.5px] text-slate-400">BPM</span>
            </div>
            <span className="h-3.5 w-px bg-slate-700" />
            <div>
              <span className="font-bold text-sky-300">{recipe.keyscale}</span>
              <span className="ml-1.5 rounded bg-slate-800 px-1 py-0.5 text-[9.5px] text-amber-300">
                {activeModeLabel}
              </span>
            </div>
            <span className="h-3.5 w-px bg-slate-700" />
            <span className="font-semibold text-emerald-300">
              {recipe.timesignature === 6 ? '6/8' : `${recipe.timesignature}/4`}
            </span>
            <span className="h-3.5 w-px bg-slate-700" />
            <span className="text-slate-300">{recipe.duration}s</span>
          </div>
        </div>

        {/* DAW Signal-Flow 5-Step Console Stepper */}
        <div className="mt-2.5 flex flex-wrap items-center gap-1.5">
          {steps.map((s, idx) => {
            const active = step === s.id;
            const passed = s.id < step;
            return (
              <React.Fragment key={s.id}>
                <button
                  type="button"
                  data-testid={`musician-step-${s.id}`}
                  onClick={() => setStep(s.id)}
                  className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1 text-xs font-bold tracking-tight transition ${
                    active
                      ? 'border-transparent text-white shadow-sm'
                      : passed
                        ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-700 hover:bg-emerald-500/20 dark:text-emerald-300'
                        : 'border-slate-200 bg-slate-100/80 text-slate-600 hover:bg-slate-200 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-300 dark:hover:border-slate-700'
                  }`}
                  style={
                    active
                      ? {
                          background: `linear-gradient(135deg, ${activeAccent}, #2563eb)`,
                          boxShadow: `0 0 14px ${activeAccent}44`,
                        }
                      : undefined
                  }
                >
                  <span>{s.label}</span>
                </button>
                {idx < steps.length - 1 && (
                  <span className="text-[10px] font-mono text-slate-400 dark:text-slate-600">→</span>
                )}
              </React.Fragment>
            );
          })}
        </div>
      </div>

      {/* Main Split Workspace */}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        {/* Left Scrollable DAW Stage */}
        <div className="min-h-0 flex-1 overflow-y-auto p-5">
          {/* STEP 1: Icon-Tagged Category Rack + 36 Presets Soundbank */}
          {step === 1 && (
            <div key="step-1" className="daw-stage-enter space-y-4">
              {/* 6-Category Styled Icon Selector Strip */}
              <div className="flex flex-wrap items-center gap-2">
                <button
                  type="button"
                  data-testid="musician-cat-all"
                  onClick={() => setActiveCategory('all')}
                  className={`daw-card-hover flex items-center gap-2 rounded-xl border px-3 py-1.5 text-left transition ${
                    activeCategory === 'all'
                      ? 'border-sky-500 bg-sky-500/15 text-sky-900 shadow-xs dark:text-white'
                      : 'border-slate-200 bg-white/90 text-slate-700 hover:border-slate-300 dark:border-slate-800 dark:bg-slate-900/70 dark:text-slate-300'
                  }`}
                >
                  <span className="flex h-6 w-6 shrink-0 items-center justify-center rounded-lg bg-sky-500/20 text-sky-500">
                    <Sparkles className="h-3.5 w-3.5" />
                  </span>
                  <div>
                    <div className="whitespace-nowrap text-[11.5px] font-bold">{t('musician.catAll')}</div>
                    <div className="font-mono text-[9px] text-slate-400">ALL BANK</div>
                  </div>
                </button>

                {categories.map(cat => {
                  const active = activeCategory === cat.key;
                  return (
                    <button
                      key={cat.key}
                      type="button"
                      data-testid={`musician-cat-${cat.key}`}
                      onClick={() => setActiveCategory(cat.key)}
                      className={`daw-card-hover flex items-center gap-2 rounded-xl border px-3 py-1.5 text-left transition ${
                        active
                          ? 'text-slate-900 shadow-xs dark:text-white'
                          : 'border-slate-200 bg-white/90 text-slate-700 hover:border-slate-300 dark:border-slate-800 dark:bg-slate-900/70 dark:text-slate-300'
                      }`}
                      style={
                        active
                          ? {
                              borderColor: cat.accent,
                              backgroundColor: `${cat.accent}1f`,
                              boxShadow: `0 0 14px ${cat.accent}2a`,
                            }
                          : undefined
                      }
                    >
                      <span
                        className="flex h-6 w-6 shrink-0 items-center justify-center rounded-lg"
                        style={{ backgroundColor: `${cat.accent}24`, color: cat.accent }}
                      >
                        <DawIcon name={cat.icon} className="h-3.5 w-3.5" />
                      </span>
                      <div>
                        <div className="whitespace-nowrap text-[11.5px] font-bold">{pickLocalized(cat.name, locale)}</div>
                        <div className="font-mono text-[9px] text-slate-400">{cat.daw_badge || '6 PRESETS'}</div>
                      </div>
                    </button>
                  );
                })}
              </div>

              {/* Search Bar + Counter */}
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="relative flex-1 max-w-md">
                  <Search className="pointer-events-none absolute left-3 top-2.5 h-3.5 w-3.5 text-slate-400" />
                  <input
                    type="text"
                    data-testid="musician-search"
                    value={search}
                    onChange={e => setSearch(e.target.value)}
                    placeholder={t('musician.searchPlaceholder')}
                    className="w-full rounded-xl border border-slate-200 bg-white/95 py-2 pl-9 pr-3 text-xs outline-none focus:border-sky-500 dark:border-slate-800 dark:bg-slate-900/90"
                  />
                </div>
                <span className="font-mono text-[11px] text-slate-500 dark:text-slate-400">
                  BANK: {filteredPresets.length} / {presets.length} PATCHES
                </span>
              </div>

              {/* 36 Styled Preset Patch Cards */}
              <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3" data-testid="musician-preset-grid">
                {filteredPresets.map(p => {
                  const isSelected = recipe.id === p.id;
                  const isPlayingThis = currentPlayable?.id === `musician:${p.id}` && playing;
                  const ens = p.ensemble_id ? ensembleById.get(p.ensemble_id) : null;
                  return (
                    <div
                      key={p.id}
                      data-testid={`musician-preset-${p.id}`}
                      className={`daw-rack-panel daw-card-hover flex flex-col justify-between rounded-xl border p-3.5 ${
                        isSelected
                          ? 'bg-white dark:bg-slate-900/95'
                          : 'border-slate-200 bg-white/90 hover:border-slate-300 dark:border-slate-800/90 dark:bg-slate-900/70 dark:hover:border-slate-700'
                      }`}
                      style={
                        isSelected
                          ? {
                              borderColor: p.accent,
                              boxShadow: `0 0 0 1px ${p.accent}66, 0 8px 24px ${p.accent}22`,
                            }
                          : undefined
                      }
                    >
                      <div>
                        {/* Card Top Accent Strip + Medallion Icon */}
                        <div className="flex items-start gap-2.5">
                          <div
                            className="flex h-9 w-9 shrink-0 items-center justify-center rounded-xl text-white shadow-xs"
                            style={{
                              background: `linear-gradient(135deg, ${p.accent}, #1e293b)`,
                              boxShadow: `0 0 12px ${p.accent}33`,
                            }}
                          >
                            <DawIcon name={p.icon} className="h-4 w-4" />
                          </div>
                          <div className="min-w-0 flex-1">
                            <div className="flex items-start justify-between gap-1.5">
                              <div className="truncate text-xs font-extrabold">{pickLocalized(p.name, locale)}</div>
                              {p.qa_score != null && (
                                <span className="shrink-0 rounded-md bg-emerald-500/15 px-1.5 py-0.5 font-mono text-[10px] font-bold text-emerald-700 dark:text-emerald-300">
                                  QA {p.qa_score}
                                </span>
                              )}
                            </div>
                            <div className="truncate text-[10.5px] text-slate-500 dark:text-slate-400">
                              {locale === 'zh-CN' ? p.name.en : p.name['zh-CN']}
                            </div>
                          </div>
                        </div>

                        <p className="mt-2 line-clamp-2 text-[11.5px] leading-relaxed text-slate-600 dark:text-slate-300">
                          {pickLocalized(p.summary, locale)}
                        </p>

                        {/* Linked Ensemble + Mode + Hardware Specs */}
                        <div className="mt-2.5 flex flex-wrap gap-1 font-mono text-[10px] font-semibold">
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-700 dark:bg-slate-800 dark:text-sky-300">
                            {p.bpm} BPM
                          </span>
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-700 dark:bg-slate-800 dark:text-violet-300">
                            {p.keyscale}
                          </span>
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                            {p.timesignature === 6 ? '6/8' : `${p.timesignature}/4`}
                          </span>
                          {ens && (
                            <span
                              className="inline-flex items-center gap-1 rounded px-1.5 py-0.5"
                              style={{ backgroundColor: `${ens.accent}18`, color: ens.accent }}
                            >
                              <Link2 className="h-2.5 w-2.5" />
                              <span>{ens.id.split('-')[0].toUpperCase()}</span>
                            </span>
                          )}
                          {!p.instrumental && (
                            <span className="rounded bg-rose-500/15 px-1.5 py-0.5 text-rose-600 dark:text-rose-300">
                              VOCAL ({p.language.toUpperCase()})
                            </span>
                          )}
                        </div>
                      </div>

                      <div className="mt-3 flex items-center gap-2 border-t border-slate-100 pt-2.5 dark:border-slate-800/80">
                        {p.sample_audio_path && (
                          <button
                            type="button"
                            onClick={() =>
                              onPlayItem(
                                {
                                  id: `musician:${p.id}`,
                                  title: pickLocalized(p.name, locale),
                                  subtitle: `${p.bpm} BPM · ${p.keyscale}`,
                                  audioPath: p.sample_audio_path!,
                                  accent: p.accent,
                                },
                                sampleQueue
                              )
                            }
                            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-[11px] font-semibold text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
                          >
                            {isPlayingThis ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
                            <span>{t('musician.audition')}</span>
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => selectPreset(p, true)}
                          className={`ml-auto inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-[11px] font-bold transition ${
                            isSelected
                              ? 'text-white'
                              : 'bg-slate-900 text-white hover:bg-slate-800 dark:bg-sky-500/20 dark:text-sky-200 dark:hover:bg-sky-500/30'
                          }`}
                          style={isSelected ? { backgroundColor: p.accent } : undefined}
                        >
                          {isSelected ? <Check className="h-3 w-3" /> : <Sliders className="h-3 w-3" />}
                          <span>{isSelected ? t('musician.selected') : t('musician.selectEdit')}</span>
                        </button>
                      </div>
                    </div>
                  );
                })}
              </div>
            </div>
          )}

          {/* STEP 2: 8 Linked Ensemble Kits + 5-Channel DAW Mixer Rack */}
          {step === 2 && palettes && (
            <div key="step-2" className="daw-stage-enter space-y-4">
              {/* Linked Ensemble Selector (Orchestra <-> Strings/Brass, 8-bit <-> NES 2A03 Channels!) */}
              <section className="daw-rack-panel rounded-xl border border-slate-200 bg-white/95 p-4 dark:border-slate-800 dark:bg-slate-900/80">
                <div className="mb-3 flex flex-wrap items-center justify-between gap-2">
                  <div className="flex items-center gap-2">
                    <Link2 className="h-4 w-4" style={{ color: activeAccent }} />
                    <h3 className="text-xs font-extrabold tracking-tight">{t('musician.ensembleTitle')}</h3>
                  </div>
                  <div className="flex items-center gap-2">
                    <button
                      type="button"
                      onClick={() => setNativeFilter(f => !f)}
                      className={`rounded-lg border px-2.5 py-1 text-[11px] font-semibold transition ${
                        nativeFilter
                          ? 'border-sky-500 bg-sky-500/15 text-sky-700 dark:text-sky-200'
                          : 'border-slate-200 text-slate-600 dark:border-slate-700 dark:text-slate-300'
                      }`}
                    >
                      {nativeFilter ? t('musician.showNativeOnly') : t('musician.showAllInstruments')}
                    </button>
                    {activeEnsemble && (
                      <button
                        type="button"
                        data-testid="musician-apply-kit"
                        onClick={() => applyEnsembleKit(activeEnsemble)}
                        className="inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-[11px] font-bold text-white shadow-xs transition hover:brightness-110"
                        style={{ backgroundColor: activeEnsemble.accent }}
                      >
                        <Wand2 className="h-3 w-3" />
                        <span>{t('musician.applyEnsembleKit')}</span>
                      </button>
                    )}
                  </div>
                </div>

                <div className="grid grid-cols-1 gap-2 sm:grid-cols-2 xl:grid-cols-4">
                  {ensembles.map(ens => {
                    const selected = activeEnsemble?.id === ens.id;
                    return (
                      <button
                        key={ens.id}
                        type="button"
                        data-testid={`musician-ensemble-${ens.id}`}
                        onClick={() => setRecipe({ ...recipe, ensemble_id: ens.id, accent: ens.accent })}
                        className={`daw-card-hover flex items-start gap-2.5 rounded-xl border p-2.5 text-left transition ${
                          selected
                            ? 'bg-slate-50 dark:bg-slate-950/90'
                            : 'border-slate-200 bg-white hover:border-slate-300 dark:border-slate-800 dark:bg-slate-950/40 dark:hover:border-slate-700'
                        }`}
                        style={
                          selected
                            ? {
                                borderColor: ens.accent,
                                boxShadow: `0 0 0 1px ${ens.accent}55, 0 4px 16px ${ens.accent}22`,
                              }
                            : undefined
                        }
                      >
                        <span
                          className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-white"
                          style={{ backgroundColor: ens.accent }}
                        >
                          <DawIcon name={ens.icon} className="h-4 w-4" />
                        </span>
                        <div className="min-w-0">
                          <div className="truncate text-[11.5px] font-bold">{pickLocalized(ens.name, locale)}</div>
                          <div className="mt-0.5 line-clamp-2 text-[10px] leading-snug text-slate-500 dark:text-slate-400">
                            {pickLocalized(ens.desc, locale)}
                          </div>
                        </div>
                      </button>
                    );
                  })}
                </div>
              </section>

              {/* 5-Channel DAW Mixer Rack (Dynamically labeled per active Ensemble!) */}
              <div className="space-y-3">
                {roleDefs.map(({ key, fallbackLabel, color }, chIdx) => {
                  const activeList = recipe.instruments[key];
                  const channelTitle = activeEnsemble
                    ? pickLocalized(activeEnsemble.channel_labels[key], locale)
                    : fallbackLabel;
                  const allOptions = palettes.instruments[key] || [];
                  const sortedOptions = [...allOptions].sort((a, b) => {
                    const an = isNativeToEnsemble(a, activeEnsemble?.id) ? 0 : 1;
                    const bn = isNativeToEnsemble(b, activeEnsemble?.id) ? 0 : 1;
                    return an - bn;
                  });
                  const visibleOptions = nativeFilter
                    ? sortedOptions.filter(o => isNativeToEnsemble(o, activeEnsemble?.id))
                    : sortedOptions;

                  return (
                    <section
                      key={key}
                      className="daw-rack-panel rounded-xl border border-slate-200 bg-white/95 p-3.5 dark:border-slate-800 dark:bg-slate-900/75"
                    >
                      <div className="mb-2.5 flex items-center justify-between gap-2">
                        <div className="flex items-center gap-2.5">
                          {/* Active Channel LED */}
                          <span
                            className="h-2.5 w-2.5 rounded-full"
                            style={{
                              backgroundColor: activeList.length > 0 ? color : '#475569',
                              boxShadow: activeList.length > 0 ? `0 0 8px ${color}` : undefined,
                            }}
                          />
                          <span className="font-mono text-xs font-extrabold tracking-wide text-slate-800 dark:text-slate-100">
                            {channelTitle}
                          </span>
                          {/* Animated Mini VU Meter Strip */}
                          <div className="flex h-3.5 items-end gap-0.5 rounded bg-slate-900/80 px-1.5 py-0.5">
                            {[0.45, 0.85, 0.62, 0.95, 0.52, 0.78].map((h, i) => (
                              <span
                                key={i}
                                className={`w-0.5 rounded-xs ${activeList.length > 0 ? 'daw-vu-bar' : ''}`}
                                style={{
                                  height: `${Math.round((activeList.length > 0 ? h : 0.2) * 10)}px`,
                                  backgroundColor: activeList.length > 0 ? color : '#334155',
                                  animationDelay: `${(chIdx * 110 + i * 75) % 600}ms`,
                                }}
                              />
                            ))}
                          </div>
                        </div>
                        <span className="font-mono text-[10.5px] text-slate-400">
                          {activeList.length} ACTIVE
                        </span>
                      </div>

                      {/* Active Instrument Chips (tagged Native vs Cross-Genre Fusion!) */}
                      <div className="mb-2.5 flex flex-wrap gap-1.5">
                        {activeList.map(item => {
                          const matchOpt = allOptions.find(o => o.en.toLowerCase() === item.toLowerCase());
                          const native = matchOpt ? isNativeToEnsemble(matchOpt, activeEnsemble?.id) : false;
                          return (
                            <span
                              key={item}
                              className="inline-flex items-center gap-1.5 rounded-lg px-2.5 py-1 text-[11.5px] font-bold text-white shadow-xs"
                              style={{ backgroundColor: color }}
                            >
                              <span>{item}</span>
                              {matchOpt && (
                                <span className="rounded bg-black/25 px-1 py-0.2 text-[9.5px] font-mono">
                                  {native ? t('musician.nativeFit') : t('musician.crossFusion')}
                                </span>
                              )}
                              <button
                                type="button"
                                onClick={() => toggleRoleTag(key, item)}
                                className="rounded-full p-0.5 hover:bg-white/20"
                              >
                                <X className="h-3 w-3" />
                              </button>
                            </span>
                          );
                        })}
                        <input
                          type="text"
                          value={customInputs[key] || ''}
                          onChange={e => setCustomInputs(prev => ({ ...prev, [key]: e.target.value }))}
                          onKeyDown={e => {
                            if (e.key === 'Enter') {
                              e.preventDefault();
                              addCustomRoleTag(key);
                            }
                          }}
                          placeholder={t('musician.addCustom')}
                          className="min-w-[170px] flex-1 rounded-lg border border-dashed border-slate-300 bg-transparent px-2.5 py-1 text-xs outline-none focus:border-sky-500 dark:border-slate-700"
                        />
                      </div>

                      {/* Smart Sorted Instrument Palette (Native Ensemble Instruments Highlighted First!) */}
                      <div className="flex flex-wrap gap-1.5">
                        {visibleOptions.map(opt => {
                          const selected = activeList.includes(opt.en);
                          const native = isNativeToEnsemble(opt, activeEnsemble?.id);
                          return (
                            <button
                              key={opt.en}
                              type="button"
                              onClick={() => toggleRoleTag(key, opt.en)}
                              className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-[11px] font-medium transition ${
                                selected
                                  ? 'border-sky-500 bg-sky-500/20 text-sky-800 dark:text-sky-200'
                                  : native
                                    ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-800 hover:bg-emerald-500/20 dark:text-emerald-200'
                                    : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300 dark:border-slate-800 dark:bg-slate-950/60 dark:text-slate-400'
                              }`}
                            >
                              {native && (
                                <span
                                  className="h-1.5 w-1.5 rounded-full"
                                  style={{ backgroundColor: activeAccent }}
                                />
                              )}
                              <span>{locale === 'zh-CN' ? opt['zh-CN'] : opt.en}</span>
                            </button>
                          );
                        })}
                      </div>
                    </section>
                  );
                })}
              </div>
            </div>
          )}

          {/* STEP 3: Hard Music Theory, Modal Harmony, Melody/Motif & Visual Arrangement Timeline */}
          {step === 3 && (
            <div key="step-3" className="daw-stage-enter space-y-4">
              {/* Hard Theory Parameters */}
              <section className="daw-rack-panel rounded-xl border border-slate-200 bg-white/95 p-4 dark:border-slate-800 dark:bg-slate-900/80">
                <h3 className="mb-3 text-xs font-extrabold">{t('musician.hardParamsTitle')}</h3>
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <div>
                    <div className="flex items-center justify-between text-xs font-semibold">
                      <span>{t('studio.bpm')}</span>
                      <span className="font-mono text-sky-500">{recipe.bpm} BPM</span>
                    </div>
                    <input
                      type="range"
                      min={50}
                      max={190}
                      value={recipe.bpm || 100}
                      onChange={e => setRecipe({ ...recipe, bpm: Number(e.target.value) })}
                      className="mt-1.5 w-full accent-sky-500"
                    />
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      {TEMPO_CHIPS.map(c => (
                        <button
                          key={c.bpm}
                          type="button"
                          onClick={() => setRecipe({ ...recipe, bpm: c.bpm })}
                          className={`rounded-md px-2 py-0.5 font-mono text-[10.5px] font-semibold ${
                            recipe.bpm === c.bpm
                              ? 'bg-sky-600 text-white'
                              : 'bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300'
                          }`}
                        >
                          {locale === 'zh-CN' ? c.zh : c.en}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="space-y-3">
                    <div>
                      <label className="block text-xs font-semibold">{t('studio.key')}</label>
                      <select
                        value={recipe.keyscale}
                        onChange={e => setRecipe({ ...recipe, keyscale: e.target.value })}
                        className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-mono dark:border-slate-700 dark:bg-slate-950"
                      >
                        {KEY_OPTIONS.map(k => (
                          <option key={k} value={k}>
                            {k}
                          </option>
                        ))}
                      </select>
                    </div>
                    <div>
                      <label className="block text-xs font-semibold">{t('studio.meter')}</label>
                      <div className="mt-1 flex gap-1.5">
                        {[4, 3, 6].map(m => (
                          <button
                            key={m}
                            type="button"
                            onClick={() => setRecipe({ ...recipe, timesignature: m })}
                            className={`flex-1 rounded-lg border py-1 font-mono text-xs font-bold ${
                              recipe.timesignature === m
                                ? 'border-sky-500 bg-sky-500/15 text-sky-700 dark:text-sky-200'
                                : 'border-slate-200 dark:border-slate-700'
                            }`}
                          >
                            {m === 6 ? '6/8' : `${m}/4`}
                          </button>
                        ))}
                      </div>
                    </div>
                  </div>

                  <div>
                    <div className="flex items-center justify-between text-xs font-semibold">
                      <span>{t('studio.duration')}</span>
                      <span className="font-mono text-sky-500">{recipe.duration}s</span>
                    </div>
                    <input
                      type="range"
                      min={15}
                      max={180}
                      step={5}
                      value={recipe.duration || 30}
                      onChange={e => setRecipe({ ...recipe, duration: Number(e.target.value) })}
                      className="mt-1.5 w-full accent-sky-500"
                    />
                    <div className="mt-1.5 flex flex-wrap gap-1">
                      {DURATION_CHIPS.map(c => (
                        <button
                          key={c.sec}
                          type="button"
                          onClick={() => setRecipe({ ...recipe, duration: c.sec })}
                          className={`rounded-md px-2 py-0.5 font-mono text-[10.5px] font-semibold ${
                            recipe.duration === c.sec
                              ? 'bg-sky-600 text-white'
                              : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300'
                          }`}
                        >
                          {locale === 'zh-CN' ? c.zh : c.en}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="space-y-2">
                    <label className="block text-xs font-semibold">
                      {t('studio.modeInstrumental')} / {t('studio.modeVocal')}
                    </label>
                    <div className="flex gap-1.5">
                      <button
                        type="button"
                        onClick={() => setRecipe({ ...recipe, instrumental: true })}
                        className={`flex-1 rounded-lg border py-1.5 text-xs font-semibold ${
                          recipe.instrumental
                            ? 'border-sky-500 bg-sky-500/15 text-sky-700 dark:text-sky-200'
                            : 'border-slate-200 dark:border-slate-700'
                        }`}
                      >
                        {t('studio.modeInstrumental')}
                      </button>
                      <button
                        type="button"
                        onClick={() =>
                          setRecipe({
                            ...recipe,
                            instrumental: false,
                            language: recipe.language || (locale === 'zh-CN' ? 'zh' : 'en'),
                          })
                        }
                        className={`flex-1 rounded-lg border py-1.5 text-xs font-semibold ${
                          !recipe.instrumental
                            ? 'border-rose-500 bg-rose-500/15 text-rose-700 dark:text-rose-200'
                            : 'border-slate-200 dark:border-slate-700'
                        }`}
                      >
                        {t('studio.modeVocal')}
                      </button>
                    </div>
                    {!recipe.instrumental && (
                      <div className="grid grid-cols-3 gap-2 pt-1">
                        <input
                          type="text"
                          value={recipe.vocal_style[locale] || recipe.vocal_style.en}
                          onChange={e =>
                            setRecipe({
                              ...recipe,
                              vocal_style: { ...recipe.vocal_style, en: e.target.value, 'zh-CN': e.target.value },
                            })
                          }
                          placeholder={t('musician.vocalStyle')}
                          className="col-span-2 rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                        />
                        <select
                          value={recipe.language || 'en'}
                          onChange={e => setRecipe({ ...recipe, language: e.target.value })}
                          className="rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                        >
                          <option value="en">EN</option>
                          <option value="zh">中文 (zh)</option>
                          <option value="ja">日本語 (ja)</option>
                        </select>
                      </div>
                    )}
                  </div>
                </div>
              </section>

              {/* NEW: Modal Harmony Color + Melody & Motif Control */}
              {palettes?.mode_flavors && palettes?.motifs && (
                <section className="daw-rack-panel rounded-xl border border-slate-200 bg-white/95 p-4 dark:border-slate-800 dark:bg-slate-900/80 space-y-4">
                  <div>
                    <h3 className="mb-2 text-xs font-extrabold">{t('musician.modeFlavorLabel')}</h3>
                    <div className="flex flex-wrap gap-1.5">
                      {palettes.mode_flavors.map(m => {
                        const selected = recipe.mode_flavor === m.id;
                        return (
                          <button
                            key={m.id}
                            type="button"
                            data-testid={`musician-mode-${m.id}`}
                            onClick={() => setRecipe({ ...recipe, mode_flavor: m.id })}
                            className={`rounded-lg border px-2.5 py-1 text-[11px] font-semibold transition ${
                              selected
                                ? 'border-amber-500 bg-amber-500/20 text-amber-800 dark:text-amber-200'
                                : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300 dark:border-slate-800 dark:bg-slate-950/60 dark:text-slate-300'
                            }`}
                          >
                            {locale === 'zh-CN' ? m['zh-CN'] : m.en}
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  <div>
                    <h3 className="mb-2 text-xs font-extrabold">{t('musician.motifLabel')}</h3>
                    <input
                      type="text"
                      value={
                        recipe.motif
                          ? locale === 'zh-CN'
                            ? recipe.motif['zh-CN']
                            : recipe.motif.en
                          : ''
                      }
                      onChange={e =>
                        setRecipe({
                          ...recipe,
                          motif: {
                            en: locale === 'en' ? e.target.value : recipe.motif?.en || e.target.value,
                            'zh-CN': locale === 'zh-CN' ? e.target.value : recipe.motif?.['zh-CN'] || e.target.value,
                          },
                        })
                      }
                      className="mb-2 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                    />
                    <div className="flex flex-wrap gap-1.5">
                      {palettes.motifs.map(opt => {
                        const selected = recipe.motif?.en === opt.en;
                        const native = isNativeToEnsemble(opt, activeEnsemble?.id);
                        return (
                          <button
                            key={opt.en}
                            type="button"
                            onClick={() =>
                              setRecipe({ ...recipe, motif: { en: opt.en, 'zh-CN': opt['zh-CN'] } })
                            }
                            className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-[11px] font-medium transition ${
                              selected
                                ? 'border-sky-500 bg-sky-500/20 text-sky-800 dark:text-sky-200'
                                : native
                                  ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-800 dark:text-emerald-200'
                                  : 'border-slate-200 bg-white text-slate-600 dark:border-slate-800 dark:bg-slate-950/60 dark:text-slate-400'
                            }`}
                          >
                            {native && <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />}
                            <span>{locale === 'zh-CN' ? opt['zh-CN'] : opt.en}</span>
                          </button>
                        );
                      })}
                    </div>
                  </div>
                </section>
              )}

              {/* Visual DAW Arrangement Timeline + Editable Sections */}
              <section className="daw-rack-panel rounded-xl border border-slate-200 bg-white/95 p-4 dark:border-slate-800 dark:bg-slate-900/80">
                <div className="mb-3 flex items-center justify-between">
                  <h3 className="text-xs font-extrabold">{t('musician.timelineTitle')}</h3>
                  <button
                    type="button"
                    onClick={addSection}
                    className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-slate-800 dark:bg-sky-500/20 dark:text-sky-200"
                  >
                    <Plus className="h-3 w-3" />
                    <span>{t('musician.addSection')}</span>
                  </button>
                </div>

                {/* Proportional Visual Track Blocks */}
                <div className="daw-lcd mb-3 flex gap-1.5 rounded-xl p-2" data-testid="musician-timeline-bar">
                  {recipe.sections.map((sec, idx) => {
                    const col = TIMELINE_COLORS[idx % TIMELINE_COLORS.length];
                    return (
                      <div
                        key={`tl-${idx}`}
                        className="flex-1 rounded-lg border px-2 py-1.5 min-w-0"
                        style={{
                          borderColor: `${col}66`,
                          backgroundColor: `${col}1c`,
                        }}
                      >
                        <div className="truncate font-mono text-[10.5px] font-extrabold" style={{ color: col }}>
                          {idx + 1}. {sec.tag}
                        </div>
                        <div className="truncate text-[9.5px] text-slate-300">{sec.cue || '—'}</div>
                      </div>
                    );
                  })}
                </div>

                <div className="space-y-2">
                  {recipe.sections.map((sec, idx) => (
                    <div
                      key={`${sec.tag}-${idx}`}
                      className="rounded-lg border border-slate-200 bg-slate-50/90 p-2.5 dark:border-slate-800 dark:bg-slate-950/60"
                    >
                      <div className="flex items-center gap-2">
                        <span
                          className="h-2.5 w-2.5 shrink-0 rounded-full"
                          style={{ backgroundColor: TIMELINE_COLORS[idx % TIMELINE_COLORS.length] }}
                        />
                        <input
                          type="text"
                          value={sec.tag}
                          onChange={e => updateSection(idx, { tag: e.target.value })}
                          className="w-28 rounded-md border border-slate-200 bg-white px-2 py-1 font-mono text-xs font-bold dark:border-slate-700 dark:bg-slate-900"
                        />
                        <input
                          type="text"
                          value={sec.cue}
                          onChange={e => updateSection(idx, { cue: e.target.value })}
                          placeholder="Arrangement cue (e.g. Solo Piano, Full Strings Swell)"
                          className="flex-1 rounded-md border border-slate-200 bg-white px-2.5 py-1 text-xs dark:border-slate-700 dark:bg-slate-900"
                        />
                        <button
                          type="button"
                          onClick={() => removeSection(idx)}
                          className="rounded p-1 text-slate-400 hover:bg-rose-500/10 hover:text-rose-500"
                        >
                          <Trash2 className="h-3.5 w-3.5" />
                        </button>
                      </div>
                      {!recipe.instrumental && (
                        <textarea
                          rows={2}
                          value={sec.lyrics}
                          onChange={e => updateSection(idx, { lyrics: e.target.value })}
                          placeholder="Lyrics for this section…"
                          className="mt-2 w-full rounded-md border border-slate-200 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
                        />
                      )}
                    </div>
                  ))}
                </div>
              </section>
            </div>
          )}

          {/* STEP 4: Emotion, Dynamic Arc & Stage Atmosphere */}
          {step === 4 && palettes && (
            <div key="step-4" className="daw-stage-enter space-y-4">
              <section className="daw-rack-panel rounded-xl border border-slate-200 bg-white/95 p-4 dark:border-slate-800 dark:bg-slate-900/80">
                <label className="mb-1.5 block text-xs font-extrabold">{t('musician.styleLabel')}</label>
                <div className="grid grid-cols-1 gap-2 md:grid-cols-2">
                  <input
                    type="text"
                    value={recipe.style.en}
                    onChange={e => setRecipe({ ...recipe, style: { ...recipe.style, en: e.target.value } })}
                    placeholder="English genre & style"
                    className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                  />
                  <input
                    type="text"
                    value={recipe.style['zh-CN']}
                    onChange={e => setRecipe({ ...recipe, style: { ...recipe.style, 'zh-CN': e.target.value } })}
                    placeholder="中文风格描述"
                    className="rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                  />
                </div>
              </section>

              <section className="daw-rack-panel rounded-xl border border-slate-200 bg-white/95 p-4 dark:border-slate-800 dark:bg-slate-900/80">
                <label className="mb-1.5 block text-xs font-extrabold">{t('musician.emotionLabel')}</label>
                <input
                  type="text"
                  value={locale === 'zh-CN' ? recipe.emotion['zh-CN'] : recipe.emotion.en}
                  onChange={e => setRecipe({ ...recipe, emotion: { ...recipe.emotion, [locale]: e.target.value } })}
                  className="mb-2.5 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                />
                <div className="flex flex-wrap gap-1.5">
                  {palettes.emotions.map(opt => (
                    <button
                      key={opt.en}
                      type="button"
                      onClick={() => setRecipe({ ...recipe, emotion: { en: opt.en, 'zh-CN': opt['zh-CN'] } })}
                      className={`rounded-full border px-2.5 py-1 text-[11px] font-medium transition ${
                        recipe.emotion.en === opt.en
                          ? 'border-sky-500 bg-sky-500/20 text-sky-800 dark:text-sky-200'
                          : 'border-slate-200 bg-white text-slate-600 dark:border-slate-800 dark:bg-slate-950/60 dark:text-slate-300'
                      }`}
                    >
                      {locale === 'zh-CN' ? opt['zh-CN'] : opt.en}
                    </button>
                  ))}
                </div>
              </section>

              <section className="daw-rack-panel rounded-xl border border-slate-200 bg-white/95 p-4 dark:border-slate-800 dark:bg-slate-900/80">
                <label className="mb-1.5 block text-xs font-extrabold">{t('musician.arcLabel')}</label>
                <input
                  type="text"
                  value={locale === 'zh-CN' ? recipe.dynamic_arc['zh-CN'] : recipe.dynamic_arc.en}
                  onChange={e =>
                    setRecipe({ ...recipe, dynamic_arc: { ...recipe.dynamic_arc, [locale]: e.target.value } })
                  }
                  className="mb-2.5 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                />
                <div className="flex flex-wrap gap-1.5">
                  {palettes.dynamic_arcs.map(opt => (
                    <button
                      key={opt.en}
                      type="button"
                      onClick={() => setRecipe({ ...recipe, dynamic_arc: { en: opt.en, 'zh-CN': opt['zh-CN'] } })}
                      className={`rounded-full border px-2.5 py-1 text-[11px] font-medium transition ${
                        recipe.dynamic_arc.en === opt.en
                          ? 'border-sky-500 bg-sky-500/20 text-sky-800 dark:text-sky-200'
                          : 'border-slate-200 bg-white text-slate-600 dark:border-slate-800 dark:bg-slate-950/60 dark:text-slate-300'
                      }`}
                    >
                      {locale === 'zh-CN' ? opt['zh-CN'] : opt.en}
                    </button>
                  ))}
                </div>
              </section>

              <section className="daw-rack-panel rounded-xl border border-slate-200 bg-white/95 p-4 dark:border-slate-800 dark:bg-slate-900/80">
                <label className="mb-1.5 block text-xs font-extrabold">{t('musician.atmoLabel')}</label>
                <input
                  type="text"
                  value={locale === 'zh-CN' ? recipe.atmosphere['zh-CN'] : recipe.atmosphere.en}
                  onChange={e =>
                    setRecipe({ ...recipe, atmosphere: { ...recipe.atmosphere, [locale]: e.target.value } })
                  }
                  className="mb-2.5 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                />
                <div className="flex flex-wrap gap-1.5">
                  {palettes.atmospheres.map(opt => (
                    <button
                      key={opt.en}
                      type="button"
                      onClick={() => setRecipe({ ...recipe, atmosphere: { en: opt.en, 'zh-CN': opt['zh-CN'] } })}
                      className={`rounded-full border px-2.5 py-1 text-[11px] font-medium transition ${
                        recipe.atmosphere.en === opt.en
                          ? 'border-sky-500 bg-sky-500/20 text-sky-800 dark:text-sky-200'
                          : 'border-slate-200 bg-white text-slate-600 dark:border-slate-800 dark:bg-slate-950/60 dark:text-slate-300'
                      }`}
                    >
                      {locale === 'zh-CN' ? opt['zh-CN'] : opt.en}
                    </button>
                  ))}
                </div>
              </section>
            </div>
          )}

          {/* STEP 5: Master Mixing FX Rack + Ensemble Sync + Advanced Engine Controls */}
          {step === 5 && palettes && (
            <div key="step-5" className="daw-stage-enter space-y-4">
              <section className="daw-rack-panel rounded-xl border border-slate-200 bg-white/95 p-4 dark:border-slate-800 dark:bg-slate-900/80">
                <div className="mb-2.5 flex items-center justify-between gap-2">
                  <h3 className="text-xs font-extrabold">{t('musician.mixingTitle')}</h3>
                  {activeEnsemble && (
                    <button
                      type="button"
                      onClick={() =>
                        setRecipe({ ...recipe, mixing_post: [...activeEnsemble.recommended_mixing] })
                      }
                      className="inline-flex items-center gap-1 rounded-lg border border-violet-500/40 bg-violet-500/10 px-2.5 py-1 text-[11px] font-semibold text-violet-700 hover:bg-violet-500/20 dark:text-violet-300"
                    >
                      <Link2 className="h-3 w-3" />
                      <span>{t('musician.syncEnsembleMix')}</span>
                    </button>
                  )}
                </div>

                <div className="mb-3 flex flex-wrap gap-1.5">
                  {recipe.mixing_post.map(tag => (
                    <span
                      key={tag}
                      className="inline-flex items-center gap-1 rounded-lg bg-violet-600 px-2.5 py-1 text-[11.5px] font-bold text-white"
                    >
                      <span>{tag}</span>
                      <button
                        type="button"
                        onClick={() => toggleMixingTag(tag)}
                        className="rounded-full p-0.5 hover:bg-white/20"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </span>
                  ))}
                  <input
                    type="text"
                    value={customInputs.mixing || ''}
                    onChange={e => setCustomInputs(prev => ({ ...prev, mixing: e.target.value }))}
                    onKeyDown={e => {
                      if (e.key === 'Enter') {
                        e.preventDefault();
                        addCustomMixingTag();
                      }
                    }}
                    placeholder={t('musician.addCustom')}
                    className="min-w-[180px] flex-1 rounded-lg border border-dashed border-slate-300 bg-transparent px-3 py-1 text-xs outline-none focus:border-violet-500 dark:border-slate-700"
                  />
                </div>

                <div className="flex flex-wrap gap-1.5">
                  {[...palettes.mixing_post]
                    .sort(
                      (a, b) =>
                        (isNativeToEnsemble(a, activeEnsemble?.id) ? 0 : 1) -
                        (isNativeToEnsemble(b, activeEnsemble?.id) ? 0 : 1)
                    )
                    .map(opt => {
                      const selected = recipe.mixing_post.includes(opt.en);
                      const native = isNativeToEnsemble(opt, activeEnsemble?.id);
                      return (
                        <button
                          key={opt.en}
                          type="button"
                          onClick={() => toggleMixingTag(opt.en)}
                          className={`inline-flex items-center gap-1 rounded-full border px-2.5 py-1 text-[11px] font-medium transition ${
                            selected
                              ? 'border-violet-500 bg-violet-500/20 text-violet-800 dark:text-violet-200'
                              : native
                                ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-800 dark:text-emerald-200'
                                : 'border-slate-200 bg-white text-slate-600 dark:border-slate-800 dark:bg-slate-950/60 dark:text-slate-400'
                          }`}
                        >
                          {native && <span className="h-1.5 w-1.5 rounded-full bg-emerald-400" />}
                          <span>{locale === 'zh-CN' ? opt['zh-CN'] : opt.en}</span>
                        </button>
                      );
                    })}
                </div>
              </section>

              <section className="daw-rack-panel rounded-xl border border-slate-200 bg-white/95 p-4 dark:border-slate-800 dark:bg-slate-900/80 space-y-4">
                <h3 className="text-xs font-extrabold">{t('musician.engineAdv')}</h3>

                {/* Creativity (Temperature) & Loop-vs-Variety (Penalty) Sliders */}
                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 dark:border-slate-800 dark:bg-slate-950/60">
                    <div className="flex items-center justify-between text-[11.5px] font-bold">
                      <span>{t('musician.creativityLabel')}</span>
                      <span className="font-mono text-sky-500">{(recipe.music_temperature ?? 1.0).toFixed(2)}</span>
                    </div>
                    <input
                      type="range"
                      min={0.5}
                      max={1.45}
                      step={0.05}
                      value={recipe.music_temperature ?? 1.0}
                      onChange={e => setRecipe({ ...recipe, music_temperature: parseFloat(e.target.value) })}
                      className="mt-1.5 w-full accent-sky-500"
                    />
                    <div className="mt-1.5 flex gap-1">
                      {[
                        { v: 0.78, label: t('musician.creativityConservative') },
                        { v: 1.0, label: t('musician.creativityBalanced') },
                        { v: 1.18, label: t('musician.creativityExperimental') },
                      ].map(p => (
                        <button
                          key={p.v}
                          type="button"
                          onClick={() => setRecipe({ ...recipe, music_temperature: p.v })}
                          className={`flex-1 rounded-md py-0.5 text-[10.5px] font-semibold ${
                            Math.abs((recipe.music_temperature ?? 1.0) - p.v) < 0.03
                              ? 'bg-sky-600 text-white'
                              : 'bg-white text-slate-600 dark:bg-slate-900 dark:text-slate-300'
                          }`}
                        >
                          {p.label}
                        </button>
                      ))}
                    </div>
                  </div>

                  <div className="rounded-lg border border-slate-200 bg-slate-50/70 p-3 dark:border-slate-800 dark:bg-slate-950/60">
                    <div className="flex items-center justify-between text-[11.5px] font-bold">
                      <span>{t('musician.penaltyLabel')}</span>
                      <span className="font-mono text-violet-500">{(recipe.loop_penalty ?? 1.2).toFixed(2)}</span>
                    </div>
                    <input
                      type="range"
                      min={1.0}
                      max={1.55}
                      step={0.05}
                      value={recipe.loop_penalty ?? 1.2}
                      onChange={e => setRecipe({ ...recipe, loop_penalty: parseFloat(e.target.value) })}
                      className="mt-1.5 w-full accent-violet-500"
                    />
                    <div className="mt-1.5 flex gap-1">
                      {[
                        { v: 1.05, label: t('musician.penaltyLoop') },
                        { v: 1.2, label: t('musician.penaltyBalanced') },
                        { v: 1.38, label: t('musician.penaltyVariety') },
                      ].map(p => (
                        <button
                          key={p.v}
                          type="button"
                          onClick={() => setRecipe({ ...recipe, loop_penalty: p.v })}
                          className={`flex-1 rounded-md py-0.5 text-[10.5px] font-semibold ${
                            Math.abs((recipe.loop_penalty ?? 1.2) - p.v) < 0.03
                              ? 'bg-violet-600 text-white'
                              : 'bg-white text-slate-600 dark:bg-slate-900 dark:text-slate-300'
                          }`}
                        >
                          {p.label}
                        </button>
                      ))}
                    </div>
                  </div>
                </div>

                {/* Format / Render Quality / CFG / Seed */}
                <div className="grid grid-cols-1 gap-3 md:grid-cols-4">
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-500">{t('studio.format')}</label>
                    <select
                      value={format}
                      onChange={e => setFormat(e.target.value as 'mp3' | 'flac' | 'wav')}
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                    >
                      <option value="mp3">MP3 (48 kHz)</option>
                      <option value="flac">FLAC (Lossless)</option>
                      <option value="wav">WAV (PCM)</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-500">{t('musician.qualityLabel')}</label>
                    <select
                      value={`${sampler}:${ditSteps}`}
                      onChange={e => {
                        const [sm, st] = e.target.value.split(':');
                        setSampler(sm);
                        setDitSteps(Number(st));
                      }}
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                    >
                      <option value="euler16:16">{t('musician.qualityFast')}</option>
                      <option value="midpoint:16">{t('musician.qualityBalanced')}</option>
                      <option value="euler50:32">{t('musician.qualityHigh')}</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-500">
                      {t('musician.cfgLabel')}: {(recipe.cfg_scale ?? 1.0).toFixed(1)}
                    </label>
                    <input
                      type="range"
                      min={1.0}
                      max={6.0}
                      step={0.5}
                      value={recipe.cfg_scale ?? 1.0}
                      onChange={e => setRecipe({ ...recipe, cfg_scale: parseFloat(e.target.value) })}
                      className="mt-2.5 w-full accent-amber-500"
                    />
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-500">{t('studio.seed')}</label>
                    <input
                      type="number"
                      value={recipe.seed || ''}
                      onChange={e => setRecipe({ ...recipe, seed: Number(e.target.value) || 0 })}
                      placeholder={t('studio.seedAuto')}
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 font-mono text-xs dark:border-slate-700 dark:bg-slate-950"
                    />
                  </div>
                </div>

                {/* ABC Melody Cover / Transpose (Collapsible) */}
                <details className="rounded-lg border border-slate-200 bg-slate-50/70 p-2.5 dark:border-slate-800 dark:bg-slate-950/60">
                  <summary className="cursor-pointer text-[11.5px] font-bold text-slate-700 dark:text-slate-200">
                    {t('musician.abcCoverTitle')}
                  </summary>
                  <div className="mt-2.5 space-y-2">
                    <textarea
                      rows={3}
                      value={recipe.score || ''}
                      onChange={e => setRecipe({ ...recipe, score: e.target.value })}
                      placeholder={t('musician.abcCoverPlaceholder')}
                      className="w-full rounded-lg border border-slate-200 bg-white p-2 font-mono text-[11px] dark:border-slate-700 dark:bg-slate-900"
                    />
                    <div className="grid grid-cols-2 gap-3">
                      <div>
                        <label className="block text-[10.5px] font-semibold text-slate-500">
                          {t('musician.transposeLabel')}: {recipe.score_semitones || 0}
                        </label>
                        <input
                          type="range"
                          min={-12}
                          max={12}
                          step={1}
                          value={recipe.score_semitones || 0}
                          onChange={e => setRecipe({ ...recipe, score_semitones: Number(e.target.value) })}
                          className="mt-1 w-full accent-sky-500"
                        />
                      </div>
                      <div>
                        <label className="block text-[10.5px] font-semibold text-slate-500">
                          {t('musician.octaveLabel')}: {recipe.score_octaves || 0}
                        </label>
                        <input
                          type="range"
                          min={-2}
                          max={2}
                          step={1}
                          value={recipe.score_octaves || 0}
                          onChange={e => setRecipe({ ...recipe, score_octaves: Number(e.target.value) })}
                          className="mt-1 w-full accent-sky-500"
                        />
                      </div>
                    </div>
                  </div>
                </details>

                <div className="space-y-2">
                  <label className="flex items-center gap-2 text-xs">
                    <input
                      type="checkbox"
                      checked={recipe.lock_plan_caption}
                      onChange={e => setRecipe({ ...recipe, lock_plan_caption: e.target.checked })}
                      className="rounded accent-sky-600"
                    />
                    <span>{t('musician.lockPlan')}</span>
                  </label>
                  <label className="flex items-center gap-2 text-xs">
                    <input
                      type="checkbox"
                      checked={recipe.abc}
                      onChange={e => setRecipe({ ...recipe, abc: e.target.checked })}
                      className="rounded accent-sky-600"
                    />
                    <span>{t('studio.abc')}</span>
                  </label>
                </div>
              </section>
            </div>
          )}

          {/* Step Footer Navigation */}
          <div className="mt-5 flex items-center justify-between border-t border-slate-200 pt-4 dark:border-slate-800">
            <button
              type="button"
              disabled={step === 1}
              onClick={() => setStep(s => Math.max(1, s - 1))}
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs font-semibold disabled:opacity-40 dark:border-slate-700 dark:bg-slate-900"
            >
              <ChevronLeft className="h-3.5 w-3.5" />
              <span>{t('musician.prevStep')}</span>
            </button>
            <button
              type="button"
              onClick={() => {
                const orig = presets.find(p => p.id === recipe.id);
                if (orig) setRecipe(clonePreset(orig));
              }}
              className="inline-flex items-center gap-1 text-xs text-slate-500 hover:text-slate-800 dark:hover:text-slate-200"
            >
              <RotateCcw className="h-3.5 w-3.5" />
              <span>{t('musician.resetPreset')}</span>
            </button>
            <button
              type="button"
              disabled={step === 5}
              onClick={() => setStep(s => Math.min(5, s + 1))}
              className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-3.5 py-1.5 text-xs font-semibold text-white hover:bg-slate-800 disabled:opacity-40 dark:bg-sky-600 dark:hover:bg-sky-500"
            >
              <span>{t('musician.nextStep')}</span>
              <ChevronRight className="h-3.5 w-3.5" />
            </button>
          </div>
        </div>

        {/* Right Persistent Master Output & Bilingual Compiler Console */}
        <aside className="flex w-[388px] shrink-0 flex-col border-l border-slate-200 bg-white/95 dark:border-slate-800 dark:bg-slate-950/90">
          <div className="border-b border-slate-200 p-4 dark:border-slate-800">
            <div className="flex items-start gap-2.5 min-w-0">
              <div
                className="flex h-8 w-8 shrink-0 items-center justify-center rounded-lg text-white"
                style={{ backgroundColor: activeAccent }}
              >
                <DawIcon name={recipe.icon} className="h-4 w-4" />
              </div>
              <div className="min-w-0 flex-1">
                <div className="truncate text-xs font-extrabold">{pickLocalized(recipe.name, locale)}</div>
                <div className="truncate font-mono text-[10.5px] text-slate-400">{recipe.id}</div>
              </div>
            </div>

            {/* Real-time Recipe Integrity Guard Badge */}
            <div
              className={`mt-2.5 flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-[11px] font-semibold ${
                warnings.length === 0
                  ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300'
                  : 'border-amber-500/40 bg-amber-500/10 text-amber-800 dark:text-amber-200'
              }`}
            >
              {warnings.length === 0 ? (
                <>
                  <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                  <span>{t('musician.integrityOk')}</span>
                </>
              ) : (
                <>
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0" />
                  <span>{t('musician.integrityWarn', { count: warnings.length })}</span>
                </>
              )}
            </div>
            {warnings.length > 0 && (
              <ul className="mt-1.5 space-y-1 text-[10.5px] text-amber-700 dark:text-amber-300">
                {warnings.map((w, i) => (
                  <li key={i} className="leading-snug">
                    • {locale === 'zh-CN' ? w['zh-CN'] : w.en}
                  </li>
                ))}
              </ul>
            )}
          </div>

          <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-4">
            {/* Custom User Direction Slot + Quick Variation Macros */}
            <div className="rounded-xl border border-sky-500/30 bg-sky-500/5 p-2.5 dark:bg-sky-500/10">
              <label className="mb-1 block text-[11px] font-extrabold text-sky-700 dark:text-sky-300">
                {t('musician.directionLabel')}
              </label>
              <textarea
                rows={2}
                data-testid="musician-user-direction"
                value={recipe.user_direction || ''}
                onChange={e => setRecipe({ ...recipe, user_direction: e.target.value })}
                placeholder={t('musician.directionPlaceholder')}
                className="w-full resize-none rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-[11.5px] leading-snug outline-none focus:border-sky-500 dark:border-slate-700 dark:bg-slate-950"
              />
              {macros.length > 0 && (
                <div className="mt-2">
                  <div className="mb-1 text-[10px] font-semibold text-slate-500 dark:text-slate-400">
                    {t('musician.macrosLabel')}
                  </div>
                  <div className="grid grid-cols-2 gap-1">
                    {macros.map(m => (
                      <button
                        key={m.id}
                        type="button"
                        data-testid={`musician-macro-${m.id}`}
                        onClick={() => applyMacro(m)}
                        title={pickLocalized(m.desc, locale)}
                        className="inline-flex items-center gap-1.5 rounded-lg border border-slate-200 bg-white px-2 py-1 text-[10.5px] font-bold text-slate-700 transition hover:border-sky-400 dark:border-slate-800 dark:bg-slate-900 dark:text-slate-200"
                      >
                        <span style={{ color: m.accent }}>
                          <DawIcon name={m.icon} className="h-3 w-3" />
                        </span>
                        <span className="truncate">{pickLocalized(m.name, locale)}</span>
                      </button>
                    ))}
                  </div>
                </div>
              )}
            </div>

            <div className="flex items-center justify-between">
              <span className="text-xs font-extrabold">{t('musician.livePreview')}</span>
              <div className="inline-flex rounded-lg border border-slate-200 p-0.5 text-[11px] dark:border-slate-700">
                <button
                  type="button"
                  data-testid="musician-lang-en"
                  onClick={() => setPromptLang('en')}
                  className={`rounded-md px-2 py-0.5 font-semibold ${
                    promptLang === 'en' ? 'bg-sky-600 text-white' : 'text-slate-500'
                  }`}
                >
                  EN
                </button>
                <button
                  type="button"
                  data-testid="musician-lang-zh"
                  onClick={() => setPromptLang('zh-CN')}
                  className={`rounded-md px-2 py-0.5 font-semibold ${
                    promptLang === 'zh-CN' ? 'bg-sky-600 text-white' : 'text-slate-500'
                  }`}
                >
                  中文
                </button>
              </div>
            </div>

            <div
              data-testid="musician-compiled-prompt"
              className="daw-lcd rounded-xl p-3 text-xs leading-relaxed text-slate-200"
            >
              {activePrompt}
            </div>

            <div className="flex items-center justify-between">
              <span className="font-mono text-[11px] font-semibold text-slate-500">
                <Music2 className="mr-1 inline h-3 w-3" />
                [SECTION CUES / LYRICS]
              </span>
              <button
                type="button"
                onClick={() => {
                  navigator.clipboard?.writeText(activePrompt).catch(() => {});
                  onCopyNotice(t('library.copiedPrompt'));
                }}
                className="inline-flex items-center gap-1 text-[11px] font-medium text-sky-600 hover:underline dark:text-sky-400"
              >
                <Copy className="h-3 w-3" />
                <span>{t('musician.copyCompiled')}</span>
              </button>
            </div>

            <pre className="max-h-28 overflow-y-auto whitespace-pre-wrap rounded-xl border border-slate-200 bg-slate-50 p-2.5 font-mono text-[10.5px] text-slate-600 dark:border-slate-800 dark:bg-slate-900/90 dark:text-slate-300">
              {activeLyrics || '[Instrumental]'}
            </pre>
          </div>

          <div className="space-y-2 border-t border-slate-200 p-3.5 dark:border-slate-800">
            {/* Suno-style Take Count (default x2) & Strategy Selector */}
            <div className="flex items-center justify-between gap-2 text-[11px]">
              <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 dark:border-slate-800 dark:bg-slate-900">
                {([1, 2, 4] as const).map(cnt => (
                  <button
                    key={cnt}
                    type="button"
                    data-testid={`musician-takes-${cnt}`}
                    onClick={() => setTakeCount(cnt)}
                    className={`rounded-md px-2 py-0.5 font-mono text-[10.5px] font-bold transition ${
                      takeCount === cnt
                        ? 'bg-sky-600 text-white'
                        : 'text-slate-600 hover:text-slate-900 dark:text-slate-400'
                    }`}
                  >
                    ×{cnt}
                  </button>
                ))}
              </div>
              {takeCount > 1 && (
                <div className="inline-flex flex-1 rounded-lg border border-slate-200 bg-slate-100 p-0.5 dark:border-slate-800 dark:bg-slate-900">
                  <button
                    type="button"
                    onClick={() => setTakeStrategy('twin-seeds')}
                    className={`flex-1 rounded-md px-1.5 py-0.5 text-[10px] font-bold transition ${
                      takeStrategy === 'twin-seeds' ? 'bg-slate-900 text-white dark:bg-slate-700' : 'text-slate-500'
                    }`}
                  >
                    {t('studio.takeStrategyTwin')}
                  </button>
                  <button
                    type="button"
                    onClick={() => setTakeStrategy('safe-vs-creative')}
                    className={`flex-1 rounded-md px-1.5 py-0.5 text-[10px] font-bold transition ${
                      takeStrategy === 'safe-vs-creative' ? 'bg-amber-600 text-white' : 'text-slate-500'
                    }`}
                  >
                    {t('studio.takeStrategySafeCreative')}
                  </button>
                </div>
              )}
            </div>

            <button
              type="button"
              data-testid="musician-generate-btn"
              disabled={submitting || state.busy}
              onClick={handleDirectGenerate}
              className="flex w-full items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-xs font-extrabold text-white shadow-md transition hover:brightness-110 disabled:opacity-50"
              style={{
                background: `linear-gradient(135deg, ${activeAccent}, #2563eb)`,
                boxShadow: `0 4px 18px ${activeAccent}40`,
              }}
            >
              {submitting || state.busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
              <span>
                {takeCount > 1
                  ? t('musician.generateTakesNow', { count: takeCount })
                  : t('musician.generateNow')}
              </span>
            </button>
            <button
              type="button"
              data-testid="musician-send-studio-btn"
              onClick={handleSend}
              className="flex w-full items-center justify-center gap-2 rounded-xl border border-slate-200 bg-white px-4 py-2 text-xs font-semibold text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800"
            >
              <Send className="h-3.5 w-3.5" />
              <span>{t('musician.sendToStudio')}</span>
            </button>
          </div>
        </aside>
      </div>
    </div>
  );
}
