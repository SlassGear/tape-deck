import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  BookOpen,
  CheckCircle2,
  Languages,
  Library,
  Loader2,
  Moon,
  RefreshCw,
  Settings,
  SlidersHorizontal,
  Sparkles,
  Sun,
  TriangleAlert,
  X,
} from 'lucide-react';
import { AboutNameplateModal, TapeDeckLoading, TapeDeckLockup } from './components/brand';
import { Badge, Button, SegmentedTabs } from './components/ui';
import { RetakeDialog } from './components/daw';
import { KnowledgeView } from './KnowledgeView';
import { LibraryView } from './LibraryView';
import { ModularStudioView } from './ModularStudioView';
import { PlayerDock } from './PlayerDock';
import { SettingsView } from './SettingsView';
import { SimpleStudioView } from './SimpleStudioView';
import { createTranslator, pickLocalized } from './i18n';
import {
  createEmptyComposition,
  libraryEntryToModular,
  presetToModular,
  trackToModular,
} from './modularUtils';
import type {
  ActiveReferenceTape,
  AppState,
  CoverTranscribeResult,
  LibraryEntry,
  ModularComposition,
  MusicianPreset,
  PlayableItem,
  Preferences,
  ReverseVariationMode,
  StudioExperienceMode,
  StyleReverseAnalyzeOptions,
  StyleReverseResult,
  TrackRecord,
} from './types';

type TabKey = 'studio' | 'library' | 'knowledge' | 'settings';

