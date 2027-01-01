import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  AudioLines,
  BookOpen,
  Languages,
  Library,
  ListMusic,
  Palette,
  RefreshCw,
  Settings,
  SlidersHorizontal,
  Sparkles,
  Undo2,
  X,
} from 'lucide-react';
import { AboutNameplateModal, TapeDeckLoading, TapeDeckLockup } from './components/brand';
import { Button, Menu, SegmentedTabs } from './components/ui';
import { ExportVideoDialog, ReferenceTapePill, RetakeDialog, StatusBar, StemsDialog } from './components/daw';
import type { ReplaceSectionPayload, RerenderPayload } from './components/daw/RetakeDialog';
import { LibraryView } from './LibraryView';
import { PlayerDock } from './PlayerDock';
import { SettingsView } from './SettingsView';
import type { SettingsTab } from './settings/types';
import { WorksView, type EncodeUploadInput } from './WorksView';
import { createTranslator, pickLocalized } from './i18n';
import {
  applyStarterCombo,
  libraryEntryToModular,
  presetAudioKey,
  trackToModular,
} from './modularUtils';
import { MusicianView } from './studio/MusicianView';
import { classifyEngineStatus, engineBlockedReason } from './studio/EngineStatusBanner';
import { ScoreDialog } from './studio/score/ScoreDialog';
import { QuickView } from './studio/QuickView';
import { formatElapsedSec, initialChoices, ReverseView, type ReverseChoices } from './studio/ReverseView';
import { TakesPanel, type TrackActions } from './studio/TakesPanel';
import {
  applyPresetStyle,
  quickStyle,
  applyScore,
  convertCompositionToInstrumental,
  creationModeOf,
  normalizeComposition,
  withTakeSeed,
} from './studio/compositionOps';
import { buildGenerateRequest } from './studio/generate';
import { presetMeta } from './studio/presetCatalog';
import { changedSettings, countModifiedBasics, settingsBaseline } from './studio/settingsMeta';
import { useCompositionHistory } from './studio/useCompositionHistory';
import { onlineManualUrlForContext } from './manualLinks';
import type {
  ActiveReferenceTape,
  AppState,
  CoverTranscribeResult,
  CustomModularPreset,
  LibraryEntry,
  ModularComposition,
  MusicianPreset,
  NesDrumMode,
  PlayableItem,
  ReverseProgressEvent,
  ReverseUpdatedMeta,
  Preferences,
  ReverseVariationMode,
  ScoreToInstrumentalResult,
  StudioMode,
  StyleReverseAnalyzeOptions,
  StyleReverseResult,
  TrackQaScore,
  TrackRecipe,
  TrackRecord,
} from './types';

type TabKey = 'studio' | 'works' | 'library' | 'settings';

const THEMES: Array<{ value: Preferences['theme']; labelKey: string }> = [
  { value: 'dark', labelKey: 'settings.themeDark' },
  { value: 'light', labelKey: 'settings.themeLight' },
  { value: 'slassgear', labelKey: 'settings.themeSlassGear' },
  { value: 'system', labelKey: 'settings.themeSystem' },
];

const SUPPORTED_EDIT_FORMATS = new Set(['mp3', 'flac', 'wav', 'ogg']);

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
    zoom: raw?.zoom || 1,
    works: raw?.works || { favorites: false, kind: 'all', order: 'newest' },
  };
}

