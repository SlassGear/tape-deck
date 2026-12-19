import React, { useEffect, useMemo, useState } from 'react';
import {
  Check,
  ChevronLeft,
  ChevronRight,
  Copy,
  Disc3,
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
import type {
  AppState,
  ComposerDraft,
  Locale,
  MusicianCompiledResult,
  MusicianPaletteOption,
  MusicianPreset,
  MusicianSection,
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
  { bpm: 64, zh: '64 禅意慢板', en: '64 Zen' },
  { bpm: 78, zh: '78 Lofi 放松', en: '78 Lo-fi' },
  { bpm: 96, zh: '96 爵士/民谣', en: '96 Groove' },
  { bpm: 118, zh: '118 现代流行', en: '118 Pop' },
  { bpm: 132, zh: '132 像素冒险', en: '132 Retro' },
  { bpm: 154, zh: '154 高燃战斗', en: '154 Boss' },
];

const DURATION_CHIPS = [
  { sec: 30, zh: '30s (单窗极速)', en: '30s (1-win)' },
  { sec: 45, zh: '45s (标准)', en: '45s' },
  { sec: 60, zh: '60s (双窗)', en: '60s' },
  { sec: 90, zh: '90s (完整段落)', en: '90s' },
];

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
  const palettes = catalog?.palettes;

  const [step, setStep] = useState<number>(1);
  const [activeCategory, setActiveCategory] = useState<string>('all');
  const [search, setSearch] = useState<string>('');
  const [recipe, setRecipe] = useState<MusicianPreset | null>(() => (presets[0] ? clonePreset(presets[0]) : null));
  const [promptLang, setPromptLang] = useState<'en' | 'zh-CN'>('en');
  const [format, setFormat] = useState<'mp3' | 'flac' | 'wav'>('mp3');
  const [sampler, setSampler] = useState<string>('midpoint');
  const [customInputs, setCustomInputs] = useState<Record<string, string>>({});
  const [compiled, setCompiled] = useState<MusicianCompiledResult | null>(null);
  const [submitting, setSubmitting] = useState(false);

  useEffect(() => {
    if (!recipe && presets[0]) {
      setRecipe(clonePreset(presets[0]));
    }
  }, [presets, recipe]);

  // Live compile recipe through Python backend so UI always matches CLI/Skill output 1:1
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
    }, 90);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [recipe, promptLang]);

  const filteredPresets = useMemo(() => {
    const q = search.trim().toLowerCase();
    return presets.filter(p => {
      if (activeCategory !== 'all' && p.category !== activeCategory) return false;
      if (!q) return true;
      const hay = `${p.id} ${p.name['zh-CN']} ${p.name.en} ${p.summary['zh-CN']} ${p.summary.en} ${p.style['zh-CN']} ${p.style.en} ${p.keyscale} ${p.bpm}`.toLowerCase();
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
        <span>Loading Musician Mode…</span>
      </div>
    );
  }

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

  function handleSend() {
    const title = pickLocalized(recipe!.name, locale);
    onSendToStudio(
      {
        title,
        prompt: activePrompt,
        lyrics: activeLyrics,
        instrumental: recipe!.instrumental,
        duration: recipe!.duration,
        bpm: String(recipe!.bpm || ''),
        keyscale: recipe!.keyscale || '',
        timesignature: recipe!.timesignature || 4,
        format,
        seed: recipe!.seed ? String(recipe!.seed) : '',
        abc: recipe!.abc,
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

  function renderPaletteChoice(
    option: MusicianPaletteOption,
    selected: boolean,
    onClick: () => void,
    testId?: string
  ) {
    return (
      <button
        key={option.en}
        type="button"
        data-testid={testId}
        onClick={onClick}
        className={`rounded-full border px-2.5 py-1 text-[11.5px] font-medium transition ${
          selected
            ? 'border-sky-500 bg-sky-500/15 text-sky-700 dark:text-sky-200'
            : 'border-slate-200 bg-white text-slate-600 hover:border-slate-300 hover:bg-slate-50 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-300 dark:hover:border-slate-600'
        }`}
      >
        {locale === 'zh-CN' ? option['zh-CN'] : option.en}
      </button>
    );
  }

  const roleDefs: Array<{ key: RoleKey; label: string }> = [
    { key: 'lead', label: t('musician.roleLead') },
    { key: 'harmony', label: t('musician.roleHarmony') },
    { key: 'bass', label: t('musician.roleBass') },
    { key: 'rhythm', label: t('musician.roleRhythm') },
    { key: 'texture', label: t('musician.roleTexture') },
  ];

  return (
    <div className="flex min-h-0 flex-1 flex-col overflow-hidden" data-testid="musician-view">
      {/* Header & Guided 5-Step Wizard Bar */}
      <div className="shrink-0 border-b border-slate-200 bg-white px-5 py-3 dark:border-slate-800 dark:bg-slate-900/70">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <div className="flex items-center gap-2">
              <Wand2 className="h-4 w-4 text-amber-500" />
              <h1 className="text-sm font-bold tracking-tight">{t('musician.title')}</h1>
              <span className="rounded-full bg-amber-500/15 px-2 py-0.5 text-[10.5px] font-semibold text-amber-700 dark:text-amber-300">
                {presets.length} Presets
              </span>
            </div>
            <p className="mt-0.5 text-xs text-slate-500 dark:text-slate-400">{t('musician.subtitle')}</p>
          </div>

          <div className="flex items-center gap-1.5">
            {steps.map(s => (
              <button
                key={s.id}
                type="button"
                data-testid={`musician-step-${s.id}`}
                onClick={() => setStep(s.id)}
                className={`rounded-lg px-2.5 py-1.5 text-xs font-semibold transition ${
                  step === s.id
                    ? 'bg-sky-600 text-white shadow-xs'
                    : s.id < step
                      ? 'bg-emerald-500/10 text-emerald-700 hover:bg-emerald-500/20 dark:text-emerald-300'
                      : 'bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-slate-700'
                }`}
              >
                {s.label}
              </button>
            ))}
          </div>
        </div>
      </div>

      {/* Main Split Workspace: Left Wizard Step + Right Live Recipe Compiler */}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        {/* Left Scrollable Wizard Area */}
        <div className="min-h-0 flex-1 overflow-y-auto p-5">
          {/* STEP 1: 36 Presets Browser */}
          {step === 1 && (
            <div className="space-y-4">
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-1.5">
                  <button
                    type="button"
                    data-testid="musician-cat-all"
                    onClick={() => setActiveCategory('all')}
                    className={`rounded-full px-3 py-1 text-xs font-semibold transition ${
                      activeCategory === 'all'
                        ? 'bg-slate-900 text-white dark:bg-sky-500 dark:text-slate-950'
                        : 'bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300'
                    }`}
                  >
                    {t('musician.catAll')}
                  </button>
                  {categories.map(cat => (
                    <button
                      key={cat.key}
                      type="button"
                      data-testid={`musician-cat-${cat.key}`}
                      onClick={() => setActiveCategory(cat.key)}
                      className={`rounded-full px-3 py-1 text-xs font-semibold transition ${
                        activeCategory === cat.key
                          ? 'bg-slate-900 text-white dark:bg-sky-500 dark:text-slate-950'
                          : 'bg-slate-100 text-slate-600 hover:bg-slate-200 dark:bg-slate-800 dark:text-slate-300'
                      }`}
                    >
                      {pickLocalized(cat.name, locale)}
                    </button>
                  ))}
                </div>

                <div className="relative w-64">
                  <Search className="pointer-events-none absolute left-2.5 top-2 h-3.5 w-3.5 text-slate-400" />
                  <input
                    type="text"
                    data-testid="musician-search"
                    value={search}
                    onChange={e => setSearch(e.target.value)}
                    placeholder={t('musician.searchPlaceholder')}
                    className="w-full rounded-lg border border-slate-200 bg-white py-1.5 pl-8 pr-3 text-xs outline-none focus:border-sky-500 dark:border-slate-700 dark:bg-slate-900"
                  />
                </div>
              </div>

              <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3" data-testid="musician-preset-grid">
                {filteredPresets.map(p => {
                  const isSelected = recipe.id === p.id;
                  const isPlayingThis = currentPlayable?.id === `musician:${p.id}` && playing;
                  return (
                    <div
                      key={p.id}
                      data-testid={`musician-preset-${p.id}`}
                      className={`flex flex-col justify-between rounded-xl border p-3.5 transition ${
                        isSelected
                          ? 'border-sky-500 bg-sky-500/5 ring-1 ring-sky-500/40 dark:bg-sky-500/10'
                          : 'border-slate-200 bg-white hover:border-slate-300 dark:border-slate-800 dark:bg-slate-900/60 dark:hover:border-slate-700'
                      }`}
                    >
                      <div>
                        <div className="flex items-start justify-between gap-2">
                          <div className="min-w-0">
                            <div className="truncate text-xs font-bold">{pickLocalized(p.name, locale)}</div>
                            <div className="truncate text-[11px] text-slate-500 dark:text-slate-400">
                              {locale === 'zh-CN' ? p.name.en : p.name['zh-CN']}
                            </div>
                          </div>
                          {p.qa_score != null && (
                            <span className="shrink-0 rounded-full bg-emerald-500/15 px-2 py-0.5 text-[10.5px] font-bold text-emerald-700 dark:text-emerald-300">
                              QA {p.qa_score}
                            </span>
                          )}
                        </div>
                        <p className="mt-2 line-clamp-2 text-[11.5px] leading-relaxed text-slate-600 dark:text-slate-300">
                          {pickLocalized(p.summary, locale)}
                        </p>
                        <div className="mt-2.5 flex flex-wrap gap-1 text-[10.5px] font-medium text-slate-500 dark:text-slate-400">
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 dark:bg-slate-800">{p.bpm} BPM</span>
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 dark:bg-slate-800">{p.keyscale}</span>
                          <span className="rounded bg-slate-100 px-1.5 py-0.5 dark:bg-slate-800">{p.timesignature === 6 ? '6/8' : `${p.timesignature}/4`}</span>
                          <span
                            className={`rounded px-1.5 py-0.5 ${
                              p.instrumental
                                ? 'bg-indigo-500/10 text-indigo-600 dark:text-indigo-300'
                                : 'bg-rose-500/10 text-rose-600 dark:text-rose-300'
                            }`}
                          >
                            {p.instrumental ? t('studio.modeInstrumental') : `${t('studio.modeVocal')} (${p.language})`}
                          </span>
                        </div>
                      </div>

                      <div className="mt-3 flex items-center gap-2 pt-2 border-t border-slate-100 dark:border-slate-800">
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
                            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-[11.5px] font-semibold text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-200 dark:hover:bg-slate-800"
                          >
                            {isPlayingThis ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
                            <span>{t('musician.audition')}</span>
                          </button>
                        )}
                        <button
                          type="button"
                          onClick={() => selectPreset(p, true)}
                          className={`ml-auto inline-flex items-center gap-1 rounded-lg px-2.5 py-1 text-[11.5px] font-semibold transition ${
                            isSelected
                              ? 'bg-sky-600 text-white'
                              : 'bg-slate-900 text-white hover:bg-slate-800 dark:bg-sky-500/20 dark:text-sky-200 dark:hover:bg-sky-500/30'
                          }`}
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

          {/* STEP 2: 5-Role Instrumentation Workbench */}
          {step === 2 && palettes && (
            <div className="space-y-4">
              {roleDefs.map(({ key, label }) => {
                const activeList = recipe.instruments[key];
                const options = palettes.instruments[key] || [];
                return (
                  <section
                    key={key}
                    className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900/60"
                  >
                    <div className="mb-2.5 flex items-center justify-between">
                      <h3 className="text-xs font-bold uppercase tracking-wide text-slate-700 dark:text-slate-200">
                        {label}
                      </h3>
                      <span className="text-[11px] text-slate-400">{activeList.length} selected</span>
                    </div>

                    {/* Active Chips */}
                    <div className="mb-3 flex flex-wrap gap-1.5">
                      {activeList.map(item => (
                        <span
                          key={item}
                          className="inline-flex items-center gap-1 rounded-full bg-sky-600 px-2.5 py-1 text-[11.5px] font-semibold text-white"
                        >
                          <span>{item}</span>
                          <button
                            type="button"
                            onClick={() => toggleRoleTag(key, item)}
                            className="rounded-full p-0.5 hover:bg-white/20"
                          >
                            <X className="h-3 w-3" />
                          </button>
                        </span>
                      ))}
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
                        className="min-w-[180px] flex-1 rounded-full border border-dashed border-slate-300 bg-transparent px-3 py-1 text-xs outline-none focus:border-sky-500 dark:border-slate-700"
                      />
                    </div>

                    {/* Curated Palette */}
                    <div className="flex flex-wrap gap-1.5">
                      {options.map(opt =>
                        renderPaletteChoice(opt, activeList.includes(opt.en), () => toggleRoleTag(key, opt.en))
                      )}
                    </div>
                  </section>
                );
              })}
            </div>
          )}

          {/* STEP 3: Hard Music Theory & Section Arrangement Builder */}
          {step === 3 && (
            <div className="space-y-4">
              <section className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900/60">
                <h3 className="mb-3 text-xs font-bold text-slate-800 dark:text-slate-100">
                  {t('musician.hardParamsTitle')}
                </h3>

                <div className="grid grid-cols-1 gap-4 md:grid-cols-2">
                  {/* BPM */}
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
                          className={`rounded-md px-2 py-0.5 text-[11px] font-medium ${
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

                  {/* Key & Meter */}
                  <div className="space-y-3">
                    <div>
                      <label className="block text-xs font-semibold">{t('studio.key')}</label>
                      <select
                        value={recipe.keyscale}
                        onChange={e => setRecipe({ ...recipe, keyscale: e.target.value })}
                        className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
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
                            className={`flex-1 rounded-lg border py-1 text-xs font-semibold ${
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

                  {/* Duration */}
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
                          className={`rounded-md px-2 py-0.5 text-[11px] font-medium ${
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

                  {/* Instrumental vs Vocal */}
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

              {/* Section Structure Editor */}
              <section className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900/60">
                <div className="mb-3 flex items-center justify-between">
                  <h3 className="text-xs font-bold text-slate-800 dark:text-slate-100">
                    {t('musician.sectionsTitle')}
                  </h3>
                  <button
                    type="button"
                    onClick={addSection}
                    className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-2.5 py-1 text-[11px] font-semibold text-white hover:bg-slate-800 dark:bg-sky-500/20 dark:text-sky-200"
                  >
                    <Plus className="h-3 w-3" />
                    <span>{t('musician.addSection')}</span>
                  </button>
                </div>

                <div className="space-y-2.5">
                  {recipe.sections.map((sec, idx) => (
                    <div
                      key={`${sec.tag}-${idx}`}
                      className="rounded-lg border border-slate-200 bg-slate-50 p-2.5 dark:border-slate-800 dark:bg-slate-950/60"
                    >
                      <div className="flex items-center gap-2">
                        <input
                          type="text"
                          value={sec.tag}
                          onChange={e => updateSection(idx, { tag: e.target.value })}
                          className="w-28 rounded-md border border-slate-200 bg-white px-2 py-1 text-xs font-bold dark:border-slate-700 dark:bg-slate-900"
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

          {/* STEP 4: Emotion, Dynamic Arc & Atmosphere */}
          {step === 4 && palettes && (
            <div className="space-y-4">
              {/* Style */}
              <section className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900/60">
                <label className="mb-1.5 block text-xs font-bold">{t('musician.styleLabel')}</label>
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

              {/* Emotion */}
              <section className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900/60">
                <label className="mb-1.5 block text-xs font-bold">{t('musician.emotionLabel')}</label>
                <input
                  type="text"
                  value={locale === 'zh-CN' ? recipe.emotion['zh-CN'] : recipe.emotion.en}
                  onChange={e =>
                    setRecipe({
                      ...recipe,
                      emotion: { ...recipe.emotion, [locale]: e.target.value },
                    })
                  }
                  className="mb-2.5 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                />
                <div className="flex flex-wrap gap-1.5">
                  {palettes.emotions.map(opt =>
                    renderPaletteChoice(opt, recipe.emotion.en === opt.en, () =>
                      setRecipe({ ...recipe, emotion: { en: opt.en, 'zh-CN': opt['zh-CN'] } })
                    )
                  )}
                </div>
              </section>

              {/* Dynamic Arc */}
              <section className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900/60">
                <label className="mb-1.5 block text-xs font-bold">{t('musician.arcLabel')}</label>
                <input
                  type="text"
                  value={locale === 'zh-CN' ? recipe.dynamic_arc['zh-CN'] : recipe.dynamic_arc.en}
                  onChange={e =>
                    setRecipe({
                      ...recipe,
                      dynamic_arc: { ...recipe.dynamic_arc, [locale]: e.target.value },
                    })
                  }
                  className="mb-2.5 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                />
                <div className="flex flex-wrap gap-1.5">
                  {palettes.dynamic_arcs.map(opt =>
                    renderPaletteChoice(opt, recipe.dynamic_arc.en === opt.en, () =>
                      setRecipe({ ...recipe, dynamic_arc: { en: opt.en, 'zh-CN': opt['zh-CN'] } })
                    )
                  )}
                </div>
              </section>

              {/* Atmosphere */}
              <section className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900/60">
                <label className="mb-1.5 block text-xs font-bold">{t('musician.atmoLabel')}</label>
                <input
                  type="text"
                  value={locale === 'zh-CN' ? recipe.atmosphere['zh-CN'] : recipe.atmosphere.en}
                  onChange={e =>
                    setRecipe({
                      ...recipe,
                      atmosphere: { ...recipe.atmosphere, [locale]: e.target.value },
                    })
                  }
                  className="mb-2.5 w-full rounded-lg border border-slate-200 bg-white px-3 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                />
                <div className="flex flex-wrap gap-1.5">
                  {palettes.atmospheres.map(opt =>
                    renderPaletteChoice(opt, recipe.atmosphere.en === opt.en, () =>
                      setRecipe({ ...recipe, atmosphere: { en: opt.en, 'zh-CN': opt['zh-CN'] } })
                    )
                  )}
                </div>
              </section>
            </div>
          )}

          {/* STEP 5: Mixing / Post-Production & Advanced Engine Options */}
          {step === 5 && palettes && (
            <div className="space-y-4">
              <section className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900/60">
                <h3 className="mb-2.5 text-xs font-bold">{t('musician.mixingTitle')}</h3>
                <div className="mb-3 flex flex-wrap gap-1.5">
                  {recipe.mixing_post.map(tag => (
                    <span
                      key={tag}
                      className="inline-flex items-center gap-1 rounded-full bg-violet-600 px-2.5 py-1 text-[11.5px] font-semibold text-white"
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
                    className="min-w-[180px] flex-1 rounded-full border border-dashed border-slate-300 bg-transparent px-3 py-1 text-xs outline-none focus:border-violet-500 dark:border-slate-700"
                  />
                </div>
                <div className="flex flex-wrap gap-1.5">
                  {palettes.mixing_post.map(opt =>
                    renderPaletteChoice(opt, recipe.mixing_post.includes(opt.en), () => toggleMixingTag(opt.en))
                  )}
                </div>
              </section>

              <section className="rounded-xl border border-slate-200 bg-white p-4 dark:border-slate-800 dark:bg-slate-900/60">
                <h3 className="mb-3 text-xs font-bold">{t('musician.engineAdv')}</h3>
                <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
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
                    <label className="block text-[11px] font-semibold text-slate-500">{t('musician.sampler')}</label>
                    <select
                      value={sampler}
                      onChange={e => setSampler(e.target.value)}
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-950"
                    >
                      <option value="midpoint">midpoint (default, balanced)</option>
                      <option value="euler16">euler16 (fast)</option>
                      <option value="euler50">euler50 (high detail)</option>
                      <option value="ab3">ab3 (smooth)</option>
                    </select>
                  </div>
                  <div>
                    <label className="block text-[11px] font-semibold text-slate-500">{t('studio.seed')}</label>
                    <input
                      type="number"
                      value={recipe.seed || ''}
                      onChange={e => setRecipe({ ...recipe, seed: Number(e.target.value) || 0 })}
                      className="mt-1 w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs font-mono dark:border-slate-700 dark:bg-slate-950"
                    />
                  </div>
                </div>

                <div className="mt-3 space-y-2">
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
              className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold disabled:opacity-40 dark:border-slate-700"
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

        {/* Right Persistent Live Bilingual Compiler & Action Panel */}
        <aside className="flex w-[380px] shrink-0 flex-col border-l border-slate-200 bg-white dark:border-slate-800 dark:bg-slate-900/70">
          <div className="border-b border-slate-200 p-4 dark:border-slate-800">
            <div className="flex items-start gap-2 min-w-0">
              <Disc3 className="mt-0.5 h-4 w-4 shrink-0 text-sky-500" />
              <div className="min-w-0 flex-1">
                <div className="truncate text-xs font-bold">{pickLocalized(recipe.name, locale)}</div>
                <div className="truncate font-mono text-[10.5px] text-slate-400">{recipe.id}</div>
              </div>
            </div>
            <div className="mt-2 flex flex-wrap gap-1.5 text-[11px] font-semibold">
              <span className="rounded-md bg-sky-500/10 px-2 py-0.5 text-sky-700 dark:text-sky-300">{recipe.bpm} BPM</span>
              <span className="rounded-md bg-violet-500/10 px-2 py-0.5 text-violet-700 dark:text-violet-300">{recipe.keyscale}</span>
              <span className="rounded-md bg-slate-100 px-2 py-0.5 text-slate-600 dark:bg-slate-800 dark:text-slate-300">{recipe.timesignature === 6 ? '6/8' : `${recipe.timesignature}/4`}</span>
              <span className="rounded-md bg-slate-100 px-2 py-0.5 text-slate-600 dark:bg-slate-800 dark:text-slate-300">{recipe.duration}s</span>
            </div>
          </div>

          <div className="min-h-0 flex-1 space-y-3 overflow-y-auto p-4">
            <div className="flex items-center justify-between">
              <span className="text-xs font-bold">{t('musician.livePreview')}</span>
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
              className="rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs leading-relaxed text-slate-700 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-200"
            >
              {activePrompt}
            </div>

            <div className="flex items-center justify-between">
              <span className="text-[11px] font-semibold text-slate-500">
                <Music2 className="mr-1 inline h-3 w-3" />
                [Section Cues / Lyrics]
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

            <pre className="max-h-40 overflow-y-auto whitespace-pre-wrap rounded-xl border border-slate-200 bg-slate-50 p-3 font-mono text-[11px] text-slate-600 dark:border-slate-800 dark:bg-slate-950 dark:text-slate-300">
              {activeLyrics || '[Instrumental]'}
            </pre>
          </div>

          <div className="space-y-2 border-t border-slate-200 p-4 dark:border-slate-800">
            <button
              type="button"
              data-testid="musician-generate-btn"
              disabled={submitting || state.busy}
              onClick={handleDirectGenerate}
              className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-sky-600 to-indigo-600 px-4 py-2.5 text-xs font-bold text-white shadow-sm hover:from-sky-500 hover:to-indigo-500 disabled:opacity-50"
            >
              {submitting || state.busy ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
              <span>{t('musician.generateNow')}</span>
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
