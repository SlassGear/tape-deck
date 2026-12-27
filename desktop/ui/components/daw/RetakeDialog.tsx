import React, { useEffect, useLayoutEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ChevronDown,
  Clock,
  Hash,
  Loader2,
  Pause,
  Play,
  RotateCcw,
  Scissors,
  Sparkles,
  Wand2,
  X,
} from 'lucide-react';
import { useAudioAnalysis } from '../../player/useAudioAnalysis';
import { useSections } from '../../player/useSections';
import { Waveform } from '../../player/Waveform';
import { sectionLabel } from '../../studio/musicianModel';
import { parseAbcSections } from '../../studio/recipeInfo';
import { sliceAbcPrefixBeforeSection } from '../../studio/score/abcRoll';
import type { TrackRecord } from '../../types';
import { Badge } from '../ui/Badge';
import { Button } from '../ui/Button';
import { InfoPopover } from '../ui/InfoPopover';
import { QuietDisclosure } from '../ui/QuietDisclosure';
import { SegmentedTabs } from '../ui/Tabs';
import { cn } from '../ui/cn';

export type EditDialogTab = 'continue' | 'section' | 'rerender';
export type SectionEditOp = 'replace' | 'insert' | 'cut';

export interface ReplaceSectionPayload {
  trackId: string;
  op: SectionEditOp;
  startSeconds: number;
  endSeconds: number;
  lengthSeconds?: number;
  lyrics?: string;
  caption?: string;
  takeCount: 1 | 2;
  seed: number | null;
  hissyfilter?: number;
}

export interface RerenderPayload {
  trackId: string;
  strength: number;
  takeCount: 1 | 2;
  seed: number | null;
  hissyfilter?: number;
}

export interface RetakeDialogProps {
  open: boolean;
  track: TrackRecord | null;
  currentPlaybackSeconds?: number;
  hissyfilterReady?: boolean;
  supportsSectionEdit?: boolean;
  supportsRerender?: boolean;
  lang: 'zh-CN' | 'en';
  t: (key: string, vars?: Record<string, string | number>) => string;
  submitting?: boolean;
  error?: string | null;
  onPauseMain?: () => void;
  onClose: () => void;
  onSubmit: (payload: {
    trackId: string;
    atSeconds: number;
    takeCount: 1 | 2;
    seed: number | null;
    abcPrefix?: string;
    hissyfilter?: number;
  }) => void;
  onSubmitReplace?: (payload: ReplaceSectionPayload) => void;
  onSubmitRerender?: (payload: RerenderPayload) => void;
}

