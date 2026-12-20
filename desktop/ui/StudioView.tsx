import React, { useMemo, useState } from 'react';
import {
  ArrowLeftRight,
  Download,
  FileMusic,
  FolderOpen,
  Heart,
  Library,
  Loader2,
  Lock,
  Mic,
  Music,
  Pause,
  Play,
  RotateCcw,
  Search,
  Settings,
  Sparkles,
  Trash2,
  X,
} from 'lucide-react';
import type {
  AppState,
  ComposerDraft,
  JobRecord,
  Locale,
  PlayableItem,
  TrackRecord,
} from './types';

interface StudioViewProps {
  state: AppState;
  locale: Locale;
  t: (key: string, values?: Record<string, string | number>) => string;
  draft: ComposerDraft;
  setDraft: React.Dispatch<React.SetStateAction<ComposerDraft>>;
  currentPlayable: PlayableItem | null;
  playing: boolean;
  onPlayItem: (item: PlayableItem, queue?: PlayableItem[], seekSeconds?: number) => void;
  onGenerate: () => void;
  onGoLibrary: () => void;
  onGoSettings: () => void;
  onFavorite: (id: string) => void;
  onDelete: (id: string) => void;
  onExport: (track: TrackRecord) => void;
  onRemix: (track: TrackRecord, lockSeed?: boolean) => void;
}

const QUICK_STARTERS: Array<{
  key: string;
  labelZh: string;
  labelEn: string;
  bpm: string;
  keyscale: string;
  prompt: string;
}> = [
  {
    key: '8bit-bgm',
    labelZh: '8-bit 游戏',
    labelEn: '8-bit BGM',
    bpm: '128',
    keyscale: 'C major',
    prompt:
      'Classic upbeat 8-bit chiptune video game background music with NES square wave lead melody, bouncy triangle wave bassline, and crisp noise percussion, instrumental.',
  },
  {
    key: 'lofi-chill',
    labelZh: 'Lofi 放松',
    labelEn: 'Lo-fi Chill',
    bpm: '76',
    keyscale: 'F major',
    prompt:
      'Late-night rain-drenched lo-fi ambient hip hop beat, muffled warm Rhodes maj7 chords with gentle tape flutter, soft vinyl crackle, hushed boom-bap snare, instrumental.',
  },
  {
    key: 'cyberpunk-synthwave',
    labelZh: '赛博合成器',
    labelEn: 'Synthwave',
    bpm: '104',
    keyscale: 'D minor',
    prompt:
      'Neon midnight cyberpunk dreamwave, lush analog Juno pads drifting through cavernous reverb, warm pulsing bass and hypnotic synth arpeggios, instrumental.',
  },
  {
    key: 'guofeng-traditional',
    labelZh: '国风古韵',
    labelEn: 'Guofeng',
    bpm: '72',
    keyscale: 'D major',
    prompt:
      'Misty Jiangnan bamboo courtyard ambient guofeng, resonant plucked guzheng harmonics, breathy airy xiao flute melody over warm low cello drone, instrumental.',
  },
  {
    key: 'cafe-jazz',
    labelZh: '咖啡馆爵士',
    labelEn: 'Café Jazz',
    bpm: '88',
    keyscale: 'B♭ major',
    prompt:
      'Smooth candlelit café jazz trio with warm felt piano improvisation, walking upright bass, and whisper-soft brushed snare drums, instrumental.',
  },
  {
    key: 'space-ambient',
    labelZh: '深空氛围',
    labelEn: 'Space Ambient',
    bpm: '64',
    keyscale: 'E minor',
    prompt:
      'Weightless deep-space orbital drift ambient soundscape, glacial granular glass pads morphing over warm sub-harmonic drones, no drums, cosmic stillness, instrumental.',
  },
];

const KEY_OPTIONS = [
  '',
  'C major',
  'G major',
  'D major',
  'F major',
  'A major',
  'B♭ major',
  'A minor',
  'D minor',
  'E minor',
  'C minor',
  'F# minor',
];

const SECTION_TAGS = ['[Intro]', '[Verse 1]', '[Pre-Chorus]', '[Chorus]', '[Bridge]', '[Outro]'];

const LYRICS_SKELETONS: Array<{
  id: 'zh' | 'en' | 'ja';
  labelKey: string;
  lang: string;
  text: string;
}> = [
  {
    id: 'zh',
    labelKey: 'studio.skeletonZh',
    lang: 'zh',
    text: `[Intro - Soft Piano, Gentle Strings]

[Verse 1 - Tender Vocal, Sparse Accompaniment]
夜风轻拂过安静的窗台
远处灯火像星辰慢慢铺开

[Chorus - Full Band Swell, Emotional Vocal]
把所有未说完的心事唱给未来
在旋律里重逢不再怕人海徘徊

[Outro - Soft Fade]`,
  },
  {
    id: 'en',
    labelKey: 'studio.skeletonEn',
    lang: 'en',
    text: `[Intro - Shimmering Synth Arpeggio, Soft Kick]

[Verse 1 - Expressive Lead Vocal, Warm Bass]
City lights are melting into silver rain
Every midnight echo softly calls your name

[Chorus - Full Arrangement, Stacked Harmonies]
Stay with me until the neon fades to gold
Dancing on the skyline, never growing old

[Outro - Clean Tail]`,
  },
  {
    id: 'ja',
    labelKey: 'studio.skeletonJa',
    lang: 'ja',
    text: `[Intro - Bright Guitar Riff, Energetic Piano]

[Verse 1 - Clear Vocal, Driving Rhythm]
青い空の向こうへ走り出すよ
胸の奥で鳴り響くメロディー

[Chorus - Explosive Band, Soaring Vocal]
止まらない夢を抱きしめたまま
光の先へ今すぐ飛び立とう

[Outro - Crash Cymbal Finish]`,
  },
];

