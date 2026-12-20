import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AudioLines,
  CheckCircle2,
  Languages,
  Library,
  Loader2,
  Moon,
  Settings,
  Sparkles,
  Sun,
  TriangleAlert,
  Wand2,
  X,
} from 'lucide-react';
import { LibraryView } from './LibraryView';
import { MusicianModeView } from './MusicianModeView';
import { PlayerDock } from './PlayerDock';
import { SettingsView } from './SettingsView';
import { StudioView } from './StudioView';
import { createTranslator, pickLocalized } from './i18n';
import type {
  AppState,
  ComposerDraft,
  LibraryEntry,
  PlayableItem,
  Preferences,
  StudioSettings,
  TrackRecord,
} from './types';

type Tab = 'studio' | 'musician' | 'library' | 'settings';

const DEFAULT_DRAFT: ComposerDraft = {
  title: '',
  prompt: '',
  lyrics: '',
  instrumental: true,
  language: '',
  duration: 30,
  bpm: '',
  keyscale: '',
  timesignature: 4,
  format: 'mp3',
  seed: '',
  abc: false,
  take_count: 2,
  take_strategy: 'twin-seeds',
  genre_key: 'custom',
  template_id: null,
};

export function App() {
  const [state, setState] = useState<AppState | null>(null);
  const [prefs, setPrefs] = useState<Preferences>({ theme: 'dark', locale: 'zh-CN' });
  const [tab, setTab] = useState<Tab>('studio');
  const [draft, setDraft] = useState<ComposerDraft>(DEFAULT_DRAFT);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Audio player state
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const [currentPlayable, setCurrentPlayable] = useState<PlayableItem | null>(null);
  const [playQueue, setPlayQueue] = useState<PlayableItem[]>([]);
  const [playing, setPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [volume, setVolume] = useState(0.9);
  const [loop, setLoop] = useState(false);

  const pollSeq = useRef(0);
  const seenFailedJobs = useRef<Set<string>>(new Set());

  const t = useMemo(() => createTranslator(prefs.locale), [prefs.locale]);

  const applyThemeClass = useCallback((theme: Preferences['theme']) => {
    const prefersDark = window.matchMedia?.('(prefers-color-scheme: dark)').matches;
    const isDark = theme === 'dark' || (theme === 'system' && prefersDark);
    document.documentElement.classList.toggle('dark', isDark);
  }, []);

  const applyState = useCallback((next: AppState, seq?: number) => {
    if (seq !== undefined && seq < pollSeq.current) return;
    setState(next);
    for (const job of next.jobs) {
      if (job.status === 'failed' && job.error && !seenFailedJobs.current.has(job.id)) {
        seenFailedJobs.current.add(job.id);
        setError(job.error);
      }
    }
  }, []);

  const refresh = useCallback(async () => {
    const seq = ++pollSeq.current;
    const next = await window.aceStudio.call<AppState>('state');
    applyState(next, seq);
  }, [applyState]);

  useEffect(() => {
    window.aceStudio.preferences().then(p => {
      setPrefs(p);
      document.documentElement.lang = p.locale;
      applyThemeClass(p.theme);
    });
    refresh().catch(err => setError(err instanceof Error ? err.message : String(err)));
  }, [applyThemeClass, refresh]);

  useEffect(() => {
    const timer = setInterval(() => {
      refresh().catch(() => {});
    }, state?.busy ? 800 : 3500);
    return () => clearInterval(timer);
  }, [refresh, state?.busy]);

  // Global audio element listeners
  useEffect(() => {
    const el = audioRef.current;
    if (!el) return;
    const onPlay = () => setPlaying(true);
    const onPause = () => setPlaying(false);
    const onTime = () => setCurrentTime(el.currentTime || 0);
    const onMeta = () => setDuration(Number.isFinite(el.duration) ? el.duration : 0);
    const onEnded = () => {
      if (el.loop) return;
      setPlaying(false);
    };
    el.addEventListener('play', onPlay);
    el.addEventListener('pause', onPause);
    el.addEventListener('timeupdate', onTime);
    el.addEventListener('loadedmetadata', onMeta);
    el.addEventListener('ended', onEnded);
    return () => {
      el.removeEventListener('play', onPlay);
      el.removeEventListener('pause', onPause);
      el.removeEventListener('timeupdate', onTime);
      el.removeEventListener('loadedmetadata', onMeta);
      el.removeEventListener('ended', onEnded);
    };
  }, [state !== null]);

  async function updatePrefs(change: Partial<Preferences>) {
    const next = await window.aceStudio.preferences(change);
    setPrefs(next);
    document.documentElement.lang = next.locale;
    applyThemeClass(next.theme);
  }

  function showNotice(msg: string) {
    setError(null);
    setNotice(msg);
  }

  function playItem(item: PlayableItem, queue?: PlayableItem[], seekSeconds?: number) {
    const el = audioRef.current;
    if (!el) return;
    if (queue) setPlayQueue(queue);

    const same = currentPlayable?.id === item.id;
    if (same && seekSeconds === undefined) {
      if (el.paused) el.play().catch(() => {});
      else el.pause();
      return;
    }

    const carryTime = seekSeconds === -1 ? el.currentTime || 0 : seekSeconds || 0;
    setCurrentPlayable(item);
    el.src = window.aceStudio.assetUrl(item.audioPath);
    el.volume = volume;
    el.loop = loop;
    el.load();
    el.addEventListener(
      'loadedmetadata',
      () => {
        if (carryTime > 0 && Number.isFinite(el.duration)) {
          el.currentTime = Math.min(carryTime, Math.max(0, el.duration - 0.5));
        }
        el.play().catch(() => {});
      },
      { once: true }
    );
  }

  async function handlePlayLibraryEntry(entry: LibraryEntry, seekSeconds?: number) {
    if (!state) return;
    let audioPath = entry.audio_local_path;
    if (!audioPath && entry.audio) {
      try {
        const res = await window.aceStudio.call<{ audio_path: string; state: AppState }>(
          'library.downloadAudio',
          { id: entry.id }
        );
        audioPath = res.audio_path;
        applyState(res.state);
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
        return;
      }
    }
    if (!audioPath) return;

    const partnerEntry =
      entry.kind === 'showcase' && (entry.variant === 'generic' || entry.variant === 'ambient')
        ? state.library.entries.find(
            e =>
              e.kind === 'showcase' &&
              e.genre_key === entry.genre_key &&
              e.variant === (entry.variant === 'generic' ? 'ambient' : 'generic')
          )
        : undefined;

    const showcaseQueue: PlayableItem[] = state.library.entries
      .filter(e => e.audio_local_path)
      .map(e => {
        const p = state.library.entries.find(
          x =>
            x.kind === 'showcase' &&
            x.genre_key === e.genre_key &&
            x.variant === (e.variant === 'generic' ? 'ambient' : 'generic')
        );
        return {
          id: `lib:${e.id}`,
          title: pickLocalized(e.title, prefs.locale),
          subtitle: `${pickLocalized(e.genre, prefs.locale)} · ${e.bpm || '?'} BPM`,
          audioPath: e.audio_local_path!,
          accent: e.accent,
          partnerId: p ? `lib:${p.id}` : undefined,
        };
      });

    playItem(
      {
        id: `lib:${entry.id}`,
        title: pickLocalized(entry.title, prefs.locale),
        subtitle: `${pickLocalized(entry.genre, prefs.locale)} · ${entry.bpm || '?'} BPM`,
        audioPath,
        accent: entry.accent,
        partnerId: partnerEntry ? `lib:${partnerEntry.id}` : undefined,
      },
      showcaseQueue,
      seekSeconds
    );
  }

  function handleSwapAB() {
    if (!currentPlayable?.partnerId || !state) return;
    if (currentPlayable.partnerId.startsWith('lib:')) {
      const targetLibId = currentPlayable.partnerId.replace(/^lib:/, '');
      const entry = state.library.entries.find(e => e.id === targetLibId);
      if (entry) {
        handlePlayLibraryEntry(entry, -1);
      }
      return;
    }
    if (currentPlayable.partnerId.startsWith('track:')) {
      const targetTrackId = currentPlayable.partnerId.replace(/^track:/, '');
      const tr = state.tracks.find(x => x.id === targetTrackId);
      if (tr) {
        const partnerBack = currentPlayable.id;
        playItem(
          {
            id: `track:${tr.id}`,
            title: tr.title,
            subtitle: `${tr.bpm || '?'} BPM · ${tr.keyscale || 'Auto'} · seed ${tr.seed ?? '?'}`,
            audioPath: tr.audio_path,
            accent: '#38bdf8',
            partnerId: partnerBack,
          },
          playQueue,
          -1
        );
      }
    }
  }

  function handleStepQueue(delta: number) {
    if (!currentPlayable || playQueue.length === 0) return;
    const idx = playQueue.findIndex(q => q.id === currentPlayable.id);
    if (idx < 0) return;
    const nextIdx = (idx + delta + playQueue.length) % playQueue.length;
    playItem(playQueue[nextIdx], playQueue, 0);
  }

  function handleUseTemplate(entry: LibraryEntry) {
    setDraft({
      title: pickLocalized(entry.title, prefs.locale),
      prompt: entry.prompt,
      lyrics: entry.lyrics || '',
      instrumental: entry.instrumental,
      language: entry.instrumental ? '' : (/[\u4e00-\u9fff]/.test(entry.lyrics || '') ? 'zh' : 'en'),
      duration: entry.duration || 30,
      bpm: entry.bpm ? String(entry.bpm) : '',
      keyscale: entry.keyscale || '',
      timesignature: entry.timesignature || 4,
      format: 'mp3',
      seed: '',
      abc: false,
      take_count: 2,
      take_strategy: 'twin-seeds',
      genre_key: entry.genre_key,
      template_id: entry.id,
    });
    setTab('studio');
    showNotice(t('library.appliedTemplate', { title: pickLocalized(entry.title, prefs.locale) }));
  }

  function handleRemix(track: TrackRecord, lockSeed = false) {
    setDraft({
      title: lockSeed ? `${track.base_title || track.title} (Seed ${track.seed})` : `${track.base_title || track.title} (Remix)`,
      prompt: track.prompt,
      lyrics: track.lyrics || '',
      instrumental: track.instrumental,
      language: track.instrumental ? '' : (track.plan?.language && track.plan.language !== 'zxx' && track.plan.language !== 'unknown' ? track.plan.language : ''),
      duration: track.duration || 30,
      bpm: track.bpm ? String(track.bpm) : '',
      keyscale: track.keyscale || '',
      timesignature: track.timesignature || 4,
      format: (track.format as 'mp3' | 'flac' | 'wav') || 'mp3',
      seed: lockSeed && track.seed != null ? String(track.seed) : '',
      abc: Boolean(track.score_abc),
      take_count: 2,
      take_strategy: 'twin-seeds',
      genre_key: track.genre_key || 'custom',
      template_id: track.template_id || null,
    });
    showNotice(
      lockSeed && track.seed != null
        ? t('studio.lockSeedNotice', { seed: track.seed })
        : t('library.appliedTemplate', { title: track.title })
    );
  }

  async function handleGenerate() {
    setError(null);
    try {
      const next = await window.aceStudio.call<AppState>('track.generate', {
        title: draft.title,
        prompt: draft.prompt,
        lyrics: draft.instrumental ? '' : draft.lyrics,
        language: draft.instrumental ? null : (draft.language || null),
        duration: draft.duration,
        bpm: draft.bpm ? Number(draft.bpm) : null,
        keyscale: draft.keyscale || null,
        timesignature: draft.timesignature,
        format: draft.format,
        seed: draft.seed ? Number(draft.seed) : null,
        abc: draft.abc,
        take_count: draft.take_count,
        take_strategy: draft.take_strategy,
        genre_key: draft.genre_key,
        template_id: draft.template_id,
      });
      applyState(next);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleGenerateFromMusician(payload: Record<string, unknown>, title: string) {
    setError(null);
    try {
      const next = await window.aceStudio.call<AppState>('track.generate', payload);
      applyState(next);
      setTab('studio');
      showNotice(t('musician.startedGenNotice', { title }));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  function handleSendMusicianToStudio(nextDraft: ComposerDraft, title: string) {
    setDraft(nextDraft);
    setTab('studio');
    showNotice(t('musician.sentNotice', { title }));
  }

  async function handleExport(track: TrackRecord) {
    const dest = await window.aceStudio.choose('saveAudio', { defaultName: track.filename });
    if (!dest) return;
    try {
      const res = await window.aceStudio.call<{ exported_path: string }>('track.export', {
        source_path: track.audio_path,
        dest_path: dest,
      });
      showNotice(t('studio.exportedNotice', { path: res.exported_path }));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  if (!state) {
    return (
      <div className="flex h-screen items-center justify-center gap-2 text-sm text-slate-500">
        <Loader2 className="h-4 w-4 animate-spin text-sky-500" />
        <span>{t('status.checking')}</span>
      </div>
    );
  }

  const runningJob = state.jobs.find(j => j.status === 'running' || j.status === 'queued');
  const engineReady = state.setup.ready_to_generate;
  const statusLabel = state.setup.fixture_mode
    ? t('status.fixture')
    : engineReady
      ? t('status.ready')
      : state.setup.service_readiness === 'warming'
        ? t('status.warming')
        : state.setup.can_start
          ? t('status.stopped')
          : t('status.notConfigured');

  const isDarkActive =
    prefs.theme === 'dark' ||
    (prefs.theme === 'system' && window.matchMedia?.('(prefers-color-scheme: dark)').matches);

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-slate-50 text-slate-900 dark:bg-slate-950 dark:text-slate-100">
      <audio ref={audioRef} preload="metadata" />

      {/* Top Navigation Bar */}
      <header className="flex shrink-0 items-center justify-between gap-4 border-b border-slate-200 bg-white px-5 py-2.5 dark:border-slate-800 dark:bg-slate-900">
        <div className="flex items-center gap-5">
          <div className="flex items-center gap-2.5">
            <span className="flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-sky-500 via-indigo-500 to-violet-500 text-white shadow-sm">
              <AudioLines className="h-4 w-4" />
            </span>
            <div>
              <div className="flex items-baseline gap-1.5">
                <span className="text-sm font-bold tracking-tight">{t('app.title')}</span>
                <span className="font-mono text-[10.5px] text-slate-400">v{state.app_version}</span>
              </div>
            </div>
          </div>

          <nav className="flex items-center gap-1 rounded-xl border border-slate-200/80 bg-slate-100 p-1 dark:border-slate-800 dark:bg-slate-950">
            <button
              type="button"
              data-testid="nav-studio"
              onClick={() => setTab('studio')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                tab === 'studio'
                  ? 'bg-white text-slate-900 shadow-xs ring-1 ring-slate-200 dark:bg-sky-500/15 dark:text-sky-200 dark:ring-sky-500/40'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white'
              }`}
            >
              <Sparkles className="h-3.5 w-3.5 text-sky-500" />
              <span>{t('nav.studio')}</span>
            </button>

            <button
              type="button"
              data-testid="nav-musician"
              onClick={() => setTab('musician')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                tab === 'musician'
                  ? 'bg-white text-slate-900 shadow-xs ring-1 ring-slate-200 dark:bg-amber-500/15 dark:text-amber-200 dark:ring-amber-500/40'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white'
              }`}
            >
              <Wand2 className="h-3.5 w-3.5 text-amber-500" />
              <span>{t('nav.musician')}</span>
            </button>

            <button
              type="button"
              data-testid="nav-library"
              onClick={() => setTab('library')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                tab === 'library'
                  ? 'bg-white text-slate-900 shadow-xs ring-1 ring-slate-200 dark:bg-violet-500/15 dark:text-violet-200 dark:ring-violet-500/40'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white'
              }`}
            >
              <Library className="h-3.5 w-3.5 text-violet-500" />
              <span>{t('nav.library')}</span>
            </button>

            <button
              type="button"
              data-testid="nav-settings"
              onClick={() => setTab('settings')}
              className={`inline-flex items-center gap-1.5 rounded-lg px-3 py-1.5 text-xs font-semibold transition ${
                tab === 'settings'
                  ? 'bg-white text-slate-900 shadow-xs ring-1 ring-slate-200 dark:bg-sky-500/15 dark:text-sky-200 dark:ring-sky-500/40'
                  : 'text-slate-600 hover:text-slate-900 dark:text-slate-400 dark:hover:text-white'
              }`}
            >
              <Settings className="h-3.5 w-3.5 text-slate-400" />
              <span>{t('nav.settings')}</span>
            </button>
          </nav>
        </div>

        {/* Right controls */}
        <div className="flex items-center gap-2">
          {runningJob && (
            <span className="inline-flex items-center gap-1.5 rounded-full bg-sky-500/15 px-2.5 py-1 text-xs font-medium text-sky-700 dark:text-sky-300">
              <Loader2 className="h-3 w-3 animate-spin" />
              <span>{t('status.running')}</span>
              <button
                type="button"
                onClick={() => window.aceStudio.call('job.cancel', { job_id: runningJob.id }).catch(() => {})}
                className="rounded p-0.5 hover:bg-sky-500/20"
                title={t('status.cancel')}
              >
                <X className="h-3 w-3" />
              </button>
            </span>
          )}

          <button
            type="button"
            data-testid="btn-engine-status"
            onClick={() => setTab('settings')}
            className={`inline-flex items-center gap-1.5 rounded-full px-3 py-1 text-xs font-semibold transition ${
              engineReady
                ? 'bg-emerald-500/15 text-emerald-700 hover:bg-emerald-500/25 dark:text-emerald-300'
                : 'bg-amber-500/15 text-amber-800 hover:bg-amber-500/25 dark:text-amber-300'
            }`}
          >
            {engineReady ? <CheckCircle2 className="h-3.5 w-3.5" /> : <TriangleAlert className="h-3.5 w-3.5" />}
            <span>{statusLabel}</span>
          </button>

          <button
            type="button"
            data-testid="btn-toggle-locale"
            onClick={() => updatePrefs({ locale: prefs.locale === 'zh-CN' ? 'en' : 'zh-CN' })}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1 text-xs font-medium text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            title="Switch Language"
          >
            <Languages className="h-3.5 w-3.5" />
            <span>{prefs.locale === 'zh-CN' ? 'EN' : '中文'}</span>
          </button>

          <button
            type="button"
            data-testid="btn-toggle-theme"
            onClick={() => updatePrefs({ theme: isDarkActive ? 'light' : 'dark' })}
            className="rounded-lg border border-slate-200 p-1.5 text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
            title="Toggle Theme"
          >
            {isDarkActive ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
          </button>
        </div>
      </header>

      {/* Update notice banner */}
      {state.update && (
        <div className="flex shrink-0 items-center justify-between border-b border-indigo-200 bg-indigo-50 px-5 py-1.5 text-xs text-indigo-800 dark:border-indigo-900 dark:bg-indigo-950/60 dark:text-indigo-200">
          <span>
            {t('update.available', { version: state.update.version })}
            {state.update.notes ? ` — ${state.update.notes}` : ''}
          </span>
          <button
            type="button"
            onClick={() => window.aceStudio.openExternal(state.update!.url)}
            className="font-semibold underline"
          >
            {t('update.download')}
          </button>
        </div>
      )}

      {/* Toast / Error banner */}
      {(notice || error) && (
        <div
          data-testid={error ? 'banner-error' : 'banner-notice'}
          className={`flex shrink-0 items-center justify-between border-b px-5 py-2 text-xs ${
            error
              ? 'border-rose-200 bg-rose-50 text-rose-800 dark:border-rose-900 dark:bg-rose-950/50 dark:text-rose-200'
              : 'border-emerald-200 bg-emerald-50 text-emerald-800 dark:border-emerald-900 dark:bg-emerald-950/40 dark:text-emerald-200'
          }`}
        >
          <span>{error || notice}</span>
          <button
            type="button"
            onClick={() => {
              setNotice(null);
              setError(null);
            }}
            className="rounded p-0.5 hover:bg-black/10"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Main content */}
      <main className="flex min-h-0 flex-1 overflow-hidden">
        {tab === 'studio' && (
          <StudioView
            state={state}
            locale={prefs.locale}
            t={t}
            draft={draft}
            setDraft={setDraft}
            currentPlayable={currentPlayable}
            playing={playing}
            onPlayItem={(item, queue, seek) => playItem(item, queue, seek)}
            onGenerate={handleGenerate}
            onGoLibrary={() => setTab('library')}
            onGoSettings={() => setTab('settings')}
            onFavorite={id =>
              window.aceStudio.call<AppState>('track.favorite', { id }).then(applyState).catch(e => setError(String(e)))
            }
            onDelete={id =>
              window.aceStudio.call<AppState>('track.delete', { id }).then(applyState).catch(e => setError(String(e)))
            }
            onExport={handleExport}
            onRemix={handleRemix}
          />
        )}
        {tab === 'musician' && (
          <MusicianModeView
            state={state}
            locale={prefs.locale}
            t={t}
            currentPlayable={currentPlayable}
            playing={playing}
            onPlayItem={(item, queue) => playItem(item, queue)}
            onGenerateRecipe={handleGenerateFromMusician}
            onSendToStudio={handleSendMusicianToStudio}
            onCopyNotice={showNotice}
          />
        )}
        {tab === 'library' && (
          <LibraryView
            state={state}
            locale={prefs.locale}
            t={t}
            currentPlayable={currentPlayable}
            playing={playing}
            onPlayEntry={handlePlayLibraryEntry}
            onUseTemplate={handleUseTemplate}
            onRefreshLibrary={() =>
              window.aceStudio
                .call<AppState>('library.refresh')
                .then(applyState)
                .catch(e => setError(String(e)))
            }
            onCopyNotice={showNotice}
          />
        )}
        {tab === 'settings' && (
          <SettingsView
            state={state}
            prefs={prefs}
            t={t}
            onUpdatePrefs={updatePrefs}
            onSaveSettings={async patch => {
              const next = await window.aceStudio.call<AppState>('setup.set', patch as Record<string, unknown>);
              applyState(next);
              showNotice(t('settings.configSaved'));
            }}
            onDeploy={async () => {
              const next = await window.aceStudio.call<AppState>('setup.deploy', {
                source: state.settings.model_source,
                pypi_mirror: state.settings.pypi_mirror,
                precision: state.settings.precision || null,
              });
              applyState(next);
            }}
            onImportOffline={async () => {
              const picked = await window.aceStudio.choose('offlineManifest');
              if (!picked) return;
              try {
                const next = await window.aceStudio.call<AppState>('setup.importOfflineBundle', {
                  manifest_path: picked,
                });
                applyState(next);
                showNotice(t('settings.offlineImported'));
              } catch (err) {
                setError(err instanceof Error ? err.message : String(err));
              }
            }}
            onAutoDetect={async () => {
              const next = await window.aceStudio.call<AppState>('setup.auto');
              applyState(next);
              showNotice(t('settings.configSaved'));
            }}
            onStartService={async () => {
              const next = await window.aceStudio.call<AppState>('setup.serviceStart');
              applyState(next);
            }}
            onStopService={async () => {
              const next = await window.aceStudio.call<AppState>('setup.serviceStop');
              applyState(next);
            }}
          />
        )}
      </main>

      {/* Persistent Audio Player Dock */}
      <PlayerDock
        t={t}
        current={currentPlayable}
        playing={playing}
        currentTime={currentTime}
        duration={duration}
        volume={volume}
        loop={loop}
        onTogglePlay={() => {
          const el = audioRef.current;
          if (!el || !currentPlayable) return;
          if (el.paused) el.play().catch(() => {});
          else el.pause();
        }}
        onPrev={() => handleStepQueue(-1)}
        onNext={() => handleStepQueue(1)}
        onSwapAB={currentPlayable?.partnerId ? handleSwapAB : undefined}
        onSeek={sec => {
          if (audioRef.current) audioRef.current.currentTime = sec;
        }}
        onVolume={v => {
          setVolume(v);
          if (audioRef.current) audioRef.current.volume = v;
        }}
        onToggleLoop={() => {
          setLoop(l => {
            const next = !l;
            if (audioRef.current) audioRef.current.loop = next;
            return next;
          });
        }}
      />
    </div>
  );
}