function formatMmSs(sec?: number | null): string {
  if (sec == null || !Number.isFinite(sec) || sec < 0) return '0:00';
  const total = Math.round(sec);
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

export function RetakeDialog({
  open,
  track,
  currentPlaybackSeconds,
  hissyfilterReady = false,
  supportsSectionEdit,
  supportsRerender,
  lang,
  t,
  submitting = false,
  error = null,
  onPauseMain,
  onClose,
  onSubmit,
  onSubmitReplace,
  onSubmitRerender,
}: RetakeDialogProps): React.ReactElement | null {
  const dialogRef = useRef<HTMLFormElement | null>(null);
  const previousActiveRef = useRef<HTMLElement | null>(null);
  const previewAudioRef = useRef<HTMLAudioElement | null>(null);
  const pendingLoadRef = useRef<(() => void) | null>(null);
  const loadedUrlRef = useRef<string>('');
  const previewEndRef = useRef<number>(0);
  const submittingRef = useRef(submitting);
  const onCloseRef = useRef(onClose);
  submittingRef.current = submitting;
  onCloseRef.current = onClose;

  const totalDuration = useMemo(() => {
    if (!track) return 0;
    const raw = track.duration_seconds ?? track.duration ?? 0;
    return Number.isFinite(raw) && raw > 0 ? raw : 0;
  }, [track]);

  const isSupported = totalDuration >= 3;
  const minCut = 1;
  const maxCut = Math.max(1, Math.floor(totalDuration - 1.01));
  const maxRangeEnd = Math.max(2, Math.floor(totalDuration));

  const activeTrack = open && track ? track : undefined;
  const analysis = useAudioAnalysis(activeTrack?.audio_path);
  const hookSections = useSections(activeTrack, totalDuration, lang);
  const abcSections = useMemo(() => {
    if (!activeTrack?.score_abc || totalDuration <= 0) return [];
    const rawAbc = activeTrack.score_abc;
    return parseAbcSections(rawAbc, totalDuration).map((s, idx) => ({
      name: sectionLabel(s.name, lang),
      at: s.atSeconds,
      abcIndex: idx,
      abcPrefix: idx >= 1 ? sliceAbcPrefixBeforeSection(rawAbc, idx) : null,
    }));
  }, [activeTrack?.score_abc, totalDuration, lang]);

  const sections = useMemo(() => {
    if (abcSections.length > 0) {
      return abcSections.map(s => ({ name: s.name, at: s.at }));
    }
    return hookSections;
  }, [abcSections, hookSections]);

  const sectionRanges = useMemo(() => {
    if (sections.length === 0 || totalDuration <= 0) return [];
    return sections
      .map((sec, idx) => {
        const start = Math.max(0, Math.round(sec.at));
        const nextAt = sections[idx + 1]?.at;
        const rawEnd = nextAt !== undefined ? Math.round(nextAt) : maxRangeEnd;
        const end = Math.min(maxRangeEnd, Math.max(start + 1, rawEnd));
        return { name: sec.name, start, end };
      })
      .filter(r => r.start < maxRangeEnd);
  }, [sections, totalDuration, maxRangeEnd]);

  const snapSections = useMemo(() => {
    const source =
      abcSections.length > 0
        ? abcSections
        : hookSections.map(s => ({
            name: s.name,
            at: s.at,
            abcIndex: null as number | null,
            abcPrefix: null as string | null,
          }));
    const bySec = new Map<
      number,
      { name: string; sec: number; abcIndex: number | null; abcPrefix: string | null }
    >();
    const order: number[] = [];
    for (const s of source) {
      const sec = Math.round(s.at);
      if (sec < minCut || sec > maxCut) continue;
      const entry = {
        name: s.name,
        sec,
        abcIndex: s.abcIndex,
        abcPrefix: s.abcPrefix,
      };
      const existing = bySec.get(sec);
      if (!existing) {
        bySec.set(sec, entry);
        order.push(sec);
      } else if (!existing.abcPrefix && entry.abcPrefix) {
        bySec.set(sec, entry);
      }
    }
    return order.map(sec => bySec.get(sec)!);
  }, [abcSections, hookSections, minCut, maxCut]);

  const audioUrl = useMemo(() => {
    if (!activeTrack?.audio_path) return '';
    try {
      return window.aceStudio?.assetUrl ? window.aceStudio.assetUrl(activeTrack.audio_path) : '';
    } catch {
      return '';
    }
  }, [activeTrack?.audio_path]);

  const playbackInRange =
    typeof currentPlaybackSeconds === 'number' &&
    Number.isFinite(currentPlaybackSeconds) &&
    Math.round(currentPlaybackSeconds) >= minCut &&
    Math.round(currentPlaybackSeconds) <= maxCut;

  const defaultCut = useMemo(() => {
    if (playbackInRange && typeof currentPlaybackSeconds === 'number') {
      return Math.round(currentPlaybackSeconds);
    }
    const fortyPct = Math.round(totalDuration * 0.4);
    return Math.min(maxCut, Math.max(minCut, fortyPct));
  }, [playbackInRange, currentPlaybackSeconds, totalDuration, minCut, maxCut]);

  // 3-tab state
  const [editTab, setEditTab] = useState<EditDialogTab>('continue');

  // Tab 1: Continue
  const [atSeconds, setAtSeconds] = useState<number>(defaultCut);
  const [retakeMode, setRetakeMode] = useState<'audio' | 'abc_prefix'>('audio');
  const [previewing, setPreviewing] = useState(false);
  const [previewUnavailable, setPreviewUnavailable] = useState(false);

  // Tab 2: Section Edit (Replace / Insert / Cut)
  const [sectionOp, setSectionOp] = useState<SectionEditOp>('replace');
  const [sectionStart, setSectionStart] = useState<number>(Math.max(1, Math.round(totalDuration * 0.25)));
  const [sectionEnd, setSectionEnd] = useState<number>(
    Math.min(maxRangeEnd, Math.max(2, Math.round(totalDuration * 0.55))),
  );
  const [insertLength, setInsertLength] = useState<number>(8);
  const [startDraft, setStartDraft] = useState<string>(() =>
    String(Math.max(1, Math.round(totalDuration * 0.25))),
  );
  const [endDraft, setEndDraft] = useState<string>(() =>
    String(Math.min(maxRangeEnd, Math.max(2, Math.round(totalDuration * 0.55)))),
  );
  const [lengthDraft, setLengthDraft] = useState<string>('8');
  const [textEditOpen, setTextEditOpen] = useState<boolean>(false);
  const [sectionLyrics, setSectionLyrics] = useState<string>('');
  const [sectionCaption, setSectionCaption] = useState<string>('');

  const isSfxTrack = Boolean(
    track &&
      (track.creation_mode === 'sfx' ||
        track.genre_key === 'sfx' ||
        (track.genre_key || '').startsWith('sfx-')),
  );
  // Tab 3: Rerender Variation
  const [rerenderStrength, setRerenderStrength] = useState<number>(0.5);
  const [hissyfilter, setHissyfilter] = useState<number | undefined>(undefined);
  const effectiveHissyfilter = !hissyfilterReady || isSfxTrack ? 0 : (hissyfilter ?? 0.25);

  // Shared Take Count + Seed
  const [takeCount, setTakeCount] = useState<1 | 2>(1);
  const [seedText, setSeedText] = useState<string>('');

  const clampedCut = Math.min(maxCut, Math.max(minCut, Math.round(atSeconds)));
  const matchedAbcSection =
    activeTrack?.score_abc && abcSections.length >= 2
      ? snapSections.find(s => s.sec === clampedCut && Boolean(s.abcPrefix)) || null
      : null;
  const hasAnyAbcPrefix = Boolean(
    activeTrack?.score_abc &&
      abcSections.some(s => Boolean(s.abcPrefix)) &&
      snapSections.some(s => Boolean(s.abcPrefix)),
  );

  // Constrained section edit values
  const sectionMinStart = sectionOp === 'cut' ? 0 : 1;
  const sectionMaxStart = Math.max(sectionMinStart, maxRangeEnd - 1);
  const clampedStart = Math.min(sectionMaxStart, Math.max(sectionMinStart, Math.round(sectionStart)));
  const clampedEnd = Math.min(maxRangeEnd, Math.max(clampedStart + 1, Math.round(sectionEnd)));
  const clampedInsertLength = Math.min(60, Math.max(2, Math.round(insertLength)));

  const stopPreview = () => {
    const el = previewAudioRef.current;
    if (el) {
      if (pendingLoadRef.current) {
        el.removeEventListener('loadedmetadata', pendingLoadRef.current);
        pendingLoadRef.current = null;
      }
      try {
        el.pause();
      } catch {
        // Ignore media element errors in test environments.
      }
    }
    setPreviewing(false);
  };

  useLayoutEffect(() => {
    stopPreview();
    if (!open || !track) {
      loadedUrlRef.current = '';
      return;
    }
    setEditTab('continue');
    setAtSeconds(defaultCut);
    setRetakeMode('audio');
    setSectionOp('replace');
    const initStart = Math.min(Math.max(1, maxRangeEnd - 1), Math.max(1, Math.round(totalDuration * 0.25)));
    const initEnd = Math.min(maxRangeEnd, Math.max(initStart + 1, Math.round(totalDuration * 0.6)));
    setSectionStart(initStart);
    setStartDraft(String(initStart));
    setSectionEnd(initEnd);
    setEndDraft(String(initEnd));
    setInsertLength(8);
    setLengthDraft('8');
    setTextEditOpen(false);
    setSectionLyrics(track.lyrics || '');
    setSectionCaption(track.prompt || '');
    setRerenderStrength(0.5);
    setHissyfilter(undefined);
    setTakeCount(1);
    setSeedText('');
    setPreviewUnavailable(false);
  }, [open, track?.id]); // eslint-disable-line react-hooks/exhaustive-deps

  useEffect(() => {
    stopPreview();
  }, [clampedCut, editTab]);

  useEffect(() => {
    if (!matchedAbcSection) {
      setRetakeMode('audio');
    }
  }, [matchedAbcSection]);

  useEffect(() => () => stopPreview(), []);

  const isDialogActive = Boolean(open && track);

  useEffect(() => {
    if (!isDialogActive) return;
    previousActiveRef.current = document.activeElement as HTMLElement | null;

    const getFocusable = (): HTMLElement[] => {
      const root = dialogRef.current;
      if (!root) return [];
      const selector =
        'button:not([disabled]), [href], input:not([disabled]), select:not([disabled]), textarea:not([disabled]), [tabindex]:not([tabindex="-1"])';
      return Array.from(root.querySelectorAll<HTMLElement>(selector)).filter(
        el => !el.matches(':disabled') && el.offsetParent !== null,
      );
    };

    const rafId = window.requestAnimationFrame(() => {
      const focusables = getFocusable();
      if (focusables.length > 0) {
        focusables[0].focus();
      } else {
        dialogRef.current?.focus();
      }
    });

    const handleKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape' && !submittingRef.current) {
        e.preventDefault();
        onCloseRef.current();
        return;
      }
      if (e.key === 'Tab') {
        const focusables = getFocusable();
        if (focusables.length === 0) {
          e.preventDefault();
          dialogRef.current?.focus();
          return;
        }
        const first = focusables[0];
        const last = focusables[focusables.length - 1];
        const active = document.activeElement as HTMLElement | null;
        const inside = active ? Boolean(dialogRef.current?.contains(active)) : false;
        if (e.shiftKey) {
          if (!inside || active === first) {
            e.preventDefault();
            last.focus();
          }
        } else if (!inside || active === last) {
          e.preventDefault();
          first.focus();
        }
      }
    };

    window.addEventListener('keydown', handleKeyDown);
    return () => {
      window.cancelAnimationFrame(rafId);
      window.removeEventListener('keydown', handleKeyDown);
      const prev = previousActiveRef.current;
      previousActiveRef.current = null;
      if (prev && prev.isConnected && typeof prev.focus === 'function') {
        prev.focus();
      }
    };
  }, [isDialogActive]);

  if (!open || !track) return null;

  const effectiveRetakeMode: 'audio' | 'abc_prefix' = matchedAbcSection ? retakeMode : 'audio';
  const keepPct =
    totalDuration > 0 ? Math.min(96, Math.max(4, (clampedCut / totalDuration) * 100)) : 40;
  const regenPct = Math.max(0, 100 - keepPct);

  const rangeStartPct =
    totalDuration > 0 ? Math.min(98, Math.max(0, (clampedStart / totalDuration) * 100)) : 20;
  const rangeEndPct =
    totalDuration > 0 ? Math.min(100, Math.max(rangeStartPct + 2, (clampedEnd / totalDuration) * 100)) : 60;

  const cutLabel = formatMmSs(clampedCut);
  const totalLabel = formatMmSs(totalDuration);

  const handleUsePlaybackTime = () => {
    if (!playbackInRange || typeof currentPlaybackSeconds !== 'number') return;
    setAtSeconds(Math.round(currentPlaybackSeconds));
  };

  const handleTogglePreviewCut = () => {
    if (previewing || pendingLoadRef.current) {
      stopPreview();
      return;
    }
    const el = previewAudioRef.current;
    if (!el || !audioUrl || previewUnavailable || !isSupported) return;
    onPauseMain?.();
    const startSec = Math.max(0, clampedCut - 3);
    const endSec = Math.min(totalDuration, clampedCut + 2);
    previewEndRef.current = endSec;
    const startPlayback = () => {
      pendingLoadRef.current = null;
      try {
        const dur = Number.isFinite(el.duration) && el.duration > 0 ? el.duration : totalDuration;
        el.currentTime = Math.min(startSec, Math.max(0, dur - 0.25));
        const p = el.play();
        if (p && typeof p.catch === 'function') {
          p.catch(() => setPreviewing(false));
        }
        setPreviewing(true);
      } catch {
        setPreviewing(false);
      }
    };
    if (loadedUrlRef.current !== audioUrl || !el.getAttribute('src')) {
      loadedUrlRef.current = audioUrl;
      el.src = audioUrl;
      pendingLoadRef.current = startPlayback;
      setPreviewing(true);
      el.addEventListener('loadedmetadata', startPlayback, { once: true });
      el.load();
    } else if (el.readyState >= 1) {
      startPlayback();
    } else {
      pendingLoadRef.current = startPlayback;
      setPreviewing(true);
      el.addEventListener('loadedmetadata', startPlayback, { once: true });
      el.load();
    }
  };

  const sectionUnsupported = editTab === 'section' && supportsSectionEdit === false;
  const rerenderUnsupported = editTab === 'rerender' && supportsRerender === false;
  const tabUnsupported = sectionUnsupported || rerenderUnsupported;

  const commitStart = (val: number, opOverride?: SectionEditOp) => {
    const op = opOverride ?? sectionOp;
    const minS = op === 'cut' ? 0 : 1;
    const maxS = Math.max(minS, maxRangeEnd - 1);
    const nextStart = Math.min(maxS, Math.max(minS, Math.round(val)));
    setSectionStart(nextStart);
    setStartDraft(String(nextStart));
    if (op !== 'insert' && nextStart >= sectionEnd) {
      const nextEnd = Math.min(maxRangeEnd, nextStart + 1);
      setSectionEnd(nextEnd);
      setEndDraft(String(nextEnd));
    }
  };

  const commitEnd = (val: number) => {
    const minE = Math.min(maxRangeEnd, clampedStart + 1);
    const nextEnd = Math.min(maxRangeEnd, Math.max(minE, Math.round(val)));
    setSectionEnd(nextEnd);
    setEndDraft(String(nextEnd));
  };

  const commitInsertLength = (val: number) => {
    const nextLen = Math.min(60, Math.max(2, Math.round(val)));
    setInsertLength(nextLen);
    setLengthDraft(String(nextLen));
  };

  const handleSectionOpChange = (nextOp: SectionEditOp) => {
    setSectionOp(nextOp);
    const nextMinStart = nextOp === 'cut' ? 0 : 1;
    if (sectionStart < nextMinStart) {
      commitStart(nextMinStart, nextOp);
    } else {
      setStartDraft(String(clampedStart));
      setEndDraft(String(clampedEnd));
      setLengthDraft(String(clampedInsertLength));
    }
  };

  const handleSubmit = (e: React.FormEvent) => {
    e.preventDefault();
    if (submitting || !isSupported || tabUnsupported) return;
    stopPreview();
    const trimmedSeed = seedText.trim();
    const parsedSeed = trimmedSeed ? Number.parseInt(trimmedSeed, 10) : null;
    const seed =
      parsedSeed !== null && Number.isFinite(parsedSeed) && parsedSeed >= 0
        ? parsedSeed
        : null;
    const activeHissy =
      hissyfilterReady && !isSfxTrack ? Number(effectiveHissyfilter.toFixed(2)) : undefined;

    if (editTab === 'section' && onSubmitReplace) {
      const parsedStart = startDraft.trim() !== '' ? Number(startDraft) : NaN;
      const rawStart = Number.isFinite(parsedStart) ? parsedStart : sectionStart;
      const finalStart = Math.min(sectionMaxStart, Math.max(sectionMinStart, Math.round(rawStart)));

      const parsedEnd = endDraft.trim() !== '' ? Number(endDraft) : NaN;
      const rawEnd = Number.isFinite(parsedEnd) ? parsedEnd : sectionEnd;
      const finalEnd = Math.min(maxRangeEnd, Math.max(finalStart + 1, Math.round(rawEnd)));

      const parsedLen = lengthDraft.trim() !== '' ? Number(lengthDraft) : NaN;
      const rawLen = Number.isFinite(parsedLen) ? parsedLen : insertLength;
      const finalInsertLength = Math.min(60, Math.max(2, Math.round(rawLen)));

      setSectionStart(finalStart);
      setStartDraft(String(finalStart));
      setSectionEnd(finalEnd);
      setEndDraft(String(finalEnd));
      setInsertLength(finalInsertLength);
      setLengthDraft(String(finalInsertLength));

      const lyricsChanged = sectionOp !== 'cut' && sectionLyrics.trim() !== (track.lyrics || '').trim();
      const captionChanged = sectionOp !== 'cut' && sectionCaption.trim() !== (track.prompt || '').trim();
      const basePayload: ReplaceSectionPayload = {
        trackId: track.id,
        op: sectionOp,
        startSeconds: finalStart,
        endSeconds: sectionOp === 'insert' ? finalStart : finalEnd,
        lengthSeconds:
          sectionOp === 'cut'
            ? 0
            : sectionOp === 'insert'
              ? finalInsertLength
              : undefined,
        lyrics: lyricsChanged ? sectionLyrics.trim() : undefined,
        caption: captionChanged ? sectionCaption.trim() : undefined,
        takeCount: sectionOp === 'cut' ? 1 : takeCount,
        seed,
        hissyfilter: sectionOp === 'cut' ? undefined : activeHissy,
      };
      onSubmitReplace(basePayload);
      return;
    }

    if (editTab === 'rerender' && onSubmitRerender) {
      onSubmitRerender({
        trackId: track.id,
        strength: Number(rerenderStrength.toFixed(2)),
        takeCount,
        seed,
        hissyfilter: activeHissy,
      });
      return;
    }

    const abcPrefix =
      effectiveRetakeMode === 'abc_prefix' && matchedAbcSection?.abcPrefix
        ? matchedAbcSection.abcPrefix
        : undefined;
    onSubmit({
      trackId: track.id,
      atSeconds: clampedCut,
      takeCount,
      seed,
      abcPrefix,
      hissyfilter: activeHissy,
    });
  };

  const confirmLabelKey =
    editTab === 'rerender'
      ? 'retake.confirmRerender'
      : editTab === 'section'
        ? sectionOp === 'cut'
          ? 'retake.confirmCut'
          : sectionOp === 'insert'
            ? 'retake.confirmInsert'
            : 'retake.confirmReplace'
        : 'retake.confirmBtn';

  return (
    <div
      className="fixed inset-0 z-50 flex items-center justify-center p-4"
      role="dialog"
      aria-modal="true"
      aria-labelledby="retake-dialog-title"
      data-testid="retake-dialog"
      data-lang={lang}
    >
      {/* Backdrop */}
      <div
        className="fixed inset-0 bg-black/55 backdrop-blur-[1px] transition-opacity"
        onClick={() => {
          if (!submitting) onClose();
        }}
        aria-hidden="true"
      />

      {/* Modal Panel */}
      <form
        ref={dialogRef}
        tabIndex={-1}
        onSubmit={handleSubmit}
        className="daw-rack-panel daw-stage-enter relative z-10 flex max-h-[90vh] w-full max-w-xl flex-col overflow-hidden rounded-xl border border-border bg-card text-card-foreground shadow-2xl outline-none"
      >
        <audio
          ref={previewAudioRef}
          preload="none"
          onTimeUpdate={() => {
            const el = previewAudioRef.current;
            if (el && el.currentTime >= previewEndRef.current) {
              el.pause();
              setPreviewing(false);
            }
          }}
          onEnded={() => setPreviewing(false)}
          onPause={() => {
            if (!pendingLoadRef.current) setPreviewing(false);
          }}
          onError={() => {
            if (pendingLoadRef.current && previewAudioRef.current) {
              previewAudioRef.current.removeEventListener('loadedmetadata', pendingLoadRef.current);
              pendingLoadRef.current = null;
            }
            loadedUrlRef.current = '';
            setPreviewing(false);
            setPreviewUnavailable(true);
          }}
        />

        {/* Header */}
        <div className="flex shrink-0 items-start justify-between gap-3 border-b border-border px-5 py-4">
          <div className="flex min-w-0 items-start gap-2.5">
            <div className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg border border-border bg-secondary text-foreground">
              <Scissors className="h-4 w-4" />
            </div>
            <div className="min-w-0">
              <h2
                id="retake-dialog-title"
                className="text-sm font-semibold tracking-tight text-foreground"
              >
                {t('retake.dialogTitle')}
              </h2>
              <p className="mt-0.5 text-xs leading-relaxed text-muted-foreground">
                {t('retake.dialogSubtitle')}
              </p>
            </div>
          </div>
          <button
            type="button"
            onClick={() => {
              if (!submitting) onClose();
            }}
            disabled={submitting}
            aria-label={t('retake.cancelBtn')}
            className="inline-flex h-7 w-7 shrink-0 items-center justify-center rounded-md text-muted-foreground transition-colors hover:bg-accent hover:text-foreground cursor-pointer disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {/* 3-Tab Switcher */}
        <div
          data-testid="edit-mode-tabs"
          className="flex shrink-0 items-center justify-center border-b border-border bg-muted/25 px-5 py-2.5"
        >
          <SegmentedTabs<EditDialogTab>
            value={editTab}
            onValueChange={next => {
              if (!submitting) setEditTab(next);
            }}
            className="w-full [&>button]:flex-1"
            items={[
              {
                value: 'continue',
                label: t('retake.tabContinue'),
                testId: 'tab-edit-continue',
              },
              {
                value: 'section',
                label: t('retake.tabSection'),
                testId: 'tab-edit-section',
              },
              {
                value: 'rerender',
                label: t('retake.tabRerender'),
                testId: 'tab-edit-rerender',
              },
            ]}
          />
        </div>

        {/* Body */}
        <div className="min-h-0 flex-1 space-y-4 overflow-y-auto p-5">
          {/* Parent Track Summary */}
          <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border/80 bg-muted/40 px-3 py-2.5">
            <div className="min-w-0 flex-1">
              <div className="truncate text-xs font-semibold text-foreground" title={track.title}>
                {track.title}
              </div>
              <div className="mt-0.5 flex flex-wrap items-center gap-2 font-mono text-[11px] tabular-nums text-muted-foreground">
                {typeof track.bpm === 'number' && track.bpm > 0 && (
                  <span>{Math.round(track.bpm)} BPM</span>
                )}
                {track.keyscale && <span>{track.keyscale}</span>}
                {track.seed != null && <span>#{track.seed}</span>}
              </div>
            </div>
            <Badge variant="secondary" className="font-mono text-[11px] tabular-nums">
              {t('retake.parentDuration', { duration: totalLabel })}
            </Badge>
          </div>

          {!isSupported && (
            <div className="flex items-start gap-2 rounded-lg border border-warning/35 bg-warning/10 px-3 py-2 text-xs text-warning-foreground">
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{t('retake.unsupportedHint')}</span>
            </div>
          )}

          {/* TAB 1: CONTINUE (100% preserves existing cut slider, waveform, snap chips, ABC mode toggle, preview) */}
          {isSupported && editTab === 'continue' && (
            <div className="space-y-2.5">
              <div className="flex items-center justify-between gap-2">
                <label
                  htmlFor="retake-cut-slider-input"
                  className="text-xs font-medium text-foreground"
                >
                  {t('retake.cutPointLabel')}
                </label>
                <span className="rounded-md bg-secondary px-2 py-0.5 font-mono text-xs font-semibold tabular-nums text-foreground">
                  @{cutLabel}
                </span>
              </div>

              {/* Visual Segmented Timeline Bar (with real waveform behind when decoded) */}
              <div
                data-testid="retake-timeline-bar"
                className="relative overflow-hidden rounded-lg border border-border bg-muted/50"
              >
                {analysis?.peaks ? (
                  <div data-testid="retake-waveform" className="relative h-14 w-full select-none">
                    <div className="absolute inset-0 flex items-center px-0.5 [&>div]:h-full">
                      <Waveform
                        peaks={analysis.peaks}
                        sections={sections}
                        currentTime={clampedCut}
                        duration={totalDuration}
                        disabled={submitting}
                        label={t('retake.cutPointLabel')}
                        sectionTitle={name => name}
                        onSeek={sec => setAtSeconds(Math.min(maxCut, Math.max(minCut, Math.round(sec))))}
                      />
                    </div>
                    {/* Keep / Regenerate translucent overlay */}
                    <div className="pointer-events-none absolute inset-0 flex items-stretch text-[11px] font-medium">
                      <div
                        style={{ width: `${keepPct}%` }}
                        className="flex min-w-0 items-end justify-start bg-action/12 p-1.5 transition-[width] duration-75"
                      >
                        <span className="truncate rounded bg-card/85 px-1.5 py-0.5 font-mono text-[10px] tabular-nums text-foreground">
                          {t('retake.keepSegment', { start: '0:00', cut: cutLabel })}
                        </span>
                      </div>
                      <div
                        style={{
                          width: `${regenPct}%`,
                          backgroundImage:
                            'repeating-linear-gradient(-45deg, rgba(245, 158, 11, 0.2) 0px, rgba(245, 158, 11, 0.2) 6px, rgba(245, 158, 11, 0.06) 6px, rgba(245, 158, 11, 0.06) 12px)',
                        }}
                        className="flex min-w-0 items-end justify-end border-l-2 border-warning p-1.5 transition-[width] duration-75"
                      >
                        <span className="truncate rounded bg-card/85 px-1.5 py-0.5 font-mono text-[10px] tabular-nums text-warning-foreground">
                          {t('retake.regenSegment', { cut: cutLabel, total: totalLabel })}
                        </span>
                      </div>
                    </div>
                  </div>
                ) : (
                  <div className="flex h-11 w-full select-none items-stretch text-[11px] font-medium">
                    <div
                      style={{ width: `${keepPct}%` }}
                      className="flex min-w-0 items-center justify-center bg-primary px-2 text-primary-foreground transition-[width] duration-75"
                      title={t('retake.keepSegment', { start: '0:00', cut: cutLabel })}
                    >
                      <span className="truncate font-mono tabular-nums">
                        {t('retake.keepSegment', { start: '0:00', cut: cutLabel })}
                      </span>
                    </div>
                    <div
                      style={{
                        width: `${regenPct}%`,
                        backgroundImage:
                          'repeating-linear-gradient(-45deg, rgba(245, 158, 11, 0.16) 0px, rgba(245, 158, 11, 0.16) 6px, rgba(245, 158, 11, 0.05) 6px, rgba(245, 158, 11, 0.05) 12px)',
                      }}
                      className="flex min-w-0 items-center justify-center border-l-2 border-warning px-2 text-warning-foreground transition-[width] duration-75"
                      title={t('retake.regenSegment', { cut: cutLabel, total: totalLabel })}
                    >
                      <span className="truncate font-mono tabular-nums">
                        {t('retake.regenSegment', { cut: cutLabel, total: totalLabel })}
                      </span>
                    </div>
                  </div>
                )}
              </div>

              {/* Section Boundary Snap Chips */}
              {snapSections.length > 0 && (
                <div data-testid="retake-section-chips" className="space-y-1">
                  <span className="block text-[11px] text-muted-foreground">{t('retake.sectionSnapLabel')}</span>
                  <div className="flex flex-wrap gap-1.5">
                    {snapSections.map((sec, idx) => (
                      <button
                        key={`${sec.name}-${sec.sec}`}
                        type="button"
                        data-testid={`retake-section-chip-${idx}`}
                        aria-pressed={clampedCut === sec.sec}
                        disabled={submitting}
                        onClick={() => setAtSeconds(sec.sec)}
                        className="inline-flex items-center gap-1 rounded-md border border-border bg-background px-2 py-0.5 text-[11px] text-foreground transition-colors hover:border-foreground/40 hover:bg-accent aria-pressed:border-selected-border aria-pressed:bg-selected aria-pressed:font-medium aria-pressed:text-selected-foreground cursor-pointer disabled:opacity-50 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring"
                      >
                        <span>{sec.name}</span>
                        <span
                          className={cn(
                            'font-mono tabular-nums',
                            clampedCut === sec.sec ? 'opacity-80' : 'text-muted-foreground',
                          )}
                        >
                          {formatMmSs(sec.sec)}
                        </span>
                      </button>
                    ))}
                  </div>
                </div>
              )}

              {/* Optional ABC Prefix Score Retake Mode Toggle */}
              {matchedAbcSection ? (
                <div
                  data-testid="retake-mode-toggle"
                  className="rounded-lg border border-border/80 bg-muted/35 p-2.5"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="inline-flex items-center gap-1.5 text-xs font-medium text-foreground">
                      <span>{t('retake.modeLabel')}</span>
                      <InfoPopover
                        label={t('info.helpLabel')}
                        align="left"
                        testId="info-retake-mode"
                      >
                        {effectiveRetakeMode === 'abc_prefix'
                          ? t('retake.modeAbcPrefixHint', { section: matchedAbcSection.name })
                          : t('retake.modeAudioHint')}
                      </InfoPopover>
                    </span>
                    <SegmentedTabs<'audio' | 'abc_prefix'>
                      value={effectiveRetakeMode}
                      onValueChange={v => {
                        if (!submitting) setRetakeMode(v);
                      }}
                      items={[
                        {
                          value: 'audio',
                          label: t('retake.modeAudio'),
                          testId: 'retake-mode-audio',
                        },
                        {
                          value: 'abc_prefix',
                          label: t('retake.modeAbcPrefix'),
                          testId: 'retake-mode-abc-prefix',
                        },
                      ]}
                    />
                  </div>
                </div>
              ) : hasAnyAbcPrefix ? (
                <p
                  data-testid="retake-snap-for-score-hint"
                  className="text-[11px] leading-snug text-muted-foreground"
                >
                  {t('retake.snapForScoreHint')}
                </p>
              ) : null}

              {/* Range Slider */}
              <div className="space-y-1">
                <input
                  id="retake-cut-slider-input"
                  type="range"
                  data-testid="retake-cut-slider"
                  min={minCut}
                  max={maxCut}
                  step={1}
                  disabled={!isSupported || submitting}
                  value={clampedCut}
                  onChange={e => setAtSeconds(Number(e.target.value))}
                  className="h-2 w-full cursor-pointer appearance-none rounded-lg bg-secondary accent-primary disabled:cursor-not-allowed disabled:opacity-50"
                />
                <div className="flex items-center justify-between font-mono text-[11px] tabular-nums text-muted-foreground">
                  <span>{formatMmSs(minCut)}</span>
                  <span>{formatMmSs(maxCut)}</span>
                </div>
              </div>

              {/* Preview Cut + Use Current Playback Time Quick Actions */}
              <div className="flex flex-wrap items-center justify-between gap-2">
                <Button
                  type="button"
                  variant={previewing ? 'action' : 'outline'}
                  size="xs"
                  data-testid="btn-retake-preview-cut"
                  title={t('retake.previewCutHint')}
                  disabled={!audioUrl || previewUnavailable || !isSupported || submitting}
                  onClick={handleTogglePreviewCut}
                >
                  {previewing ? <Pause className="h-3 w-3" /> : <Play className="h-3 w-3" />}
                  <span>{t(previewing ? 'retake.stopPreviewCut' : 'retake.previewCut')}</span>
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  size="xs"
                  disabled={!playbackInRange || !isSupported || submitting}
                  onClick={handleUsePlaybackTime}
                >
                  <Clock className="h-3 w-3" />
                  <span>
                    {playbackInRange && typeof currentPlaybackSeconds === 'number'
                      ? t('retake.usePlaybackTimeAt', {
                          time: formatMmSs(Math.round(currentPlaybackSeconds)),
                        })
                      : t('retake.usePlaybackTime')}
                  </span>
                </Button>
              </div>
            </div>
          )}

          {/* TAB 2: SECTION EDIT (Replace / Insert / Cut) */}
          {isSupported && editTab === 'section' && (
            <div data-testid="section-edit-panel" className="space-y-3.5">
              {sectionUnsupported && (
                <div
                  role="status"
                  data-testid="retake-upgrade-notice"
                  className="flex items-start gap-2 rounded-lg border border-warning/35 bg-warning/10 px-3 py-2 text-xs text-warning-foreground"
                >
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span>{t('retake.upgradeRequiredHint')}</span>
                </div>
              )}

              {/* Sub-action selector */}
              <div className="flex flex-wrap items-center justify-between gap-2">
                <span className="inline-flex items-center gap-1.5 text-xs font-medium text-foreground">
                  <span>{t('retake.sectionOpLabel')}</span>
                  <InfoPopover
                    label={t('info.helpLabel')}
                    align="left"
                    testId="info-section-op"
                  >
                    {sectionOp === 'replace'
                      ? t('retake.opReplaceHint')
                      : sectionOp === 'insert'
                        ? t('retake.opInsertHint')
                        : t('retake.opCutHint')}
                  </InfoPopover>
                </span>
                <SegmentedTabs<SectionEditOp>
                  value={sectionOp}
                  onValueChange={next => {
                    if (!submitting) handleSectionOpChange(next);
                  }}
                  items={[
                    { value: 'replace', label: t('retake.opReplace'), testId: 'section-op-replace' },
                    { value: 'insert', label: t('retake.opInsert'), testId: 'section-op-insert' },
                    { value: 'cut', label: t('retake.opCut'), testId: 'section-op-cut' },
                  ]}
                />
              </div>

              {/* Visual Range Highlight Bar on Waveform */}
              <div
                data-testid="section-timeline-bar"
                className="relative overflow-hidden rounded-lg border border-border bg-muted/50"
              >
                <div className="relative h-14 w-full select-none">
                  {analysis?.peaks && (
                    <div className="absolute inset-0 flex items-center px-0.5 [&>div]:h-full">
                      <Waveform
                        peaks={analysis.peaks}
                        sections={sections}
                        currentTime={clampedStart}
                        duration={totalDuration}
                        disabled={submitting}
                        label={t('retake.startSecLabel')}
                        sectionTitle={name => name}
                        onSeek={sec => {
                          const s = Math.round(sec);
                          if (sectionOp === 'insert') {
                            commitStart(s);
                          } else {
                            const distStart = Math.abs(s - clampedStart);
                            const distEnd = Math.abs(s - clampedEnd);
                            if (distStart <= distEnd) {
                              commitStart(Math.min(clampedEnd - 1, s));
                            } else {
                              commitEnd(Math.max(clampedStart + 1, s));
                            }
                          }
                        }}
                      />
                    </div>
                  )}
                  <div className="pointer-events-none absolute inset-0">
                    {sectionOp === 'insert' ? (
                      <div
                        style={{ left: `${rangeStartPct}%` }}
                        className="absolute inset-y-0 flex items-center"
                      >
                        <div className="h-full w-0.5 bg-action" />
                        <span className="ml-1 rounded bg-action px-1.5 py-0.5 font-mono text-[10px] font-semibold text-action-foreground">
                          +{clampedInsertLength}s @{formatMmSs(clampedStart)}
                        </span>
                      </div>
                    ) : (
                      <div
                        style={{
                          left: `${rangeStartPct}%`,
                          width: `${Math.max(2, rangeEndPct - rangeStartPct)}%`,
                          backgroundImage:
                            sectionOp === 'cut'
                              ? 'repeating-linear-gradient(-45deg, rgba(239, 68, 68, 0.28) 0px, rgba(239, 68, 68, 0.28) 6px, rgba(239, 68, 68, 0.08) 6px, rgba(239, 68, 68, 0.08) 12px)'
                              : 'repeating-linear-gradient(-45deg, rgba(245, 158, 11, 0.26) 0px, rgba(245, 158, 11, 0.26) 6px, rgba(245, 158, 11, 0.08) 6px, rgba(245, 158, 11, 0.08) 12px)',
                        }}
                        className={cn(
                          'absolute inset-y-0 flex items-end justify-center border-x-2 p-1',
                          sectionOp === 'cut' ? 'border-destructive' : 'border-warning',
                        )}
                      >
                        <span className="truncate rounded bg-card/90 px-1.5 py-0.5 font-mono text-[10px] font-semibold tabular-nums text-foreground">
                          {formatMmSs(clampedStart)} → {formatMmSs(clampedEnd)}
                        </span>
                      </div>
                    )}
                  </div>
                </div>
              </div>

              {/* Clickable ABC / Section Span Chips */}
              {sectionRanges.length > 0 && (
                <div data-testid="section-range-chips" className="space-y-1">
                  <span className="block text-[11px] text-muted-foreground">
                    {t('retake.sectionSpanChipsLabel')}
                  </span>
                  <div className="flex flex-wrap gap-1.5">
                    {sectionRanges.map((sec, idx) => {
                      const targetStart = Math.min(sectionMaxStart, Math.max(sectionMinStart, sec.start));
                      const targetEnd = Math.min(maxRangeEnd, Math.max(targetStart + 1, sec.end));
                      const active =
                        sectionOp === 'insert'
                          ? clampedStart === targetStart
                          : clampedStart === targetStart && clampedEnd === targetEnd;
                      return (
                        <button
                          key={`${sec.name}-${idx}`}
                          type="button"
                          data-testid={`section-range-chip-${idx}`}
                          aria-pressed={active}
                          disabled={submitting}
                          onClick={() => {
                            setSectionStart(targetStart);
                            setStartDraft(String(targetStart));
                            if (sectionOp !== 'insert') {
                              setSectionEnd(targetEnd);
                              setEndDraft(String(targetEnd));
                            }
                          }}
                          className="inline-flex items-center gap-1 rounded-md border border-border bg-background px-2 py-0.5 text-[11px] text-foreground transition-colors hover:border-foreground/40 hover:bg-accent aria-pressed:border-selected-border aria-pressed:bg-selected aria-pressed:font-medium aria-pressed:text-selected-foreground cursor-pointer disabled:opacity-50"
                        >
                          <span>{sec.name}</span>
                          <span className="font-mono tabular-nums opacity-80">
                            {formatMmSs(sec.start)}–{formatMmSs(sec.end)}
                          </span>
                        </button>
                      );
                    })}
                  </div>
                </div>
              )}

              {/* Range Controls */}
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                <div className="space-y-1">
                  <div className="flex items-center justify-between text-xs">
                    <label htmlFor="section-start-num" className="font-medium text-foreground">
                      {sectionOp === 'insert' ? t('retake.insertAtLabel') : t('retake.startSecLabel')}
                    </label>
                    <span className="font-mono text-[11px] tabular-nums text-muted-foreground">
                      {formatMmSs(clampedStart)}
                    </span>
                  </div>
                  <div className="flex items-center gap-2">
                    <input
                      type="range"
                      min={sectionMinStart}
                      max={sectionOp === 'insert' ? sectionMaxStart : Math.max(sectionMinStart, clampedEnd - 1)}
                      step={1}
                      disabled={submitting}
                      value={clampedStart}
                      onChange={e => commitStart(Number(e.target.value))}
                      className="h-1.5 flex-1 cursor-pointer accent-primary"
                    />
                    <input
                      id="section-start-num"
                      type="number"
                      data-testid="section-start-input"
                      min={sectionMinStart}
                      max={sectionMaxStart}
                      step={1}
                      disabled={submitting}
                      value={startDraft}
                      onChange={e => {
                        const raw = e.target.value;
                        setStartDraft(raw);
                        if (raw.trim() === '') return;
                        const val = Number(raw);
                        if (Number.isFinite(val) && val >= sectionMinStart && val <= sectionMaxStart) {
                          const rounded = Math.round(val);
                          setSectionStart(rounded);
                          if (sectionOp !== 'insert' && rounded >= sectionEnd) {
                            const nextEnd = Math.min(maxRangeEnd, rounded + 1);
                            setSectionEnd(nextEnd);
                            setEndDraft(String(nextEnd));
                          }
                        }
                      }}
                      onBlur={() => {
                        const parsed = startDraft.trim() !== '' ? Number(startDraft) : NaN;
                        commitStart(Number.isFinite(parsed) ? parsed : clampedStart);
                      }}
                      className="h-8 w-16 rounded-md border border-input bg-background px-2 font-mono text-xs text-foreground outline-none focus:ring-2 focus:ring-ring"
                    />
                  </div>
                </div>

                {sectionOp === 'insert' ? (
                  <div className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <label htmlFor="section-length-num" className="font-medium text-foreground">
                        {t('retake.insertLengthLabel')}
                      </label>
                      <span className="font-mono text-[11px] tabular-nums text-muted-foreground">
                        +{clampedInsertLength}s
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <input
                        type="range"
                        min={2}
                        max={60}
                        step={1}
                        disabled={submitting}
                        value={clampedInsertLength}
                        onChange={e => commitInsertLength(Number(e.target.value))}
                        className="h-1.5 flex-1 cursor-pointer accent-primary"
                      />
                      <input
                        id="section-length-num"
                        type="number"
                        data-testid="section-length-input"
                        min={2}
                        max={60}
                        step={1}
                        disabled={submitting}
                        value={lengthDraft}
                        onChange={e => {
                          const raw = e.target.value;
                          setLengthDraft(raw);
                          if (raw.trim() === '') return;
                          const val = Number(raw);
                          if (Number.isFinite(val) && val >= 2 && val <= 60) {
                            setInsertLength(Math.round(val));
                          }
                        }}
                        onBlur={() => {
                          const parsed = lengthDraft.trim() !== '' ? Number(lengthDraft) : NaN;
                          commitInsertLength(Number.isFinite(parsed) ? parsed : clampedInsertLength);
                        }}
                        className="h-8 w-16 rounded-md border border-input bg-background px-2 font-mono text-xs text-foreground outline-none focus:ring-2 focus:ring-ring"
                      />
                    </div>
                  </div>
                ) : (
                  <div className="space-y-1">
                    <div className="flex items-center justify-between text-xs">
                      <label htmlFor="section-end-num" className="font-medium text-foreground">
                        {t('retake.endSecLabel')}
                      </label>
                      <span className="font-mono text-[11px] tabular-nums text-muted-foreground">
                        {formatMmSs(clampedEnd)}
                      </span>
                    </div>
                    <div className="flex items-center gap-2">
                      <input
                        type="range"
                        min={Math.min(maxRangeEnd, clampedStart + 1)}
                        max={maxRangeEnd}
                        step={1}
                        disabled={submitting}
                        value={clampedEnd}
                        onChange={e => commitEnd(Number(e.target.value))}
                        className="h-1.5 flex-1 cursor-pointer accent-primary"
                      />
                      <input
                        id="section-end-num"
                        type="number"
                        data-testid="section-end-input"
                        min={Math.min(maxRangeEnd, clampedStart + 1)}
                        max={maxRangeEnd}
                        step={1}
                        disabled={submitting}
                        value={endDraft}
                        onChange={e => {
                          const raw = e.target.value;
                          setEndDraft(raw);
                          if (raw.trim() === '') return;
                          const val = Number(raw);
                          const minEnd = Math.min(maxRangeEnd, clampedStart + 1);
                          if (Number.isFinite(val) && val >= minEnd && val <= maxRangeEnd) {
                            setSectionEnd(Math.round(val));
                          }
                        }}
                        onBlur={() => {
                          const parsed = endDraft.trim() !== '' ? Number(endDraft) : NaN;
                          commitEnd(Number.isFinite(parsed) ? parsed : clampedEnd);
                        }}
                        className="h-8 w-16 rounded-md border border-input bg-background px-2 font-mono text-xs text-foreground outline-none focus:ring-2 focus:ring-ring"
                      />
                    </div>
                  </div>
                )}
              </div>

              {/* Collapsible Optional Lyrics / Caption Editor */}
              {sectionOp !== 'cut' && (
                <div className="rounded-lg border border-border/80 bg-muted/25">
                  <button
                    type="button"
                    data-testid="section-text-edit-toggle"
                    aria-expanded={textEditOpen}
                    onClick={() => setTextEditOpen(v => !v)}
                    className="flex w-full items-center justify-between gap-2 px-3 py-2 text-xs font-medium text-foreground cursor-pointer"
                  >
                    <span>{t('retake.editTextToggle')}</span>
                    <ChevronDown
                      className={cn(
                        'h-3.5 w-3.5 text-muted-foreground transition-transform',
                        !textEditOpen && '-rotate-90',
                      )}
                    />
                  </button>
                  {textEditOpen && (
                    <div className="space-y-2.5 border-t border-border/70 p-3">
                      <div className="space-y-1">
                        <label htmlFor="section-caption-textarea" className="block text-[11px] font-medium text-foreground">
                          {t('retake.editCaptionLabel')}
                        </label>
                        <textarea
                          id="section-caption-textarea"
                          data-testid="section-caption-input"
                          rows={2}
                          value={sectionCaption}
                          disabled={submitting}
                          onChange={e => setSectionCaption(e.target.value)}
                          placeholder={t('retake.editCaptionPlaceholder')}
                          className="w-full resize-y rounded-md border border-input bg-background p-2 text-xs text-foreground outline-none focus:ring-2 focus:ring-ring"
                        />
                      </div>
                      <div className="space-y-1">
                        <label htmlFor="section-lyrics-textarea" className="block text-[11px] font-medium text-foreground">
                          {t('retake.editLyricsLabel')}
                        </label>
                        <textarea
                          id="section-lyrics-textarea"
                          data-testid="section-lyrics-input"
                          rows={3}
                          value={sectionLyrics}
                          disabled={submitting}
                          onChange={e => setSectionLyrics(e.target.value)}
                          placeholder={t('retake.editLyricsPlaceholder')}
                          className="w-full resize-y rounded-md border border-input bg-background p-2 text-xs text-foreground outline-none focus:ring-2 focus:ring-ring"
                        />
                      </div>
                    </div>
                  )}
                </div>
              )}
            </div>
          )}

          {/* TAB 3: RERENDER VARIATION */}
          {isSupported && editTab === 'rerender' && (
            <div data-testid="rerender-panel" className="space-y-4">
              {rerenderUnsupported && (
                <div
                  role="status"
                  data-testid="retake-upgrade-notice"
                  className="flex items-start gap-2 rounded-lg border border-warning/35 bg-warning/10 px-3 py-2 text-xs text-warning-foreground"
                >
                  <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
                  <span>{t('retake.upgradeRequiredHint')}</span>
                </div>
              )}

              <div className="space-y-2 rounded-lg border border-border/80 bg-muted/30 p-3.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-xs font-medium text-foreground">
                    <label
                      htmlFor="rerender-strength-input"
                      className="inline-flex items-center gap-1.5"
                    >
                      <Wand2 className="h-3.5 w-3.5 text-muted-foreground" />
                      <span>{t('retake.rerenderStrengthLabel')}</span>
                    </label>
                    <InfoPopover
                      label={t('info.helpLabel')}
                      align="left"
                      testId="info-rerender-strength"
                    >
                      {t('retake.rerenderStrengthHint')}
                    </InfoPopover>
                  </span>
                  <span className="rounded-md bg-secondary px-2 py-0.5 font-mono text-xs font-semibold tabular-nums text-foreground">
                    {rerenderStrength.toFixed(2)}
                  </span>
                </div>
                <input
                  id="rerender-strength-input"
                  type="range"
                  data-testid="rerender-strength-slider"
                  min={0.1}
                  max={1.0}
                  step={0.05}
                  disabled={submitting}
                  value={rerenderStrength}
                  onChange={e => setRerenderStrength(Number(e.target.value))}
                  className="h-2 w-full cursor-pointer appearance-none rounded-lg bg-secondary accent-primary disabled:opacity-50"
                />
                <div className="flex items-center justify-between text-[11px] text-muted-foreground">
                  <span>0.10 · {t('retake.rerenderSubtle')}</span>
                  <span>1.00 · {t('retake.rerenderFresh')}</span>
                </div>
              </div>
            </div>
          )}

          {/* Shared Controls: Take Count + QuietDisclosure for Seed & optional Hissyfilter (hidden only for deterministic Cut) */}
          {!(editTab === 'section' && sectionOp === 'cut') && (() => {
            const showHissyfilter = Boolean(hissyfilterReady && !isSfxTrack);
            const advancedNotes = [
              seedText.trim() ? `#${seedText.trim()}` : null,
              showHissyfilter && Math.round(effectiveHissyfilter * 100) !== 25
                ? `${t('setting.hissyfilter')} ${Math.round(effectiveHissyfilter * 100)}%`
                : null,
            ].filter(Boolean);

            return (
              <div className="space-y-3">
                <fieldset
                  disabled={!isSupported || submitting || tabUnsupported}
                  className={cn(
                    'm-0 flex flex-wrap items-center justify-between gap-2 border-0 p-0',
                    (!isSupported || submitting || tabUnsupported) && 'pointer-events-none opacity-50',
                  )}
                >
                  <span className="text-xs font-medium text-foreground">
                    {t('retake.takeCountLabel')}
                  </span>
                  <SegmentedTabs<'1' | '2'>
                    value={String(takeCount) as '1' | '2'}
                    onValueChange={v => {
                      if (!isSupported || submitting || tabUnsupported) return;
                      setTakeCount(v === '2' ? 2 : 1);
                    }}
                    items={[
                      { value: '1', label: t('retake.takeCount1') },
                      { value: '2', label: t('retake.takeCount2') },
                    ]}
                  />
                </fieldset>

                <QuietDisclosure
                  compact
                  defaultOpen={false}
                  testId="retake-advanced-disclosure"
                  title={t('retake.advancedOpts')}
                  note={advancedNotes.length > 0 ? advancedNotes.join(' · ') : undefined}
                >
                  <div className="space-y-3">
                    <div className="space-y-1.5">
                      <label
                        htmlFor="retake-seed-input"
                        className="flex items-center gap-1 text-xs font-medium text-foreground"
                      >
                        <Hash className="h-3 w-3 text-muted-foreground" />
                        <span>{t('retake.seedLabel')}</span>
                      </label>
                      <input
                        id="retake-seed-input"
                        type="text"
                        inputMode="numeric"
                        value={seedText}
                        disabled={!isSupported || submitting || tabUnsupported}
                        onChange={e => setSeedText(e.target.value.replace(/[^0-9]/g, ''))}
                        placeholder={t('retake.seedPlaceholder')}
                        className={cn(
                          'h-8 w-full rounded-md border border-input bg-background px-2.5 font-mono text-xs text-foreground placeholder:font-sans placeholder:text-muted-foreground',
                          'focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-ring disabled:cursor-not-allowed disabled:opacity-50',
                        )}
                      />
                    </div>

                    {showHissyfilter && (
                      <div className="space-y-1.5">
                        <div className="flex items-center justify-between gap-2 text-xs">
                          <span className="inline-flex items-center gap-1.5 font-medium text-foreground">
                            <label htmlFor="rerender-hissy-input">
                              {t('setting.hissyfilter')}
                            </label>
                            <InfoPopover
                              label={t('info.helpLabel')}
                              align="left"
                              testId="info-retake-hissyfilter"
                            >
                              {t('hint.hissyfilter')}
                            </InfoPopover>
                          </span>
                          <span className="font-mono text-[11px] tabular-nums text-muted-foreground">
                            {Math.round(effectiveHissyfilter * 100)}%
                          </span>
                        </div>
                        <input
                          id="rerender-hissy-input"
                          type="range"
                          data-testid="rerender-hissyfilter-slider"
                          min={0}
                          max={1}
                          step={0.05}
                          disabled={!isSupported || submitting || tabUnsupported}
                          title={t('hint.hissyfilter')}
                          value={effectiveHissyfilter}
                          onChange={e => setHissyfilter(Number(e.target.value))}
                          className="h-1.5 w-full cursor-pointer accent-primary disabled:cursor-not-allowed disabled:opacity-40"
                        />
                      </div>
                    )}
                  </div>
                </QuietDisclosure>
              </div>
            );
          })()}

          {error && (
            <div
              role="alert"
              data-testid="retake-dialog-error"
              className="flex items-start gap-2 rounded-lg border border-destructive/35 bg-destructive/10 px-3 py-2 text-xs text-destructive"
            >
              <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0" />
              <span>{error}</span>
            </div>
          )}
        </div>

        {/* Footer */}
        <div className="flex shrink-0 items-center justify-end gap-2 border-t border-border bg-muted/25 px-5 py-3.5">
          <Button
            type="button"
            variant="outline"
            size="sm"
            disabled={submitting}
            onClick={onClose}
          >
            {t('retake.cancelBtn')}
          </Button>
          <Button
            type="submit"
            variant="action"
            size="sm"
            data-testid="btn-confirm-retake"
            disabled={submitting || !isSupported || tabUnsupported}
          >
            {submitting ? (
              <>
                <Loader2 className="h-3.5 w-3.5 animate-spin" />
                <span>{t('retake.submittingBtn')}</span>
              </>
            ) : (
              <>
                <RotateCcw className="h-3.5 w-3.5" />
                <span>{t(confirmLabelKey)}</span>
                <Sparkles className="h-3 w-3 opacity-75" />
              </>
            )}
          </Button>
        </div>
      </form>
    </div>
  );
}