export function StudioView({
  state,
  locale,
  t,
  draft,
  setDraft,
  currentPlayable,
  playing,
  onPlayItem,
  onGenerate,
  onGoLibrary,
  onGoSettings,
  onFavorite,
  onDelete,
  onExport,
  onRemix,
}: StudioViewProps) {
  const [search, setSearch] = useState('');
  const [onlyFav, setOnlyFav] = useState(false);
  const [abcTrack, setAbcTrack] = useState<TrackRecord | null>(null);

  const activeGenJob: JobRecord | undefined = state.jobs.find(
    j => j.kind === 'generate' && (j.status === 'running' || j.status === 'queued')
  );

  const filteredTracks = useMemo(() => {
    const q = search.trim().toLowerCase();
    return state.tracks.filter(tr => {
      if (onlyFav && !tr.favorite) return false;
      if (!q) return true;
      return (
        tr.title.toLowerCase().includes(q) ||
        tr.prompt.toLowerCase().includes(q) ||
        (tr.genre_key || '').toLowerCase().includes(q)
      );
    });
  }, [state.tracks, search, onlyFav]);

  const queueItems: PlayableItem[] = useMemo(
    () =>
      filteredTracks.map(tr => {
        const partner = tr.batch_id
          ? filteredTracks.find(other => other.batch_id === tr.batch_id && other.id !== tr.id)
          : undefined;
        return {
          id: `track:${tr.id}`,
          title: tr.title,
          subtitle: `${tr.bpm || tr.plan?.bpm || '?'} BPM · ${tr.keyscale || tr.plan?.keyscale || 'Auto'} · seed ${tr.seed ?? '?'}`,
          audioPath: tr.audio_path,
          accent: '#38bdf8',
          partnerId: partner ? `track:${partner.id}` : undefined,
        };
      }),
    [filteredTracks]
  );

  // Group shared batch_id tracks into Suno-style Dual-Take Pair Cards
  const trackGroups = useMemo(() => {
    const groups: Array<{
      key: string;
      batchId: string | null;
      items: Array<{ track: TrackRecord; index: number }>;
    }> = [];
    const batchMap = new Map<string, number>();
    filteredTracks.forEach((tr, idx) => {
      if (tr.batch_id) {
        const existingIdx = batchMap.get(tr.batch_id);
        if (existingIdx !== undefined) {
          groups[existingIdx].items.push({ track: tr, index: idx });
          return;
        }
        batchMap.set(tr.batch_id, groups.length);
        groups.push({ key: `batch:${tr.batch_id}`, batchId: tr.batch_id, items: [{ track: tr, index: idx }] });
      } else {
        groups.push({ key: `single:${tr.id}`, batchId: null, items: [{ track: tr, index: idx }] });
      }
    });
    return groups;
  }, [filteredTracks]);

  function insertSectionTag(tag: string) {
    setDraft(prev => ({
      ...prev,
      lyrics: prev.lyrics ? `${prev.lyrics.trimEnd()}\n\n${tag}\n` : `${tag}\n`,
    }));
  }

  const canGenerate = Boolean(draft.prompt.trim()) && !activeGenJob;
  const renderedSec = activeGenJob?.progress?.rendered_seconds || 0;
  const targetSec = activeGenJob?.progress?.target_seconds || draft.duration || 30;
  const pct = targetSec > 0 ? Math.min(100, Math.round((renderedSec / targetSec) * 100)) : 0;

  return (
    <div data-testid="studio-view" className="mx-auto flex h-full w-full max-w-[1440px] flex-1 gap-5 overflow-hidden p-5">
      {/* Left: Composer panel (sticky header + scrollable body + pinned bottom CTA) */}
      <section className="flex w-[440px] shrink-0 flex-col overflow-hidden rounded-2xl border border-slate-200 bg-white shadow-sm dark:border-slate-800 dark:bg-slate-900">
        <div className="flex shrink-0 items-start justify-between gap-2 border-b border-slate-100 px-5 py-3.5 dark:border-slate-800/80">
          <div>
            <h1 className="text-base font-bold text-slate-900 dark:text-slate-100">{t('studio.title')}</h1>
            <p className="mt-0.5 text-[11.5px] text-slate-500 dark:text-slate-400">{t('studio.subtitle')}</p>
          </div>
          <button
            type="button"
            onClick={onGoLibrary}
            className="inline-flex shrink-0 items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-medium text-slate-700 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <Library className="h-3.5 w-3.5 text-violet-500" />
            <span>{t('studio.goLibrary')}</span>
          </button>
        </div>

        <div className="flex-1 overflow-y-auto px-5 py-3.5">
        {/* Quick starter chips */}
        <div className="mb-3">
          <div className="mb-1.5 text-[11px] font-medium text-slate-500 dark:text-slate-400">
            {t('studio.quickStyles')}
          </div>
          <div className="flex flex-wrap gap-1.5">
            {QUICK_STARTERS.map(s => (
              <button
                key={s.key}
                type="button"
                data-testid={`chip-starter-${s.key}`}
                onClick={() =>
                  setDraft(prev => ({
                    ...prev,
                    title: locale === 'zh-CN' ? s.labelZh : s.labelEn,
                    prompt: s.prompt,
                    bpm: s.bpm,
                    keyscale: s.keyscale,
                    instrumental: true,
                    lyrics: '',
                    genre_key: s.key,
                  }))
                }
                className="rounded-full border border-slate-200 bg-slate-50 px-2.5 py-1 text-[11.5px] font-medium text-slate-700 transition hover:border-sky-400 hover:bg-sky-50 hover:text-sky-700 dark:border-slate-700 dark:bg-slate-800/70 dark:text-slate-300 dark:hover:border-sky-500/60 dark:hover:bg-sky-500/15 dark:hover:text-sky-300"
              >
                {locale === 'zh-CN' ? s.labelZh : s.labelEn}
              </button>
            ))}
          </div>
        </div>

        {/* Track title */}
        <div className="mb-3">
          <label className="mb-1 block text-xs font-medium text-slate-700 dark:text-slate-300">
            {t('studio.trackTitle')}
          </label>
          <input
            type="text"
            data-testid="input-track-title"
            value={draft.title}
            onChange={e => setDraft(prev => ({ ...prev, title: e.target.value }))}
            placeholder={t('studio.trackTitlePlaceholder')}
            className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs text-slate-900 placeholder:text-slate-400 focus:border-sky-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:focus:border-sky-400"
          />
        </div>

        {/* Prompt */}
        <div className="mb-3">
          <div className="mb-1 flex items-center justify-between">
            <label className="text-xs font-medium text-slate-700 dark:text-slate-300">
              {t('studio.promptLabel')}
            </label>
            <span className="font-mono text-[10.5px] text-slate-400">{draft.prompt.length} / 2000</span>
          </div>
          <textarea
            rows={3}
            data-testid="input-prompt"
            value={draft.prompt}
            onChange={e => setDraft(prev => ({ ...prev, prompt: e.target.value }))}
            placeholder={t('studio.promptPlaceholder')}
            className="w-full resize-y rounded-xl border border-slate-200 bg-slate-50 p-3 text-xs leading-relaxed text-slate-900 placeholder:text-slate-400 focus:border-sky-500 focus:bg-white focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100 dark:focus:border-sky-400"
          />
        </div>

        {/* Instrumental / Vocal mode */}
        <div className="mb-3 flex rounded-xl border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-slate-950">
          <button
            type="button"
            data-testid="btn-mode-instrumental"
            onClick={() => setDraft(prev => ({ ...prev, instrumental: true }))}
            className={`flex flex-1 items-center justify-center gap-1.5 rounded-lg py-1.5 text-xs font-medium transition ${
              draft.instrumental
                ? 'bg-white text-slate-900 shadow-xs dark:bg-slate-800 dark:text-white'
                : 'text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200'
            }`}
          >
            <Music className="h-3.5 w-3.5" />
            <span>{t('studio.modeInstrumental')}</span>
          </button>
          <button
            type="button"
            data-testid="btn-mode-vocal"
            onClick={() => setDraft(prev => ({ ...prev, instrumental: false }))}
            className={`flex flex-1 items-center justify-center gap-1.5 rounded-lg py-1.5 text-xs font-medium transition ${
              !draft.instrumental
                ? 'bg-white text-slate-900 shadow-xs dark:bg-slate-800 dark:text-white'
                : 'text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-200'
            }`}
          >
            <Mic className="h-3.5 w-3.5" />
            <span>{t('studio.modeVocal')}</span>
          </button>
        </div>

        {/* Lyrics editor when Vocal mode */}
        {!draft.instrumental && (
          <div className="mb-3 space-y-2 rounded-xl border border-rose-500/20 bg-rose-500/[0.03] p-2.5 dark:border-rose-500/25 dark:bg-rose-950/15">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label className="text-xs font-semibold text-slate-700 dark:text-slate-200">
                {t('studio.lyricsLabel')}
              </label>
              <div className="flex items-center gap-1.5">
                <span className="text-[11px] text-slate-500 dark:text-slate-400">{t('studio.vocalLanguage')}</span>
                <select
                  data-testid="select-vocal-language"
                  value={draft.language}
                  onChange={e => setDraft(prev => ({ ...prev, language: e.target.value }))}
                  className="rounded-lg border border-slate-200 bg-white px-2 py-0.5 text-[11px] font-semibold dark:border-slate-700 dark:bg-slate-900"
                >
                  <option value="">{t('studio.vocalLangAuto')}</option>
                  <option value="zh">中文 (zh)</option>
                  <option value="en">English (en)</option>
                  <option value="ja">日本語 (ja)</option>
                  <option value="ko">한국어 (ko)</option>
                </select>
              </div>
            </div>

            {/* One-click Lyrics Skeleton Templates */}
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="text-[10.5px] font-medium text-slate-500 dark:text-slate-400">
                {t('studio.lyricsSkeletons')}:
              </span>
              {LYRICS_SKELETONS.map(sk => (
                <button
                  key={sk.id}
                  type="button"
                  data-testid={`btn-skeleton-${sk.id}`}
                  onClick={() =>
                    setDraft(prev => ({
                      ...prev,
                      lyrics: sk.text,
                      language: sk.lang,
                      duration: Math.max(prev.duration || 30, 40),
                    }))
                  }
                  className="rounded-md border border-rose-300/60 bg-white px-2 py-0.5 text-[10.5px] font-semibold text-rose-700 transition hover:bg-rose-50 dark:border-rose-500/35 dark:bg-slate-900 dark:text-rose-300 dark:hover:bg-rose-500/15"
                >
                  {t(sk.labelKey)}
                </button>
              ))}
            </div>

            <div className="flex flex-wrap gap-1">
              {SECTION_TAGS.map(tag => (
                <button
                  key={tag}
                  type="button"
                  onClick={() => insertSectionTag(tag)}
                  className="rounded-md bg-slate-100 px-1.5 py-0.5 font-mono text-[10.5px] text-slate-600 hover:bg-sky-100 hover:text-sky-700 dark:bg-slate-800 dark:text-slate-300 dark:hover:bg-sky-500/20"
                >
                  +{tag}
                </button>
              ))}
            </div>
            <textarea
              rows={5}
              data-testid="input-lyrics"
              value={draft.lyrics}
              onChange={e => setDraft(prev => ({ ...prev, lyrics: e.target.value }))}
              placeholder={t('studio.lyricsPlaceholder')}
              className="w-full resize-y rounded-xl border border-slate-200 bg-white p-2.5 font-mono text-xs text-slate-900 placeholder:text-slate-400 focus:border-sky-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950 dark:text-slate-100"
            />
            <div className="text-[10.5px] text-slate-500 dark:text-slate-400">{t('studio.lyricsHint')}</div>
          </div>
        )}

        {/* Musical parameters */}
        <div className="mb-4 space-y-3 rounded-xl border border-slate-200 bg-slate-50/70 p-3 dark:border-slate-800 dark:bg-slate-950/60">
          <div>
            <div className="mb-1 flex items-center justify-between text-xs">
              <span className="font-medium text-slate-700 dark:text-slate-300">{t('studio.duration')}</span>
              <span className="font-mono font-semibold text-sky-600 dark:text-sky-400">{draft.duration}s</span>
            </div>
            <input
              type="range"
              min={15}
              max={180}
              step={5}
              value={draft.duration}
              onChange={e => setDraft(prev => ({ ...prev, duration: Number(e.target.value) }))}
              className="h-1.5 w-full cursor-pointer accent-sky-500"
            />
          </div>

          <div className="grid grid-cols-3 gap-2">
            <div>
              <label className="mb-1 block text-[11px] text-slate-500 dark:text-slate-400">{t('studio.bpm')}</label>
              <input
                type="number"
                min={40}
                max={220}
                value={draft.bpm}
                onChange={e => setDraft(prev => ({ ...prev, bpm: e.target.value }))}
                placeholder={t('studio.bpmAuto')}
                className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
              />
            </div>
            <div>
              <label className="mb-1 block text-[11px] text-slate-500 dark:text-slate-400">{t('studio.key')}</label>
              <select
                value={draft.keyscale}
                onChange={e => setDraft(prev => ({ ...prev, keyscale: e.target.value }))}
                className="w-full rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
              >
                {KEY_OPTIONS.map(k => (
                  <option key={k || 'auto'} value={k}>
                    {k || t('studio.keyAuto')}
                  </option>
                ))}
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[11px] text-slate-500 dark:text-slate-400">{t('studio.meter')}</label>
              <select
                value={draft.timesignature}
                onChange={e => setDraft(prev => ({ ...prev, timesignature: Number(e.target.value) }))}
                className="w-full rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
              >
                <option value={4}>4/4</option>
                <option value={3}>3/4</option>
                <option value={6}>6/8</option>
              </select>
            </div>
          </div>

          <div className="grid grid-cols-2 gap-2">
            <div>
              <label className="mb-1 block text-[11px] text-slate-500 dark:text-slate-400">{t('studio.format')}</label>
              <select
                value={draft.format}
                onChange={e => setDraft(prev => ({ ...prev, format: e.target.value as 'mp3' | 'flac' | 'wav' }))}
                className="w-full rounded-lg border border-slate-200 bg-white px-2 py-1.5 text-xs uppercase dark:border-slate-700 dark:bg-slate-900"
              >
                <option value="mp3">MP3 (48kHz / 320k)</option>
                <option value="flac">FLAC (Lossless)</option>
                <option value="wav">WAV (PCM)</option>
              </select>
            </div>
            <div>
              <label className="mb-1 block text-[11px] text-slate-500 dark:text-slate-400">{t('studio.seed')}</label>
              <input
                type="number"
                value={draft.seed}
                onChange={e => setDraft(prev => ({ ...prev, seed: e.target.value }))}
                placeholder={t('studio.seedAuto')}
                className="w-full rounded-lg border border-slate-200 bg-white px-2.5 py-1.5 text-xs dark:border-slate-700 dark:bg-slate-900"
              />
            </div>
          </div>

          <label className="flex cursor-pointer items-center gap-2 text-xs text-slate-600 dark:text-slate-300">
            <input
              type="checkbox"
              data-testid="toggle-abc"
              checked={draft.abc}
              onChange={e => setDraft(prev => ({ ...prev, abc: e.target.checked }))}
              className="rounded accent-sky-500"
            />
            <span>{t('studio.abc')}</span>
          </label>
        </div>

        {/* Engine hint if not ready */}
        {!state.setup.ready_to_generate && (
          <div className="mb-3 rounded-xl border border-amber-300/60 bg-amber-50 p-3 text-xs text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
            <p className="leading-relaxed">{t('studio.engineNotReadyHint')}</p>
            <div className="mt-2 flex gap-2">
              <button
                type="button"
                onClick={onGoSettings}
                className="inline-flex items-center gap-1 rounded-lg bg-amber-500 px-2.5 py-1 text-[11.5px] font-semibold text-white hover:bg-amber-400"
              >
                <Settings className="h-3 w-3" />
                {t('studio.goSettings')}
              </button>
              <button
                type="button"
                onClick={onGoLibrary}
                className="inline-flex items-center gap-1 rounded-lg border border-amber-400/50 px-2.5 py-1 text-[11.5px] font-medium hover:bg-amber-500/15"
              >
                {t('studio.goLibrary')}
              </button>
            </div>
          </div>
        )}

        </div>

        {/* Pinned Primary Generate CTA with Suno-style ×2 Take Selector */}
        <div className="shrink-0 space-y-2 border-t border-slate-100 bg-white px-5 py-3 dark:border-slate-800/80 dark:bg-slate-900">
          <div className="flex items-center justify-between gap-2 text-[11px]">
            <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 dark:border-slate-800 dark:bg-slate-950">
              {([1, 2, 4] as const).map(cnt => (
                <button
                  key={cnt}
                  type="button"
                  data-testid={`studio-takes-${cnt}`}
                  onClick={() => setDraft(prev => ({ ...prev, take_count: cnt }))}
                  className={`rounded-md px-2 py-0.5 font-mono text-[10.5px] font-bold transition ${
                    draft.take_count === cnt
                      ? 'bg-sky-600 text-white'
                      : 'text-slate-600 hover:text-slate-900 dark:text-slate-400'
                  }`}
                >
                  ×{cnt}
                </button>
              ))}
            </div>
            {draft.take_count > 1 && (
              <div className="inline-flex flex-1 rounded-lg border border-slate-200 bg-slate-100 p-0.5 dark:border-slate-800 dark:bg-slate-950">
                <button
                  type="button"
                  onClick={() => setDraft(prev => ({ ...prev, take_strategy: 'twin-seeds' }))}
                  className={`flex-1 rounded-md px-1.5 py-0.5 text-[10px] font-bold transition ${
                    draft.take_strategy === 'twin-seeds'
                      ? 'bg-slate-900 text-white dark:bg-slate-700'
                      : 'text-slate-500'
                  }`}
                >
                  {t('studio.takeStrategyTwin')}
                </button>
                <button
                  type="button"
                  onClick={() => setDraft(prev => ({ ...prev, take_strategy: 'safe-vs-creative' }))}
                  className={`flex-1 rounded-md px-1.5 py-0.5 text-[10px] font-bold transition ${
                    draft.take_strategy === 'safe-vs-creative' ? 'bg-amber-600 text-white' : 'text-slate-500'
                  }`}
                >
                  {t('studio.takeStrategySafeCreative')}
                </button>
              </div>
            )}
          </div>
          <button
            type="button"
            data-testid="btn-generate"
            disabled={!canGenerate}
            onClick={onGenerate}
            className="flex w-full items-center justify-center gap-2 rounded-xl bg-gradient-to-r from-sky-500 to-indigo-500 py-2.5 text-sm font-semibold text-white shadow-md transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-45"
          >
            {activeGenJob ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
            <span>
              {activeGenJob
                ? t('studio.generatingBtn')
                : draft.take_count > 1
                  ? t('studio.generateTakesBtn', { count: draft.take_count })
                  : t('studio.generateBtn')}
            </span>
          </button>
        </div>
      </section>

      {/* Right: Active Generation + My Tracks */}
      <section className="flex min-w-0 flex-1 flex-col gap-4 overflow-hidden">
        {/* Active generation progress banner */}
        {activeGenJob && (
          <div
            data-testid="active-generation-card"
            className="shrink-0 rounded-2xl border border-sky-400/40 bg-gradient-to-r from-sky-500/10 via-indigo-500/10 to-violet-500/10 p-4"
          >
            <div className="flex items-center justify-between gap-3">
              <div className="flex items-center gap-2.5">
                <Loader2 className="h-4 w-4 animate-spin text-sky-500" />
                <span className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  {t('studio.activeJob')}: {activeGenJob.label}
                </span>
              </div>
              <span className="font-mono text-xs text-sky-600 dark:text-sky-400">
                {activeGenJob.message || `${pct}%`}
              </span>
            </div>
            <div className="mt-2.5 h-2 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
              <div
                className="h-full rounded-full bg-gradient-to-r from-sky-500 to-violet-500 transition-all duration-300"
                style={{ width: `${Math.max(8, pct)}%` }}
              />
            </div>
            {activeGenJob.plan?.caption && (
              <div className="mt-2.5 rounded-xl bg-white/70 p-2.5 text-xs text-slate-600 dark:bg-slate-900/70 dark:text-slate-300">
                <span className="font-semibold text-sky-600 dark:text-sky-400">
                  {t('studio.planPreview')} ({activeGenJob.plan.bpm} BPM · {activeGenJob.plan.keyscale}):
                </span>{' '}
                {activeGenJob.plan.caption}
              </div>
            )}
          </div>
        )}

        {/* My Tracks Library Card */}
        <div className="flex min-h-0 flex-1 flex-col rounded-2xl border border-slate-200 bg-white p-5 shadow-sm dark:border-slate-800 dark:bg-slate-900">
          <div className="mb-4 flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2">
              <h2 className="text-base font-bold text-slate-900 dark:text-slate-100">{t('studio.myTracks')}</h2>
              <span className="rounded-full bg-slate-100 px-2 py-0.5 font-mono text-xs text-slate-600 dark:bg-slate-800 dark:text-slate-300">
                {state.tracks.length}
              </span>
            </div>

            <div className="flex items-center gap-2">
              <div className="relative">
                <Search className="pointer-events-none absolute top-2 left-2.5 h-3.5 w-3.5 text-slate-400" />
                <input
                  type="text"
                  value={search}
                  onChange={e => setSearch(e.target.value)}
                  placeholder={t('studio.searchPlaceholder')}
                  className="w-52 rounded-lg border border-slate-200 bg-slate-50 py-1.5 pr-3 pl-8 text-xs focus:border-sky-500 focus:outline-none dark:border-slate-700 dark:bg-slate-950"
                />
              </div>
              <button
                type="button"
                onClick={() => setOnlyFav(f => !f)}
                className={`inline-flex items-center gap-1 rounded-lg border px-2.5 py-1.5 text-xs font-medium transition ${
                  onlyFav
                    ? 'border-rose-400 bg-rose-500/15 text-rose-600 dark:text-rose-300'
                    : 'border-slate-200 text-slate-600 hover:bg-slate-50 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800'
                }`}
              >
                <Heart className={`h-3.5 w-3.5 ${onlyFav ? 'fill-current' : ''}`} />
                <span>{onlyFav ? t('studio.filterFav') : t('studio.filterAll')}</span>
              </button>
            </div>
          </div>

          {/* Track list */}
          {filteredTracks.length === 0 ? (
            <div className="flex flex-1 flex-col items-center justify-center rounded-xl border border-dashed border-slate-200 p-10 text-center dark:border-slate-800">
              <div className="mb-3 flex h-12 w-12 items-center justify-center rounded-2xl bg-sky-500/10 text-sky-500">
                <Music className="h-6 w-6" />
              </div>
              <div className="text-sm font-semibold text-slate-800 dark:text-slate-200">
                {t('studio.emptyTracksTitle')}
              </div>
              <p className="mt-1 max-w-sm text-xs text-slate-500 dark:text-slate-400">
                {t('studio.emptyTracksDesc')}
              </p>
              <button
                type="button"
                onClick={onGoLibrary}
                className="mt-4 inline-flex items-center gap-1.5 rounded-xl bg-slate-900 px-4 py-2 text-xs font-semibold text-white hover:bg-slate-800 dark:bg-sky-500 dark:hover:bg-sky-400"
              >
                <Library className="h-3.5 w-3.5" />
                {t('studio.goLibrary')}
              </button>
            </div>
          ) : (
            <div className="flex-1 space-y-3 overflow-y-auto pr-1">
              {trackGroups.map(group => {
                const isPair = group.items.length > 1;
                const firstTrack = group.items[0].track;
                const secondTrack = isPair ? group.items[1].track : null;
                return (
                  <div
                    key={group.key}
                    data-testid={isPair ? `batch-pair-${group.batchId}` : undefined}
                    className={
                      isPair
                        ? 'rounded-2xl border border-sky-500/30 bg-sky-500/[0.03] p-2.5 dark:border-sky-500/25 dark:bg-sky-950/20'
                        : ''
                    }
                  >
                    {isPair && (
                      <div className="mb-2 flex flex-wrap items-center justify-between gap-2 px-1">
                        <div className="flex items-center gap-2 min-w-0">
                          <span className="rounded-md bg-sky-500/15 px-2 py-0.5 font-mono text-[10px] font-extrabold text-sky-700 dark:text-sky-300">
                            {t('studio.batchCompare')} · ×{group.items.length}
                          </span>
                          <span className="truncate text-xs font-bold text-slate-800 dark:text-slate-100">
                            {firstTrack.base_title || firstTrack.title}
                          </span>
                          {firstTrack.user_direction && (
                            <span className="truncate rounded bg-amber-500/15 px-1.5 py-0.5 text-[10px] font-medium text-amber-700 dark:text-amber-300">
                              ✦ {firstTrack.user_direction}
                            </span>
                          )}
                        </div>
                        {secondTrack && (
                          <button
                            type="button"
                            data-testid="btn-batch-swap-ab"
                            onClick={() => {
                              const playingA = currentPlayable?.id === `track:${firstTrack.id}`;
                              const targetIdx = playingA ? group.items[1].index : group.items[0].index;
                              onPlayItem(queueItems[targetIdx], queueItems, playingA ? -1 : 0);
                            }}
                            className="inline-flex items-center gap-1 rounded-lg border border-violet-400/40 bg-violet-500/15 px-2 py-0.5 text-[10.5px] font-bold text-violet-700 hover:bg-violet-500/25 dark:text-violet-300"
                          >
                            <ArrowLeftRight className="h-3 w-3" />
                            <span>{t('studio.swapTakeAB')}</span>
                          </button>
                        )}
                      </div>
                    )}

                    <div className={isPair ? 'space-y-2' : ''}>
                      {group.items.map(({ track: tr, index: i }) => {
                        const playId = `track:${tr.id}`;
                        const isThisPlaying = currentPlayable?.id === playId && playing;
                        const isThisSelected = currentPlayable?.id === playId;
                        const variantLabel =
                          tr.take_variant === 'safe'
                            ? t('studio.variantSafe')
                            : tr.take_variant === 'creative'
                              ? t('studio.variantCreative')
                              : isPair
                                ? t('studio.variantTwin')
                                : null;
                        return (
                          <div
                            key={tr.id}
                            data-testid={`track-card-${i}`}
                            className={`group rounded-xl border p-3.5 transition ${
                              isThisSelected
                                ? 'border-sky-500/60 bg-sky-50/50 dark:border-sky-500/50 dark:bg-sky-500/10'
                                : 'border-slate-200 bg-slate-50/60 hover:border-slate-300 dark:border-slate-800 dark:bg-slate-950/60 dark:hover:border-slate-700'
                            }`}
                          >
                            <div className="flex items-start gap-3">
                              <button
                                type="button"
                                data-testid={`btn-play-track-${i}`}
                                onClick={() => onPlayItem(queueItems[i], queueItems)}
                                className="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-sky-500 text-white shadow-xs transition hover:bg-sky-400"
                              >
                                {isThisPlaying ? <Pause className="h-4 w-4" /> : <Play className="ml-0.5 h-4 w-4" />}
                              </button>

                              <div className="min-w-0 flex-1">
                                <div className="flex items-center justify-between gap-2">
                                  <div className="flex items-center gap-1.5 min-w-0">
                                    {tr.take_label && (
                                      <span className="shrink-0 rounded bg-slate-900 px-1.5 py-0.5 font-mono text-[10px] font-bold text-white dark:bg-sky-500/20 dark:text-sky-200">
                                        {tr.take_label}
                                      </span>
                                    )}
                                    {variantLabel && (
                                      <span
                                        className={`shrink-0 rounded px-1.5 py-0.5 text-[10px] font-bold ${
                                          tr.take_variant === 'creative'
                                            ? 'bg-amber-500/15 text-amber-700 dark:text-amber-300'
                                            : 'bg-emerald-500/15 text-emerald-700 dark:text-emerald-300'
                                        }`}
                                      >
                                        {variantLabel}
                                      </span>
                                    )}
                                    <div className="truncate text-sm font-semibold text-slate-900 dark:text-slate-100">
                                      {tr.title}
                                    </div>
                                  </div>
                                  <div className="flex shrink-0 items-center gap-1">
                                    <button
                                      type="button"
                                      data-testid={`btn-fav-track-${i}`}
                                      onClick={() => onFavorite(tr.id)}
                                      className={`rounded-lg p-1.5 transition ${
                                        tr.favorite
                                          ? 'text-rose-500'
                                          : 'text-slate-400 hover:bg-slate-200/70 dark:hover:bg-slate-800'
                                      }`}
                                    >
                                      <Heart className={`h-3.5 w-3.5 ${tr.favorite ? 'fill-current' : ''}`} />
                                    </button>
                                    {tr.seed != null && (
                                      <button
                                        type="button"
                                        onClick={() => onRemix(tr, true)}
                                        title={t('studio.lockSeed')}
                                        className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-medium text-sky-600 hover:bg-sky-500/15 dark:text-sky-300"
                                      >
                                        <Lock className="h-3 w-3" />
                                        {t('studio.lockSeed')}
                                      </button>
                                    )}
                                    <button
                                      type="button"
                                      onClick={() => onRemix(tr, false)}
                                      title={t('studio.remix')}
                                      className="inline-flex items-center gap-1 rounded-lg px-2 py-1 text-[11px] font-medium text-slate-600 hover:bg-slate-200/70 dark:text-slate-300 dark:hover:bg-slate-800"
                                    >
                                      <RotateCcw className="h-3 w-3" />
                                      {t('studio.remix')}
                                    </button>
                                    {tr.score_abc && (
                                      <button
                                        type="button"
                                        onClick={() => setAbcTrack(tr)}
                                        title={t('studio.abcModalTitle')}
                                        className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-200/70 dark:text-slate-400 dark:hover:bg-slate-800"
                                      >
                                        <FileMusic className="h-3.5 w-3.5" />
                                      </button>
                                    )}
                                    <button
                                      type="button"
                                      data-testid={`btn-export-track-${i}`}
                                      onClick={() => onExport(tr)}
                                      title={t('studio.export')}
                                      className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-200/70 dark:text-slate-400 dark:hover:bg-slate-800"
                                    >
                                      <Download className="h-3.5 w-3.5" />
                                    </button>
                                    <button
                                      type="button"
                                      onClick={() => window.aceStudio.reveal(tr.audio_path)}
                                      title={t('studio.reveal')}
                                      className="rounded-lg p-1.5 text-slate-500 hover:bg-slate-200/70 dark:text-slate-400 dark:hover:bg-slate-800"
                                    >
                                      <FolderOpen className="h-3.5 w-3.5" />
                                    </button>
                                    <button
                                      type="button"
                                      data-testid={`btn-delete-track-${i}`}
                                      onClick={() => onDelete(tr.id)}
                                      title={t('studio.delete')}
                                      className="rounded-lg p-1.5 text-slate-400 hover:bg-rose-500/15 hover:text-rose-500"
                                    >
                                      <Trash2 className="h-3.5 w-3.5" />
                                    </button>
                                  </div>
                                </div>

                                <p className="mt-1 line-clamp-2 text-xs text-slate-600 dark:text-slate-400">
                                  {tr.prompt}
                                </p>

                                <div className="mt-2 flex flex-wrap items-center gap-1.5 font-mono text-[10.5px] text-slate-500 dark:text-slate-400">
                                  <span className="rounded bg-slate-200/70 px-1.5 py-0.5 uppercase dark:bg-slate-800">
                                    {tr.format}
                                  </span>
                                  <span className="rounded bg-slate-200/70 px-1.5 py-0.5 dark:bg-slate-800">
                                    {tr.duration_seconds ?? tr.duration}s
                                  </span>
                                  {(tr.bpm || tr.plan?.bpm) && (
                                    <span className="rounded bg-slate-200/70 px-1.5 py-0.5 dark:bg-slate-800">
                                      {tr.bpm || tr.plan?.bpm} BPM
                                    </span>
                                  )}
                                  {(tr.keyscale || tr.plan?.keyscale) && (
                                    <span className="rounded bg-slate-200/70 px-1.5 py-0.5 dark:bg-slate-800">
                                      {tr.keyscale || tr.plan?.keyscale}
                                    </span>
                                  )}
                                  {tr.elapsed_seconds != null && (
                                    <span className="rounded bg-emerald-500/15 px-1.5 py-0.5 text-emerald-700 dark:text-emerald-300">
                                      {tr.elapsed_seconds}s gen
                                    </span>
                                  )}
                                  {tr.seed != null && (
                                    <span className="rounded bg-slate-200/70 px-1.5 py-0.5 dark:bg-slate-800">
                                      seed {tr.seed}
                                    </span>
                                  )}
                                </div>
                              </div>
                            </div>
                          </div>
                        );
                      })}
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </div>
      </section>

      {/* ABC Score modal */}
      {abcTrack && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-6 backdrop-blur-xs">
          <div className="flex max-h-[80vh] w-full max-w-2xl flex-col rounded-2xl border border-slate-200 bg-white p-5 shadow-2xl dark:border-slate-700 dark:bg-slate-900">
            <div className="mb-3 flex items-center justify-between">
              <h3 className="text-sm font-bold">
                {t('studio.abcModalTitle')} · {abcTrack.title}
              </h3>
              <button
                type="button"
                onClick={() => setAbcTrack(null)}
                className="rounded-lg p-1 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <pre className="flex-1 overflow-auto rounded-xl bg-slate-950 p-4 font-mono text-xs text-emerald-300">
              {abcTrack.score_abc}
            </pre>
          </div>
        </div>
      )}
    </div>
  );
}