export function App() {
  const [state, setState] = useState<AppState | null>(null);
  const stateRef = useRef<AppState | null>(null);
  stateRef.current = state;
  const [prefs, setPrefs] = useState<Preferences>(() => normalizePrefs());
  const [tab, setTab] = useState<TabKey>('studio');
  /** The score of a finished track, or the one in the editor. */
  const [scoreOpen, setScoreOpen] = useState<TrackRecord | 'draft' | null>(null);
  const [convertingInstrumental, setConvertingInstrumental] = useState(false);
  const convertingRef = useRef(false);
  const scoreSessionRef = useRef(0);
  const [exporting, setExporting] = useState(false);
  const { composition, reference: activeReference, setComposition, setDoc, undo, redo, canUndo, canRedo } =
    useCompositionHistory(tab === 'studio' && !scoreOpen);
  const draftScoreRef = useRef(composition.score);
  draftScoreRef.current = composition.score;
  const [notice, setNotice] = useState<{ text: string; undo: boolean } | null>(null);
  const [setAsideSeen, setSetAsideSeen] = useState(false);
  const [submitting, setSubmitting] = useState(false);
  /** Undo in the score window stops at the score it was opened with. */
  const scoreAtOpen = useRef('');
  const compAtOpen = useRef<ModularComposition | null>(null);
  const [scoreMutatedInSession, setScoreMutatedInSession] = useState(false);
  const [scoreUndone, setScoreUndone] = useState(0);

  const updateScoreOpen = useCallback((next: TrackRecord | 'draft' | null) => {
    scoreSessionRef.current += 1;
    setScoreMutatedInSession(false);
    if (next !== 'draft') compAtOpen.current = null;
    setScoreOpen(next);
  }, []);
  const [error, setError] = useState<string | null>(null);
  const [bootError, setBootError] = useState<string | null>(null);
  const [aboutOpen, setAboutOpen] = useState(false);
  const [settingsTargetTab, setSettingsTargetTab] = useState<SettingsTab | null>(null);
  const consumeSettingsTargetTab = useCallback(() => setSettingsTargetTab(null), []);
  const [studioStatusMeta, setStudioStatusMeta] = useState<{
    warningsCount: number;
    onOpenWarnings?: () => void;
    onOpenOutput?: () => void;
  }>({ warningsCount: 0 });
  const [quickMoreOpen, setQuickMoreOpen] = useState(false);

  function openSettings(target?: SettingsTab) {
    if (target) setSettingsTargetTab(target);
    setTab('settings');
  }

  // Song reverse, melody transcription and retake
  const [reverseResult, setReverseResult] = useState<StyleReverseResult | null>(null);
  const [reverseChoices, setReverseChoices] = useState<ReverseChoices | null>(null);
  /** Not a preference: after a restart the page would be empty. */
  const [reverseOpen, setReverseOpen] = useState(false);
  const [reversingAudio, setReversingAudio] = useState(false);
  const [startingEngine, setStartingEngine] = useState(false);
  const startingEngineRef = useRef(false);
  const [reverseProgress, setReverseProgress] = useState<ReverseProgressEvent | null>(null);
  const [reverseStartedAt, setReverseStartedAt] = useState<number | null>(null);
  const [reverseTargetEngine, setReverseTargetEngine] = useState<string | null>(null);
  const [reverseUpdatedMeta, setReverseUpdatedMeta] = useState<ReverseUpdatedMeta | null>(null);
  const [transcribingCover, setTranscribingCover] = useState(false);
  /** The musician view should open on the melody score, once. */
  const [showScore, setShowScore] = useState(false);
  const [retakeTarget, setRetakeTarget] = useState<TrackRecord | null>(null);
  const [submittingRetake, setSubmittingRetake] = useState(false);
  const [retakeError, setRetakeError] = useState<string | null>(null);
  const [stemsTarget, setStemsTarget] = useState<TrackRecord | null>(null);
  const [exportVideoTarget, setExportVideoTarget] = useState<TrackRecord | null>(null);
  const evaluatingQaRef = useRef<Set<string>>(new Set());
  const [evaluatingQaIds, setEvaluatingQaIds] = useState<Set<string>>(() => new Set());
  const nesRenderingRef = useRef<Set<string>>(new Set());
  const [nesRenderingIds, setNesRenderingIds] = useState<Set<string>>(() => new Set());
  const inFlightDownloadsRef = useRef<Map<string, Promise<string | null>>>(new Map());
  const playIntentRef = useRef(0);
  const reverseSeqRef = useRef(0);

  // Audio player state
  const audioRef = useRef<HTMLAudioElement | null>(null);
  const pendingMetaRef = useRef<(() => void) | null>(null);
  const autoLoopRef = useRef(false);
  const [currentPlayable, setCurrentPlayable] = useState<PlayableItem | null>(null);
  const [playQueue, setPlayQueue] = useState<PlayableItem[]>([]);
  const [playing, setPlaying] = useState(false);
  const [currentTime, setCurrentTime] = useState(0);
  const [duration, setDuration] = useState(0);
  const [volume, setVolume] = useState(0.9);
  const [loop, setLoop] = useState(false);

  /** Order of the state requests: an answer older than what is shown is dropped. */
  const stateSeq = useRef(0);
  const shownSeq = useRef(0);
  const polling = useRef(false);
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
    const order = seq ?? ++stateSeq.current;
    if (order < shownSeq.current) return;
    shownSeq.current = order;
    setState(next);
    for (const job of next.jobs) {
      if (job.status === 'failed' && job.error && !seenFailedJobs.current.has(job.id)) {
        seenFailedJobs.current.add(job.id);
        setError(job.error);
      }
    }
  }, []);

  const refresh = useCallback(async () => {
    const seq = ++stateSeq.current;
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
      .catch(() => {});
    refresh().catch(err => {
      const msg = err instanceof Error ? err.message : String(err);
      setBootError(msg);
      setError(msg);
    });
  }, [applyThemeClass, refresh]);

  // The zoom keys are handled outside the page.
  useEffect(() => window.aceStudio.onPreferences(next => setPrefs(normalizePrefs(next))), []);

  useEffect(() => {
    const timer = setInterval(() => {
      // An answer can take longer than the interval (Windows needs seconds to find the engine stopped).
      if (polling.current) return;
      polling.current = true;
      refresh()
        .catch(() => {})
        .finally(() => {
          polling.current = false;
        });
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
      if (pendingMetaRef.current) {
        el.removeEventListener('loadedmetadata', pendingMetaRef.current);
        pendingMetaRef.current = null;
      }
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

  function showNotice(text: string, canUndo = false) {
    setError(null);
    setNotice({ text, undo: canUndo });
  }

  useEffect(() => {
    if (!notice) return;
    const timer = setTimeout(() => setNotice(null), notice.undo ? 9000 : 6000);
    return () => clearTimeout(timer);
  }, [notice]);

  // "Undo" in a notice means what the notice tells about: after another edit it would undo that one.
  const noticeFor = useRef({ notice, composition });
  useEffect(() => {
    if (noticeFor.current.notice !== notice) noticeFor.current = { notice, composition };
    else if (notice?.undo && noticeFor.current.composition !== composition) setNotice(null);
  }, [notice, composition]);

  function clearPendingMeta(el: HTMLAudioElement) {
    if (pendingMetaRef.current) {
      el.removeEventListener('loadedmetadata', pendingMetaRef.current);
      pendingMetaRef.current = null;
    }
  }

  function handleToggleLoop() {
    autoLoopRef.current = false;
    setLoop(l => {
      const next = !l;
      if (audioRef.current) audioRef.current.loop = next;
      return next;
    });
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

    if (same && seekSeconds === -1) {
      if (el.paused) el.play().catch(() => {});
      return;
    }

    if (same && seekSeconds !== undefined && seekSeconds >= 0) {
      clearPendingMeta(el);
      const applySeek = () => {
        const targetTime =
          Number.isFinite(el.duration) && el.duration > 0
            ? Math.min(seekSeconds, Math.max(0, el.duration - 0.25))
            : seekSeconds;
        el.currentTime = Math.max(0, targetTime);
        if (el.paused) el.play().catch(() => {});
      };
      if (el.readyState >= 1) {
        applySeek();
      } else {
        const onMeta = () => {
          pendingMetaRef.current = null;
          applySeek();
        };
        pendingMetaRef.current = onMeta;
        el.addEventListener('loadedmetadata', onMeta, { once: true });
      }
      return;
    }

    const carryTime = seekSeconds === -1 ? el.currentTime || 0 : seekSeconds || 0;
    let nextLoop = loop;
    if (!same) {
      if (item.defaultLoop && !loop) {
        nextLoop = true;
        autoLoopRef.current = true;
        setLoop(true);
      } else if (!item.defaultLoop && autoLoopRef.current) {
        nextLoop = false;
        autoLoopRef.current = false;
        setLoop(false);
      }
    }
    clearPendingMeta(el);
    setCurrentPlayable(item);
    setCurrentTime(carryTime);
    setDuration(0);
    el.src = window.aceStudio.assetUrl(item.audioPath);
    el.volume = volume;
    el.loop = nextLoop;
    const onMeta = () => {
      pendingMetaRef.current = null;
      if (carryTime > 0 && Number.isFinite(el.duration) && el.duration > 0) {
        el.currentTime = Math.min(carryTime, Math.max(0, el.duration - 0.25));
      }
      el.play().catch(() => {});
    };
    pendingMetaRef.current = onMeta;
    el.addEventListener('loadedmetadata', onMeta, { once: true });
    el.load();
  }

  function buildTrackQueue(tracks: TrackRecord[]): PlayableItem[] {
    return tracks.filter(tr => !tr.missing).map(tr => {
      const partner =
        (tr.source_vocal_track_id ? tracks.find(other => other.id === tr.source_vocal_track_id) : undefined) ||
        tracks.find(other => other.source_vocal_track_id === tr.id) ||
        (tr.batch_id ? tracks.find(other => other.batch_id === tr.batch_id && other.id !== tr.id) : undefined);
      return {
        id: `track:${tr.id}`,
        title: tr.title,
        subtitle: `${tr.bpm || '?'} BPM · ${tr.keyscale || 'Auto'} · seed ${tr.seed ?? '?'}`,
        audioPath: tr.audio_path,
        accent: '#18181b',
        partnerId: partner ? `track:${partner.id}` : undefined,
        defaultLoop: Boolean(tr.loop_mode),
      };
    });
  }

  function handlePlayTrack(track: TrackRecord, keepPosition = false) {
    if (!state) return;
    playIntentRef.current += 1;
    const trackQueue = buildTrackQueue(state.tracks);
    const target = trackQueue.find(q => q.id === `track:${track.id}`);
    if (target) {
      playItem(target, trackQueue, keepPosition ? -1 : undefined);
    }
  }

  function handleSeekTrack(track: TrackRecord, seconds: number) {
    if (!state) return;
    const clampedSeconds = Math.max(0, seconds);
    const el = audioRef.current;
    if (el && currentPlayable?.id === `track:${track.id}`) {
      clearPendingMeta(el);
      if (el.readyState >= 1) {
        const targetTime =
          Number.isFinite(el.duration) && el.duration > 0
            ? Math.min(clampedSeconds, Math.max(0, el.duration - 0.25))
            : clampedSeconds;
        el.currentTime = Math.max(0, targetTime);
        if (el.paused) el.play().catch(() => {});
      } else {
        const onMeta = () => {
          pendingMetaRef.current = null;
          const targetTime =
            Number.isFinite(el.duration) && el.duration > 0
              ? Math.min(clampedSeconds, Math.max(0, el.duration - 0.25))
              : clampedSeconds;
          el.currentTime = Math.max(0, targetTime);
          el.play().catch(() => {});
        };
        pendingMetaRef.current = onMeta;
        el.addEventListener('loadedmetadata', onMeta, { once: true });
      }
      return;
    }
    const trackQueue = buildTrackQueue(state.tracks);
    const target = trackQueue.find(q => q.id === `track:${track.id}`);
    if (target) {
      playItem(target, trackQueue, clampedSeconds);
    }
  }

  function dedupAudioDownload(
    key: string,
    callRpc: () => Promise<{ audio_path: string; state: AppState }>,
  ): Promise<string | null> {
    const existing = inFlightDownloadsRef.current.get(key);
    if (existing) return existing;
    const promise = (async () => {
      try {
        const res = await callRpc();
        applyState(res.state);
        return res.audio_path;
      } catch (err) {
        setError(err instanceof Error ? err.message : String(err));
        return null;
      } finally {
        inFlightDownloadsRef.current.delete(key);
      }
    })();
    inFlightDownloadsRef.current.set(key, promise);
    return promise;
  }

  function ensureLibraryEntryAudio(entry: LibraryEntry): Promise<string | null> {
    if (entry.audio_local_path) return Promise.resolve(entry.audio_local_path);
    if (!entry.audio) return Promise.resolve(null);
    return dedupAudioDownload(`lib:${entry.id}`, () =>
      window.aceStudio.call<{ audio_path: string; state: AppState }>('library.downloadAudio', {
        id: entry.id,
      }),
    );
  }

  async function handlePlayLibraryEntry(entry: LibraryEntry, seekSeconds?: number) {
    if (!state) return;
    const intent = ++playIntentRef.current;
    const audioPath = await ensureLibraryEntryAudio(entry);
    if (!audioPath || playIntentRef.current !== intent) return;

    const latestEntries = stateRef.current?.library.entries || state.library.entries;
    const partnerEntry =
      entry.kind === 'showcase' && (entry.variant === 'generic' || entry.variant === 'ambient')
        ? latestEntries.find(
            e =>
              e.kind === 'showcase' &&
              e.genre_key === entry.genre_key &&
              e.variant === (entry.variant === 'generic' ? 'ambient' : 'generic'),
          )
        : undefined;

    const showcaseQueue: PlayableItem[] = latestEntries
      .filter(e => e.audio_local_path || e.id === entry.id)
      .map(e => {
        const p = latestEntries.find(
          x =>
            x.kind === 'showcase' &&
            x.genre_key === e.genre_key &&
            x.variant === (e.variant === 'generic' ? 'ambient' : 'generic'),
        );
        return {
          id: `lib:${e.id}`,
          title: pickLocalized(e.title, prefs.locale),
          subtitle: `${pickLocalized(e.genre, prefs.locale)} · ${e.bpm || '?'} BPM`,
          audioPath: e.id === entry.id ? audioPath : e.audio_local_path!,
          accent: e.accent,
          partnerId: p ? `lib:${p.id}` : undefined,
          defaultLoop: Boolean(e.default_loop || e.loop_mode),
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
        defaultLoop: Boolean(entry.default_loop || entry.loop_mode),
      },
      showcaseQueue,
      seekSeconds,
    );
  }

  const liveAB = useMemo<{ partnerId: string; label: string } | null>(() => {
    if (!currentPlayable || !state) return null;
    if (currentPlayable.id.startsWith('track:')) {
      const curId = currentPlayable.id.slice('track:'.length);
      const cur = state.tracks.find(tr => tr.id === curId);
      if (!cur) {
        if (currentPlayable.partnerId?.startsWith('track:')) {
          const pid = currentPlayable.partnerId.slice('track:'.length);
          if (state.tracks.some(tr => tr.id === pid)) {
            return { partnerId: currentPlayable.partnerId, label: t('player.swapAB') };
          }
        }
        return null;
      }
      if (cur.source_vocal_track_id) {
        const vocal = state.tracks.find(tr => tr.id === cur.source_vocal_track_id);
        if (vocal) return { partnerId: `track:${vocal.id}`, label: t('timeline.swapToVocal') };
      }
      const inst = state.tracks.find(tr => tr.source_vocal_track_id === cur.id);
      if (inst) return { partnerId: `track:${inst.id}`, label: t('timeline.swapToInstrumental') };
      if (cur.batch_id) {
        const twin = state.tracks.find(tr => tr.batch_id === cur.batch_id && tr.id !== cur.id);
        if (twin) return { partnerId: `track:${twin.id}`, label: t('player.swapAB') };
      }
      return null;
    }
    if (currentPlayable.id.startsWith('lib:')) {
      if (!currentPlayable.partnerId?.startsWith('lib:')) return null;
      const pid = currentPlayable.partnerId.slice('lib:'.length);
      const exists = state.library.entries.some(e => e.id === pid);
      return exists ? { partnerId: currentPlayable.partnerId, label: t('player.swapAB') } : null;
    }
    return null;
  }, [currentPlayable, state, t]);

  function handleSwapAB() {
    if (!liveAB || !currentPlayable || !state) return;
    if (liveAB.partnerId.startsWith('lib:')) {
      const targetLibId = liveAB.partnerId.replace(/^lib:/, '');
      const entry = state.library.entries.find(e => e.id === targetLibId);
      if (entry) handlePlayLibraryEntry(entry, -1);
      return;
    }
    if (liveAB.partnerId.startsWith('track:')) {
      const targetTrackId = liveAB.partnerId.replace(/^track:/, '');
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
            defaultLoop: Boolean(tr.loop_mode),
          },
          buildTrackQueue(state.tracks),
          -1
        );
      }
    }
  }

  function handleDockSeek(sec: number, autoplay = false) {
    const el = audioRef.current;
    if (!el || !currentPlayable) return;
    const clampedBase = Math.max(0, sec);
    const apply = () => {
      const target =
        Number.isFinite(el.duration) && el.duration > 0
          ? Math.max(0, Math.min(clampedBase, el.duration))
          : clampedBase;
      el.currentTime = target;
      setCurrentTime(target);
      if (autoplay && el.paused) el.play().catch(() => {});
    };
    if (el.readyState >= 1) {
      apply();
    } else {
      clearPendingMeta(el);
      const onMeta = () => {
        pendingMetaRef.current = null;
        apply();
      };
      pendingMetaRef.current = onMeta;
      el.addEventListener('loadedmetadata', onMeta, { once: true });
    }
  }

  function handleStepQueue(delta: number) {
    if (!currentPlayable || playQueue.length === 0) return;
    const idx = playQueue.findIndex(q => q.id === currentPlayable.id);
    if (idx < 0) return;
    const nextIdx = (idx + delta + playQueue.length) % playQueue.length;
    playItem(playQueue[nextIdx], playQueue, 0);
  }

  function handleLoadPreset(preset: MusicianPreset, forMusician = false) {
    setDoc(doc => {
      const next = applyPresetStyle(doc.composition, preset, state?.musician, prefs.locale);
      return { composition: forMusician ? next : quickStyle(doc.composition, next, state?.musician, prefs.locale), reference: null };
    });
    const activeVariant =
      preset.active_variant_id && preset.variants && preset.variants.length > 1
        ? preset.variants.find(v => v.id === preset.active_variant_id)
        : undefined;
    const baseName = pickLocalized(preset.name, prefs.locale);
    const displayName = activeVariant
      ? `${baseName} · ${pickLocalized(activeVariant.tag, prefs.locale)}`
      : baseName;
    showNotice(t('quick.styleLoaded', { name: displayName }), true);
  }

  function handleLoadCustom(preset: CustomModularPreset) {
    const saved = normalizeComposition(preset.composition);
    // The saved description belongs to this style, and goes when another one is picked.
    const style = { ...saved, autoPrompt: saved.freePrompt.trim() || undefined };
    setDoc(doc => ({ composition: quickStyle(doc.composition, style, state?.musician, prefs.locale), reference: null }));
    showNotice(t('quick.styleLoaded', { name: preset.name }), true);
  }

  function handleApplyEntry(entry: LibraryEntry) {
    setDoc(() => ({
      composition: libraryEntryToModular(entry, prefs.locale, state?.musician),
      reference: null,
    }));
    showNotice(t('library.appliedTemplate', { title: pickLocalized(entry.title, prefs.locale) }), true);
  }

  /** Read back what a track was made from. Tracks from older versions only have their prompt. */
  async function readTrackRecipe(track: TrackRecord): Promise<{ recipe: TrackRecipe; complete: boolean }> {
    if (track.has_recipe) {
      const res = await window.aceStudio.call<{ recipe: TrackRecipe | null }>('track.recipe', { id: track.id });
      if (res.recipe) {
        return {
          recipe: { ...res.recipe, composition: normalizeComposition(res.recipe.composition) },
          complete: true,
        };
      }
    }
    const composition = { ...trackToModular(track), name: track.base_title || track.title };
    return { recipe: { version: 0, composition }, complete: false };
  }

  async function handleContinueEditing(track: TrackRecord, sameSeed = false) {
    try {
      const { recipe, complete } = await readTrackRecipe(track);
      setDoc(() => ({
        composition: sameSeed ? withTakeSeed(recipe.composition, track) : recipe.composition,
        reference: recipe.reference || null,
      }));
      openStudio();
      const key = complete ? 'takes.restored' : 'takes.restoredPromptOnly';
      const text = t(key, { title: track.title });
      showNotice(sameSeed ? `${text} ${t('takes.seedKept', { seed: track.seed ?? '' })}` : text, true);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  /** The recipe of a track with the score the model wrote for it, to change the score and render again. */
  async function handleContinueWithScore(track: TrackRecord) {
    if (!track.score_abc) return;
    try {
      const { recipe } = await readTrackRecipe(track);
      // The score came back already transposed: doing it again would move it twice.
      const composition = { ...applyScore(recipe.composition, track.score_abc, prefs.locale), scoreSemitones: 0, scoreOctaves: 0 };
      setDoc(() => ({ composition, reference: recipe.reference || null }));
      updateScoreOpen(null);
      setShowScore(true);
      openStudio('pro');
      showNotice(t('takes.restoredWithScore', { title: track.title }), true);
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  /** Move vocal melody notes into V: Ins, keep chords on Vocal, clear lyrics, and switch to Instrumental. */
  async function handleToInstrumental(target: TrackRecord | 'draft') {
    if (convertingRef.current) return;
    const sourceAbc = target === 'draft' ? draftScoreRef.current : target.score_abc || '';
    if (!sourceAbc.trim()) return;
    const session = scoreSessionRef.current;
    convertingRef.current = true;
    setConvertingInstrumental(true);
    setError(null);
    try {
      const res = await window.aceStudio.call<ScoreToInstrumentalResult>('score.toInstrumental', {
        abc: sourceAbc,
      });
      if (scoreSessionRef.current !== session) return;
      const nextAbc = res?.abc || sourceAbc;
      if (target === 'draft') {
        if (draftScoreRef.current !== sourceAbc) return;
        setScoreUndone(0);
        setScoreMutatedInSession(true);
        setComposition(
          prev => (prev.score === sourceAbc ? convertCompositionToInstrumental(prev, nextAbc, false) : prev),
          { merge: false },
        );
      } else {
        const { recipe } = await readTrackRecipe(target);
        if (scoreSessionRef.current !== session) return;
        const nextComp = convertCompositionToInstrumental(recipe.composition, nextAbc, true);
        setDoc(() => ({ composition: nextComp, reference: recipe.reference || null }), { merge: false });
        updateScoreOpen(null);
        setShowScore(true);
        openStudio('pro');
      }
      showNotice(
        res?.already_instrumental
          ? t('score.alreadyInstrumental')
          : t('score.toInstrumentalSuccess', { moved: res?.moved ?? 0, chords: res?.chords_kept ?? 0 }),
        true,
      );
    } catch (err) {
      if (scoreSessionRef.current !== session) return;
      const msg = err instanceof Error ? err.message : String(err);
      setError(t('score.toInstrumentalFailed', { error: msg }));
    } finally {
      convertingRef.current = false;
      setConvertingInstrumental(false);
    }
  }

  function openDraftScore() {
    scoreAtOpen.current = composition.score;
    compAtOpen.current = composition;
    setScoreUndone(0);
    updateScoreOpen('draft');
  }

  /** Go to the studio, in the mode last used unless one is named. */
  function openStudio(mode?: StudioMode) {
    setReverseOpen(mode === 'reverse');
    if (mode && mode !== 'reverse' && mode !== prefs.studioMode) void updatePrefs({ studioMode: mode });
    setTab('studio');
  }

  async function handleGenerate(from?: { composition: ModularComposition; reference: ActiveReferenceTape }) {
    if (submitting) return;
    if (blocked) {
      showNotice(blocked);
      return;
    }
    const targetComp = from?.composition || composition;
    if (
      creationModeOf(targetComp) === 'instrumental' &&
      !(targetComp.score || '').trim() &&
      targetComp.instrumentalStrategy === 'vocal-score-transfer' &&
      !(targetComp.draftLyrics || '').trim()
    ) {
      showNotice(t('timeline.draftLyricsRequired'));
      return;
    }
    setSubmitting(true);
    setError(null);
    try {
      const { title, payload } = await buildGenerateRequest(targetComp, {
        titleFrom: !from && prefs.studioMode === 'simple' ? 'description' : 'name',
        reference: from ? from.reference : activeReference,
        fallbackTitle: t('takes.untitled'),
        hissyfilterReady: Boolean(state?.engine_capabilities?.hissyfilter_ready),
      });
      applyState(await window.aceStudio.call<AppState>('track.generate', payload));
      showNotice(t(audioJobs.length > 0 ? 'takes.queued' : 'takes.started', { title }));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmitting(false);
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

  async function handleMany(method: 'track.favoriteMany' | 'track.deleteMany', params: Record<string, unknown>) {
    try {
      const res = await window.aceStudio.call<AppState & { failed?: string[] }>(method, params);
      applyState(res);
      if (res.failed?.length) setError(t('works.notDeleted', { count: res.failed.length, names: res.failed.join(', ') }));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleExportMany(ids: string[]) {
    const dest = await window.aceStudio.choose('exportDir');
    if (!dest) return;
    setExporting(true);
    showNotice(t('works.exporting', { count: ids.length }));
    try {
      const res = await window.aceStudio.call<{ exported: number; dest_dir: string; failed: string[] }>('track.exportMany', { ids, dest_dir: dest });
      showNotice(t('works.exported', { count: res.exported, path: res.dest_dir }));
      if (res.failed.length) setError(t('works.notExported', { count: res.failed.length, names: res.failed.join(', ') }));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      setExporting(false);
    }
  }

  async function handleDownloadAudioFile(
    audioPath: string,
    suggestedTitle: string,
    fallbackFilename?: string,
  ) {
    const extMatch = /\.([a-z0-9]+)$/i.exec(audioPath);
    const ext = extMatch ? extMatch[1].toLowerCase() : 'mp3';
    const sanitizeName = (raw: string) =>
      raw
        .replace(/[\x00-\x1f\\/:*?"<>|]+/g, ' ')
        .replace(/\s+/g, ' ')
        .trim()
        .replace(/\.+$/g, '')
        .slice(0, 72);
    const stripTrailingExt = (stem: string) =>
      stem.replace(new RegExp(`\\.${ext}$`, 'i'), '').replace(/\.+$/g, '').trim();

    let defaultName: string;
    if (fallbackFilename) {
      const cleaned = sanitizeName(fallbackFilename);
      defaultName = cleaned ? (cleaned.toLowerCase().endsWith(`.${ext}`) ? cleaned : `${stripTrailingExt(cleaned)}.${ext}`) : `audio.${ext}`;
    } else {
      const safeStem = stripTrailingExt(sanitizeName(suggestedTitle));
      defaultName = safeStem ? `${safeStem}.${ext}` : `audio.${ext}`;
    }
    const dest = await window.aceStudio.choose('saveAudio', { defaultName });
    if (!dest) return;
    try {
      const res = await window.aceStudio.call<{ exported_path: string }>('track.export', {
        source_path: audioPath,
        dest_path: dest,
      });
      showNotice(t('studio.exportedNotice', { path: res.exported_path }));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    }
  }

  async function handleExport(track: TrackRecord) {
    await handleDownloadAudioFile(track.audio_path, track.title, track.filename);
  }

  function resolvePresetAudioPath(preset: MusicianPreset): Promise<string | null> {
    if (preset.sample_audio_path) return Promise.resolve(preset.sample_audio_path);
    if (!preset.sample_audio) return Promise.resolve(null);
    const audioKey = presetAudioKey(preset);
    return dedupAudioDownload(`preset:${audioKey}`, () =>
      window.aceStudio.call<{ audio_path: string; state: AppState }>('musician.downloadSample', {
        id: audioKey,
      }),
    );
  }

  async function handlePlayPreset(preset: MusicianPreset) {
    const intent = ++playIntentRef.current;
    const audioPath = await resolvePresetAudioPath(preset);
    if (!audioPath || playIntentRef.current !== intent) return;
    const audioKey = presetAudioKey(preset);
    const activeVariant =
      preset.active_variant_id && preset.variants && preset.variants.length > 1
        ? preset.variants.find(v => v.id === preset.active_variant_id && !v.is_default && v.id !== 'default')
        : undefined;
    const meta = presetMeta(preset, prefs.locale, t);
    const target: PlayableItem = {
      id: `musician:${audioKey}`,
      title: pickLocalized(preset.name, prefs.locale),
      subtitle: activeVariant ? `${pickLocalized(activeVariant.tag, prefs.locale)} · ${meta}` : meta,
      audioPath,
      accent: preset.accent,
    };
    const isVariant = audioKey !== preset.id;
    const allReady = (stateRef.current?.musician?.presets || [])
      .filter(p => p.sample_audio_path || (!isVariant && p.id === preset.id))
      .map(p => ({
        id: `musician:${p.id}`,
        title: pickLocalized(p.name, prefs.locale),
        subtitle: presetMeta(p, prefs.locale, t),
        audioPath: !isVariant && p.id === preset.id ? audioPath : p.sample_audio_path!,
        accent: p.accent,
      }));
    const queue = isVariant
      ? [target, ...allReady.filter(item => item.id !== target.id)]
      : allReady.length > 0
        ? allReady
        : [target];
    playItem(target, queue);
  }

  async function handleDownloadPreset(preset: MusicianPreset) {
    const audioPath = await resolvePresetAudioPath(preset);
    if (!audioPath) return;
    const audioKey = presetAudioKey(preset);
    const title = pickLocalized(preset.name, prefs.locale);
    const extMatch = /\.([a-z0-9]+)$/i.exec(audioPath);
    const ext = extMatch ? extMatch[1].toLowerCase() : 'mp3';
    const safeStem = audioKey.replace('@', '-');
    await handleDownloadAudioFile(audioPath, title, `${safeStem}.${ext}`);
  }

  async function handleDownloadLibraryEntry(entry: LibraryEntry) {
    if (!entry.audio) return;
    const audioPath = await ensureLibraryEntryAudio(entry);
    if (!audioPath) return;
    const title = pickLocalized(entry.title, prefs.locale);
    const baseName = entry.audio.filename.split('/').pop() || `${entry.id}.${entry.audio.format}`;
    await handleDownloadAudioFile(audioPath, title, baseName);
  }

  async function handleDownloadCurrentPlayable() {
    if (!currentPlayable?.audioPath) return;
    const ownTrack = state?.tracks.find(tr => currentPlayable.id === `track:${tr.id}`);
    if (ownTrack) {
      await handleExport(ownTrack);
      return;
    }
    const libEntry = state?.library.entries.find(e => currentPlayable.id === `lib:${e.id}`);
    if (libEntry) {
      await handleDownloadLibraryEntry(libEntry);
      return;
    }
    await handleDownloadAudioFile(currentPlayable.audioPath, currentPlayable.title);
  }

  async function handleSetAsideSeen() {
    setSetAsideSeen(true);
    try {
      applyState(await window.aceStudio.call<AppState>('files.setAsideSeen'));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err)); // It comes back at the next start.
    }
  }

  async function handleEvaluateQa(track: TrackRecord) {
    if (evaluatingQaRef.current.has(track.id)) return;
    evaluatingQaRef.current.add(track.id);
    setEvaluatingQaIds(new Set(evaluatingQaRef.current));
    setError(null);
    try {
      const res = await window.aceStudio.call<{ id: string; qa: TrackQaScore | null; track?: TrackRecord }>(
        'track.evaluateQa',
        { id: track.id },
      );
      const nextQa = res?.qa ?? res?.track?.qa ?? null;
      const stillExists = Boolean(stateRef.current?.tracks.some(tr => tr.id === track.id));
      setState(prev => {
        if (!prev || !prev.tracks.some(tr => tr.id === track.id)) return prev;
        return {
          ...prev,
          tracks: prev.tracks.map(tr =>
            tr.id === track.id ? { ...tr, qa: nextQa ?? tr.qa } : tr,
          ),
        };
      });
      if (stillExists && nextQa) {
        showNotice(t('qa.evaluatedNotice', { score: nextQa.total_score.toFixed(1), grade: nextQa.grade }));
      }
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      evaluatingQaRef.current.delete(track.id);
      setEvaluatingQaIds(new Set(evaluatingQaRef.current));
    }
  }

  async function handleRenderNesHardware(track: TrackRecord, drumMode: NesDrumMode) {
    if (!track.score_abc?.trim()) return;
    if (nesRenderingRef.current.has(track.id)) return;
    nesRenderingRef.current.add(track.id);
    setNesRenderingIds(new Set(nesRenderingRef.current));
    setError(null);
    try {
      const res = await window.aceStudio.call<{
        track?: TrackRecord;
        state?: AppState;
        id?: string;
      }>('track.renderNesHardware', {
        id: track.id,
        score_abc: track.score_abc,
        drum_mode: drumMode,
        audio_format: 'mp3',
      });
      let latestTracks: TrackRecord[] = stateRef.current?.tracks || [];
      if (res?.state) {
        applyState(res.state);
        latestTracks = res.state.tracks;
      } else {
        const seq = ++stateSeq.current;
        const nextState = await window.aceStudio.call<AppState>('state');
        setBootError(null);
        applyState(nextState, seq);
        latestTracks = nextState.tracks;
      }
      const createdId = res?.track?.id || res?.id;
      const renderedTrack =
        (createdId ? latestTracks.find(tr => tr.id === createdId) : undefined) ||
        res?.track ||
        latestTracks[0];
      if (renderedTrack?.audio_path) {
        playIntentRef.current += 1;
        const trackQueue = buildTrackQueue(latestTracks.length > 0 ? latestTracks : [renderedTrack]);
        const target = trackQueue.find(q => q.id === `track:${renderedTrack.id}`);
        if (target) {
          playItem(target, trackQueue);
        }
      }
      showNotice(
        t('qa.nesRender.successToast', {
          title: renderedTrack?.title || track.title,
        }),
      );
    } catch (err) {
      setError(
        t('qa.nesRender.errorToast', {
          error: err instanceof Error ? err.message : String(err),
        }),
      );
    } finally {
      nesRenderingRef.current.delete(track.id);
      setNesRenderingIds(new Set(nesRenderingRef.current));
    }
  }

  useEffect(() => {
    const offProgress = window.aceStudio.onReverseProgress?.(step => {
      if (!step || !step.stage) return;
      if (step.requestId !== undefined && step.requestId !== reverseSeqRef.current) return;
      setReverseProgress(step);
    });
    return () => {
      offProgress?.();
    };
  }, []);

  async function handleAnalyzeReferenceAudio(
    audioPath: string,
    options: StyleReverseAnalyzeOptions = {},
    mode?: ReverseVariationMode,
  ) {
    if (!audioPath || !audioPath.trim()) return;
    const seq = ++reverseSeqRef.current;
    const startedAt = Date.now();
    const isRefine = Boolean(options.providerOverride || options.useMultimodal || options.cliOverride);
    const targetEngine =
      options.cliOverride && options.cliOverride !== 'auto'
        ? options.cliOverride
        : options.providerOverride === 'cli'
          ? 'cli'
          : options.providerOverride === 'openai-compatible' || options.useMultimodal
            ? 'multimodal'
            : null;
    openStudio('reverse');
    setReverseUpdatedMeta(null);
    if (audioPath !== reverseResult?.source_path) {
      setReverseResult(null);
      setReverseChoices(null);
    }
    setReversingAudio(true);
    setReverseStartedAt(startedAt);
    setReverseTargetEngine(targetEngine);
    setReverseProgress({ stage: 'decode', requestId: seq });
    setError(null);
    try {
      const params: Record<string, unknown> = {
        audio_path: audioPath,
        request_id: seq,
      };
      if (options.useMultimodal !== undefined) {
        params.use_multimodal = options.useMultimodal;
      }
      if (options.providerOverride) {
        params.provider_override = options.providerOverride;
      }
      if (options.cliOverride) {
        params.cli_override = options.cliOverride;
      }
      const res = await window.aceStudio.call<StyleReverseResult>('style.reverse', params);
      if (seq !== reverseSeqRef.current) return;
      const elapsedSec = Math.max(1, Math.round((Date.now() - startedAt) / 1000));
      const hadFallback = Boolean(res.multimodal_error);
      const aiActuallyRan = Boolean(res.cli_used) || /multimodal|openai/i.test(String(res.analyzer || ''));
      const refineSucceeded = Boolean(isRefine && !hadFallback && aiActuallyRan);
      const usedEngineLabel = res.cli_used
        ? t('reverse.badgeCliGeneric', { cli: res.cli_used })
        : /multimodal|openai/i.test(String(res.analyzer || ''))
          ? t('reverse.badgeMultimodal')
          : t('reverse.badgeOnnxTagger');
      setReverseResult(res);
      setReverseUpdatedMeta({
        seq,
        engine: usedEngineLabel,
        elapsedSec,
        refined: refineSucceeded,
        hadFallback: hadFallback || (isRefine && !aiActuallyRan),
      });
      // Analysing the same audio again keeps the direction; what was found may differ.
      setReverseChoices(prev => {
        const next = initialChoices(res, mode || prev?.mode);
        return prev ? { ...next, keep: prev.keep, ensembleId: prev.ensembleId } : next;
      });
      if (refineSucceeded) {
        showNotice(
          t('reverse.refineSuccessToast', { engine: usedEngineLabel, time: formatElapsedSec(elapsedSec) }),
          true,
        );
      }
    } catch (err) {
      if (seq !== reverseSeqRef.current) return;
      const msg = err instanceof Error ? err.message : String(err);
      setError(t('reverse.errorToast', { error: msg }));
    } finally {
      if (seq === reverseSeqRef.current) {
        setReversingAudio(false);
        setReverseProgress(null);
        setReverseStartedAt(null);
        setReverseTargetEngine(null);
      }
    }
  }

  async function handleStartService() {
    if (startingEngineRef.current) return;
    startingEngineRef.current = true;
    setStartingEngine(true);
    setError(null);
    try {
      const next = await window.aceStudio.call<AppState>('setup.serviceStart');
      applyState(next);
      showNotice(t('statusBar.engineStartedToast'));
    } catch (err) {
      setError(err instanceof Error ? err.message : String(err));
    } finally {
      startingEngineRef.current = false;
      setStartingEngine(false);
    }
  }

  function handleOpenReverseSettings() {
    openSettings('reverse');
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
    // The page may still hold this very audio with everything chosen for it.
    if (reverseResult?.source_path === activeReference.sourcePath) {
      openStudio('reverse');
      return;
    }
    // A reference restored from a saved track has no analysis with it.
    if (!activeReference.result) {
      void handleAnalyzeReferenceAudio(activeReference.sourcePath, {}, activeReference.mode);
      return;
    }
    setReverseResult(activeReference.result);
    setReverseChoices(initialChoices(activeReference.result, activeReference.mode));
    openStudio('reverse');
  }

  /** The composition of the reverse page becomes what every mode edits. */
  function takeOverReverse(next: ModularComposition, mode: ReverseVariationMode): ActiveReferenceTape | null {
    if (!reverseResult) return null;
    const reference: ActiveReferenceTape = {
      sourcePath: reverseResult.source_path,
      filename: reverseResult.filename,
      bpm: Math.round(reverseResult.bpm || 0),
      keyLabel: reverseResult.key_label || '',
      mode,
      durationSeconds: reverseResult.duration_seconds,
      energyCurve: reverseResult.energy_curve,
      result: reverseResult,
    };
    setDoc(() => ({ composition: next, reference }));
    return reference;
  }

  async function handleChooseReference() {
    openStudio('reverse');
    const picked = await window.aceStudio.choose('audioFile');
    if (picked) await handleAnalyzeReferenceAudio(picked);
  }

  async function handleUseLibraryAsStyleRef(entry: LibraryEntry) {
    const audioPath = await ensureLibraryEntryAudio(entry);
    if (audioPath) await handleAnalyzeReferenceAudio(audioPath);
  }

  async function handleTranscribeCover(next: ModularComposition, mode: ReverseVariationMode) {
    const audioPath = reverseResult?.source_path;
    if (!audioPath) return;
    setTranscribingCover(true);
    setError(null);
    try {
      const res = await window.aceStudio.call<CoverTranscribeResult>('cover.transcribe', { audio_path: audioPath });
      takeOverReverse(applyScore(next, res.abc, prefs.locale), mode);
      setShowScore(true);
      openStudio('pro');
      showNotice(t('cover.successToast', { name: res.filename || reverseResult.filename }), true);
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
    abcPrefix?: string;
    hissyfilter?: number;
  }) {
    setSubmittingRetake(true);
    setRetakeError(null);
    setError(null);
    const targetTitle = retakeTarget?.title || 'Track';
    try {
      const rpcParams: Record<string, unknown> = {
        track_id: payload.trackId,
        at_seconds: payload.atSeconds,
        take_count: payload.takeCount,
        seed: payload.seed,
      };
      if (payload.abcPrefix) {
        rpcParams.abc_prefix = payload.abcPrefix;
      }
      if (payload.hissyfilter !== undefined) {
        rpcParams.hissyfilter = payload.hissyfilter;
      }
      await window.aceStudio.call<{ job_id?: string }>('track.retake', rpcParams);
      setRetakeTarget(null);
      setRetakeError(null);
      await refresh();
      showNotice(
        t(payload.abcPrefix ? 'retake.submittedScoreToast' : 'retake.submittedToast', {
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

  async function handleReplaceSectionSubmit(payload: ReplaceSectionPayload) {
    setSubmittingRetake(true);
    setRetakeError(null);
    setError(null);
    const targetTitle = retakeTarget?.title || 'Track';
    try {
      const rpcParams: Record<string, unknown> = {
        track_id: payload.trackId,
        start_seconds: payload.startSeconds,
        end_seconds: payload.endSeconds,
        take_count: payload.takeCount,
        seed: payload.seed,
      };
      if (payload.lengthSeconds !== undefined) rpcParams.length_seconds = payload.lengthSeconds;
      if (payload.lyrics !== undefined) rpcParams.lyrics = payload.lyrics;
      if (payload.caption !== undefined) rpcParams.caption = payload.caption;
      if (payload.hissyfilter !== undefined) rpcParams.hissyfilter = payload.hissyfilter;
      const parentFormat = retakeTarget?.format?.toLowerCase();
      if (parentFormat && SUPPORTED_EDIT_FORMATS.has(parentFormat)) {
        rpcParams.format = parentFormat;
      }
      const res = await window.aceStudio.call<{ job_id?: string; state?: AppState }>(
        'track.replaceSection',
        rpcParams,
      );
      setRetakeTarget(null);
      setRetakeError(null);
      if (res?.state) applyState(res.state);
      else await refresh();
      showNotice(
        t(
          payload.op === 'cut'
            ? 'retake.submittedCutToast'
            : payload.op === 'insert'
              ? 'retake.submittedInsertToast'
              : 'retake.submittedReplaceToast',
          {
            start: formatMmSs(payload.startSeconds),
            end: formatMmSs(payload.endSeconds),
            title: targetTitle,
          },
        ),
      );
    } catch (err) {
      setRetakeError(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmittingRetake(false);
    }
  }

  async function handleRerenderSubmit(payload: RerenderPayload) {
    setSubmittingRetake(true);
    setRetakeError(null);
    setError(null);
    const targetTitle = retakeTarget?.title || 'Track';
    try {
      const rpcParams: Record<string, unknown> = {
        track_id: payload.trackId,
        strength: payload.strength,
        take_count: payload.takeCount,
        seed: payload.seed,
      };
      if (payload.hissyfilter !== undefined) rpcParams.hissyfilter = payload.hissyfilter;
      const parentFormat = retakeTarget?.format?.toLowerCase();
      if (parentFormat && SUPPORTED_EDIT_FORMATS.has(parentFormat)) {
        rpcParams.format = parentFormat;
      }
      const res = await window.aceStudio.call<{ job_id?: string; state?: AppState }>(
        'track.rerender',
        rpcParams,
      );
      setRetakeTarget(null);
      setRetakeError(null);
      if (res?.state) applyState(res.state);
      else await refresh();
      showNotice(
        t('retake.submittedRerenderToast', {
          strength: payload.strength.toFixed(2),
          title: targetTitle,
        }),
      );
    } catch (err) {
      setRetakeError(err instanceof Error ? err.message : String(err));
    } finally {
      setSubmittingRetake(false);
    }
  }

  async function handleEncodeUpload(payload: EncodeUploadInput) {
    const res = await window.aceStudio.call<{ track?: TrackRecord; state?: AppState }>(
      'track.encodeUpload',
      {
        audio_path: payload.audioPath,
        title: payload.title,
        caption: payload.caption,
        lyrics: payload.lyrics,
      },
    );
    if (res?.state) applyState(res.state);
    else await refresh();
    showNotice(t('works.encodeSuccessToast', { title: res?.track?.title || payload.title || '' }));
  }

  const pauseMain = useCallback(() => audioRef.current?.pause(), []);

  const compMode = creationModeOf(composition);
  const hissyReady = Boolean(state?.engine_capabilities?.hissyfilter_ready);
  const studioBaseline = useMemo(
    () => settingsBaseline(composition, state?.musician, prefs.locale),
    [composition.basePresetId, composition.baseVariantId, compMode, state?.musician, prefs.locale],
  );
  const modifiedCount = useMemo(
    () =>
      changedSettings(composition, studioBaseline, hissyReady).filter(k => k !== 'takeCount').length +
      countModifiedBasics(composition, studioBaseline),
    [composition, studioBaseline, hissyReady],
  );

  useEffect(() => {
    if (tab !== 'studio' || reverseOpen || prefs.studioMode !== 'simple') {
      setQuickMoreOpen(false);
    }
  }, [tab, reverseOpen, prefs.studioMode]);

  const active = state?.jobs.filter(j => j.status === 'running' || j.status === 'queued') || [];
  /** Newest first in the state; here in the order they are made. */
  const audioJobs = active
    .filter(j => j.kind === 'generate' || j.kind === 'retake' || j.kind === 'replace_section' || j.kind === 'rerender')
    .reverse();
  const engineLifecycle = classifyEngineStatus(state, startingEngine);
  const blocked = engineBlockedReason(engineLifecycle, t);

  if (!state) {
    return (
      <div
        data-testid="boot-loading-screen"
        className="flex h-screen flex-col items-center justify-center gap-4 bg-background px-6 text-center"
      >
        <TapeDeckLoading
          error={Boolean(bootError)}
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

  const runningJob = active.find(j => j.status === 'running') || active[0];
  const waitingJobs = Math.max(0, active.length - 1);

  function handleRefreshLibrary() {
    window.aceStudio
      .call<AppState>('library.refresh')
      .then(applyState)
      .catch(e => setError(String(e)));
  }

  const retakePlaybackSeconds =
    retakeTarget && currentPlayable?.id === `track:${retakeTarget.id}`
      ? currentTime
      : undefined;

  const playingRefPath =
    playing && currentPlayable?.id.startsWith('ref:') ? currentPlayable.audioPath : null;

  const audioJob = audioJobs[0];

  const trackActions: TrackActions = {
    play: handlePlayTrack,
    seekTrack: handleSeekTrack,
    favorite: handleToggleFavorite,
    rename: handleRenameTrack,
    remove: handleDeleteTrack,
    exportAudio: track => void handleExport(track),
    continueEditing: track => void handleContinueEditing(track),
    continueWithScore: track => void handleContinueWithScore(track),
    sameSeed: track => void handleContinueEditing(track, true),
    retake: handleRetakeTrack,
    openStems: track => setStemsTarget(track),
    exportVideo: track => setExportVideoTarget(track),
    useAsReference: track => void handleAnalyzeReferenceAudio(track.audio_path),
    viewScore: track => updateScoreOpen(track),
    evaluateQa: track => void handleEvaluateQa(track),
    evaluatingQaIds,
    renderNesHardware: (track, drumMode) => handleRenderNesHardware(track, drumMode),
    nesRenderingIds,
  };

  const takesPanel = (
    <TakesPanel
      tracks={state.tracks}
      jobs={audioJobs}
      composition={composition}
      currentPlayable={currentPlayable}
      playing={playing}
      currentTime={currentTime}
      playerDuration={duration}
      loop={loop}
      onToggleLoop={handleToggleLoop}
      hissyReady={Boolean(state.engine_capabilities?.hissyfilter_ready)}
      locale={prefs.locale}
      t={t}
      actions={trackActions}
      onOpenWorks={() => setTab('works')}
    />
  );

  const referenceBar = activeReference ? (
    <ReferenceTapePill
      reference={activeReference}
      lang={prefs.locale}
      t={t}
      isPlaying={playingRefPath === activeReference.sourcePath}
      onPlayReference={handlePlayReference}
      onReopenReverse={handleReopenReverse}
      onClearReference={() => setDoc(doc => ({ ...doc, reference: null }))}
    />
  ) : null;

  type NavKey = StudioMode | Exclude<TabKey, 'studio'>;
  const studioMode: StudioMode = reverseOpen ? 'reverse' : prefs.studioMode;
  const navValue: NavKey = tab === 'studio' ? studioMode : tab;
  // Reference pages shrink to icons in a narrow window; the ways to make music keep their names.
  const navLabel = (Icon: typeof Sparkles, text: string, collapsible = false) => (
    <span className="inline-flex items-center gap-1.5 whitespace-nowrap" title={text}>
      <Icon className="h-3.5 w-3.5 shrink-0" />
      <span className={collapsible ? (prefs.locale === 'en' ? 'sr-only min-[1500px]:not-sr-only' : 'sr-only xl:not-sr-only') : undefined}>{text}</span>
    </span>
  );

  return (
    <div className="flex h-screen flex-col overflow-hidden bg-background text-foreground">
      <audio ref={audioRef} preload="metadata" />

      {/* Making music and what came out of it stand out; the rest of the bar stays quiet. */}
      <header className="flex shrink-0 flex-wrap items-center justify-between gap-x-4 gap-y-2 border-b border-border bg-card px-5 py-2.5">
        <div className="flex flex-wrap items-center gap-x-5 gap-y-2 max-md:contents">
          <TapeDeckLockup
            onOpenAbout={() => setAboutOpen(true)}
            badgeTitle={t('about.badgeTitle')}
          />

          <nav aria-label="Primary" className="flex items-center gap-2 max-md:order-last">
            <SegmentedTabs<NavKey>
              value={navValue}
              onValueChange={next => {
                if (next === 'simple' || next === 'reverse' || next === 'pro') openStudio(next);
              }}
              items={[
                { value: 'simple', label: navLabel(Sparkles, t('mode.simple')), testId: 'mode-switch-simple' },
                { value: 'reverse', label: navLabel(AudioLines, t('mode.reverse')), testId: 'mode-switch-reverse' },
                { value: 'pro', label: navLabel(SlidersHorizontal, t('mode.pro')), testId: 'mode-switch-pro' },
              ]}
            />
            <SegmentedTabs<NavKey>
              value={navValue}
              onValueChange={next => setTab(next as TabKey)}
              className="border-transparent bg-transparent"
              items={[
                { value: 'works', label: navLabel(ListMusic, t('nav.works')), testId: 'nav-works' },
                { value: 'library', label: navLabel(Library, t('nav.library'), true), testId: 'nav-library' },
              ]}
            />
          </nav>
        </div>

        {/* Right Controls */}
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            data-testid="nav-knowledge"
            aria-label={t('nav.knowledge')}
            title={t('nav.knowledge')}
            onClick={() => void window.aceStudio.openExternal(onlineManualUrlForContext(prefs.locale, tab, studioMode))}
            className="inline-flex h-7 w-7 items-center justify-center rounded-md border border-transparent text-muted-foreground transition-colors hover:bg-accent hover:text-foreground cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <BookOpen className="h-3.5 w-3.5" aria-hidden="true" />
          </button>

          <button
            type="button"
            data-testid="nav-settings"
            aria-label={t('nav.settings')}
            aria-current={navValue === 'settings' ? 'page' : undefined}
            title={t('nav.settings')}
            onClick={() => setTab('settings')}
            className={`inline-flex h-7 w-7 items-center justify-center rounded-md border transition-colors cursor-pointer focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring ${
              navValue === 'settings'
                ? 'border-selected-border bg-selected text-selected-foreground'
                : 'border-transparent text-muted-foreground hover:bg-accent hover:text-foreground'
            }`}
          >
            <Settings className="h-3.5 w-3.5" aria-hidden="true" />
          </button>

          <Button
            variant="ghost"
            size="xs"
            data-testid="btn-toggle-locale"
            onClick={() => updatePrefs({ locale: prefs.locale === 'zh-CN' ? 'en' : 'zh-CN' })}
            title={t('settings.language')}
          >
            <Languages className="h-3.5 w-3.5" />
            <span>{prefs.locale === 'zh-CN' ? 'EN' : '中文'}</span>
          </Button>

          <Menu
            label={t('settings.theme')}
            testId="btn-toggle-theme"
            items={THEMES.map(({ value, labelKey }) => ({
              id: value,
              label: t(labelKey),
              checked: prefs.theme === value,
              testId: `theme-option-${value}`,
              onSelect: () => void updatePrefs({ theme: value }),
            }))}
          >
            <Palette className="h-3.5 w-3.5" />
          </Menu>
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

      {!setAsideSeen && Boolean(state.set_aside?.length) && (
        <div
          role="alert"
          data-testid="set-aside"
          className="flex shrink-0 items-center justify-between gap-3 border-b border-border bg-warning/10 px-5 py-1.5 text-xs text-warning-foreground"
        >
          <span className="min-w-0 break-all">{t('files.setAside', { files: state.set_aside!.join(', ') })}</span>
          <button
            type="button"
            aria-label={t('notice.close')}
            onClick={() => void handleSetAsideSeen()}
            className="rounded p-0.5 hover:bg-accent cursor-pointer"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Notices float in calm bottom-right above PlayerDock and studio Generate bars so they never cover primary CTAs or toolbars. */}
      {(notice || error) && (
        <div
          role={error ? 'alert' : 'status'}
          data-testid={error ? 'banner-error' : 'banner-notice'}
          className={`fixed bottom-36 right-4 md:bottom-28 md:right-5 z-50 flex max-w-[min(28rem,calc(100vw-2.5rem))] items-center gap-3 rounded-lg border bg-popover px-4 py-2 text-xs shadow-lg ${
            error ? 'border-destructive/50 text-destructive' : 'border-border text-popover-foreground'
          }`}
        >
          <span className="min-w-0 break-words">{error || notice?.text}</span>
          {!error && notice?.undo && (
            <Button
              variant="outline"
              size="xs"
              data-testid="btn-notice-undo"
              onClick={() => {
                undo();
                setNotice(null);
              }}
            >
              <Undo2 className="h-3 w-3" />
              <span>{t('notice.undo')}</span>
            </Button>
          )}
          <button
            type="button"
            aria-label={t('notice.close')}
            onClick={() => {
              setNotice(null);
              setError(null);
            }}
            className="rounded p-0.5 hover:bg-accent cursor-pointer"
          >
            <X className="h-3.5 w-3.5" />
          </button>
        </div>
      )}

      {/* Main Content */}
      <main className="flex min-h-0 flex-1 overflow-hidden">
        {tab === 'studio' && (
          <div className="flex min-h-0 flex-1 flex-col overflow-hidden">
            {studioMode === 'reverse' ? (
              <ReverseView
                state={state}
                locale={prefs.locale}
                t={t}
                result={reverseResult}
                choices={reverseChoices}
                onChoices={setReverseChoices}
                analyzing={reversingAudio}
                analyzeProgress={reverseProgress}
                analyzeStartedAt={reverseStartedAt}
                analyzeTargetEngine={reverseTargetEngine}
                updatedMeta={reverseUpdatedMeta}
                transcribing={transcribingCover}
                job={audioJob}
                blocked={blocked}
                submitting={submitting}
                playingPath={playing ? currentPlayable?.audioPath || null : null}
                takes={takesPanel}
                onAnalyze={(path, options) => void handleAnalyzeReferenceAudio(path, options)}
                onChooseFile={() => void handleChooseReference()}
                onPlay={handlePlayReference}
                onGenerate={(next, mode) => {
                  const reference = takeOverReverse(next, mode);
                  if (reference) void handleGenerate({ composition: next, reference });
                }}
                onSendToMusician={(next, mode) => {
                  takeOverReverse(next, mode);
                  openStudio('pro');
                  showNotice(t('reverse.appliedToast', { name: next.name }), true);
                }}
                onCover={(next, mode) => void handleTranscribeCover(next, mode)}
                onOpenEngineSettings={handleOpenReverseSettings}
                onOpenSettings={() => openSettings('engine')}
                startingEngine={startingEngine}
                onStartEngine={handleStartService}
                onNotice={showNotice}
              />
            ) : studioMode === 'simple' ? (
              <QuickView
                state={state}
                locale={prefs.locale}
                t={t}
                composition={composition}
                setComposition={setComposition}
                job={audioJob}
                blocked={blocked}
                submitting={submitting}
                currentPlayable={currentPlayable}
                playing={playing}
                currentTime={currentTime}
                playerDuration={duration}
                loop={loop}
                onToggleLoop={handleToggleLoop}
                referenceSlot={referenceBar}
                takes={takesPanel}
                onLoadPreset={preset => handleLoadPreset(preset)}
                onLoadCustom={handleLoadCustom}
                onDeleteCustom={id => void handleDeleteCustomPreset(id)}
                onSelectCombo={combo => {
                  const next = state.musician && applyStarterCombo(combo, state.musician, prefs.locale);
                  if (next) {
                    setDoc(() => ({ composition: { ...next, seed: '' }, reference: null }));
                    showNotice(t('quick.styleLoaded', { name: pickLocalized(combo.name, prefs.locale) }), true);
                  }
                }}
                onPlayPreset={preset => void handlePlayPreset(preset)}
                onOpenScore={openDraftScore}
                onApplyEntry={handleApplyEntry}
                onUseAsStyleRef={handleUseLibraryAsStyleRef}
                onPlayEntry={(entry, seekSeconds) => void handlePlayLibraryEntry(entry, seekSeconds)}
                onDownloadPreset={preset => void handleDownloadPreset(preset)}
                onDownloadEntry={entry => void handleDownloadLibraryEntry(entry)}
                onRefreshLibrary={handleRefreshLibrary}
                onGenerate={() => void handleGenerate()}
                onReferenceAudio={path => void handleAnalyzeReferenceAudio(path)}
                onChooseReference={() => void handleChooseReference()}
                onOpenMusician={() => openStudio('pro')}
                onOpenSettings={() => openSettings('engine')}
                startingEngine={startingEngine}
                onStartEngine={handleStartService}
                onReplaced={text => showNotice(text, true)}
                onNotice={showNotice}
                moreOpen={quickMoreOpen}
                onMoreOpenChange={setQuickMoreOpen}
              />
            ) : (
              <MusicianView
                state={state}
                locale={prefs.locale}
                t={t}
                composition={composition}
                setComposition={setComposition}
                undo={undo}
                redo={redo}
                canUndo={canUndo}
                canRedo={canRedo}
                job={audioJob}
                blocked={blocked}
                submitting={submitting}
                currentPlayable={currentPlayable}
                playing={playing}
                currentTime={currentTime}
                playerDuration={duration}
                loop={loop}
                onToggleLoop={handleToggleLoop}
                referenceSlot={referenceBar}
                takes={takesPanel}
                showScore={showScore}
                onScoreShown={() => setShowScore(false)}
                onPlayPreset={preset => void handlePlayPreset(preset)}
                onPlayEntry={(entry, seekSeconds) => void handlePlayLibraryEntry(entry, seekSeconds)}
                onDownloadPreset={preset => void handleDownloadPreset(preset)}
                onDownloadEntry={entry => void handleDownloadLibraryEntry(entry)}
                onRefreshLibrary={handleRefreshLibrary}
                onLoadPreset={preset => handleLoadPreset(preset, true)}
                onApplyEntry={handleApplyEntry}
                onUseAsStyleRef={handleUseLibraryAsStyleRef}
                onLoadComposition={(next, name) => {
                  setDoc(() => ({ composition: next, reference: null }));
                  showNotice(t('quick.styleLoaded', { name }), true);
                }}
                onGenerate={() => void handleGenerate()}
                onOpenScore={openDraftScore}
                onSavePreset={handleSaveCustomPreset}
                onDeletePreset={handleDeleteCustomPreset}
                onOpenSettings={() => openSettings('engine')}
                startingEngine={startingEngine}
                onStartEngine={handleStartService}
                onOpenExternal={url => window.aceStudio.openExternal(url)}
                onReferenceAudio={path => void handleAnalyzeReferenceAudio(path)}
                onReplaced={text => showNotice(text, true)}
                onNotice={showNotice}
                onError={msg => {
                  setNotice(null);
                  setError(msg);
                }}
                onStudioStatusChange={setStudioStatusMeta}
              />
            )}
          </div>
        )}

        {tab === 'works' && (
          <WorksView
            tracks={state.tracks}
            jobs={audioJobs}
            filter={prefs.works}
            onFilter={works => void updatePrefs({ works })}
            composition={composition}
            currentPlayable={currentPlayable}
            playing={playing}
            currentTime={currentTime}
            playerDuration={duration}
            loop={loop}
            onToggleLoop={handleToggleLoop}
            locale={prefs.locale}
            t={t}
            actions={trackActions}
            onFavoriteMany={(ids, favorite) => void handleMany('track.favoriteMany', { ids, favorite })}
            exporting={exporting}
            onExportMany={ids => void handleExportMany(ids)}
            onDeleteMany={ids => void handleMany('track.deleteMany', { ids })}
            engineCapabilities={state.engine_capabilities}
            hissyReady={Boolean(state.engine_capabilities?.hissyfilter_ready)}
            onEncodeUpload={handleEncodeUpload}
          />
        )}

        {tab === 'library' && (
          <LibraryView
            state={state}
            locale={prefs.locale}
            t={t}
            currentPlayable={currentPlayable}
            playing={playing}
            currentTime={currentTime}
            playerDuration={duration}
            loop={loop}
            onToggleLoop={handleToggleLoop}
            onPlayPreset={preset => void handlePlayPreset(preset)}
            onPlayEntry={handlePlayLibraryEntry}
            onDownloadPreset={preset => void handleDownloadPreset(preset)}
            onDownloadEntry={entry => void handleDownloadLibraryEntry(entry)}
            onSelectPreset={preset => {
              handleLoadPreset(preset, prefs.studioMode === 'pro');
              openStudio();
            }}
            onSelectCustom={preset => {
              handleLoadCustom(preset);
              openStudio();
            }}
            onDeleteCustom={id => void handleDeleteCustomPreset(id)}
            onSelectCombo={combo => {
              const next = state.musician && applyStarterCombo(combo, state.musician, prefs.locale);
              if (next) {
                setDoc(() => ({ composition: { ...next, seed: '' }, reference: null }));
                showNotice(t('quick.styleLoaded', { name: pickLocalized(combo.name, prefs.locale) }), true);
                openStudio('pro');
              }
            }}
            onUseTemplate={entry => {
              handleApplyEntry(entry);
              openStudio();
            }}
            onUseAsStyleRef={handleUseLibraryAsStyleRef}
            onRefreshLibrary={handleRefreshLibrary}
            onCopyNotice={showNotice}
          />
        )}

        {tab === 'settings' && (
          <SettingsView
            state={state}
            prefs={prefs}
            t={t}
            initialTab={settingsTargetTab}
            onConsumeInitialTab={consumeSettingsTargetTab}
            onUpdatePrefs={updatePrefs}
            onSaveSettings={async patch => {
              try {
                const next = await window.aceStudio.call<AppState>('setup.set', patch as Record<string, unknown>);
                applyState(next);
                showNotice(t('settings.configSaved'));
              } catch (err) {
                setError(err instanceof Error ? err.message : String(err));
                throw err;
              }
            }}
            onDeploy={async () => {
              const next = await window.aceStudio.call<AppState>('setup.deploy', {
                source: state.settings.model_source,
                pypi_mirror: state.settings.pypi_mirror,
                precision: state.settings.precision || null,
              });
              applyState(next);
            }}
            onAutoDetect={async () => {
              const next = await window.aceStudio.call<AppState>('setup.auto');
              applyState(next);
              showNotice(t('settings.configSaved'));
            }}
            onStartService={handleStartService}
            onStopService={async () => {
              const next = await window.aceStudio.call<AppState>('setup.serviceStop');
              applyState(next);
            }}
            onApplyState={applyState}
            onNotice={showNotice}
            onOpenExternal={url => window.aceStudio.openExternal(url)}
          />
        )}
      </main>

      {/* Graphical Application Status Bar */}
      <StatusBar
        state={state}
        locale={prefs.locale}
        t={t}
        activeTab={tab}
        studioMode={studioMode}
        composition={composition}
        runningJob={runningJob}
        waitingJobs={waitingJobs}
        warningsCount={tab === 'studio' && studioMode === 'pro' ? studioStatusMeta.warningsCount : 0}
        modifiedCount={tab === 'studio' && studioMode !== 'reverse' ? modifiedCount : 0}
        startingEngine={startingEngine}
        onStartEngine={handleStartService}
        onOpenEngineSettings={() => openSettings('engine')}
        onCancelJob={jobId => {
          window.aceStudio.call('job.cancel', { job_id: jobId }).catch(() => {});
        }}
        onRefreshLibrary={handleRefreshLibrary}
        onOpenWarnings={
          tab === 'studio' && studioMode === 'pro' ? studioStatusMeta.onOpenWarnings : undefined
        }
        onOpenModifiedSettings={() => {
          if (tab === 'studio' && studioMode === 'simple') {
            setQuickMoreOpen(true);
            return;
          }
          if (tab === 'studio' && studioMode === 'pro') {
            studioStatusMeta.onOpenOutput?.();
          }
        }}
      />

      {/* Persistent DAW Master Transport & LED Visualizer */}
      <PlayerDock
        t={t}
        locale={prefs.locale}
        track={state.tracks.find(tr => currentPlayable?.id === `track:${tr.id}`)}
        libraryEntry={state.library.entries.find(e => currentPlayable?.id === `lib:${e.id}`)}
        getTime={() => audioRef.current?.currentTime || 0}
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
        onSwapAB={liveAB ? handleSwapAB : undefined}
        abLabel={liveAB?.label}
        onSeek={handleDockSeek}
        onVolume={v => {
          setVolume(v);
          if (audioRef.current) audioRef.current.volume = v;
        }}
        onToggleLoop={handleToggleLoop}
        onDownload={() => void handleDownloadCurrentPlayable()}
        onEvaluateQa={track => void handleEvaluateQa(track)}
        evaluatingQa={Boolean(
          currentPlayable?.id.startsWith('track:') &&
            evaluatingQaIds.has(currentPlayable.id.slice('track:'.length)),
        )}
        onRenderNesHardware={(track, drumMode) => handleRenderNesHardware(track, drumMode)}
        nesRendering={Boolean(
          currentPlayable?.id.startsWith('track:') &&
            nesRenderingIds.has(currentPlayable.id.slice('track:'.length)),
        )}
      />

      {/* Global Track Retake / Section Edit / Rerender Dialog */}
      <RetakeDialog
        open={Boolean(retakeTarget)}
        track={retakeTarget}
        currentPlaybackSeconds={retakePlaybackSeconds}
        hissyfilterReady={Boolean(state.engine_capabilities?.hissyfilter_ready)}
        supportsSectionEdit={state.engine_capabilities?.supports_section_edit}
        supportsRerender={state.engine_capabilities?.supports_rerender}
        lang={prefs.locale}
        t={t}
        submitting={submittingRetake}
        error={retakeError}
        onPauseMain={pauseMain}
        onClose={() => {
          setRetakeTarget(null);
          setRetakeError(null);
        }}
        onSubmit={handleRetakeSubmit}
        onSubmitReplace={handleReplaceSectionSubmit}
        onSubmitRerender={handleRerenderSubmit}
      />

      {/* HTDemucs 4/6-Stem Separation & Mixer Dialog */}
      <StemsDialog
        open={Boolean(stemsTarget)}
        track={stemsTarget}
        engineCapabilities={state.engine_capabilities}
        locale={prefs.locale}
        t={t}
        onPauseMain={pauseMain}
        onClose={() => setStemsTarget(null)}
        onStateUpdated={applyState}
        onSavedMix={(nextState, title) => {
          applyState(nextState);
          showNotice(t('stems.savedMixToast', { title }));
        }}
      />

      {/* Lightweight ffmpeg MP4 Video Export Dialog */}
      <ExportVideoDialog
        open={Boolean(exportVideoTarget)}
        track={exportVideoTarget}
        t={t}
        onClose={() => setExportVideoTarget(null)}
        onExported={res => showNotice(t('video.exportedToast', { path: res.video_path }))}
      />
      {scoreOpen && (
        <ScoreDialog
          title={`${t('studio.abcModalTitle')} · ${scoreOpen === 'draft' ? composition.name || t('takes.untitled') : scoreOpen.title}`}
          abc={scoreOpen === 'draft' ? composition.score : scoreOpen.score_abc || ''}
          t={t}
          volume={volume}
          mainPlaying={playing}
          onPauseMain={pauseMain}
          onClose={() => updateScoreOpen(null)}
          onNotice={showNotice}
          onToInstrumental={() => void handleToInstrumental(scoreOpen)}
          convertingInstrumental={convertingInstrumental}
          {...(scoreOpen === 'draft'
            ? {
                onChange: (score: string) => {
                  setScoreUndone(0);
                  setComposition(prev => ({ ...prev, score }));
                },
                onUndo:
                  canUndo &&
                  (composition.score !== scoreAtOpen.current ||
                    (scoreMutatedInSession && composition !== compAtOpen.current))
                    ? () => {
                        undo();
                        setScoreUndone(n => n + 1);
                      }
                    : undefined,
                onRedo:
                  canRedo && scoreUndone > 0
                    ? () => {
                        redo();
                        setScoreUndone(n => n - 1);
                      }
                    : undefined,
              }
            : { onContinue: () => void handleContinueWithScore(scoreOpen) })}
        />
      )}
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
