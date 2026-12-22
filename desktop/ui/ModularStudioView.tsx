import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeftRight,
  AudioLines,
  BookmarkPlus,
  CheckCircle2,
  Copy,
  Download,
  Eraser,
  FileMusic,
  FolderOpen,
  GripVertical,
  Heart,
  Library,
  Loader2,
  Lock,
  Mic,
  Music,
  Music2,
  PanelLeftClose,
  PanelLeftOpen,
  Pause,
  Play,
  Plus,
  Power,
  RotateCcw,
  Scissors,
  Search,
  Settings,
  SlidersHorizontal,
  Sparkles,
  Trash2,
  Unlock,
  Upload,
  X,
  Zap,
} from 'lucide-react';
import { PixelSeedLock, TapeDeckLoading } from './components/brand';
import { Badge, Button, CollapsibleSection, cn } from './components/ui';
import { StyleReverseCard, TransportLcd } from './components/daw';
import { ReferenceTapePill } from './components/daw/StyleReverseCard';
import {
  getDroppedAudioFilePath,
  hasDraggedAudioFiles,
  readDroppedTextFile,
  reorderList,
} from './dndUtils';
import { DawIcon } from './icons';
import { ModuleDock, type NewBlockTemplate } from './ModuleDock';
import {
  applyBlueprintToComposition,
  applyMacroToComposition,
  applyStarterCombo,
  BLOCK_KIND_COLORS,
  createEmptyComposition,
  makeUid,
  mergePresetIntoComposition,
  parseLyricsIntoStages,
  presetToModular,
} from './modularUtils';
import type {
  ActiveReferenceTape,
  AppState,
  JobRecord,
  Locale,
  ModularComposition,
  ModularStage,
  MusicBlock,
  MusicianCompiledResult,
  PlayableItem,
  ReverseVariationMode,
  StyleReverseAnalyzeOptions,
  StyleReverseInstrumentRole,
  StyleReverseResult,
  StyleReverseVariationResult,
  TrackRecord,
} from './types';

function formatMmSs(sec?: number | null): string {
  if (sec == null || !Number.isFinite(sec) || sec < 0) return '0:00';
  const total = Math.round(sec);
  const m = Math.floor(total / 60);
  const s = total % 60;
  return `${m}:${String(s).padStart(2, '0')}`;
}

interface ModularStudioViewProps {
  state: AppState;
  locale: Locale;
  t: (key: string, vars?: Record<string, string | number>) => string;
  composition: ModularComposition;
  setComposition: React.Dispatch<React.SetStateAction<ModularComposition>>;
  currentPlayable: PlayableItem | null;
  playing: boolean;
  onPlayItem: (item: PlayableItem, queue?: PlayableItem[], seekSeconds?: number) => void;
  onGenerate: (payload: Record<string, unknown>, title: string) => Promise<void>;
  onSaveCustomPreset: (data: {
    name: string;
    summary: string;
    icon: string;
    accent: string;
    composition: ModularComposition;
  }) => Promise<void>;
  onDeleteCustomPreset: (id: string) => Promise<void>;
  onGoLibrary: () => void;
  onGoSettings: () => void;
  onOpenReverseSettings?: () => void;
  onFavorite: (id: string) => void;
  onDeleteTrack: (id: string) => void;
  onExportTrack: (track: TrackRecord) => void;
  onRemixTrack: (track: TrackRecord, lockSeed?: boolean) => void;
  onNotice: (msg: string) => void;
  reverseResult?: StyleReverseResult | null;
  reverseInitialMode?: ReverseVariationMode;
  activeReference?: ActiveReferenceTape | null;
  playingRefPath?: string | null;
  reversingAudio?: boolean;
  transcribingCover?: boolean;
  pendingCoverAbc?: { abc: string; filename: string; nonce: number } | null;
  onConsumePendingCoverAbc?: () => void;
  onAnalyzeReferenceAudio?: (
    audioPath: string,
    opts?: boolean | StyleReverseAnalyzeOptions,
  ) => Promise<void> | void;
  onDismissReverse?: () => void;
  onPlayReference?: (audioPath: string, filename: string) => void;
  onSetActiveReference?: (refTape: ActiveReferenceTape | null) => void;
  onReopenReverse?: () => void;
  onClearReference?: () => void;
  onTranscribeCover?: (audioPath: string) => Promise<void> | void;
  onRetakeTrack?: (track: TrackRecord) => void;
}

interface DraggingBlockRef {
  uid: string;
  location: 'global' | 'stage';
  stageId?: string;
}

const KEY_OPTIONS = [
  '',
  'C major',
  'C# major',
  'D major',
  'E♭ major',
  'E major',
  'F major',
  'F# major',
  'G major',
  'A♭ major',
  'A major',
  'B♭ major',
  'B major',
  'C minor',
  'C# minor',
  'D minor',
  'E♭ minor',
  'E minor',
  'F minor',
  'F# minor',
  'G minor',
  'A♭ minor',
  'A minor',
  'B♭ minor',
  'B minor',
];