function formatMmSs(sec?: number | null): string {
  if (sec == null || !Number.isFinite(sec) || sec < 0) return '0:00';
  const total = Math.round(sec);
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

function normalizePrefs(raw?: Partial<Preferences> | null): Preferences {
  const theme =
    raw?.theme === 'light' || raw?.theme === 'system' || raw?.theme === 'slassgear'
      ? raw.theme
      : 'dark';
  return {
    theme,
    locale: raw?.locale === 'en' ? 'en' : 'zh-CN',
    studioMode: raw?.studioMode === 'pro' ? 'pro' : 'simple',
  };
}

export function App() {
  const [state, setState] = useState<AppState | null>(null);
  const [prefs, setPrefs] = useState<Preferences>({
    theme: 'dark',
    locale: 'zh-CN',
    studioMode: 'simple',
  });
  const [prefsLoaded, setPrefsLoaded] = useState(false);
  const [tab, setTab] = useState<TabKey>('studio');
  const [composition, setComposition] = useState<ModularComposition>(() => createEmptyComposition());
  const [initializedPreset, setInitializedPreset] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [bootError, setBootError] = useState<string | null>(null);
  const [aboutOpen, setAboutOpen] = useState(false);
  const [openSettingsExtensions, setOpenSettingsExtensions] = useState(false);

  // V6 Reference Audio Style Reverse, ABC Cover Transcription & Retake state
  const [reverseResult, setReverseResult] = useState<StyleReverseResult | null>(null);
  const [reverseInitialMode, setReverseInitialMode] = useState<ReverseVariationMode>('faithful');
  const [activeReference, setActiveReference] = useState<ActiveReferenceTape | null>(null);
  const [reversingAudio, setReversingAudio] = useState(false);
  const [transcribingCover, setTranscribingCover] = useState(false);
  const [pendingCoverAbc, setPendingCoverAbc] = useState<{
    abc: string;
    filename: string;
    nonce: number;
  } | null>(null);
  const [retakeTarget, setRetakeTarget] = useState<TrackRecord | null>(null);
  const [submittingRetake, setSubmittingRetake] = useState(false);
  const [retakeError, setRetakeError] = useState<string | null>(null);
  const reverseSeqRef = useRef(0);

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
    const isSlassGear = theme === 'slassgear';
    const prefersDark = window.matchMedia?.('(prefers-color-scheme: dark)').matches;
    const isDark = isSlassGear || theme === 'dark' || (theme === 'system' && prefersDark);
    document.documentElement.classList.toggle('dark', isDark);
    if (isSlassGear) {
      document.documentElement.setAttribute('data-theme', 'slassgear');
    } else {
      document.documentElement.removeAttribute('data-theme');
    }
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
    setBootError(null);
    applyState(next, seq);
  }, [applyState]);

  useEffect(() => {
    window.aceStudio
      .preferences()
      .then(p => {
        const next = normalizePrefs(p);
        setPrefs(next);
        document.documentElement.lang = next.locale;
        applyThemeClass(next.theme);
      })
      .catch(() => {})
      .finally(() => {
        setPrefsLoaded(true);
      });
    refresh().catch(err => {
      const msg = err instanceof Error ? err.message : String(err);
      setBootError(msg);
      setError(msg);
    });
  }, [applyThemeClass, refresh]);

  // Seed default canvas once with flagship 8-bit preset after preferences finish loading so title uses real locale
  useEffect(() => {
    if (prefsLoaded && !initializedPreset && state?.musician?.presets?.length) {
      setComposition(presetToModular(state.musician.presets[0], state.musician, prefs.locale));
      setInitializedPreset(true);
    }
  }, [prefsLoaded, initializedPreset, state?.musician, prefs.locale]);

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
    const raw = await window.aceStudio.preferences(change);
    const next = normalizePrefs(raw);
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

  function handlePlayTrack(track: TrackRecord) {
    if (!state) return;
    const trackQueue: PlayableItem[] = state.tracks.map(tr => {
      const partner = tr.batch_id
        ? state.tracks.find(other => other.batch_id === tr.batch_id && other.id !== tr.id)
        : undefined;
      return {
        id: `track:${tr.id}`,
        title: tr.title,
        subtitle: `${tr.bpm || '?'} BPM · ${tr.keyscale || 'Auto'} · seed ${tr.seed ?? '?'}`,
        audioPath: tr.audio_path,
        accent: '#18181b',
        partnerId: partner ? `track:${partner.id}` : undefined,
      };
    });
    const target = trackQueue.find(q => q.id === `track:${track.id}`);
    if (target) {
      playItem(target, trackQueue);
    }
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
      if (entry) handlePlayLibraryEntry(entry, -1);
      return;
    }
    if (currentPlayable.partnerId.startsWith('track:')) {
      const targetTrackId = currentPlayable.partnerId.replace(/^track:/, '');
      const tr = state.tracks.find(x => x.id === targetTrackId);
      if (tr) {
        playItem(
          {
            id: `track:${tr.id}`,
            title: tr.title,
            subtitle: `${tr.bpm || '?'} BPM · ${tr.keyscale || 'Auto'} · seed ${tr.seed ?? '?'}`,
            audioPath: tr.audio_path,
            accent: '#18181b',
            partnerId: currentPlayable.id,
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

  function handleLoadPreset(preset: MusicianPreset) {
    setActiveReference(null);
    const next = presetToModular(preset, state?.musician, prefs.locale);
    setComposition(prev => ({
      ...next,
      freePrompt: prev.freePrompt.trim() ? prev.freePrompt : next.freePrompt,
    }));
  }

  function handleApplyLibraryEntryInStudio(entry: LibraryEntry) {
    setActiveReference(null);
    setComposition(libraryEntryToModular(entry, prefs.locale));
    showNotice(t('library.appliedTemplate', { title: pickLocalized(entry.title, prefs.locale) }));
  }

  function handleUseTemplate(entry: LibraryEntry) {
    setActiveReference(null);
    setComposition(libraryEntryToModular(entry, prefs.locale));
    setTab('studio');
    showNotice(t('library.appliedTemplate', { title: pickLocalized(entry.title, prefs.locale) }));
  }

  function handleRemix(track: TrackRecord, lockSeed = false) {
    setActiveReference(null);
    setComposition(trackToModular(track, lockSeed));
    showNotice(
      lockSeed && track.seed != null
        ? t('studio.lockSeedNotice', { seed: track.seed })
        : t('library.appliedTemplate', { title: track.title })
    );
  }

  async function handleGenerate(payload: Record<string, unknown>, title?: string) {
    const resolvedTitle = title || String(payload.title || 'Track');
    setError(null);
    try {
      const next = await window.aceStudio.call<AppState>('track.generate', payload);
      applyState(next);
      if (prefs.studioMode === 'simple') {
        showNotice(
          prefs.locale === 'zh-CN'
            ? `已开始生成「${resolvedTitle}」`
            : `Started generating "${resolvedTitle}"`
        );
      } else {
        showNotice(t('musician.startedGenNotice', { title: resolvedTitle }));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleSaveCustomPreset(data: {
    name: string;
    summary: string;
    icon: string;
    accent: string;
    composition: ModularComposition;
  }) {
    try {
      const res = await window.aceStudio.call<{ state: AppState }>('musician.savePreset', data);
      applyState(res.state);
      showNotice(t('modular.savedPresetNotice', { name: data.name }));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleDeleteCustomPreset(id: string) {
    try {
      const next = await window.aceStudio.call<AppState>('musician.deletePreset', { id });
      applyState(next);
      showNotice(t('modular.deletedPresetNotice'));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  function handleToggleFavorite(id: string) {
    window.aceStudio
      .call<AppState>('track.favorite', { id })
      .then(applyState)
      .catch(e => setError(String(e)));
  }

  function handleRenameTrack(id: string, title: string) {
    window.aceStudio
      .call<AppState>('track.rename', { id, title })
      .then(applyState)
      .catch(e => setError(String(e)));
  }

  function handleDeleteTrack(id: string) {
    window.aceStudio
      .call<AppState>('track.delete', { id })
      .then(applyState)
      .catch(e => setError(String(e)));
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

  async function handleAnalyzeReferenceAudio(
    audioPath: string,
    opts?: boolean | StyleReverseAnalyzeOptions,
  ) {
    if (!audioPath || !audioPath.trim()) return;
    const normalized: StyleReverseAnalyzeOptions =
      typeof opts === 'boolean' ? { useMultimodal: opts } : opts || {};
    const seq = ++reverseSeqRef.current;
    if (
      normalized.useMultimodal === undefined &&
      !normalized.providerOverride &&
      !normalized.cliOverride
    ) {
      setReverseInitialMode('faithful');
    }
    setReversingAudio(true);
    setError(null);
    try {
      const params: Record<string, unknown> = {
        audio_path: audioPath,
      };
      if (normalized.useMultimodal !== undefined) {
        params.use_multimodal = normalized.useMultimodal;
      }
      if (normalized.providerOverride) {
        params.provider_override = normalized.providerOverride;
      }
      if (normalized.cliOverride) {
        params.cli_override = normalized.cliOverride;
      }
      const res = await window.aceStudio.call<StyleReverseResult>('style.reverse', params);
      if (seq !== reverseSeqRef.current) return;
      setReverseResult(res);
    } catch (err) {
      if (seq !== reverseSeqRef.current) return;
      const msg = err instanceof Error ? err.message : String(err);
      setError(t('reverse.errorToast', { error: msg }));
    } finally {
      if (seq === reverseSeqRef.current) {
        setReversingAudio(false);
      }
    }
  }

  function handleOpenReverseSettings() {
    setOpenSettingsExtensions(true);
    setTab('settings');
  }

  function handleDismissReverse() {
    reverseSeqRef.current += 1;
    setReversingAudio(false);
    setReverseResult(null);
  }

  function handlePlayReference(audioPath: string, filename: string) {
    if (!audioPath) return;
    playItem({
      id: `ref:${audioPath}`,
      title: `${t('reverse.refPillPrefix')}: ${filename}`,
      subtitle: t('reverse.referenceAudioSubtitle'),
      audioPath,
      accent: '#38bdf8',
    });
  }

  function handleReopenReverse() {
    if (!activeReference) return;
    setReverseInitialMode(activeReference.mode);
    setReverseResult(activeReference.result);
  }

  function handleClearReference() {
    setActiveReference(null);
  }

  function handleUseLibraryAsStyleRef(entry: LibraryEntry) {
    if (!entry.audio_local_path) return;
    setTab('studio');
    void handleAnalyzeReferenceAudio(entry.audio_local_path);
  }

  async function handleTranscribeCover(audioPath: string) {
    if (!audioPath || !audioPath.trim()) return;
    setTranscribingCover(true);
    setError(null);
    try {
      const res = await window.aceStudio.call<CoverTranscribeResult>('cover.transcribe', {
        audio_path: audioPath,
      });
      const fallbackName = audioPath.split(/[/\\]/).pop() || 'reference';
      const filename = res.filename || fallbackName;
      setPendingCoverAbc({
        abc: res.abc,
        filename,
        nonce: Date.now(),
      });
      setTab('studio');
      if (prefs.studioMode !== 'pro') {
        void updatePrefs({ studioMode: 'pro' });
      }
      showNotice(t('cover.successToast', { name: filename }));
    } catch (err) {
      const msg = err instanceof Error ? err.message : String(err);
      setError(t('cover.errorToast', { error: msg }));
    } finally {
      setTranscribingCover(false);
    }
  }

  function handleRetakeTrack(track: TrackRecord) {
    setRetakeError(null);
    setRetakeTarget(track);
  }

  async function handleRetakeSubmit(payload: {
    trackId: string;
    atSeconds: number;
    takeCount: 1 | 2;
    seed: number | null;
  }) {
    setSubmittingRetake(true);
    setRetakeError(null);
    setError(null);
    const targetTitle = retakeTarget?.title || 'Track';
    try {
      await window.aceStudio.call<{ job_id?: string }>('track.retake', {
        track_id: payload.trackId,
        at_seconds: payload.atSeconds,
        take_count: payload.takeCount,
        seed: payload.seed,
      });
      setRetakeTarget(null);
      setRetakeError(null);
      await refresh();
      showNotice(
        t('retake.submittedToast', {
          time: formatMmSs(payload.atSeconds),
          title: targetTitle,
        })
      );
    } catch (err) {
      setRetakeError(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmittingRetake(false);
    }
  }

  if (!state) {
    return (
      <div
        data-testid="boot-loading-screen"
        className="flex h-screen flex-col items-center justify-center gap-4 bg-background px-6 text-center"
      >
        <TapeDeckLoading
          scale={3}
          mode={bootError ? 'error' : 'boot'}
          label={bootError ? t('status.bootError') : t('status.checking')}
        />
        <div className="space-y-1">
          <div className="font-mono text-[11px] tracking-[0.2em] text-muted-foreground">
            SG-03 // TAPE DECK
          </div>
          <div className="text-sm font-medium text-foreground">
            {bootError ? t('status.bootError') : t('status.checking')}
          </div>
          {bootError && (
            <div className="max-w-md font-mono text-xs text-destructive">{bootError}</div>
          )}
        </div>
        {bootError && (
          <Button
            variant="outline"
            size="sm"
            onClick={() => {
              setBootError(null);
              refresh().catch(err =>
                setBootError(err instanceof Error ? err.message : String(err))
              );
            }}
          >
            <RefreshCw className="h-3.5 w-3.5" />
            <span>{t('status.retry')}</span>
          </Button>
        )}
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
    prefs.theme === 'slassgear' ||
    prefs.theme === 'dark' ||
    (prefs.theme === 'system' && window.matchMedia?.('(prefers-color-scheme: dark)').matches);

  const retakePlaybackSeconds =
    retakeTarget && currentPlayable?.id === `track:${retakeTarget.id}`
      ? currentTime
      : undefined;

  const playingRefPath =
    playing && currentPlayable?.id.startsWith('ref:') ? currentPlayable.audioPath : null;

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-background text-foreground">
      <audio ref={audioRef} preload="metadata" />

      {/* Top Navigation Bar (SG-03 Tape Deck Lockup + 4-Tab Shell) */}
      <header className="flex shrink-0 items-center justify-between gap-4 border-b border-border bg-card px-5 py-2.5">
        <div className="flex items-center gap-5">
          <TapeDeckLockup
            scale={2}
            onOpenAbout={() => setAboutOpen(true)}
            badgeTitle={t('about.badgeTitle')}
          />

          <nav aria-label="Primary">
            <SegmentedTabs<TabKey>
              value={tab}
              onValueChange={setTab}
              items={[
                {
                  value: 'studio',
                  label: (
                    <span className="inline-flex items-center gap-1.5">
                      <Sparkles className="h-3.5 w-3.5" />
                      <span>{t('nav.studio')}</span>
                    </span>
                  ),
                  testId: 'nav-studio',
                },
                {
                  value: 'library',
                  label: (
                    <span className="inline-flex items-center gap-1.5">
                      <Library className="h-3.5 w-3.5" />
                      <span>{t('nav.library')}</span>
                    </span>
                  ),
                  testId: 'nav-library',
                },
                {
                  value: 'knowledge',
                  label: (
                    <span className="inline-flex items-center gap-1.5">
                      <BookOpen className="h-3.5 w-3.5" />
                      <span>{t('nav.knowledge')}</span>
                    </span>
                  ),
                  testId: 'nav-knowledge',
                },
                {
                  value: 'settings',
                  label: (
                    <span className="inline-flex items-center gap-1.5">
                      <Settings className="h-3.5 w-3.5" />
                      <span>{t('nav.settings')}</span>
                    </span>
                  ),
                  testId: 'nav-settings',
                },
              ]}
            />
          </nav>
        </div>

        {/* Right Controls */}
        <div className="flex items-center gap-2">
          {runningJob && (
            <Badge variant="secondary" className="gap-1.5 py-1 pl-2.5 pr-1.5 text-xs">
              <Loader2 className="h-3 w-3 animate-spin" />
              <span>{t('status.running')}</span>
              <button
                type="button"
                onClick={() =>
                  window.aceStudio.call('job.cancel', { job_id: runningJob.id }).catch(() => {})
                }
                className="rounded p-0.5 text-muted-foreground transition-colors hover:bg-background hover:text-foreground cursor-pointer"
                title={t('status.cancel')}
              >
                <X className="h-3 w-3" />
              </button>
            </Badge>
          )}

          <button
            type="button"
            data-testid="btn-engine-status"
            onClick={() => setTab('settings')}
            className={`inline-flex items-center gap-1.5 rounded-md border px-2.5 py-1 text-xs font-medium transition-colors cursor-pointer ${
              engineReady
                ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-700 hover:bg-emerald-500/15 dark:text-emerald-400'
                : 'border-amber-500/30 bg-amber-500/10 text-amber-700 hover:bg-amber-500/15 dark:text-amber-400'
            }`}
          >
            {engineReady ? (
              <CheckCircle2 className="h-3.5 w-3.5" />
            ) : (
              <TriangleAlert className="h-3.5 w-3.5" />
            )}
            <span>{statusLabel}</span>
          </button>

          <Button
            variant="outline"
            size="xs"
            data-testid="btn-toggle-locale"
            onClick={() => updatePrefs({ locale: prefs.locale === 'zh-CN' ? 'en' : 'zh-CN' })}
            title="Switch Language"
          >
            <Languages className="h-3.5 w-3.5" />
            <span>{prefs.locale === 'zh-CN' ? 'EN' : '中文'}</span>
          </Button>

          <Button
            variant="outline"
            size="icon"
            className="h-7 w-7"
            data-testid="btn-toggle-theme"
            onClick={() => updatePrefs({ theme: isDarkActive ? 'light' : 'dark' })}
            title="Toggle Theme"
          >
            {isDarkActive ? <Sun className="h-3.5 w-3.5" /> : <Moon className="h-3.5 w-3.5" />}
          </Button>
        </div>
      </header>

      {/* Update Notice */}
      {state.update && (
        <div className="flex shrink-0 items-center justify-between border-b border-border bg-muted/60 px-5 py-1.5 text-xs text-foreground">
          <span>
            {t('update.available', { version: state.update.version })}
            {state.update.notes ? ` — ${state.update.notes}` : ''}
          </span>
          <button
            type="button"
            onClick={() => window.aceStudio.openExternal(state.update!.url)}
            className="font-semibold underline underline-offset-2 hover:text-muted-foreground cursor-pointer"
          >
            {t('update.download')}
          </button>
        </div>
      )}

      {/* Toast / Error Banner */}
      {(notice || error) && (
        <div
          data-testid={error ? 'banner-error' : 'banner-notice'}
          className={`flex shrink-0 items-center justify-between border-b px-5 py-2 text-xs ${
            error
              ? 'border-destructive/30 bg-destructive/10 text-destructive'
              : 'border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-400'
          }`}
        >
          <span>{error || notice}</span>
          <button
            type="button"
            onClick={() => {
              setNotice(null);
              setError(null);
            }}
            className="rounded p-0.5 hover:bg-black/10 dark:hover:bg-white/10 cursor-pointer"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Main Content */}
      <main className="flex min-h-0 flex-1 overflow-hidden">
        {tab === 'studio' && (
          <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
            {/* Compact Progressive-Disclosure Mode Switcher (Simple vs Pro Studio) */}
            <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-border bg-card/70 px-5 py-2 backdrop-blur-xs">
              <div className="flex flex-wrap items-center gap-3">
                <SegmentedTabs<StudioExperienceMode>
                  value={prefs.studioMode}
                  onValueChange={nextMode => updatePrefs({ studioMode: nextMode })}
                  items={[
                    {
                      value: 'simple',
                      label: (
                        <span className="inline-flex items-center gap-1.5">
                          <Sparkles className="h-3.5 w-3.5" />
                          <span>{t('mode.simple')}</span>
                        </span>
                      ),
                      testId: 'mode-switch-simple',
                    },
                    {
                      value: 'pro',
                      label: (
                        <span className="inline-flex items-center gap-1.5">
                          <SlidersHorizontal className="h-3.5 w-3.5" />
                          <span>{t('mode.pro')}</span>
                        </span>
                      ),
                      testId: 'mode-switch-pro',
                    },
                  ]}
                />
                <span className="hidden text-xs text-muted-foreground sm:inline">
                  {prefs.studioMode === 'simple' ? t('mode.simpleDesc') : t('mode.proDesc')}
                </span>
              </div>
            </div>

            {prefs.studioMode === 'simple' ? (
              <SimpleStudioView
                state={state}
                locale={prefs.locale}
                t={t}
                composition={composition}
                onChangeComposition={setComposition}
                onLoadPreset={handleLoadPreset}
                onApplyLibraryEntry={handleApplyLibraryEntryInStudio}
                onPlayLibraryEntry={entry => handlePlayLibraryEntry(entry)}
                onGenerate={handleGenerate}
                onOpenProMode={() => updatePrefs({ studioMode: 'pro' })}
                onOpenLibrary={() => setTab('library')}
                onOpenKnowledge={() => setTab('knowledge')}
                onOpenSettings={() => setTab('settings')}
                onOpenReverseSettings={handleOpenReverseSettings}
                playingId={playing ? currentPlayable?.id || null : null}
                onPlayTrack={handlePlayTrack}
                onToggleFavorite={handleToggleFavorite}
                onRenameTrack={handleRenameTrack}
                onDeleteTrack={handleDeleteTrack}
                onExportTrack={handleExport}
                onLockSeed={track => handleRemix(track, true)}
                reverseResult={reverseResult}
                reverseInitialMode={reverseInitialMode}
                activeReference={activeReference}
                playingRefPath={playingRefPath}
                reversingAudio={reversingAudio}
                transcribingCover={transcribingCover}
                onAnalyzeReferenceAudio={handleAnalyzeReferenceAudio}
                onDismissReverse={handleDismissReverse}
                onPlayReference={handlePlayReference}
                onSetActiveReference={setActiveReference}
                onReopenReverse={handleReopenReverse}
                onClearReference={handleClearReference}
                onTranscribeCover={handleTranscribeCover}
                onRetakeTrack={handleRetakeTrack}
              />
            ) : (
              <ModularStudioView
                state={state}
                locale={prefs.locale}
                t={t}
                composition={composition}
                setComposition={setComposition}
                currentPlayable={currentPlayable}
                playing={playing}
                onPlayItem={(item, queue, seek) => playItem(item, queue, seek)}
                onGenerate={handleGenerate}
                onSaveCustomPreset={handleSaveCustomPreset}
                onDeleteCustomPreset={handleDeleteCustomPreset}
                onGoLibrary={() => setTab('library')}
                onGoSettings={() => setTab('settings')}
                onOpenReverseSettings={handleOpenReverseSettings}
                onFavorite={handleToggleFavorite}
                onDeleteTrack={handleDeleteTrack}
                onExportTrack={handleExport}
                onRemixTrack={handleRemix}
                onNotice={showNotice}
                reverseResult={reverseResult}
                reverseInitialMode={reverseInitialMode}
                activeReference={activeReference}
                playingRefPath={playingRefPath}
                reversingAudio={reversingAudio}
                transcribingCover={transcribingCover}
                pendingCoverAbc={pendingCoverAbc}
                onConsumePendingCoverAbc={() => setPendingCoverAbc(null)}
                onAnalyzeReferenceAudio={handleAnalyzeReferenceAudio}
                onDismissReverse={handleDismissReverse}
                onPlayReference={handlePlayReference}
                onSetActiveReference={setActiveReference}
                onReopenReverse={handleReopenReverse}
                onClearReference={handleClearReference}
                onTranscribeCover={handleTranscribeCover}
                onRetakeTrack={handleRetakeTrack}
              />
            )}
          </div>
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
            onUseAsStyleRef={handleUseLibraryAsStyleRef}
            onRefreshLibrary={() =>
              window.aceStudio
                .call<AppState>('library.refresh')
                .then(applyState)
                .catch(e => setError(String(e)))
            }
            onCopyNotice={showNotice}
          />
        )}

        {tab === 'knowledge' && (
          <KnowledgeView
            knowledge={state.knowledge}
            locale={prefs.locale}
            t={t}
            onSelectStoryMode={(mode, presetId) => {
              if (presetId) {
                const p = state.musician?.presets.find(x => x.id === presetId);
                if (p) setComposition(presetToModular(p, state.musician, prefs.locale));
              }
              updatePrefs({ studioMode: mode });
              setTab('studio');
            }}
            onOpenExternal={url => window.aceStudio.openExternal(url)}
          />
        )}

        {tab === 'settings' && (
          <SettingsView
            state={state}
            prefs={prefs}
            t={t}
            initialOpenExtensions={openSettingsExtensions}
            onConsumeInitialOpenExtensions={() => setOpenSettingsExtensions(false)}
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

      {/* Persistent DAW Master Transport & LED Visualizer */}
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

      {/* Global Track Retake / Continue Dialog */}
      <RetakeDialog
        open={Boolean(retakeTarget)}
        track={retakeTarget}
        currentPlaybackSeconds={retakePlaybackSeconds}
        lang={prefs.locale}
        t={t}
        submitting={submittingRetake}
        error={retakeError}
        onClose={() => {
          setRetakeTarget(null);
          setRetakeError(null);
        }}
        onSubmit={handleRetakeSubmit}
      />
      {/* SG-03 Tape Deck Unit Nameplate About Modal */}
      <AboutNameplateModal
        open={aboutOpen}
        appVersion={state.app_version}
        locale={prefs.locale}
        t={t}
        onClose={() => setAboutOpen(false)}
        onOpenExternal={url => window.aceStudio.openExternal(url)}
      />
    </div>
  );
}