function normalizeKeyLabel(raw: string): string {
  const normalized = raw
    .trim()
    .replace(/♯/g, '#')
    .replace(/\bBb\b/i, 'B♭')
    .replace(/\bEb\b/i, 'E♭')
    .replace(/\bAb\b/i, 'A♭')
    .replace(/\bDb\b/i, 'C#')
    .replace(/\bGb\b/i, 'F#')
    .replace(/\bD#\b/i, 'E♭')
    .replace(/\bG#\b/i, 'A♭')
    .replace(/\bA#\b/i, 'B♭')
    .toLowerCase();
  return KEY_OPTIONS.find(k => k.toLowerCase() === normalized) || '';
}

const TIMELINE_COLORS = ['#38bdf8', '#22c55e', '#a855f7', '#f59e0b', '#f43f5e', '#14b8a6'];

const PRESET_ICONS = [
  'sparkles',
  'gamepad',
  'crown',
  'headphones',
  'mic',
  'coffee',
  'wind',
  'zap',
  'piano',
  'flame',
];

const SAMPLER_OPTIONS: Array<{ value: string; labelZh: string; labelEn: string }> = [
  { value: 'midpoint', labelZh: 'midpoint（均衡推荐）', labelEn: 'midpoint (Balanced)' },
  { value: 'ab3', labelZh: 'ab3（三阶多步）', labelEn: 'ab3 (3rd-Order Multistep)' },
  { value: 'euler16', labelZh: 'euler16（极速 16 步）', labelEn: 'euler16 (Fast 16-Step)' },
  { value: 'euler50', labelZh: 'euler50（高精度细节）', labelEn: 'euler50 (High Detail)' },
];

const LYRICS_SKELETONS: Array<{ id: 'zh' | 'en' | 'ja'; labelKey: string; lang: string; text: string }> = [
  {
    id: 'zh',
    labelKey: 'studio.skeletonZh',
    lang: 'zh',
    text: `[Intro - Soft Piano, Gentle Strings]

[Verse 1 - Tender Vocal, Sparse Accompaniment]
夜风轻拂过安静的窗台
远处灯火像星辰慢慢铺开
旧时光在琴键上轻声徘徊
谁的笑颜仍留在回忆之外

[Pre-Chorus - Rising Strings, Building Pulse]
心跳随夜色一点点加速起来
听见风把远方的思念吹开

[Chorus 1 - Full Band Swell, Emotional Vocal]
把所有未说完的心事唱给未来
在旋律里重逢不再怕人海徘徊
纵然长夜漫漫星河也会盛开
为你点亮这一刻永恒的光彩

[Verse 2 - Warm Groove, Added Counter-Melody]
街角微雨落下模糊了站台
耳机里循环着熟悉的节拍
穿过人潮向着黎明奔跑而来
每一次转身都有你在等待

[Chorus 2 - Wider Arrangement, Layered Harmonies]
把所有未说完的心事唱给未来
在旋律里重逢不再怕人海徘徊
纵然长夜漫漫星河也会盛开
为你点亮这一刻永恒的光彩

[Bridge - Stripped-Back Piano & Intimate Vocal Turn]
就算风雪遮住了前行的路牌
我也愿意为你跨越千山万海

[Final Chorus - Soaring Climax, Full Band]
把所有未说完的心事唱给未来
在旋律里重逢不再怕人海徘徊
纵然长夜漫漫星河也会盛开
为你点亮这一刻永恒的光彩

[Outro - Soft Piano Fade]`,
  },
  {
    id: 'en',
    labelKey: 'studio.skeletonEn',
    lang: 'en',
    text: `[Intro - Shimmering Synth Arpeggio, Soft Kick]

[Verse 1 - Expressive Lead Vocal, Warm Bass]
City lights are melting into silver rain
Every midnight echo softly calls your name
Reflections dancing on the avenue tonight
Chasing silhouettes beneath the neon light

[Pre-Chorus - Rising Pads, Building Snare]
Hold my hand before the skyline fades away
We are brighter than the dawn of yesterday

[Chorus 1 - Full Arrangement, Stacked Harmonies]
Stay with me until the neon fades to gold
Dancing on the skyline, never growing old
Heartbeats racing in the electric summer night
Running with the starlight till the morning light

[Verse 2 - Groovier Bassline, Crisp Hi-Hats]
Static on the radio begins to clear
Every distant dream is suddenly right here
Windows down along the glowing coastal road
Writing futures in a melody we own

[Chorus 2 - Wider High-Energy Lift]
Stay with me until the neon fades to gold
Dancing on the skyline, never growing old
Heartbeats racing in the electric summer night
Running with the starlight till the morning light

[Bridge - Stripped-Back Dreamy Pads, Intimate Lift]
Even if the city sleeps beneath the tide
I will keep this burning frequency alive

[Final Chorus - Soaring Peak with Ad-Libs]
Stay with me until the neon fades to gold
Dancing on the skyline, never growing old
Heartbeats racing in the electric summer night
Running with the starlight till the morning light

[Outro - Clean Shimmering Tail]`,
  },
  {
    id: 'ja',
    labelKey: 'studio.skeletonJa',
    lang: 'ja',
    text: `[Intro - Bright Guitar Riff, Energetic Piano]

[Verse 1 - Clear Vocal, Driving Rhythm]
青い空の向こうへ走り出すよ
胸の奥で鳴り響くメロディー
昨日までの迷いを風に預けて
新しい朝が今始まるから

[Pre-Chorus - Ascending Chords, Snare Fill]
誰にも止められない鼓動のスピード
この声よ遠くまで届いてゆけ

[Chorus 1 - Explosive Band, Soaring Vocal]
止まらない夢を抱きしめたまま
光の先へ今すぐ飛び立とう
涙の跡さえ輝きに変えて
僕らの物語はここから続く

[Verse 2 - Tight Band Pocket, Sparkling Synth]
交差点を抜けて見上げた星空
同じ願いをずっと描いていた

[Chorus 2 - Full Power Rock Chorus]
止まらない夢を抱きしめたまま
光の先へ今すぐ飛び立とう
涙の跡さえ輝きに変えて
僕らの物語はここから続く

[Bridge - Half-Time Guitar Breakdown]
たとえ遠く離れてしまっても
この歌が二人を繋いでいる

[Final Chorus - Maximum Energy Finale]
止まらない夢を抱きしめたまま
光の先へ今すぐ飛び立とう

[Outro - Crash Cymbal Finish]`,
  },
];

export function ModularStudioView({
  state,
  locale,
  t,
  composition,
  setComposition,
  currentPlayable,
  playing,
  onPlayItem,
  onGenerate,
  onSaveCustomPreset,
  onDeleteCustomPreset,
  onGoLibrary,
  onGoSettings,
  onOpenReverseSettings,
  onFavorite,
  onDeleteTrack,
  onExportTrack,
  onRemixTrack,
  onNotice,
  reverseResult = null,
  reverseInitialMode = 'faithful',
  activeReference = null,
  playingRefPath = null,
  reversingAudio = false,
  transcribingCover = false,
  pendingCoverAbc = null,
  onConsumePendingCoverAbc,
  onAnalyzeReferenceAudio,
  onDismissReverse,
  onPlayReference,
  onSetActiveReference,
  onReopenReverse,
  onClearReference,
  onTranscribeCover,
  onRetakeTrack,
}: ModularStudioViewProps) {
  const catalog = state.musician;
  const abcScoreRef = useRef<HTMLTextAreaElement | null>(null);
  const lastAppliedCoverNonceRef = useRef<number | null>(null);
  const coverFocusTimerRef = useRef<number | null>(null);
  const [dockOpen, setDockOpen] = useState(true);
  const [rightTab, setRightTab] = useState<'compiler' | 'tracks'>('compiler');
  const [promptLang, setPromptLang] = useState<'en' | 'zh-CN'>('en');
  const [activeStageId, setActiveStageId] = useState<string>(() => composition.stages[0]?.id || '');
  const [dropHoverTarget, setDropHoverTarget] = useState<string | null>(null);
  const [compiled, setCompiled] = useState<MusicianCompiledResult | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [lockDuration, setLockDuration] = useState(true);

  // Progressive disclosure: Advanced ML/Engine controls default-collapsed
  const [advancedOpen, setAdvancedOpen] = useState(false);

  // Enhanced DND state: intra-lane block reorder, trash drop zone, OS .abc file drop
  const [draggingBlock, setDraggingBlock] = useState<DraggingBlockRef | null>(null);
  const draggingBlockId: string | null = draggingBlock?.uid ?? null;
  const [blockDropHoverUid, setBlockDropHoverUid] = useState<string | null>(null);
  const [trashHover, setTrashHover] = useState(false);
  const [fileDragActive, setFileDragActive] = useState(false);

  // My Tracks filter & ABC viewer
  const [trackSearch, setTrackSearch] = useState('');
  const [onlyFav, setOnlyFav] = useState(false);
  const [abcTrack, setAbcTrack] = useState<TrackRecord | null>(null);

  // Save Custom Preset modal
  const [saveModalOpen, setSaveModalOpen] = useState(false);
  const [presetNameInput, setPresetNameInput] = useState('');
  const [presetSummaryInput, setPresetSummaryInput] = useState('');
  const [presetIconInput, setPresetIconInput] = useState('sparkles');

  // Keep activeStageId valid when stages change
  useEffect(() => {
    if (composition.stages.length > 0 && !composition.stages.some(s => s.id === activeStageId)) {
      setActiveStageId(composition.stages[0].id);
    }
  }, [composition.stages, activeStageId]);

  // Live modular compilation through Python backend
  useEffect(() => {
    let alive = true;
    const timer = setTimeout(() => {
      window.aceStudio
        .call<MusicianCompiledResult>('musician.compileModular', {
          composition,
          prompt_lang: promptLang,
        })
        .then(res => {
          if (alive) setCompiled(res);
        })
        .catch(() => {});
    }, 75);
    return () => {
      alive = false;
      clearTimeout(timer);
    };
  }, [composition, promptLang]);

  useEffect(() => {
    return () => {
      if (coverFocusTimerRef.current !== null) {
        window.clearTimeout(coverFocusTimerRef.current);
      }
    };
  }, []);

  // React to transcribed ABC cover payload from SheetSage2
  useEffect(() => {
    if (!pendingCoverAbc || pendingCoverAbc.nonce === lastAppliedCoverNonceRef.current) {
      return;
    }
    lastAppliedCoverNonceRef.current = pendingCoverAbc.nonce;
    setComposition(prev => {
      const wasSfx = prev.creationMode === 'sfx';
      return {
        ...prev,
        creationMode: wasSfx ? 'instrumental' : prev.creationMode,
        instrumental: wasSfx ? true : prev.instrumental,
        duration: wasSfx ? 60 : prev.duration,
        format: wasSfx ? 'mp3' : prev.format,
        lockPlanCaption: wasSfx ? false : prev.lockPlanCaption,
        takeCount: wasSfx ? 2 : prev.takeCount,
        takeStrategy: wasSfx ? 'safe-vs-creative' : prev.takeStrategy,
        stages: wasSfx ? createEmptyComposition().stages : prev.stages,
        score: pendingCoverAbc.abc,
        abc: true,
      };
    });
    setAdvancedOpen(true);
    onConsumePendingCoverAbc?.();
    if (coverFocusTimerRef.current !== null) {
      window.clearTimeout(coverFocusTimerRef.current);
    }
    coverFocusTimerRef.current = window.setTimeout(() => {
      coverFocusTimerRef.current = null;
      const el = abcScoreRef.current;
      if (el) {
        el.scrollIntoView({ behavior: 'smooth', block: 'center' });
        el.focus({ preventScroll: true });
      }
    }, 120);
  }, [pendingCoverAbc, setComposition, onConsumePendingCoverAbc]);

  const activeGenJob: JobRecord | undefined = state.jobs.find(
    j => (j.kind === 'generate' || j.kind === 'retake') && (j.status === 'running' || j.status === 'queued')
  );

  // Auto-switch right panel to My Tracks when a job starts
  useEffect(() => {
    if (activeGenJob) {
      setRightTab('tracks');
    }
  }, [activeGenJob?.id]);

  const activeStage = composition.stages.find(s => s.id === activeStageId) || composition.stages[0];
  const activeAccent = composition.accent || '#38bdf8';
  const activeModeBlock = composition.globalBlocks.find(b => b.kind === 'mode' && b.enabled);
  const warnings = compiled?.warnings || [];

  const activePrompt = compiled?.active_prompt ?? composition.freePrompt;
  const activeLyrics = compiled?.compiled_lyrics ?? '';
  const canGenerate = Boolean((activePrompt || composition.freePrompt).trim()) && !activeGenJob && !submitting;

  const filteredTracks = useMemo(() => {
    const q = trackSearch.trim().toLowerCase();
    return state.tracks.filter(tr => {
      if (onlyFav && !tr.favorite) return false;
      if (!q) return true;
      return (
        tr.title.toLowerCase().includes(q) ||
        tr.prompt.toLowerCase().includes(q) ||
        (tr.genre_key || '').toLowerCase().includes(q)
      );
    });
  }, [state.tracks, trackSearch, onlyFav]);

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

  // ---- Modular Block Operations (Insert, Bypass, Remove, Drag & Drop) ----
  function makeBlock(tpl: NewBlockTemplate): MusicBlock {
    return {
      uid: makeUid('blk'),
      kind: tpl.kind,
      value: tpl.value,
      labelZh: tpl.labelZh,
      labelEn: tpl.labelEn,
      role: tpl.role,
      enabled: true,
      accent: tpl.accent || BLOCK_KIND_COLORS[tpl.kind],
      meta: tpl.meta,
    };
  }

  function insertBlock(tpl: NewBlockTemplate, target: 'global' | 'stage', explicitStageId?: string) {
    setComposition(prev => {
      const blk = makeBlock(tpl);
      if (target === 'global') {
        const exists = prev.globalBlocks.some(
          b => b.kind === blk.kind && b.value.toLowerCase() === blk.value.toLowerCase()
        );
        if (exists) return prev;
        return { ...prev, globalBlocks: [...prev.globalBlocks, blk] };
      }
      const sid = explicitStageId || activeStageId || prev.stages[0]?.id;
      return {
        ...prev,
        stages: prev.stages.map(s => {
          if (s.id !== sid) return s;
          const exists = s.blocks.some(
            b => b.kind === blk.kind && b.value.toLowerCase() === blk.value.toLowerCase()
          );
          if (exists) return s;
          return { ...s, blocks: [...s.blocks, blk] };
        }),
      };
    });
  }

  function toggleGlobalBypass(uid: string) {
    setComposition(prev => ({
      ...prev,
      globalBlocks: prev.globalBlocks.map(b => (b.uid === uid ? { ...b, enabled: !b.enabled } : b)),
    }));
  }

  function removeGlobalBlock(uid: string) {
    setComposition(prev => ({
      ...prev,
      globalBlocks: prev.globalBlocks.filter(b => b.uid !== uid),
    }));
  }

  function toggleStageBlockBypass(stageId: string, uid: string) {
    setComposition(prev => ({
      ...prev,
      stages: prev.stages.map(s =>
        s.id === stageId
          ? { ...s, blocks: s.blocks.map(b => (b.uid === uid ? { ...b, enabled: !b.enabled } : b)) }
          : s
      ),
    }));
  }

  function removeStageBlock(stageId: string, uid: string) {
    setComposition(prev => ({
      ...prev,
      stages: prev.stages.map(s =>
        s.id === stageId ? { ...s, blocks: s.blocks.filter(b => b.uid !== uid) } : s
      ),
    }));
  }

  function resetDragState() {
    setDraggingBlock(null);
    setBlockDropHoverUid(null);
    setTrashHover(false);
    setDropHoverTarget(null);
    setFileDragActive(false);
  }

  function parseDragPayload(e: React.DragEvent): Record<string, unknown> | null {
    const raw =
      e.dataTransfer.getData('application/x-ace-block') ||
      e.dataTransfer.getData('application/x-ace-preset') ||
      e.dataTransfer.getData('application/x-ace-stage') ||
      e.dataTransfer.getData('text/plain');
    if (!raw) return null;
    try {
      return JSON.parse(raw) as Record<string, unknown>;
    } catch {
      return null;
    }
  }

  function resolveSuggestedBlock(rawValue: string): MusicBlock | null {
    const trimmed = rawValue.trim();
    if (!trimmed || !catalog) return null;
    const low = trimmed.toLowerCase();

    const ens = catalog.ensembles?.find(e => e.id.toLowerCase() === low);
    if (ens) {
      return {
        uid: makeUid('blk'),
        kind: 'ensemble',
        value: ens.id,
        labelZh: ens.name['zh-CN'],
        labelEn: ens.name.en,
        enabled: true,
        accent: ens.accent || BLOCK_KIND_COLORS.ensemble,
      };
    }

    const modeOpt = catalog.palettes.mode_flavors?.find(m => m.id.toLowerCase() === low);
    if (modeOpt) {
      return {
        uid: makeUid('blk'),
        kind: 'mode',
        value: modeOpt.id,
        labelZh: modeOpt['zh-CN'],
        labelEn: modeOpt.en,
        enabled: true,
        accent: BLOCK_KIND_COLORS.mode,
      };
    }

    const mixingOpt = catalog.palettes.mixing_post?.find(m => m.en.toLowerCase() === low);
    if (mixingOpt) {
      return {
        uid: makeUid('blk'),
        kind: 'mixing',
        value: mixingOpt.en,
        labelZh: mixingOpt['zh-CN'],
        labelEn: mixingOpt.en,
        enabled: true,
        accent: BLOCK_KIND_COLORS.mixing,
      };
    }

    const roles: Array<'lead' | 'harmony' | 'bass' | 'rhythm' | 'texture'> = [
      'lead',
      'harmony',
      'bass',
      'rhythm',
      'texture',
    ];
    for (const role of roles) {
      const inst = catalog.palettes.instruments?.[role]?.find(x => x.en.toLowerCase() === low);
      if (inst) {
        return {
          uid: makeUid('blk'),
          kind: 'instrument',
          value: inst.en,
          labelZh: inst['zh-CN'],
          labelEn: inst.en,
          role,
          enabled: true,
          accent: BLOCK_KIND_COLORS.instrument,
        };
      }
    }

    const paletteGroups: Array<{
      kind: 'motif' | 'emotion' | 'arc' | 'atmosphere';
      items?: Array<{ en: string; 'zh-CN': string }>;
    }> = [
      { kind: 'motif', items: catalog.palettes.motifs },
      { kind: 'emotion', items: catalog.palettes.emotions },
      { kind: 'arc', items: catalog.palettes.dynamic_arcs },
      { kind: 'atmosphere', items: catalog.palettes.atmospheres },
    ];
    for (const grp of paletteGroups) {
      const hit = grp.items?.find(x => x.en.toLowerCase() === low);
      if (hit) {
        return {
          uid: makeUid('blk'),
          kind: grp.kind,
          value: hit.en,
          labelZh: hit['zh-CN'],
          labelEn: hit.en,
          enabled: true,
          accent: BLOCK_KIND_COLORS[grp.kind],
        };
      }
    }

    return null;
  }

  function buildInstrumentBlock(
    name: string,
    role: StyleReverseInstrumentRole['role'],
  ): MusicBlock {
    const clean = name.trim();
    const low = clean.toLowerCase();
    const roles: Array<'lead' | 'harmony' | 'bass' | 'rhythm' | 'texture'> = [
      'lead',
      'harmony',
      'bass',
      'rhythm',
      'texture',
    ];
    if (catalog) {
      for (const r of roles) {
        const hit = catalog.palettes.instruments?.[r]?.find(x => x.en.toLowerCase() === low);
        if (hit) {
          return {
            uid: makeUid('blk'),
            kind: 'instrument',
            value: hit.en,
            labelZh: hit['zh-CN'],
            labelEn: hit.en,
            role,
            enabled: true,
            accent: BLOCK_KIND_COLORS.instrument,
          };
        }
      }
    }
    return {
      uid: makeUid('blk'),
      kind: 'instrument',
      value: clean,
      labelZh: clean,
      labelEn: clean,
      role,
      enabled: true,
      accent: BLOCK_KIND_COLORS.instrument,
    };
  }

  function handleApplyReverseStyle(
    presetId: string,
    promptText: string,
    res: StyleReverseResult,
    variation?: StyleReverseVariationResult | null
  ) {
    const variationMode: ReverseVariationMode = variation?.variation_mode || 'faithful';

    setComposition(prev => {
      const matchedPreset = presetId
        ? catalog?.presets?.find(p => p.id === presetId)
        : undefined;
      const incomingIsSfx = res.recommended_mode === 'sfx';

      let base: ModularComposition;
      if (matchedPreset) {
        const presetIsSfx = matchedPreset.creation_mode === 'sfx' || incomingIsSfx;
        const curIsSfx = prev.creationMode === 'sfx';
        const keepDur =
          lockDuration && presetIsSfx === curIsSfx ? prev.duration : undefined;
        base = presetToModular(matchedPreset, catalog, locale, keepDur);
      } else {
        const empty = createEmptyComposition();
        if (incomingIsSfx) {
          base = {
            ...empty,
            creationMode: 'sfx',
            instrumental: true,
            bpm: null,
            keyscale: '',
            abc: false,
            lockPlanCaption: true,
            format: 'wav',
            takeCount: 4,
            takeStrategy: 'twin-seeds',
            duration:
              res.duration_seconds > 0
                ? Math.min(10, Math.max(1.5, Math.round(res.duration_seconds * 2) / 2))
                : 3.0,
            sfxPost: prev.sfxPost || { trimSilence: true, fadeEdges: true, normalize: true },
            stages: [
              {
                id: makeUid('stg'),
                tag: 'SFX Impact',
                enabled: true,
                blocks: [],
                customCue: 'single crisp one-shot sound effect burst with clean decay',
                lyrics: '',
              },
            ],
          };
        } else {
          const keepDur = lockDuration && prev.creationMode !== 'sfx' ? prev.duration : undefined;
          base = {
            ...empty,
            creationMode: 'instrumental',
            instrumental: true,
            duration: keepDur !== undefined ? keepDur : empty.duration,
          };
        }
      }

      const isSfx = incomingIsSfx || base.creationMode === 'sfx';
      let nextBpm = base.bpm;
      let nextKeyscale = base.keyscale;

      if (!isSfx) {
        if (typeof res.bpm === 'number' && Number.isFinite(res.bpm) && res.bpm > 0) {
          nextBpm = Math.round(res.bpm);
        }
        if (res.key_label) {
          const matchedKey = normalizeKeyLabel(res.key_label);
          if (matchedKey) {
            nextKeyscale = matchedKey;
          }
        }
      } else {
        nextBpm = null;
        nextKeyscale = '';
      }

      let nextGlobalBlocks = [...base.globalBlocks];

      if (!isSfx) {
        // In mashup mode, replace ensemble, instruments, and conflicting mixing blocks from the old preset
        if (variationMode === 'mashup' && variation?.target_ensemble_id) {
          nextGlobalBlocks = nextGlobalBlocks.filter(
            b => b.kind !== 'ensemble' && b.kind !== 'instrument' && b.kind !== 'mixing'
          );
          const ens = catalog?.ensembles?.find(e => e.id === variation.target_ensemble_id);
          if (ens) {
            nextGlobalBlocks.unshift({
              uid: makeUid('blk'),
              kind: 'ensemble',
              value: ens.id,
              labelZh: ens.name['zh-CN'],
              labelEn: ens.name.en,
              enabled: true,
              accent: ens.accent || BLOCK_KIND_COLORS.ensemble,
            });
          }
        }

        // Instantiate EVERY enabled instrument from variation/result as a REAL MusicBlock with exact role
        const instrumentRoles: StyleReverseInstrumentRole[] =
          Array.isArray(variation?.detected_instrument_roles) &&
          variation.detected_instrument_roles.length > 0
            ? variation.detected_instrument_roles
            : Array.isArray(res.detected_instrument_roles) && res.detected_instrument_roles.length > 0
              ? res.detected_instrument_roles
              : (variation?.detected_instruments || res.detected_instruments || []).map(
                  (name, i) => ({
                    name,
                    role: i === 0 ? 'lead' : 'harmony',
                  })
                );

        if (instrumentRoles.length > 0) {
          nextGlobalBlocks = nextGlobalBlocks.filter(b => b.kind !== 'instrument');
          for (const inst of instrumentRoles) {
            if (!inst.name?.trim()) continue;
            const blk = buildInstrumentBlock(inst.name, inst.role);
            const dup = nextGlobalBlocks.some(
              b => b.kind === 'instrument' && b.value.toLowerCase() === blk.value.toLowerCase()
            );
            if (!dup) nextGlobalBlocks.push(blk);
          }
        }
      }

      // Apply detected suggested_mode if valid in mode_flavors
      if (!isSfx && res.suggested_mode && catalog?.palettes.mode_flavors) {
        const modeOpt = catalog.palettes.mode_flavors.find(
          m => m.id.toLowerCase() === res.suggested_mode.toLowerCase()
        );
        if (modeOpt) {
          nextGlobalBlocks = [
            ...nextGlobalBlocks.filter(b => b.kind !== 'mode'),
            {
              uid: makeUid('blk'),
              kind: 'mode',
              value: modeOpt.id,
              labelZh: modeOpt['zh-CN'],
              labelEn: modeOpt.en,
              enabled: true,
              accent: BLOCK_KIND_COLORS.mode,
            },
          ];
        }
      }

      const sourceSections =
        !isSfx && Array.isArray(variation?.suggested_sections) && variation.suggested_sections.length > 0
          ? variation.suggested_sections
          : Array.isArray(res.suggested_sections)
            ? res.suggested_sections
            : [];
      const revSections = sourceSections.filter(s => s && typeof s.tag === 'string' && s.tag.trim());
      const useReversedStages =
        !isSfx &&
        revSections.length > 0 &&
        (Boolean(variation?.suggested_sections?.length) ||
          !matchedPreset ||
          res.analyzer === 'multimodal+mir' ||
          revSections.length > base.stages.length);
      const nextStages: ModularStage[] = useReversedStages
        ? revSections.map(s => ({
            id: makeUid('stg'),
            tag: s.tag.trim(),
            enabled: true,
            blocks: [],
            customCue: (s.cue || '').trim(),
            lyrics: (s.lyrics || '').trim(),
          }))
        : base.stages.map(s => ({ ...s, blocks: [...s.blocks] }));

      // In fresh-twist mode, inject stage-level Bridge Solo MusicBlock directly inside the Bridge stage
      if (!isSfx && variationMode === 'fresh-twist' && variation?.bridge_solo?.trim()) {
        const soloBlock = buildInstrumentBlock(variation.bridge_solo.trim(), 'lead');
        const bridgeIdx = nextStages.findIndex(s => /bridge|solo|break/i.test(s.tag));
        const targetIdx = bridgeIdx >= 0 ? bridgeIdx : Math.floor(nextStages.length / 2);
        if (nextStages[targetIdx]) {
          const exists = nextStages[targetIdx].blocks.some(
            b => b.kind === 'instrument' && b.value.toLowerCase() === soloBlock.value.toLowerCase()
          );
          if (!exists) {
            nextStages[targetIdx] = {
              ...nextStages[targetIdx],
              blocks: [...nextStages[targetIdx].blocks, soloBlock],
            };
          }
        }
      }

      // Add any valid non-instrument suggested_blocks into globalBlocks without duplicating global or stage blocks
      const blocksToApply = variation?.suggested_blocks?.length
        ? variation.suggested_blocks
        : res.suggested_blocks || [];
      for (const rawBlock of blocksToApply) {
        const resolved = resolveSuggestedBlock(rawBlock);
        if (!resolved) continue;
        if (isSfx && resolved.kind === 'mode') continue;
        if (resolved.kind === 'instrument') continue;
        if (resolved.kind === 'mode') {
          nextGlobalBlocks = [...nextGlobalBlocks.filter(b => b.kind !== 'mode'), resolved];
          continue;
        }
        const dupInGlobal = nextGlobalBlocks.some(
          b =>
            b.kind === resolved.kind &&
            b.value.toLowerCase() === resolved.value.toLowerCase()
        );
        const dupInStages = nextStages.some(s =>
          s.blocks.some(
            b =>
              b.kind === resolved.kind &&
              b.value.toLowerCase() === resolved.value.toLowerCase()
          )
        );
        if (dupInGlobal || dupInStages) continue;
        // Avoid adding a second ensemble if a preset or mashup already loaded one
        if (
          resolved.kind === 'ensemble' &&
          nextGlobalBlocks.some(b => b.kind === 'ensemble')
        ) {
          continue;
        }
        nextGlobalBlocks.push(resolved);
      }

      const resolvedDuration = isSfx
        ? base.duration
        : typeof variation?.recommended_duration === 'number' &&
            Number.isFinite(variation.recommended_duration) &&
            variation.recommended_duration >= 15
          ? Math.round(variation.recommended_duration)
          : typeof res.recommended_duration === 'number' &&
              Number.isFinite(res.recommended_duration) &&
              res.recommended_duration >= 15
            ? Math.round(res.recommended_duration)
            : base.duration;

      const resolvedTakeStrategy: 'twin-seeds' | 'safe-vs-creative' = isSfx
        ? 'twin-seeds'
        : variation?.take_strategy || (variationMode === 'faithful' ? 'twin-seeds' : 'safe-vs-creative');

      const resolvedLoopPenalty = isSfx
        ? base.loopPenalty
        : typeof variation?.loop_penalty === 'number' && Number.isFinite(variation.loop_penalty)
          ? variation.loop_penalty
          : nextStages.length >= 4
            ? Math.max(base.loopPenalty || 1.15, 1.25)
            : base.loopPenalty;

      const fallbackName = res.filename.replace(/\.[^.]+$/, '');
      return {
        ...base,
        name: base.name.trim() ? base.name : fallbackName,
        styleEn:
          variationMode === 'mashup' && variation?.prompt_en
            ? variation.prompt_en
            : base.styleEn || variation?.prompt_en || res.prompt_en || '',
        styleZh:
          variationMode === 'mashup' && variation?.prompt_zh
            ? variation.prompt_zh
            : base.styleZh || variation?.prompt_zh || res.prompt_zh || '',
        creationMode: isSfx ? 'sfx' : base.creationMode === 'sfx' ? 'instrumental' : base.creationMode,
        instrumental: isSfx ? true : base.instrumental,
        bpm: nextBpm,
        keyscale: nextKeyscale,
        duration: resolvedDuration,
        takeStrategy: resolvedTakeStrategy,
        abc: isSfx ? false : Boolean(variation?.recommended_abc ?? res.recommended_abc ?? base.abc),
        loopPenalty: resolvedLoopPenalty,
        stages: nextStages,
        freePrompt: promptText,
        globalBlocks: nextGlobalBlocks,
      };
    });

    onSetActiveReference?.({
      sourcePath: res.source_path,
      filename: res.filename,
      bpm: Math.round(res.bpm || 0),
      keyLabel: res.key_label || '',
      mode: variationMode,
      durationSeconds: res.duration_seconds,
      energyCurve: res.energy_curve,
      result: res,
    });
    onDismissReverse?.();
    onNotice(t('reverse.appliedToast', { name: res.filename }));
  }

  async function handleDroppedAbcFile(e: React.DragEvent): Promise<boolean> {
    if (!e.dataTransfer?.files || e.dataTransfer.files.length === 0) {
      return false;
    }
    e.preventDefault();
    e.stopPropagation();
    resetDragState();
    const file = await readDroppedTextFile(e, ['.abc']);
    if (!file) {
      onNotice(
        locale === 'zh-CN'
          ? '请拖入 .abc 乐谱文件或常见音频文件（MP3 / WAV / FLAC）'
          : 'Please drop a valid .abc score or audio file (MP3 / WAV / FLAC)'
      );
      return true;
    }
    setComposition(prev => ({
      ...prev,
      score: file.text,
      abc: true,
    }));
    setAdvancedOpen(true);
    onNotice(
      locale === 'zh-CN'
        ? `已导入 ABC 乐谱「${file.name}」并展开高级引擎面板`
        : `Imported ABC score "${file.name}" into Advanced Engine`
    );
    return true;
  }

  function handleDroppedOsFile(e: React.DragEvent): boolean {
    if (!e.dataTransfer?.files || e.dataTransfer.files.length === 0) {
      return false;
    }
    // Extract dropped audio file path synchronously before any await
    const audioPath = getDroppedAudioFilePath(e);
    if (audioPath && onAnalyzeReferenceAudio) {
      e.preventDefault();
      e.stopPropagation();
      resetDragState();
      void onAnalyzeReferenceAudio(audioPath);
      return true;
    }
    void handleDroppedAbcFile(e);
    return true;
  }

  function handleWorkspaceDragOver(e: React.DragEvent) {
    if (hasDraggedAudioFiles(e)) {
      e.preventDefault();
      e.dataTransfer.dropEffect = 'copy';
      if (!fileDragActive) setFileDragActive(true);
    }
  }

  function handleWorkspaceDragLeave(e: React.DragEvent) {
    if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
      setFileDragActive(false);
    }
  }

  function handleWorkspaceDrop(e: React.DragEvent) {
    if (e.dataTransfer?.files && e.dataTransfer.files.length > 0) {
      handleDroppedOsFile(e);
    } else {
      setFileDragActive(false);
    }
  }

  function handleDropOnGlobal(e: React.DragEvent) {
    if (e.dataTransfer?.files && e.dataTransfer.files.length > 0) {
      handleDroppedOsFile(e);
      return;
    }
    e.preventDefault();
    setDropHoverTarget(null);
    setBlockDropHoverUid(null);
    const data = parseDragPayload(e);
    if (!data) return;

    if (data.source === 'preset' && typeof data.presetId === 'string' && catalog) {
      const p = catalog.presets.find(x => x.id === data.presetId);
      if (p) {
        const incomingIsSfx = p.creation_mode === 'sfx';
        const curIsSfx = composition.creationMode === 'sfx';
        const keepDur = lockDuration && incomingIsSfx === curIsSfx ? composition.duration : undefined;
        setComposition(presetToModular(p, catalog, locale, keepDur));
      }
      resetDragState();
      return;
    }
    if (data.source === 'dock' && data.block) {
      insertBlock(data.block as NewBlockTemplate, 'global');
      resetDragState();
      return;
    }
    if (data.source === 'stage-block' && typeof data.stageId === 'string' && typeof data.uid === 'string') {
      // Cross-slot move from Stage -> Global (deduplicate by kind + value)
      setComposition(prev => {
        const srcStage = prev.stages.find(s => s.id === data.stageId);
        const moving = srcStage?.blocks.find(b => b.uid === data.uid);
        if (!moving) return prev;
        const exists = prev.globalBlocks.some(
          b => b.kind === moving.kind && b.value.toLowerCase() === moving.value.toLowerCase()
        );
        return {
          ...prev,
          globalBlocks: exists ? prev.globalBlocks : [...prev.globalBlocks, moving],
          stages: prev.stages.map(s =>
            s.id === data.stageId ? { ...s, blocks: s.blocks.filter(b => b.uid !== data.uid) } : s
          ),
        };
      });
      resetDragState();
    }
  }

  function handleDropOnStage(e: React.DragEvent, targetStageId: string) {
    if (e.dataTransfer?.files && e.dataTransfer.files.length > 0) {
      handleDroppedOsFile(e);
      return;
    }
    e.preventDefault();
    setDropHoverTarget(null);
    setBlockDropHoverUid(null);
    const data = parseDragPayload(e);
    if (!data) return;

    if (data.source === 'stage-card' && typeof data.stageId === 'string' && data.stageId !== targetStageId) {
      // Reorder stage timeline cleanly via reorderList
      setComposition(prev => {
        const fromIdx = prev.stages.findIndex(s => s.id === data.stageId);
        const toIdx = prev.stages.findIndex(s => s.id === targetStageId);
        if (fromIdx < 0 || toIdx < 0) return prev;
        return { ...prev, stages: reorderList(prev.stages, fromIdx, toIdx) };
      });
      resetDragState();
      return;
    }
    if (data.source === 'dock' && data.block) {
      setActiveStageId(targetStageId);
      insertBlock(data.block as NewBlockTemplate, 'stage', targetStageId);
      resetDragState();
      return;
    }
    if (data.source === 'global-block' && typeof data.uid === 'string') {
      // Cross-slot move from Global -> Stage (deduplicate by kind + value)
      setComposition(prev => {
        const moving = prev.globalBlocks.find(b => b.uid === data.uid);
        if (!moving) return prev;
        return {
          ...prev,
          globalBlocks: prev.globalBlocks.filter(b => b.uid !== data.uid),
          stages: prev.stages.map(s => {
            if (s.id !== targetStageId) return s;
            const exists = s.blocks.some(
              b => b.kind === moving.kind && b.value.toLowerCase() === moving.value.toLowerCase()
            );
            return exists ? s : { ...s, blocks: [...s.blocks, moving] };
          }),
        };
      });
      resetDragState();
      return;
    }
    if (
      data.source === 'stage-block' &&
      typeof data.stageId === 'string' &&
      typeof data.uid === 'string' &&
      data.stageId !== targetStageId
    ) {
      // Move block from Stage A -> Stage B (deduplicate by kind + value)
      setComposition(prev => {
        const srcStage = prev.stages.find(s => s.id === data.stageId);
        const moving = srcStage?.blocks.find(b => b.uid === data.uid);
        if (!moving) return prev;
        return {
          ...prev,
          stages: prev.stages.map(s => {
            if (s.id === data.stageId) return { ...s, blocks: s.blocks.filter(b => b.uid !== data.uid) };
            if (s.id === targetStageId) {
              const exists = s.blocks.some(
                b => b.kind === moving.kind && b.value.toLowerCase() === moving.value.toLowerCase()
              );
              return exists ? s : { ...s, blocks: [...s.blocks, moving] };
            }
            return s;
          }),
        };
      });
      resetDragState();
    }
  }

  function handleBlockChipDrop(
    e: React.DragEvent,
    targetUid: string,
    location: 'global' | 'stage',
    stageId?: string
  ) {
    const data = parseDragPayload(e);
    const srcLocation =
      data?.source === 'global-block'
        ? 'global'
        : data?.source === 'stage-block'
          ? 'stage'
          : draggingBlock?.location;
    const srcUid = typeof data?.uid === 'string' ? data.uid : draggingBlock?.uid;
    const srcStageId = typeof data?.stageId === 'string' ? data.stageId : draggingBlock?.stageId;

    if (!srcUid || srcUid === targetUid) return;

    if (location === 'global' && srcLocation === 'global') {
      e.preventDefault();
      e.stopPropagation();
      setComposition(prev => {
        const fromIdx = prev.globalBlocks.findIndex(b => b.uid === srcUid);
        const toIdx = prev.globalBlocks.findIndex(b => b.uid === targetUid);
        if (fromIdx < 0 || toIdx < 0 || fromIdx === toIdx) return prev;
        return { ...prev, globalBlocks: reorderList(prev.globalBlocks, fromIdx, toIdx) };
      });
      resetDragState();
      return;
    }

    if (location === 'stage' && srcLocation === 'stage' && stageId && srcStageId === stageId) {
      e.preventDefault();
      e.stopPropagation();
      setComposition(prev => ({
        ...prev,
        stages: prev.stages.map(s => {
          if (s.id !== stageId) return s;
          const fromIdx = s.blocks.findIndex(b => b.uid === srcUid);
          const toIdx = s.blocks.findIndex(b => b.uid === targetUid);
          if (fromIdx < 0 || toIdx < 0 || fromIdx === toIdx) return s;
          return { ...s, blocks: reorderList(s.blocks, fromIdx, toIdx) };
        }),
      }));
      resetDragState();
    }
  }

  function handleDropOnTrash(e: React.DragEvent) {
    e.preventDefault();
    e.stopPropagation();
    const data = parseDragPayload(e);
    if (data?.source === 'global-block' && typeof data.uid === 'string') {
      removeGlobalBlock(data.uid);
    } else if (
      data?.source === 'stage-block' &&
      typeof data.stageId === 'string' &&
      typeof data.uid === 'string'
    ) {
      removeStageBlock(data.stageId, data.uid);
    } else if (draggingBlock) {
      if (draggingBlock.location === 'global') {
        removeGlobalBlock(draggingBlock.uid);
      } else if (draggingBlock.stageId) {
        removeStageBlock(draggingBlock.stageId, draggingBlock.uid);
      }
    }
    resetDragState();
  }

  function updateStage(stageId: string, patch: Partial<ModularStage>) {
    setComposition(prev => ({
      ...prev,
      stages: prev.stages.map(s => (s.id === stageId ? { ...s, ...patch } : s)),
    }));
  }

  function addStage() {
    const newId = makeUid('stg');
    setComposition(prev => ({
      ...prev,
      stages: [
        ...prev.stages,
        { id: newId, tag: 'Bridge', enabled: true, blocks: [], customCue: '', lyrics: '' },
      ],
    }));
    setActiveStageId(newId);
  }

  function removeStage(stageId: string) {
    setComposition(prev => {
      if (prev.stages.length <= 1) return prev;
      return { ...prev, stages: prev.stages.filter(s => s.id !== stageId) };
    });
  }

  function resetAdvancedEngineDefaults() {
    setComposition(prev => ({
      ...prev,
      seed: '',
      sampler: 'midpoint',
      steps: 16,
      cfgScale: 1.0,
      musicTemperature: 1.0,
      loopPenalty: 1.2,
      lockPlanCaption: prev.creationMode === 'sfx',
      score: '',
      scoreSemitones: 0,
      scoreOctaves: 0,
    }));
  }

  async function handleTriggerGenerate() {
    if (!canGenerate) return;
    setSubmitting(true);
    try {
      const opts = compiled?.engine_options || {};
      const cmode = composition.creationMode || (composition.instrumental ? 'instrumental' : 'vocal');
      const isSfx = cmode === 'sfx';
      const title =
        composition.name.trim() ||
        composition.freePrompt.trim().slice(0, 42) ||
        (isSfx ? 'SFX Asset' : 'Modular Studio Track');
      const prompt = String(opts.caption || activePrompt || composition.freePrompt).trim();
      const payload: Record<string, unknown> = {
        title,
        prompt,
        lyrics: isSfx ? '' : String(opts.lyrics ?? activeLyrics),
        creation_mode: cmode,
        sfx_post: isSfx
          ? {
              trim_silence: composition.sfxPost?.trimSilence ?? true,
              fade_edges: composition.sfxPost?.fadeEdges ?? true,
              normalize: composition.sfxPost?.normalize ?? true,
            }
          : undefined,
        duration: composition.duration,
        bpm: isSfx ? null : composition.bpm || null,
        keyscale: isSfx ? null : composition.keyscale || null,
        timesignature: composition.timesignature || 4,
        language: isSfx || composition.instrumental ? null : composition.language || null,
        format: composition.format,
        seed: composition.seed ? Number(composition.seed) : null,
        abc: isSfx ? false : composition.abc,
        sampler: composition.sampler,
        steps: composition.steps,
        sampling: {
          music: { temperature: composition.musicTemperature, penalty: composition.loopPenalty, window: 50 },
          plan: { temperature: Math.max(0.5, Math.min(1.4, composition.musicTemperature)) },
        },
        cfg_scale: composition.cfgScale > 1.0 ? composition.cfgScale : null,
        score: isSfx ? null : composition.score.trim() || null,
        score_semitones: composition.scoreSemitones || null,
        score_octaves: composition.scoreOctaves || null,
        user_direction: composition.freePrompt.trim(),
        take_count: composition.takeCount,
        take_strategy: isSfx ? 'twin-seeds' : composition.takeStrategy,
        genre_key: isSfx ? 'sfx-cinema-film' : composition.basePresetId || 'modular',
        template_id: composition.basePresetId || null,
      };
      if ((isSfx || composition.lockPlanCaption) && prompt) {
        payload.plan_caption = prompt;
        payload.plan_caption_prompt = true;
      }
      await onGenerate(payload, title);
      setRightTab('tracks');
    } finally {
      setSubmitting(false);
    }
  }

  async function handleConfirmSavePreset() {
    const cleanName = presetNameInput.trim();
    if (!cleanName) return;
    await onSaveCustomPreset({
      name: cleanName,
      summary: presetSummaryInput.trim(),
      icon: presetIconInput,
      accent: activeAccent,
      composition: { ...composition, name: cleanName, icon: presetIconInput },
    });
    setSaveModalOpen(false);
    setPresetNameInput('');
    setPresetSummaryInput('');
  }

  function renderBlockChip(
    b: MusicBlock,
    location: 'global' | 'stage',
    stageId?: string
  ) {
    const color = b.accent || BLOCK_KIND_COLORS[b.kind];
    const isDropTarget = blockDropHoverUid === b.uid && draggingBlockId !== b.uid;
    const isDraggingThis = draggingBlockId === b.uid;

    return (
      <div
        key={b.uid}
        data-testid={`canvas-block-${b.uid}`}
        draggable
        title={t('dnd.dragToReorder')}
        onDragStart={e => {
          e.stopPropagation();
          const payload = JSON.stringify(
            location === 'global'
              ? { source: 'global-block', uid: b.uid }
              : { source: 'stage-block', stageId, uid: b.uid }
          );
          e.dataTransfer.setData('application/x-ace-block', payload);
          e.dataTransfer.setData('text/plain', payload);
          e.dataTransfer.effectAllowed = 'move';
          setDraggingBlock({ uid: b.uid, location, stageId });
        }}
        onDragEnd={() => resetDragState()}
        onDragOver={e => {
          if (
            draggingBlock &&
            draggingBlock.uid !== b.uid &&
            draggingBlock.location === location &&
            draggingBlock.stageId === stageId
          ) {
            e.preventDefault();
            e.stopPropagation();
            e.dataTransfer.dropEffect = 'move';
            if (blockDropHoverUid !== b.uid) setBlockDropHoverUid(b.uid);
          }
        }}
        onDragLeave={e => {
          if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
            if (blockDropHoverUid === b.uid) setBlockDropHoverUid(null);
          }
        }}
        onDrop={e => handleBlockChipDrop(e, b.uid, location, stageId)}
        className={cn(
          'inline-flex items-center gap-1.5 rounded-lg border px-2 py-1 text-[11px] font-semibold transition-all cursor-grab active:cursor-grabbing select-none',
          b.enabled
            ? 'text-foreground shadow-xs'
            : 'daw-block-muted border-border bg-muted text-muted-foreground',
          isDraggingThis && 'opacity-50 scale-95',
          isDropTarget && 'ring-2 ring-ring ring-offset-2 ring-offset-background scale-[1.03]'
        )}
        style={b.enabled ? { backgroundColor: `${color}1f`, borderColor: `${color}66` } : undefined}
      >
        <GripVertical className="h-3 w-3 shrink-0 text-muted-foreground/70" aria-hidden="true" />
        <button
          type="button"
          data-testid={`block-bypass-${b.uid}`}
          onClick={e => {
            e.stopPropagation();
            if (location === 'global') toggleGlobalBypass(b.uid);
            else if (stageId) toggleStageBlockBypass(stageId, b.uid);
          }}
          title={b.enabled ? 'Mute / Bypass' : 'Enable'}
          className="inline-flex h-4 w-4 items-center justify-center rounded-full bg-foreground/10 text-foreground/80 transition-colors hover:bg-foreground/20 hover:text-foreground cursor-pointer"
        >
          <Power className="h-2.5 w-2.5" />
        </button>
        <span
          className="h-2 w-2 shrink-0 rounded-full"
          style={{ backgroundColor: b.enabled ? color : '#71717a' }}
          aria-hidden="true"
        />
        <span>{locale === 'zh-CN' ? b.labelZh : b.labelEn}</span>
        {b.role && (
          <span className="rounded bg-foreground/10 px-1 py-0.5 font-mono text-[9px] font-semibold uppercase text-foreground/80">
            {b.role}
          </span>
        )}
        <button
          type="button"
          onClick={e => {
            e.stopPropagation();
            if (location === 'global') removeGlobalBlock(b.uid);
            else if (stageId) removeStageBlock(stageId, b.uid);
          }}
          className="rounded-full p-0.5 text-muted-foreground transition-colors hover:bg-foreground/15 hover:text-foreground cursor-pointer"
        >
          <X className="h-2.5 w-2.5" />
        </button>
      </div>
    );
  }

  const renderedSec = activeGenJob?.progress?.rendered_seconds || 0;
  const targetSec = activeGenJob?.progress?.target_seconds || composition.duration || 60;
  const pct = targetSec > 0 ? Math.min(100, Math.round((renderedSec / targetSec) * 100)) : 0;

  const lcdModeLabel =
    composition.creationMode === 'sfx'
      ? 'SFX'
      : activeModeBlock
        ? activeModeBlock.value.toUpperCase()
        : composition.instrumental
          ? 'INST'
          : 'VOCAL';

  const advancedSubtitle =
    locale === 'zh-CN'
      ? 'Seed、采样器、步数、CFG、温度、循环惩罚与 ABC 乐谱改编（默认折叠）'
      : 'Seed, Sampler, Steps, CFG, Temperature, Loop Penalty & ABC Score Cover';

  return (
    <div
      data-testid="studio-view"
      onDragOver={handleWorkspaceDragOver}
      onDragLeave={handleWorkspaceDragLeave}
      onDrop={handleWorkspaceDrop}
      className="daw-grid-bg flex min-h-0 flex-1 flex-col overflow-hidden bg-background text-foreground"
    >
      {/* Unified ShadcnUI + DAW Toolbar: Dock Toggle + Transport LCD + Preset Actions */}
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-border bg-card/95 px-4 py-2 backdrop-blur">
        <div className="flex items-center gap-2">
          <Button
            variant={dockOpen ? 'secondary' : 'outline'}
            size="sm"
            data-testid="btn-toggle-dock"
            onClick={() => setDockOpen(o => !o)}
          >
            {dockOpen ? <PanelLeftClose className="h-3.5 w-3.5" /> : <PanelLeftOpen className="h-3.5 w-3.5" />}
            <span>{dockOpen ? t('modular.dockOpen') : t('modular.dockClosed')}</span>
          </Button>

          <input
            type="text"
            data-testid="input-track-title"
            value={composition.name}
            onChange={e => setComposition(prev => ({ ...prev, name: e.target.value }))}
            placeholder={t('studio.trackTitlePlaceholder')}
            className="h-8 w-56 rounded-md border border-input bg-background px-2.5 text-xs font-medium text-foreground placeholder:text-muted-foreground outline-none focus:ring-2 focus:ring-ring"
          />
        </div>

        {/* Hardware DAW Transport LCD + Synced Raw-Second Readout */}
        <div className="flex items-center gap-1.5">
          <TransportLcd
            bpm={composition.bpm}
            keyscale={composition.keyscale}
            meter={composition.timesignature || 4}
            durationSec={composition.duration}
            modeLabel={lcdModeLabel}
            isSfx={composition.creationMode === 'sfx'}
            isPlaying={playing}
          />
          <span
            data-testid="lcd-duration"
            title={t('studio.duration')}
            className={cn(
              'daw-lcd inline-flex items-center rounded-lg border border-zinc-800 px-2.5 py-1.5 font-mono text-xs font-semibold tabular-nums select-none',
              composition.duration == null ? 'text-amber-300' : 'text-zinc-100'
            )}
          >
            {composition.duration == null ? 'AUTO' : `${composition.duration}s`}
          </span>
        </div>

        {/* Reverse Style / Save Preset / Clear / Showcase */}
        <div className="flex items-center gap-1.5">
          <Button
            variant="outline"
            size="sm"
            data-testid="btn-pro-reverse-audio"
            disabled={reversingAudio}
            title={t('reverse.dropHint')}
            onClick={async () => {
              const picked = await window.aceStudio?.choose('audioFile');
              if (picked) {
                await onAnalyzeReferenceAudio?.(picked);
              }
            }}
          >
            {reversingAudio ? (
              <Loader2 className="h-3.5 w-3.5 animate-spin" />
            ) : (
              <AudioLines className="h-3.5 w-3.5" />
            )}
            <span>{t('reverse.button')}</span>
          </Button>
          <Button
            variant="outline"
            size="sm"
            data-testid="btn-save-custom-preset"
            onClick={() => {
              setPresetNameInput(composition.name || '');
              setPresetIconInput(composition.icon || 'sparkles');
              setSaveModalOpen(true);
            }}
          >
            <BookmarkPlus className="h-3.5 w-3.5" />
            <span>{t('modular.savePreset')}</span>
          </Button>
          <Button
            variant="outline"
            size="sm"
            data-testid="btn-clear-blocks"
            onClick={() =>
              setComposition(prev => ({
                ...prev,
                basePresetId: null,
                styleEn: '',
                styleZh: '',
                globalBlocks: [],
                stages: prev.stages.map(s => ({ ...s, blocks: [] })),
              }))
            }
          >
            <Eraser className="h-3.5 w-3.5" />
            <span>{t('modular.clearBlocks')}</span>
          </Button>
          <Button variant="ghost" size="sm" onClick={onGoLibrary}>
            <Library className="h-3.5 w-3.5 text-muted-foreground" />
            <span>{t('studio.goLibrary')}</span>
          </Button>
        </div>
      </div>

      {/* Main 3-Column Modular DAW Workspace */}
      <div className="flex min-h-0 flex-1 overflow-hidden">
        {/* LEFT: Collapsible Module Dock */}
        {dockOpen && catalog && (
          <ModuleDock
            catalog={catalog}
            composition={composition}
            activeStageTag={activeStage?.tag || 'Intro'}
            locale={locale}
            t={t}
            currentPlayable={currentPlayable}
            playing={playing}
            onPlayItem={onPlayItem}
            onLoadPreset={p => {
              const incomingIsSfx = p.creation_mode === 'sfx';
              const curIsSfx = composition.creationMode === 'sfx';
              const keepDur = lockDuration && incomingIsSfx === curIsSfx ? composition.duration : undefined;
              setComposition(presetToModular(p, catalog, locale, keepDur));
            }}
            onMashupPreset={p => setComposition(prev => mergePresetIntoComposition(prev, p, catalog, locale))}
            onLoadCustomPreset={cp => setComposition({ ...cp.composition, id: cp.id })}
            onDeleteCustomPreset={onDeleteCustomPreset}
            onInsertBlock={(tpl, target) => insertBlock(tpl, target)}
            onApplyMacro={m => setComposition(prev => applyMacroToComposition(prev, m, catalog))}
            onApplyBlueprint={bp => setComposition(prev => applyBlueprintToComposition(prev, bp))}
            onApplyCombo={combo => {
              const next = applyStarterCombo(combo, catalog, locale);
              if (next) setComposition(next);
            }}
            onUpdateComposition={setComposition}
          />
        )}

        {/* CENTER: Free-Form + Global Rack + Trash Zone + Per-Stage Canvas + Collapsed Advanced Engine */}
        <section
          className={cn(
            'relative min-h-0 flex-1 overflow-y-auto p-4 space-y-4 transition-colors',
            fileDragActive && 'ring-2 ring-inset ring-ring/50 bg-accent/30'
          )}
        >
          {/* OS Audio / .abc File Drop Overlay Banner */}
          {fileDragActive && (
            <div className="pointer-events-none sticky top-0 z-30 flex items-center justify-center gap-2 rounded-xl border-2 border-dashed border-primary bg-card/95 px-4 py-2.5 text-xs font-semibold text-foreground shadow-md backdrop-blur">
              <Upload className="h-4 w-4 text-primary" />
              <span>
                {locale === 'zh-CN'
                  ? '松开反推参考音频风格（MP3/WAV/FLAC），或导入 .abc 乐谱到高级引擎'
                  : 'Release to reverse-engineer reference audio (MP3/WAV/FLAC) or import .abc score'}
              </span>
            </div>
          )}

          {/* Engine not ready notice */}
          {!state.setup.ready_to_generate && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-500/35 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-800 dark:text-amber-200">
              <span>{t('studio.engineNotReadyHint')}</span>
              <Button variant="secondary" size="xs" onClick={onGoSettings}>
                <Settings className="h-3 w-3" />
                {t('studio.goSettings')}
              </Button>
            </div>
          )}

          {/* Reference Audio Style Reverse Loading / Result Card */}
          {reversingAudio && !reverseResult && (
            <div
              data-testid="style-reverse-loading"
              className="flex items-center gap-2 rounded-xl border border-border bg-card px-4 py-3 text-xs text-muted-foreground shadow-xs"
            >
              <Loader2 className="h-4 w-4 animate-spin text-foreground" />
              <span>{t('reverse.analyzing')}</span>
            </div>
          )}

          {reverseResult && (
            <StyleReverseCard
              result={reverseResult}
              lang={locale}
              t={t}
              catalog={catalog}
              initialMode={reverseInitialMode}
              loadingMultimodal={reversingAudio}
              transcribingCover={transcribingCover}
              multimodalEnabled={Boolean(
                (state.settings?.style_reverse_enabled
                  ? state.settings.style_reverse_enabled['openai-compatible']
                  : true) &&
                  state.settings?.style_reverse_api_base?.trim() &&
                  state.settings?.style_reverse_model?.trim()
              )}
              reverseCapabilities={state.setup.reverse_capabilities ?? null}
              isPlayingReference={Boolean(
                playingRefPath && playingRefPath === reverseResult.source_path
              )}
              onPlayReference={onPlayReference}
              onApplyStyle={handleApplyReverseStyle}
              onTranscribeCover={
                onTranscribeCover ? audioPath => void onTranscribeCover(audioPath) : undefined
              }
              onReanalyzeMultimodal={
                onAnalyzeReferenceAudio
                  ? audioPath =>
                      void onAnalyzeReferenceAudio(audioPath, {
                        useMultimodal: true,
                        providerOverride: 'openai-compatible',
                      })
                  : undefined
              }
              onReanalyzeWithCli={
                onAnalyzeReferenceAudio
                  ? (audioPath, cliId) =>
                      void onAnalyzeReferenceAudio(audioPath, {
                        providerOverride: 'cli',
                        cliOverride:
                          cliId === 'agy' || cliId === 'claude' || cliId === 'codex'
                            ? cliId
                            : 'auto',
                      })
                  : undefined
              }
              onOpenReverseSettings={onOpenReverseSettings}
              onDismiss={() => onDismissReverse?.()}
            />
          )}

          {/* Active Reference Tape Pill (top rack bar when StyleReverseCard is collapsed) */}
          {activeReference && !reverseResult && (
            <div className="flex flex-wrap items-center justify-between gap-2">
              <ReferenceTapePill
                reference={activeReference}
                lang={locale}
                t={t}
                isPlaying={Boolean(
                  playingRefPath && playingRefPath === activeReference.sourcePath
                )}
                onPlayReference={onPlayReference}
                onReopenReverse={onReopenReverse}
                onClearReference={onClearReference}
              />
            </div>
          )}

          {/* Zone 1: Free Prompt + Vocal Controls + Core Theory Parameters */}
          <div className="daw-rack-panel rounded-xl border border-border bg-card p-4 text-card-foreground shadow-xs space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label className="text-xs font-semibold tracking-tight text-foreground">
                {t('modular.freePromptLabel')}
              </label>
              <div className="inline-flex items-center rounded-lg border border-border bg-muted p-0.5 text-[11px]">
                <button
                  type="button"
                  data-testid="btn-mode-instrumental"
                  onClick={() =>
                    setComposition(prev => {
                      const wasSfx = prev.creationMode === 'sfx';
                      return {
                        ...prev,
                        creationMode: 'instrumental',
                        instrumental: true,
                        duration: wasSfx ? 75 : prev.duration,
                        format: wasSfx ? 'mp3' : prev.format,
                        takeCount: wasSfx ? 2 : prev.takeCount,
                        takeStrategy: wasSfx ? 'safe-vs-creative' : prev.takeStrategy,
                        lockPlanCaption: wasSfx ? false : prev.lockPlanCaption,
                        stages: wasSfx ? createEmptyComposition().stages : prev.stages,
                      };
                    })
                  }
                  className={cn(
                    'inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-medium transition-colors cursor-pointer',
                    composition.creationMode !== 'sfx' && composition.instrumental
                      ? 'bg-background text-foreground shadow-xs'
                      : 'text-muted-foreground hover:text-foreground'
                  )}
                >
                  <Music className="h-3 w-3" />
                  <span>{t('studio.modeInstrumental')}</span>
                </button>
                <button
                  type="button"
                  data-testid="btn-mode-vocal"
                  onClick={() =>
                    setComposition(prev => {
                      const wasSfx = prev.creationMode === 'sfx';
                      return {
                        ...prev,
                        creationMode: 'vocal',
                        instrumental: false,
                        duration: wasSfx ? 120 : prev.duration,
                        format: wasSfx ? 'mp3' : prev.format,
                        takeCount: wasSfx ? 2 : prev.takeCount,
                        takeStrategy: wasSfx ? 'safe-vs-creative' : prev.takeStrategy,
                        lockPlanCaption: wasSfx ? false : prev.lockPlanCaption,
                        stages: wasSfx ? createEmptyComposition().stages : prev.stages,
                      };
                    })
                  }
                  className={cn(
                    'inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-medium transition-colors cursor-pointer',
                    composition.creationMode !== 'sfx' && !composition.instrumental
                      ? 'bg-background text-foreground shadow-xs'
                      : 'text-muted-foreground hover:text-foreground'
                  )}
                >
                  <Mic className="h-3 w-3" />
                  <span>{t('studio.modeVocal')}</span>
                </button>
                <button
                  type="button"
                  data-testid="btn-mode-sfx"
                  onClick={() =>
                    setComposition(prev => ({
                      ...prev,
                      creationMode: 'sfx',
                      instrumental: true,
                      duration: prev.duration != null && prev.duration <= 10 ? prev.duration : 3.0,
                      bpm: null,
                      keyscale: '',
                      abc: false,
                      lockPlanCaption: true,
                      format: 'wav',
                      takeCount: 4,
                      takeStrategy: 'twin-seeds',
                      sfxPost: prev.sfxPost || { trimSilence: true, fadeEdges: true, normalize: true },
                      stages:
                        prev.stages.length <= 2
                          ? prev.stages
                          : [
                              {
                                id: makeUid('stg'),
                                tag: 'SFX Impact',
                                enabled: true,
                                blocks: [],
                                customCue: 'single crisp one-shot sound effect burst with clean decay',
                                lyrics: '',
                              },
                            ],
                    }))
                  }
                  className={cn(
                    'inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-medium transition-colors cursor-pointer',
                    composition.creationMode === 'sfx'
                      ? 'bg-background text-amber-600 shadow-xs dark:text-amber-400'
                      : 'text-muted-foreground hover:text-foreground'
                  )}
                >
                  <Zap className="h-3 w-3" />
                  <span>{t('studio.modeSfx')}</span>
                </button>
              </div>
            </div>

            {composition.creationMode === 'sfx' && (
              <div
                data-testid="sfx-mode-banner"
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-500/35 bg-amber-500/10 px-3 py-1.5 text-[11px] font-medium text-amber-800 dark:text-amber-300"
              >
                <span className="inline-flex items-center gap-1.5">
                  <Zap className="h-3.5 w-3.5" />
                  {t('studio.sfxModeBadge')}
                </span>
                <span className="font-mono text-[10px] opacity-85">
                  WAV · ×{composition.takeCount} · ~3.5s/take
                </span>
              </div>
            )}

            <textarea
              rows={2}
              data-testid="input-prompt"
              value={composition.freePrompt}
              onChange={e => setComposition(prev => ({ ...prev, freePrompt: e.target.value }))}
              placeholder={t('modular.freePromptPlaceholder')}
              className="w-full resize-y rounded-lg border border-input bg-background p-2.5 text-xs leading-relaxed text-foreground placeholder:text-muted-foreground outline-none focus:ring-2 focus:ring-ring"
            />

            {/* Vocal Language + ZH/EN/JA Lyrics Skeleton Bar (when Vocal Mode) */}
            {!composition.instrumental && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-border bg-muted/60 px-3 py-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-[11px] font-semibold text-foreground">
                    {t('studio.lyricsSkeletons')}:
                  </span>
                  {LYRICS_SKELETONS.map(sk => (
                    <button
                      key={sk.id}
                      type="button"
                      data-testid={`btn-skeleton-${sk.id}`}
                      onClick={() =>
                        setComposition(prev => ({
                          ...prev,
                          language: sk.lang,
                          duration: prev.duration == null ? null : Math.max(prev.duration, 120),
                          stages: parseLyricsIntoStages(sk.text),
                        }))
                      }
                      className="rounded-md border border-input bg-background px-2 py-0.5 text-[10.5px] font-medium text-foreground transition-colors hover:bg-accent cursor-pointer"
                    >
                      {t(sk.labelKey)}
                    </button>
                  ))}
                </div>
                <div className="flex items-center gap-2">
                  <input
                    type="text"
                    value={composition.vocalStyle}
                    onChange={e => setComposition(prev => ({ ...prev, vocalStyle: e.target.value }))}
                    placeholder={t('musician.vocalStyle')}
                    className="h-7 w-40 rounded-md border border-input bg-background px-2 text-[11px] text-foreground placeholder:text-muted-foreground outline-none focus:ring-2 focus:ring-ring"
                  />
                  <select
                    data-testid="select-vocal-language"
                    value={composition.language}
                    onChange={e => setComposition(prev => ({ ...prev, language: e.target.value }))}
                    className="h-7 rounded-md border border-input bg-background px-2 text-[11px] font-medium text-foreground outline-none focus:ring-2 focus:ring-ring"
                  >
                    <option value="">{t('studio.vocalLangAuto')}</option>
                    <option value="zh">中文 (zh)</option>
                    <option value="en">English (en)</option>
                    <option value="ja">日本語 (ja)</option>
                    <option value="ko">한국어 (ko)</option>
                  </select>
                </div>
              </div>
            )}

            {/* Core Theory Controls Row */}
            <div className="grid grid-cols-2 gap-2.5 md:grid-cols-4">
              <div>
                <label className="block text-[10.5px] font-medium text-muted-foreground">
                  {t('studio.bpm')}
                </label>
                <input
                  type="number"
                  min={40}
                  max={220}
                  value={composition.bpm ?? ''}
                  onChange={e =>
                    setComposition(prev => ({ ...prev, bpm: e.target.value ? Number(e.target.value) : null }))
                  }
                  placeholder={t('studio.bpmAuto')}
                  className="mt-1 h-8 w-full rounded-md border border-input bg-background px-2.5 font-mono text-xs text-foreground placeholder:text-muted-foreground outline-none focus:ring-2 focus:ring-ring"
                />
              </div>
              <div>
                <label className="block text-[10.5px] font-medium text-muted-foreground">
                  {t('studio.key')}
                </label>
                <select
                  value={composition.keyscale}
                  onChange={e => setComposition(prev => ({ ...prev, keyscale: e.target.value }))}
                  className="mt-1 h-8 w-full rounded-md border border-input bg-background px-2.5 font-mono text-xs text-foreground outline-none focus:ring-2 focus:ring-ring"
                >
                  {KEY_OPTIONS.map(k => (
                    <option key={k || 'auto'} value={k}>
                      {k || t('studio.keyAuto')}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-[10.5px] font-medium text-muted-foreground">
                  {t('studio.meter')}
                </label>
                <div className="mt-1 flex gap-1">
                  {[4, 3, 6].map(m => (
                    <button
                      key={m}
                      type="button"
                      onClick={() => setComposition(prev => ({ ...prev, timesignature: m }))}
                      className={cn(
                        'h-8 flex-1 rounded-md border font-mono text-[11px] font-semibold transition-colors cursor-pointer',
                        composition.timesignature === m
                          ? 'border-primary bg-primary text-primary-foreground'
                          : 'border-input bg-background text-muted-foreground hover:bg-accent hover:text-foreground'
                      )}
                    >
                      {m === 6 ? '6/8' : `${m}/4`}
                    </button>
                  ))}
                </div>
              </div>
              <div>
                <div className="flex items-center justify-between gap-1 text-[10.5px] font-medium text-muted-foreground whitespace-nowrap">
                  <span className="shrink-0">{t('studio.duration')}</span>
                  <div className="flex shrink-0 items-center gap-1">
                    {composition.creationMode !== 'sfx' && (
                      <button
                        type="button"
                        data-testid="btn-lock-duration"
                        onClick={() => setLockDuration(v => !v)}
                        title={t('studio.lockDurationTip')}
                        className={cn(
                          'inline-flex shrink-0 items-center gap-0.5 rounded px-1.5 py-0.5 text-[9.5px] font-semibold transition-colors whitespace-nowrap cursor-pointer',
                          lockDuration
                            ? 'bg-primary text-primary-foreground'
                            : 'bg-muted text-muted-foreground hover:text-foreground'
                        )}
                      >
                        {lockDuration ? <Lock className="h-2.5 w-2.5" /> : <Unlock className="h-2.5 w-2.5" />}
                        <span>{t('studio.lockDuration')}</span>
                      </button>
                    )}
                    <span
                      data-testid="label-duration-value"
                      className={cn(
                        'font-mono font-semibold tabular-nums',
                        composition.creationMode === 'sfx'
                          ? 'text-amber-600 dark:text-amber-400'
                          : composition.duration == null
                            ? 'text-amber-600 dark:text-amber-400'
                            : 'text-foreground'
                      )}
                    >
                      {composition.duration == null ? t('studio.durationAuto') : `${composition.duration}s`}
                    </span>
                  </div>
                </div>
                {composition.creationMode === 'sfx' ? (
                  <input
                    type="range"
                    data-testid="slider-duration"
                    min={1.0}
                    max={10.0}
                    step={0.5}
                    value={Math.min(10, Math.max(1, composition.duration ?? 3.0))}
                    onChange={e => setComposition(prev => ({ ...prev, duration: parseFloat(e.target.value) }))}
                    className="mt-2 w-full accent-amber-500"
                  />
                ) : (
                  <input
                    type="range"
                    data-testid="slider-duration"
                    min={15}
                    max={300}
                    step={5}
                    value={composition.duration ?? 75}
                    onChange={e => setComposition(prev => ({ ...prev, duration: Number(e.target.value) }))}
                    className={cn(
                      'mt-2 w-full accent-zinc-900 dark:accent-zinc-100',
                      composition.duration == null && 'opacity-50'
                    )}
                  />
                )}
              </div>
            </div>

            {/* Quick Duration Presets + Auto Mode (adapts to Music vs SFX mode) */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-border pt-2.5">
              {composition.creationMode === 'sfx' ? (
                <div className="flex flex-wrap items-center gap-1">
                  {[1.5, 2, 3, 4, 6, 8].map(sec => (
                    <button
                      key={sec}
                      type="button"
                      data-testid={`btn-sfx-dur-${String(sec).replace('.', '_')}`}
                      onClick={() => setComposition(prev => ({ ...prev, duration: sec }))}
                      className={cn(
                        'rounded-md border px-2 py-0.5 font-mono text-[10.5px] font-semibold transition-colors cursor-pointer',
                        composition.duration === sec
                          ? 'border-amber-500 bg-amber-500/15 text-amber-700 dark:text-amber-300'
                          : 'border-input bg-background text-muted-foreground hover:bg-accent hover:text-foreground'
                      )}
                    >
                      {sec}s
                    </button>
                  ))}
                </div>
              ) : (
                <>
                  <div className="flex flex-wrap items-center gap-1">
                    <button
                      type="button"
                      data-testid="btn-dur-auto"
                      onClick={() => setComposition(prev => ({ ...prev, duration: null }))}
                      title={t('studio.durationAutoHint')}
                      className={cn(
                        'rounded-md border px-2 py-0.5 text-[10.5px] font-semibold transition-colors cursor-pointer',
                        composition.duration == null
                          ? 'border-amber-500 bg-amber-500/15 text-amber-700 dark:text-amber-300'
                          : 'border-input bg-background text-muted-foreground hover:bg-accent hover:text-foreground'
                      )}
                    >
                      {t('studio.durationAuto')}
                    </button>
                    {[30, 60, 90, 120, 180, 300].map(sec => (
                      <button
                        key={sec}
                        type="button"
                        data-testid={`btn-dur-${sec}`}
                        onClick={() => setComposition(prev => ({ ...prev, duration: sec }))}
                        className={cn(
                          'rounded-md border px-2 py-0.5 font-mono text-[10.5px] font-semibold transition-colors cursor-pointer',
                          composition.duration === sec
                            ? 'border-primary bg-primary text-primary-foreground'
                            : 'border-input bg-background text-muted-foreground hover:bg-accent hover:text-foreground'
                        )}
                      >
                        {sec >= 60 && sec % 60 === 0 ? `${sec / 60}m` : `${sec}s`}
                      </button>
                    ))}
                  </div>
                  {composition.duration == null && (
                    <span className="text-[10.5px] text-amber-600 dark:text-amber-300">
                      {t('studio.durationAutoHint')}
                    </span>
                  )}
                </>
              )}
            </div>
          </div>

          {/* Zone 2: Global Module Rack (Drop Zone + Intra-lane Block Reorder) */}
          <div
            data-testid="global-drop-zone"
            onDragOver={e => {
              if (hasDraggedAudioFiles(e)) return;
              e.preventDefault();
              setDropHoverTarget('global');
            }}
            onDragLeave={e => {
              if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
                setDropHoverTarget(curr => (curr === 'global' ? null : curr));
              }
            }}
            onDrop={handleDropOnGlobal}
            className={cn(
              'daw-rack-panel rounded-xl border-2 border-dashed p-3.5 transition-all',
              dropHoverTarget === 'global'
                ? 'daw-drop-active'
                : 'border-border bg-card text-card-foreground'
            )}
          >
            <div className="mb-2 flex items-center justify-between gap-2">
              <span className="text-xs font-semibold tracking-tight text-foreground">
                {t('modular.globalRackTitle')}
              </span>
              <Badge variant="secondary" className="font-mono text-[10px]">
                {composition.globalBlocks.filter(b => b.enabled).length} / {composition.globalBlocks.length} ON
              </Badge>
            </div>

            {composition.globalBlocks.length === 0 ? (
              <div className="rounded-lg bg-muted/60 px-3 py-3 text-center text-[11.5px] text-muted-foreground">
                {t('modular.globalDropHint')}
              </div>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {composition.globalBlocks.map(b => renderBlockChip(b, 'global'))}
              </div>
            )}
          </div>

          {/* Zone 3: Stage Timeline Rack (Per-Stage Drag & Drop + Stage Reorder + Intra-stage Block Reorder) */}
          <div className="daw-rack-panel rounded-xl border border-border bg-card p-4 text-card-foreground shadow-xs space-y-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-semibold tracking-tight text-foreground">
                {t('modular.stageRackTitle')}
              </span>
              <Button variant="default" size="xs" data-testid="btn-add-stage" onClick={addStage}>
                <Plus className="h-3 w-3" />
                <span>{t('musician.addSection')}</span>
              </Button>
            </div>

            {/* Duration <-> Structure Real-Time Health Guard */}
            {compiled?.structure_health && compiled.structure_health.status !== 'ok' && (
              <div
                data-testid="structure-health-bar"
                className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-500/40 bg-amber-500/10 px-3 py-2 text-[11px] text-amber-800 dark:text-amber-200"
              >
                <div className="flex items-center gap-1.5 min-w-0 flex-1">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-500" />
                  <span>{compiled.structure_health[locale]}</span>
                </div>
                <div className="flex shrink-0 items-center gap-1.5">
                  {catalog?.blueprints?.find(b => b.id === compiled.structure_health?.suggested_blueprint_id) && (
                    <Button
                      variant="default"
                      size="xs"
                      data-testid="btn-apply-suggested-blueprint"
                      onClick={() => {
                        const bp = catalog.blueprints?.find(
                          b => b.id === compiled.structure_health?.suggested_blueprint_id
                        );
                        if (bp) setComposition(prev => applyBlueprintToComposition(prev, bp));
                      }}
                    >
                      {t('studio.applyBlueprint')}
                    </Button>
                  )}
                  <Button
                    variant="outline"
                    size="xs"
                    data-testid="btn-sync-recommended-duration"
                    onClick={() =>
                      setComposition(prev => ({
                        ...prev,
                        duration: compiled.structure_health?.recommended_duration ?? prev.duration,
                      }))
                    }
                  >
                    {t('studio.syncRecDuration', { sec: compiled.structure_health.recommended_duration })}
                  </Button>
                </div>
              </div>
            )}

            {/* Proportional Visual DAW Timeline Bar */}
            <div
              className="daw-lcd flex gap-1.5 rounded-xl border border-zinc-800 p-2"
              data-testid="musician-timeline-bar"
            >
              {composition.stages.map((stg, idx) => {
                const col = TIMELINE_COLORS[idx % TIMELINE_COLORS.length];
                const isActive = stg.id === activeStageId;
                return (
                  <button
                    key={`tl-${stg.id}`}
                    type="button"
                    onClick={() => setActiveStageId(stg.id)}
                    className={cn(
                      'flex-1 rounded-lg border px-2 py-1.5 text-left min-w-0 transition cursor-pointer',
                      !stg.enabled && 'opacity-40'
                    )}
                    style={{
                      borderColor: isActive ? col : `${col}55`,
                      backgroundColor: isActive ? `${col}2e` : `${col}14`,
                    }}
                  >
                    <div className="truncate font-mono text-[10.5px] font-bold" style={{ color: col }}>
                      {idx + 1}. {stg.tag}
                    </div>
                    <div className="truncate text-[9.5px] text-zinc-300">
                      {stg.blocks.filter(b => b.enabled).length > 0
                        ? `${stg.blocks.filter(b => b.enabled).length} blocks`
                        : stg.customCue || '—'}
                    </div>
                  </button>
                );
              })}
            </div>

            {/* Draggable Per-Stage Drop Cards */}
            <div className="space-y-2.5">
              {composition.stages.map((stg, idx) => {
                const col = TIMELINE_COLORS[idx % TIMELINE_COLORS.length];
                const isActive = stg.id === activeStageId;
                const isHover = dropHoverTarget === stg.id;
                return (
                  <div
                    key={stg.id}
                    data-testid={`stage-drop-zone-${idx}`}
                    draggable
                    onDragStart={e => {
                      const payload = JSON.stringify({ source: 'stage-card', stageId: stg.id });
                      e.dataTransfer.setData('application/x-ace-stage', payload);
                      e.dataTransfer.setData('text/plain', payload);
                      e.dataTransfer.effectAllowed = 'move';
                    }}
                    onDragEnd={() => setDropHoverTarget(null)}
                    onClick={() => setActiveStageId(stg.id)}
                    onDragOver={e => {
                      if (hasDraggedAudioFiles(e)) return;
                      e.preventDefault();
                      setDropHoverTarget(stg.id);
                    }}
                    onDragLeave={e => {
                      if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
                        setDropHoverTarget(curr => (curr === stg.id ? null : curr));
                      }
                    }}
                    onDrop={e => handleDropOnStage(e, stg.id)}
                    className={cn(
                      'rounded-xl border p-3 transition-all',
                      isHover
                        ? 'daw-drop-active border-dashed'
                        : isActive
                          ? 'border-foreground/45 bg-accent/40 ring-1 ring-foreground/15'
                          : 'border-border bg-muted/40 hover:border-foreground/25',
                      !stg.enabled && 'opacity-50'
                    )}
                  >
                    <div className="flex items-center gap-2">
                      <GripVertical
                        className="h-4 w-4 shrink-0 cursor-grab text-muted-foreground hover:text-foreground"
                        aria-hidden="true"
                      />
                      <button
                        type="button"
                        onClick={e => {
                          e.stopPropagation();
                          updateStage(stg.id, { enabled: !stg.enabled });
                        }}
                        className="rounded-full p-0.5 cursor-pointer"
                        style={{ color: stg.enabled ? col : '#71717a' }}
                        title="Toggle Stage"
                      >
                        <Power className="h-3.5 w-3.5" />
                      </button>
                      <input
                        type="text"
                        value={stg.tag}
                        onChange={e => updateStage(stg.id, { tag: e.target.value })}
                        className="h-7 w-28 rounded-md border border-input bg-background px-2 font-mono text-xs font-semibold text-foreground outline-none focus:ring-2 focus:ring-ring"
                      />
                      {isActive && (
                        <Badge variant="default" className="text-[10px]">
                          {t('modular.activeStageBadge')}
                        </Badge>
                      )}
                      <input
                        type="text"
                        value={stg.customCue}
                        onChange={e => updateStage(stg.id, { customCue: e.target.value })}
                        placeholder="Arrangement cue..."
                        className="h-7 flex-1 rounded-md border border-input bg-background px-2 text-xs text-foreground placeholder:text-muted-foreground outline-none focus:ring-2 focus:ring-ring"
                      />
                      <Button
                        variant="ghost"
                        size="icon"
                        className="h-7 w-7 text-muted-foreground hover:bg-destructive/10 hover:text-destructive"
                        onClick={e => {
                          e.stopPropagation();
                          removeStage(stg.id);
                        }}
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </Button>
                    </div>

                    {/* Local Stage Dropped Blocks */}
                    <div className="mt-2 flex flex-wrap items-center gap-1.5 rounded-lg border border-dashed border-border bg-background/70 px-2.5 py-1.5">
                      {stg.blocks.length === 0 ? (
                        <span className="text-[10.5px] text-muted-foreground">
                          {t('modular.stageDropHint')}
                        </span>
                      ) : (
                        stg.blocks.map(b => renderBlockChip(b, 'stage', stg.id))
                      )}
                    </div>

                    {!composition.instrumental && (
                      <textarea
                        rows={2}
                        data-testid={
                          idx === 1 || (idx === 0 && composition.stages.length === 1)
                            ? 'input-lyrics'
                            : `input-lyrics-${idx}`
                        }
                        value={stg.lyrics}
                        onChange={e => updateStage(stg.id, { lyrics: e.target.value })}
                        placeholder={t('studio.lyricsPlaceholder')}
                        className="mt-2 w-full rounded-lg border border-input bg-background p-2 font-mono text-xs text-foreground placeholder:text-muted-foreground outline-none focus:ring-2 focus:ring-ring"
                      />
                    )}
                  </div>
                );
              })}
            </div>
          </div>

          {/* Zone 4: Default-Collapsed Advanced Engine Parameters (Progressive Disclosure) */}
          <CollapsibleSection
            open={advancedOpen}
            onOpenChange={setAdvancedOpen}
            testId="advanced-engine-collapsible"
            title={
              <span className="inline-flex items-center gap-1.5">
                <SlidersHorizontal className="h-3.5 w-3.5 text-muted-foreground" />
                <span>{t('advanced.title')}</span>
              </span>
            }
            subtitle={advancedSubtitle}
            badge={
              <div className="flex items-center gap-1.5">
                <Badge variant="secondary">{t('advanced.hiddenByDefault')}</Badge>
                <Badge variant="outline" className="hidden font-mono text-[10px] sm:inline-flex">
                  {composition.sampler} · {composition.steps}st · CFG {composition.cfgScale.toFixed(1)}
                </Badge>
              </div>
            }
            headerRight={
              advancedOpen ? (
                <Button
                  variant="ghost"
                  size="xs"
                  data-testid="btn-reset-advanced"
                  onClick={resetAdvancedEngineDefaults}
                >
                  <RotateCcw className="h-3 w-3" />
                  <span>{t('advanced.resetDefaults')}</span>
                </Button>
              ) : null
            }
          >
            <div className="space-y-4 text-xs">
              {/* Row 1: Seed, Export Format, Sampler, Steps */}
              <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
                <div>
                  <div className="flex items-center justify-between">
                    <label className="inline-flex items-center gap-1 text-[11px] font-medium text-muted-foreground">
                      <PixelSeedLock locked={Boolean(composition.seed.trim())} size={11} />
                      <span>{t('studio.seed')}</span>
                    </label>
                    {composition.seed && (
                      <button
                        type="button"
                        onClick={() => setComposition(prev => ({ ...prev, seed: '' }))}
                        className="inline-flex items-center gap-1 text-[10px] font-medium text-[#15803d] dark:text-[#4ADE80] hover:underline cursor-pointer"
                      >
                        <span>{locale === 'zh-CN' ? '解锁' : 'Unlock'}</span>
                      </button>
                    )}
                  </div>
                  <input
                    type="number"
                    data-testid="input-advanced-seed"
                    value={composition.seed}
                    onChange={e => setComposition(prev => ({ ...prev, seed: e.target.value }))}
                    placeholder={t('studio.seedAuto')}
                    className="mt-1 h-8 w-full rounded-md border border-input bg-background px-2.5 font-mono text-xs text-foreground placeholder:text-muted-foreground outline-none focus:ring-2 focus:ring-ring"
                  />
                </div>

                <div>
                  <label className="block text-[11px] font-medium text-muted-foreground">
                    {t('studio.format')}
                  </label>
                  <select
                    data-testid="select-advanced-format"
                    value={composition.format}
                    onChange={e =>
                      setComposition(prev => ({
                        ...prev,
                        format: e.target.value as 'mp3' | 'flac' | 'wav',
                      }))
                    }
                    className="mt-1 h-8 w-full rounded-md border border-input bg-background px-2.5 font-mono text-xs text-foreground outline-none focus:ring-2 focus:ring-ring"
                  >
                    <option value="mp3">MP3</option>
                    <option value="flac">FLAC</option>
                    <option value="wav">WAV</option>
                  </select>
                </div>

                <div>
                  <label className="block text-[11px] font-medium text-muted-foreground">
                    {t('musician.sampler')}
                  </label>
                  <select
                    data-testid="select-advanced-sampler"
                    value={composition.sampler}
                    onChange={e => setComposition(prev => ({ ...prev, sampler: e.target.value }))}
                    className="mt-1 h-8 w-full rounded-md border border-input bg-background px-2 font-mono text-xs text-foreground outline-none focus:ring-2 focus:ring-ring"
                  >
                    {SAMPLER_OPTIONS.map(opt => (
                      <option key={opt.value} value={opt.value}>
                        {locale === 'zh-CN' ? opt.labelZh : opt.labelEn}
                      </option>
                    ))}
                  </select>
                </div>

                <div>
                  <div className="flex items-center justify-between">
                    <label className="text-[11px] font-medium text-muted-foreground">
                      {locale === 'zh-CN' ? '推理步数 (Steps)' : 'Steps'}
                    </label>
                    <span className="font-mono text-[11px] font-semibold text-foreground">
                      {composition.steps}
                    </span>
                  </div>
                  <div className="mt-1 flex items-center gap-1">
                    <input
                      type="number"
                      data-testid="input-advanced-steps"
                      min={8}
                      max={64}
                      value={composition.steps}
                      onChange={e =>
                        setComposition(prev => ({
                          ...prev,
                          steps: Math.max(8, Math.min(64, Number(e.target.value) || 16)),
                        }))
                      }
                      className="h-8 w-16 rounded-md border border-input bg-background px-2 font-mono text-xs text-foreground outline-none focus:ring-2 focus:ring-ring"
                    />
                    {[16, 24, 32].map(st => (
                      <button
                        key={st}
                        type="button"
                        onClick={() => setComposition(prev => ({ ...prev, steps: st }))}
                        className={cn(
                          'h-8 flex-1 rounded-md border font-mono text-[10.5px] font-semibold transition-colors cursor-pointer',
                          composition.steps === st
                            ? 'border-primary bg-primary text-primary-foreground'
                            : 'border-input bg-background text-muted-foreground hover:bg-accent hover:text-foreground'
                        )}
                      >
                        {st}
                      </button>
                    ))}
                  </div>
                </div>
              </div>

              {/* Row 2: Music Temperature, Loop Penalty, CFG Scale */}
              <div className="grid grid-cols-1 gap-3 md:grid-cols-3">
                <div className="rounded-lg border border-border bg-muted/40 p-3 space-y-2">
                  <div className="flex items-center justify-between text-[11px] font-semibold">
                    <span>{t('musician.creativityLabel')}</span>
                    <span className="font-mono text-foreground">{composition.musicTemperature.toFixed(2)}</span>
                  </div>
                  <input
                    type="range"
                    min={0.5}
                    max={1.45}
                    step={0.05}
                    value={composition.musicTemperature}
                    onChange={e =>
                      setComposition(prev => ({ ...prev, musicTemperature: parseFloat(e.target.value) }))
                    }
                    className="w-full accent-zinc-900 dark:accent-zinc-100"
                  />
                  <div className="flex gap-1">
                    {[
                      { v: 0.78, label: t('musician.creativityConservative') },
                      { v: 1.0, label: t('musician.creativityBalanced') },
                      { v: 1.18, label: t('musician.creativityExperimental') },
                    ].map(p => (
                      <button
                        key={p.v}
                        type="button"
                        onClick={() => setComposition(prev => ({ ...prev, musicTemperature: p.v }))}
                        className={cn(
                          'flex-1 rounded-md py-1 text-[10px] font-medium transition-colors cursor-pointer',
                          Math.abs(composition.musicTemperature - p.v) < 0.03
                            ? 'bg-primary text-primary-foreground'
                            : 'bg-background text-muted-foreground hover:text-foreground'
                        )}
                      >
                        {p.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="rounded-lg border border-border bg-muted/40 p-3 space-y-2">
                  <div className="flex items-center justify-between text-[11px] font-semibold">
                    <span>{t('musician.penaltyLabel')}</span>
                    <span className="font-mono text-foreground">{composition.loopPenalty.toFixed(2)}</span>
                  </div>
                  <input
                    type="range"
                    min={1.0}
                    max={1.55}
                    step={0.05}
                    value={composition.loopPenalty}
                    onChange={e =>
                      setComposition(prev => ({ ...prev, loopPenalty: parseFloat(e.target.value) }))
                    }
                    className="w-full accent-zinc-900 dark:accent-zinc-100"
                  />
                  <div className="flex gap-1">
                    {[
                      { v: 1.05, label: t('musician.penaltyLoop') },
                      { v: 1.2, label: t('musician.penaltyBalanced') },
                      { v: 1.38, label: t('musician.penaltyVariety') },
                    ].map(p => (
                      <button
                        key={p.v}
                        type="button"
                        onClick={() => setComposition(prev => ({ ...prev, loopPenalty: p.v }))}
                        className={cn(
                          'flex-1 rounded-md py-1 text-[10px] font-medium transition-colors cursor-pointer',
                          Math.abs(composition.loopPenalty - p.v) < 0.03
                            ? 'bg-primary text-primary-foreground'
                            : 'bg-background text-muted-foreground hover:text-foreground'
                        )}
                      >
                        {p.label}
                      </button>
                    ))}
                  </div>
                </div>

                <div className="rounded-lg border border-border bg-muted/40 p-3 space-y-2">
                  <div className="flex items-center justify-between text-[11px] font-semibold">
                    <span>{t('musician.cfgLabel')}</span>
                    <span className="font-mono text-foreground">{composition.cfgScale.toFixed(1)}</span>
                  </div>
                  <input
                    type="range"
                    min={1.0}
                    max={6.0}
                    step={0.5}
                    value={composition.cfgScale}
                    onChange={e =>
                      setComposition(prev => ({ ...prev, cfgScale: parseFloat(e.target.value) }))
                    }
                    className="w-full accent-zinc-900 dark:accent-zinc-100"
                  />
                  <p className="text-[10px] leading-snug text-muted-foreground">
                    {locale === 'zh-CN'
                      ? 'V1-Flash 蒸馏模型推荐 1.0；>1.0 仅适用于非 Flash 底座'
                      : 'V1-Flash distilled DiT uses 1.0; values >1.0 are for non-Flash models'}
                  </p>
                </div>
              </div>

              {/* Row 3: Lock Plan Caption & ABC Score Toggle */}
              <div className="flex flex-wrap items-center gap-4 rounded-lg border border-border bg-muted/30 px-3 py-2.5">
                <label className="flex cursor-pointer items-center gap-2 text-[11.5px] font-medium text-foreground">
                  <input
                    type="checkbox"
                    data-testid="chk-lock-plan-caption"
                    checked={composition.lockPlanCaption}
                    onChange={e =>
                      setComposition(prev => ({ ...prev, lockPlanCaption: e.target.checked }))
                    }
                    className="rounded accent-zinc-900 dark:accent-zinc-100"
                  />
                  <span>{t('musician.lockPlan')}</span>
                </label>

                <label className="flex cursor-pointer items-center gap-2 text-[11.5px] font-medium text-foreground">
                  <input
                    type="checkbox"
                    data-testid="advanced-toggle-abc"
                    checked={composition.abc}
                    onChange={e => setComposition(prev => ({ ...prev, abc: e.target.checked }))}
                    className="rounded accent-zinc-900 dark:accent-zinc-100"
                  />
                  <span>{t('studio.abc')}</span>
                </label>
              </div>

              {/* Row 4: SFX Post-Processing (when SFX mode active) */}
              {composition.creationMode === 'sfx' && (
                <div className="rounded-lg border border-amber-500/35 bg-amber-500/10 p-3 space-y-2">
                  <div className="text-[11px] font-semibold text-amber-800 dark:text-amber-300">
                    {t('studio.sfxPostTitle')}
                  </div>
                  <div className="flex flex-wrap gap-4">
                    <label className="flex cursor-pointer items-center gap-2 text-[11px]">
                      <input
                        type="checkbox"
                        checked={composition.sfxPost?.trimSilence ?? true}
                        onChange={e =>
                          setComposition(prev => ({
                            ...prev,
                            sfxPost: {
                              trimSilence: e.target.checked,
                              fadeEdges: prev.sfxPost?.fadeEdges ?? true,
                              normalize: prev.sfxPost?.normalize ?? true,
                            },
                          }))
                        }
                        className="rounded accent-amber-500"
                      />
                      <span>{t('studio.sfxTrimSilence')}</span>
                    </label>
                    <label className="flex cursor-pointer items-center gap-2 text-[11px]">
                      <input
                        type="checkbox"
                        checked={composition.sfxPost?.fadeEdges ?? true}
                        onChange={e =>
                          setComposition(prev => ({
                            ...prev,
                            sfxPost: {
                              trimSilence: prev.sfxPost?.trimSilence ?? true,
                              fadeEdges: e.target.checked,
                              normalize: prev.sfxPost?.normalize ?? true,
                            },
                          }))
                        }
                        className="rounded accent-amber-500"
                      />
                      <span>{t('studio.sfxFadeEdges')}</span>
                    </label>
                    <label className="flex cursor-pointer items-center gap-2 text-[11px]">
                      <input
                        type="checkbox"
                        checked={composition.sfxPost?.normalize ?? true}
                        onChange={e =>
                          setComposition(prev => ({
                            ...prev,
                            sfxPost: {
                              trimSilence: prev.sfxPost?.trimSilence ?? true,
                              fadeEdges: prev.sfxPost?.fadeEdges ?? true,
                              normalize: e.target.checked,
                            },
                          }))
                        }
                        className="rounded accent-amber-500"
                      />
                      <span>{t('studio.sfxNormalize')}</span>
                    </label>
                  </div>
                </div>
              )}

              {/* Row 5: ABC Score Cover + Transpose + Octave */}
              <div className="rounded-lg border border-border bg-muted/40 p-3 space-y-2.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="inline-flex items-center gap-1.5 text-[11.5px] font-semibold text-foreground">
                    <FileMusic className="h-3.5 w-3.5 text-muted-foreground" />
                    <span>{t('musician.abcCoverTitle')}</span>
                  </span>
                  <span className="text-[10px] text-muted-foreground">
                    {locale === 'zh-CN' ? '支持拖入 .abc 文件到画布' : 'Drop .abc file onto canvas'}
                  </span>
                </div>
                <textarea
                  ref={abcScoreRef}
                  rows={3}
                  data-testid="input-abc-score"
                  value={composition.score}
                  onChange={e => setComposition(prev => ({ ...prev, score: e.target.value }))}
                  placeholder={t('musician.abcCoverPlaceholder')}
                  className="w-full rounded-lg border border-input bg-background p-2 font-mono text-[11px] text-foreground placeholder:text-muted-foreground outline-none focus:ring-2 focus:ring-ring"
                />
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  <div>
                    <div className="flex items-center justify-between text-[10.5px] font-medium text-muted-foreground">
                      <span>{t('musician.transposeLabel')}</span>
                      <span className="font-mono font-semibold text-foreground">
                        {composition.scoreSemitones > 0
                          ? `+${composition.scoreSemitones}`
                          : composition.scoreSemitones}
                      </span>
                    </div>
                    <input
                      type="range"
                      min={-12}
                      max={12}
                      value={composition.scoreSemitones}
                      onChange={e =>
                        setComposition(prev => ({ ...prev, scoreSemitones: Number(e.target.value) }))
                      }
                      className="mt-1 w-full accent-zinc-900 dark:accent-zinc-100"
                    />
                  </div>
                  <div>
                    <div className="flex items-center justify-between text-[10.5px] font-medium text-muted-foreground">
                      <span>{t('musician.octaveLabel')}</span>
                      <span className="font-mono font-semibold text-foreground">
                        {composition.scoreOctaves > 0
                          ? `+${composition.scoreOctaves}`
                          : composition.scoreOctaves}
                      </span>
                    </div>
                    <input
                      type="range"
                      min={-2}
                      max={2}
                      value={composition.scoreOctaves}
                      onChange={e =>
                        setComposition(prev => ({ ...prev, scoreOctaves: Number(e.target.value) }))
                      }
                      className="mt-1 w-full accent-zinc-900 dark:accent-zinc-100"
                    />
                  </div>
                </div>
              </div>
            </div>
          </CollapsibleSection>
        </section>

        {/* RIGHT: Live Bilingual Compiler + Suno Dual-Take My Tracks + Generate CTA */}
        <aside className="flex w-[400px] shrink-0 flex-col border-l border-border bg-card/95">
          {/* Right Panel Switcher */}
          <div className="shrink-0 border-b border-border p-3">
            <div className="grid grid-cols-2 gap-1 rounded-lg border border-border bg-muted p-1">
              <button
                type="button"
                data-testid="right-tab-compiler"
                onClick={() => setRightTab('compiler')}
                className={cn(
                  'rounded-md py-1.5 text-xs font-semibold transition-colors cursor-pointer',
                  rightTab === 'compiler'
                    ? 'bg-background text-foreground shadow-xs'
                    : 'text-muted-foreground hover:text-foreground'
                )}
              >
                {t('modular.rightCompiler')}
              </button>
              <button
                type="button"
                data-testid="right-tab-tracks"
                onClick={() => setRightTab('tracks')}
                className={cn(
                  'inline-flex items-center justify-center gap-1.5 rounded-md py-1.5 text-xs font-semibold transition-colors cursor-pointer',
                  rightTab === 'tracks'
                    ? 'bg-background text-foreground shadow-xs'
                    : 'text-muted-foreground hover:text-foreground'
                )}
              >
                <span>{t('modular.rightTracks')}</span>
                <span className="rounded-full bg-secondary px-1.5 py-0.5 font-mono text-[10px] text-secondary-foreground">
                  {state.tracks.length}
                </span>
              </button>
            </div>
          </div>

          {/* Right Panel Body */}
          <div className="min-h-0 flex-1 overflow-y-auto p-3.5 space-y-3">
            {/* Active Generation Banner (Plan A Cartridge + Dual Reels + VU Bars) */}
            {activeGenJob && (
              <div
                data-testid="active-generation-card"
                className="rounded-xl border border-[#4ADE80]/45 bg-muted/60 p-3"
              >
                <div className="flex items-center gap-3">
                  <TapeDeckLoading
                    scale={1.5}
                    mode="generating"
                    label={activeGenJob.label}
                  />
                  <div className="min-w-0 flex-1">
                    <div className="flex items-center justify-between gap-2 text-xs">
                      <span className="truncate font-semibold text-foreground">
                        {activeGenJob.label}
                      </span>
                      <span className="shrink-0 font-mono text-[10.5px] text-muted-foreground">
                        {activeGenJob.message || `${pct}%`}
                      </span>
                    </div>
                    <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-secondary">
                      <div
                        className="h-full rounded-full bg-[#4ADE80] transition-all"
                        style={{ width: `${Math.max(8, pct)}%` }}
                      />
                    </div>
                  </div>
                </div>
              </div>
            )}

            {/* TAB A: Live Bilingual Compiler + Conflict Guard */}
            {rightTab === 'compiler' && (
              <div className="space-y-3">
                <div
                  className={cn(
                    'flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-[11px] font-medium',
                    warnings.length === 0
                      ? 'border-emerald-500/30 bg-emerald-500/10 text-emerald-700 dark:text-emerald-300'
                      : 'border-amber-500/40 bg-amber-500/10 text-amber-800 dark:text-amber-200'
                  )}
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
                  <ul className="space-y-1 text-[10.5px] text-amber-700 dark:text-amber-300">
                    {warnings.map((w, i) => (
                      <li key={i}>• {locale === 'zh-CN' ? w['zh-CN'] : w.en}</li>
                    ))}
                  </ul>
                )}

                <div className="flex items-center justify-between">
                  <span className="text-xs font-semibold text-foreground">{t('musician.livePreview')}</span>
                  <div className="inline-flex rounded-md border border-border bg-muted p-0.5 text-[11px]">
                    <button
                      type="button"
                      data-testid="musician-lang-en"
                      onClick={() => setPromptLang('en')}
                      className={cn(
                        'rounded px-2 py-0.5 font-medium transition-colors cursor-pointer',
                        promptLang === 'en'
                          ? 'bg-primary text-primary-foreground'
                          : 'text-muted-foreground hover:text-foreground'
                      )}
                    >
                      EN
                    </button>
                    <button
                      type="button"
                      data-testid="musician-lang-zh"
                      onClick={() => setPromptLang('zh-CN')}
                      className={cn(
                        'rounded px-2 py-0.5 font-medium transition-colors cursor-pointer',
                        promptLang === 'zh-CN'
                          ? 'bg-primary text-primary-foreground'
                          : 'text-muted-foreground hover:text-foreground'
                      )}
                    >
                      中文
                    </button>
                  </div>
                </div>

                <div
                  data-testid="musician-compiled-prompt"
                  className="daw-lcd min-h-[96px] rounded-xl border border-zinc-800 p-3 text-xs leading-relaxed text-zinc-200"
                >
                  {activePrompt || t('studio.promptPlaceholder')}
                </div>

                <div className="flex items-center justify-between">
                  <span className="font-mono text-[11px] font-medium text-muted-foreground">
                    <Music2 className="mr-1 inline h-3 w-3" />
                    [SECTION CUES / LYRICS]
                  </span>
                  <button
                    type="button"
                    onClick={() => {
                      navigator.clipboard?.writeText(activePrompt).catch(() => {});
                      onNotice(t('library.copiedPrompt'));
                    }}
                    className="inline-flex items-center gap-1 text-[11px] font-medium text-foreground underline-offset-4 hover:underline cursor-pointer"
                  >
                    <Copy className="h-3 w-3" />
                    <span>{t('musician.copyCompiled')}</span>
                  </button>
                </div>

                <pre
                  data-testid="musician-compiled-lyrics"
                  className="max-h-56 overflow-y-auto whitespace-pre-wrap rounded-xl border border-border bg-muted/50 p-3 font-mono text-[11px] text-muted-foreground"
                >
                  {activeLyrics || '[Instrumental]'}
                </pre>
              </div>
            )}

            {/* TAB B: Suno-Style Dual-Take My Tracks */}
            {rightTab === 'tracks' && (
              <div className="space-y-3">
                <div className="flex items-center gap-2">
                  <div className="relative flex-1">
                    <Search className="pointer-events-none absolute top-2 left-2.5 h-3.5 w-3.5 text-muted-foreground" />
                    <input
                      type="text"
                      value={trackSearch}
                      onChange={e => setTrackSearch(e.target.value)}
                      placeholder={t('studio.searchPlaceholder')}
                      className="h-8 w-full rounded-md border border-input bg-background py-1 pr-2 pl-8 text-xs text-foreground placeholder:text-muted-foreground outline-none focus:ring-2 focus:ring-ring"
                    />
                  </div>
                  <Button
                    variant={onlyFav ? 'secondary' : 'outline'}
                    size="icon"
                    onClick={() => setOnlyFav(f => !f)}
                    className={cn(onlyFav && 'border-rose-500/40 bg-rose-500/10 text-rose-500')}
                  >
                    <Heart className={cn('h-3.5 w-3.5', onlyFav && 'fill-current')} />
                  </Button>
                </div>

                {filteredTracks.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-border bg-muted/30 p-8 text-center">
                    <Music className="mx-auto mb-2 h-6 w-6 text-muted-foreground" />
                    <div className="text-xs font-semibold text-foreground">{t('studio.emptyTracksTitle')}</div>
                    <p className="mt-1 text-[11px] text-muted-foreground">{t('studio.emptyTracksDesc')}</p>
                  </div>
                ) : (
                  <div className="space-y-2.5">
                    {trackGroups.map(group => {
                      const isPair = group.items.length > 1;
                      const firstTrack = group.items[0].track;
                      return (
                        <div
                          key={group.key}
                          className={cn(
                            isPair && 'rounded-xl border border-border bg-muted/40 p-2'
                          )}
                        >
                          {isPair && (
                            <div className="mb-1.5 flex items-center justify-between gap-2 px-1">
                              <span className="truncate font-mono text-[10px] font-semibold text-muted-foreground">
                                {t('studio.batchCompare')} · ×{group.items.length}
                              </span>
                              <Button
                                variant="outline"
                                size="xs"
                                data-testid="btn-batch-swap-ab"
                                onClick={() => {
                                  const playingA = currentPlayable?.id === `track:${firstTrack.id}`;
                                  const targetIdx = playingA ? group.items[1].index : group.items[0].index;
                                  onPlayItem(queueItems[targetIdx], queueItems, playingA ? -1 : 0);
                                }}
                                className="h-6 px-2 text-[10px]"
                              >
                                <ArrowLeftRight className="h-3 w-3" />
                                <span>{t('studio.swapTakeAB')}</span>
                              </Button>
                            </div>
                          )}

                          <div className="space-y-1.5">
                            {group.items.map(({ track: tr, index: i }) => {
                              const playId = `track:${tr.id}`;
                              const isThisPlaying = currentPlayable?.id === playId && playing;
                              return (
                                <div
                                  key={tr.id}
                                  data-testid={`track-card-${i}`}
                                  className={cn(
                                    'rounded-xl border bg-card p-2.5 text-card-foreground transition-colors',
                                    currentPlayable?.id === playId
                                      ? 'border-[#4ADE80]/60 ring-1 ring-[#4ADE80]/25'
                                      : 'border-border hover:border-foreground/25'
                                  )}
                                >
                                  <div className="flex items-start gap-2.5">
                                    <button
                                      type="button"
                                      data-testid={`btn-play-track-${i}`}
                                      onClick={() => onPlayItem(queueItems[i], queueItems)}
                                      className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-primary text-primary-foreground hover:bg-primary/90 transition-colors cursor-pointer"
                                    >
                                      {isThisPlaying ? (
                                        <Pause className="h-3.5 w-3.5" />
                                      ) : (
                                        <Play className="ml-0.5 h-3.5 w-3.5" />
                                      )}
                                    </button>
                                    <div className="min-w-0 flex-1">
                                      <div className="flex items-center gap-1.5 min-w-0">
                                        {tr.take_label && (
                                          <Badge variant="secondary" className="shrink-0 font-mono text-[9.5px]">
                                            {tr.take_label}
                                          </Badge>
                                        )}
                                        {typeof tr.retake_at_seconds === 'number' && (
                                          <Badge
                                            variant="warning"
                                            data-testid={`badge-retake-${tr.id}`}
                                            className="shrink-0 font-mono text-[9.5px] tabular-nums"
                                          >
                                            {t('retake.badge', { time: formatMmSs(tr.retake_at_seconds) })}
                                          </Badge>
                                        )}
                                        <div className="truncate text-xs font-semibold text-foreground">
                                          {tr.title}
                                        </div>
                                      </div>
                                      <div className="mt-1 flex flex-wrap gap-1 font-mono text-[9.5px] text-muted-foreground tabular-nums">
                                        <span>{tr.duration_seconds ?? tr.duration}s</span>
                                        {tr.bpm && <span>· {tr.bpm} BPM</span>}
                                        {tr.seed != null && <span>· seed {tr.seed}</span>}
                                      </div>
                                      <div className="mt-1.5 flex flex-wrap items-center gap-1">
                                        <button
                                          type="button"
                                          data-testid={`btn-fav-track-${i}`}
                                          onClick={() => onFavorite(tr.id)}
                                          className={cn(
                                            'rounded p-1 transition-colors cursor-pointer',
                                            tr.favorite
                                              ? 'text-rose-500 hover:bg-rose-500/10'
                                              : 'text-muted-foreground hover:bg-accent hover:text-foreground'
                                          )}
                                        >
                                          <Heart className={cn('h-3 w-3', tr.favorite && 'fill-current')} />
                                        </button>
                                        {tr.seed != null && (
                                          <button
                                            type="button"
                                            data-testid={`btn-pro-lock-seed-${tr.id}`}
                                            onClick={() => onRemixTrack(tr, true)}
                                            className={cn(
                                              'inline-flex items-center gap-1 rounded border px-1.5 py-0.5 text-[10px] font-medium transition-colors cursor-pointer',
                                              composition.seed.trim() === String(tr.seed)
                                                ? 'border-[#4ADE80]/60 bg-[#4ADE80]/15 text-[#15803d] dark:text-[#4ADE80]'
                                                : 'border-transparent text-foreground hover:border-[#4ADE80]/40 hover:bg-accent'
                                            )}
                                          >
                                            <PixelSeedLock
                                              locked={composition.seed.trim() === String(tr.seed)}
                                              size={11}
                                            />
                                            <span>{t('studio.lockSeed')}</span>
                                          </button>
                                        )}
                                        {tr.session_id && onRetakeTrack && (
                                          <button
                                            type="button"
                                            data-testid={`btn-retake-track-${tr.id}`}
                                            onClick={() => onRetakeTrack(tr)}
                                            title={t('retake.dialogTitle')}
                                            className="inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 text-[10px] font-medium text-foreground hover:bg-accent cursor-pointer"
                                          >
                                            <Scissors className="h-2.5 w-2.5" />
                                            <span>{t('retake.button')}</span>
                                          </button>
                                        )}
                                        {onAnalyzeReferenceAudio &&
                                          tr.audio_path &&
                                          tr.creation_mode !== 'sfx' &&
                                          tr.genre_key !== 'sfx' &&
                                          !(tr.genre_key || '').startsWith('sfx-') && (
                                            <button
                                              type="button"
                                              data-testid="btn-track-style-ref"
                                              onClick={() => void onAnalyzeReferenceAudio(tr.audio_path)}
                                              title={t('reverse.useAsStyleRef')}
                                              className="inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 text-[10px] font-medium text-foreground hover:bg-accent cursor-pointer"
                                            >
                                              <AudioLines className="h-2.5 w-2.5" />
                                              <span>{t('reverse.useAsStyleRef')}</span>
                                            </button>
                                          )}
                                        <button
                                          type="button"
                                          onClick={() => onRemixTrack(tr, false)}
                                          className="rounded p-1 text-muted-foreground hover:bg-accent hover:text-foreground cursor-pointer"
                                          title={t('studio.remix')}
                                        >
                                          <RotateCcw className="h-3 w-3" />
                                        </button>
                                        {tr.score_abc && (
                                          <button
                                            type="button"
                                            onClick={() => setAbcTrack(tr)}
                                            className="rounded p-1 text-muted-foreground hover:bg-accent hover:text-foreground cursor-pointer"
                                            title={t('studio.abcModalTitle')}
                                          >
                                            <FileMusic className="h-3 w-3" />
                                          </button>
                                        )}
                                        <button
                                          type="button"
                                          data-testid={`btn-export-track-${i}`}
                                          onClick={() => onExportTrack(tr)}
                                          className="rounded p-1 text-muted-foreground hover:bg-accent hover:text-foreground cursor-pointer"
                                          title={t('studio.export')}
                                        >
                                          <Download className="h-3 w-3" />
                                        </button>
                                        <button
                                          type="button"
                                          onClick={() => window.aceStudio.reveal(tr.audio_path)}
                                          className="rounded p-1 text-muted-foreground hover:bg-accent hover:text-foreground cursor-pointer"
                                          title={t('studio.reveal')}
                                        >
                                          <FolderOpen className="h-3 w-3" />
                                        </button>
                                        <button
                                          type="button"
                                          data-testid={`btn-delete-track-${i}`}
                                          onClick={() => onDeleteTrack(tr.id)}
                                          className="ml-auto rounded p-1 text-muted-foreground hover:bg-destructive/10 hover:text-destructive cursor-pointer"
                                          title={t('studio.delete')}
                                        >
                                          <Trash2 className="h-3 w-3" />
                                        </button>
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
            )}
          </div>

          {/* Pinned Generate Footer (always visible outside Advanced collapsible) */}
          <div className="shrink-0 space-y-2.5 border-t border-border bg-card p-3.5">
            <div className="flex items-center justify-between gap-2 text-[11px]">
              <label className="flex cursor-pointer items-center gap-1.5 text-[11px] text-muted-foreground hover:text-foreground">
                <input
                  type="checkbox"
                  data-testid="toggle-abc"
                  checked={composition.abc}
                  onChange={e => setComposition(prev => ({ ...prev, abc: e.target.checked }))}
                  className="rounded accent-zinc-900 dark:accent-zinc-100"
                />
                <span>{t('studio.abc')}</span>
              </label>
              <button
                type="button"
                onClick={() => setAdvancedOpen(v => !v)}
                className="inline-flex items-center gap-1 text-[10.5px] font-medium text-muted-foreground hover:text-foreground cursor-pointer"
              >
                <SlidersHorizontal className="h-3 w-3" />
                <span>{advancedOpen ? t('advanced.hideAdvanced') : t('advanced.showAdvanced')}</span>
              </button>
            </div>

            <div className="flex items-center justify-between gap-2 text-[11px]">
              <div className="inline-flex rounded-lg border border-border bg-muted p-0.5">
                {([1, 2, 4] as const).map(cnt => (
                  <button
                    key={cnt}
                    type="button"
                    data-testid={`studio-takes-${cnt}`}
                    onClick={() => setComposition(prev => ({ ...prev, takeCount: cnt }))}
                    className={cn(
                      'rounded-md px-2 py-0.5 font-mono text-[10.5px] font-semibold transition-colors cursor-pointer',
                      composition.takeCount === cnt
                        ? 'bg-primary text-primary-foreground'
                        : 'text-muted-foreground hover:text-foreground'
                    )}
                  >
                    ×{cnt}
                  </button>
                ))}
              </div>
              {composition.takeCount > 1 && (
                <div className="inline-flex flex-1 rounded-lg border border-border bg-muted p-0.5">
                  <button
                    type="button"
                    onClick={() => setComposition(prev => ({ ...prev, takeStrategy: 'twin-seeds' }))}
                    className={cn(
                      'flex-1 rounded-md px-1.5 py-0.5 text-[10px] font-semibold transition-colors cursor-pointer',
                      composition.takeStrategy === 'twin-seeds'
                        ? 'bg-background text-foreground shadow-xs'
                        : 'text-muted-foreground hover:text-foreground'
                    )}
                  >
                    {t('studio.takeStrategyTwin')}
                  </button>
                  <button
                    type="button"
                    onClick={() => setComposition(prev => ({ ...prev, takeStrategy: 'safe-vs-creative' }))}
                    className={cn(
                      'flex-1 rounded-md px-1.5 py-0.5 text-[10px] font-semibold transition-colors cursor-pointer',
                      composition.takeStrategy === 'safe-vs-creative'
                        ? 'bg-background text-foreground shadow-xs'
                        : 'text-muted-foreground hover:text-foreground'
                    )}
                  >
                    {t('studio.takeStrategySafeCreative')}
                  </button>
                </div>
              )}
            </div>

            <Button
              variant="default"
              size="lg"
              data-testid="btn-generate"
              disabled={!canGenerate}
              onClick={handleTriggerGenerate}
              className="w-full font-semibold"
            >
              {activeGenJob || submitting ? (
                <Loader2 className="h-4 w-4 animate-spin" />
              ) : (
                <Sparkles className="h-4 w-4" />
              )}
              <span>
                {activeGenJob
                  ? t('studio.generatingBtn')
                  : composition.takeCount > 1
                    ? t('studio.generateTakesBtn', { count: composition.takeCount })
                    : t('studio.generateBtn')}
              </span>
            </Button>
          </div>
        </aside>
      </div>

      {/* Enhanced DND: Floating Drop-to-Remove Trash Zone (overlay above PlayerDock — zero layout shift) */}
      {draggingBlockId !== null && (
        <div
          data-testid="block-trash-zone"
          onDragOver={e => {
            e.preventDefault();
            e.stopPropagation();
            e.dataTransfer.dropEffect = 'move';
            setTrashHover(true);
          }}
          onDragLeave={e => {
            if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
              setTrashHover(false);
            }
          }}
          onDrop={handleDropOnTrash}
          className={cn(
            'fixed bottom-20 left-1/2 z-40 flex -translate-x-1/2 items-center justify-center gap-2 rounded-xl border-2 border-dashed px-6 py-2.5 text-xs font-semibold shadow-lg backdrop-blur transition-all',
            trashHover
              ? 'border-destructive bg-destructive/20 text-destructive ring-2 ring-destructive/30 scale-[1.03]'
              : 'border-destructive/60 bg-card/95 text-destructive'
          )}
        >
          <Trash2 className="h-4 w-4" />
          <span>
            {locale === 'zh-CN'
              ? '拖放到此处移除该积木模块'
              : 'Drop block here to remove'}
          </span>
        </div>
      )}

      {/* Save Custom Preset Modal */}
      {saveModalOpen && (
        <div
          data-testid="save-preset-modal"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-6 backdrop-blur-xs"
        >
          <div className="w-full max-w-md rounded-xl border border-border bg-card p-5 text-card-foreground shadow-2xl space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-semibold tracking-tight">{t('modular.savePresetTitle')}</h3>
              <Button variant="ghost" size="icon" onClick={() => setSaveModalOpen(false)}>
                <X className="h-4 w-4" />
              </Button>
            </div>
            <input
              type="text"
              data-testid="input-custom-preset-name"
              value={presetNameInput}
              onChange={e => setPresetNameInput(e.target.value)}
              placeholder={t('modular.presetNamePlaceholder')}
              className="h-9 w-full rounded-md border border-input bg-background px-3 text-xs font-medium text-foreground placeholder:text-muted-foreground outline-none focus:ring-2 focus:ring-ring"
            />
            <input
              type="text"
              value={presetSummaryInput}
              onChange={e => setPresetSummaryInput(e.target.value)}
              placeholder={t('modular.presetSummaryPlaceholder')}
              className="h-9 w-full rounded-md border border-input bg-background px-3 text-xs text-foreground placeholder:text-muted-foreground outline-none focus:ring-2 focus:ring-ring"
            />
            <div className="flex flex-wrap gap-1.5">
              {PRESET_ICONS.map(ic => (
                <button
                  key={ic}
                  type="button"
                  onClick={() => setPresetIconInput(ic)}
                  className={cn(
                    'flex h-8 w-8 items-center justify-center rounded-md border transition-colors cursor-pointer',
                    presetIconInput === ic
                      ? 'border-primary bg-primary text-primary-foreground'
                      : 'border-input bg-background text-muted-foreground hover:bg-accent hover:text-foreground'
                  )}
                >
                  <DawIcon name={ic} className="h-4 w-4" />
                </button>
              ))}
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <Button variant="outline" size="sm" onClick={() => setSaveModalOpen(false)}>
                {t('status.cancel')}
              </Button>
              <Button
                variant="default"
                size="sm"
                data-testid="btn-confirm-save-preset"
                disabled={!presetNameInput.trim()}
                onClick={handleConfirmSavePreset}
              >
                {t('modular.savePreset')}
              </Button>
            </div>
          </div>
        </div>
      )}

      {/* ABC Score Modal */}
      {abcTrack && (
        <div className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-6 backdrop-blur-xs">
          <div className="flex max-h-[80vh] w-full max-w-2xl flex-col rounded-xl border border-border bg-card p-5 text-card-foreground shadow-2xl">
            <div className="mb-3 flex items-center justify-between">
              <h3 className="text-sm font-semibold">
                {t('studio.abcModalTitle')} · {abcTrack.title}
              </h3>
              <Button variant="ghost" size="icon" onClick={() => setAbcTrack(null)}>
                <X className="h-4 w-4" />
              </Button>
            </div>
            <pre className="daw-lcd flex-1 overflow-auto rounded-lg border border-zinc-800 p-4 font-mono text-xs text-emerald-300">
              {abcTrack.score_abc}
            </pre>
          </div>
        </div>
      )}
    </div>
  );
}
