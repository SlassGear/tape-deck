import React, { useEffect, useMemo, useState } from 'react';
import {
  AlertTriangle,
  ArrowLeftRight,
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
  Search,
  Settings,
  Sparkles,
  Trash2,
  Unlock,
  X,
  Zap,
} from 'lucide-react';
import { pickLocalized } from './i18n';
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
  AppState,
  CustomModularPreset,
  JobRecord,
  Locale,
  ModularComposition,
  ModularStage,
  MusicBlock,
  MusicianCompiledResult,
  MusicianPreset,
  PlayableItem,
  TrackRecord,
} from './types';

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
  onSaveCustomPreset: (data: { name: string; summary: string; icon: string; accent: string; composition: ModularComposition }) => Promise<void>;
  onDeleteCustomPreset: (id: string) => Promise<void>;
  onGoLibrary: () => void;
  onGoSettings: () => void;
  onFavorite: (id: string) => void;
  onDeleteTrack: (id: string) => void;
  onExportTrack: (track: TrackRecord) => void;
  onRemixTrack: (track: TrackRecord, lockSeed?: boolean) => void;
  onNotice: (msg: string) => void;
}

const KEY_OPTIONS = [
  '',
  'C major', 'G major', 'D major', 'A major', 'E major', 'F major', 'B♭ major', 'E♭ major',
  'A minor', 'E minor', 'D minor', 'C minor', 'G minor', 'F# minor', 'B minor',
];

const TIMELINE_COLORS = ['#38bdf8', '#22c55e', '#a855f7', '#f59e0b', '#f43f5e', '#14b8a6'];

const PRESET_ICONS = ['sparkles', 'gamepad', 'crown', 'headphones', 'mic', 'coffee', 'wind', 'zap', 'piano', 'flame'];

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
  onFavorite,
  onDeleteTrack,
  onExportTrack,
  onRemixTrack,
  onNotice,
}: ModularStudioViewProps) {
  const catalog = state.musician;
  const [dockOpen, setDockOpen] = useState(true);
  const [rightTab, setRightTab] = useState<'compiler' | 'tracks'>('compiler');
  const [promptLang, setPromptLang] = useState<'en' | 'zh-CN'>('en');
  const [activeStageId, setActiveStageId] = useState<string>(() => composition.stages[0]?.id || '');
  const [dropHoverTarget, setDropHoverTarget] = useState<string | null>(null);
  const [compiled, setCompiled] = useState<MusicianCompiledResult | null>(null);
  const [submitting, setSubmitting] = useState(false);
  const [lockDuration, setLockDuration] = useState(true);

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

  const activeGenJob: JobRecord | undefined = state.jobs.find(
    j => j.kind === 'generate' && (j.status === 'running' || j.status === 'queued')
  );

  // Auto-switch right panel to My Tracks when a job starts
  useEffect(() => {
    if (activeGenJob) {
      setRightTab('tracks');
    }
  }, [activeGenJob?.id]);

  const activeStage = composition.stages.find(s => s.id === activeStageId) || composition.stages[0];
  const activeAccent = composition.accent || '#38bdf8';
  const beatDurationSec = Math.max(0.3, Math.min(1.5, 60 / Math.max(40, composition.bpm || 108)));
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

  function handleDropOnGlobal(e: React.DragEvent) {
    e.preventDefault();
    setDropHoverTarget(null);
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
      return;
    }
    if (data.source === 'dock' && data.block) {
      insertBlock(data.block as NewBlockTemplate, 'global');
      return;
    }
    if (data.source === 'stage-block' && typeof data.stageId === 'string' && typeof data.uid === 'string') {
      // Cross-slot move from Stage -> Global
      setComposition(prev => {
        const srcStage = prev.stages.find(s => s.id === data.stageId);
        const moving = srcStage?.blocks.find(b => b.uid === data.uid);
        if (!moving) return prev;
        return {
          ...prev,
          globalBlocks: [...prev.globalBlocks, moving],
          stages: prev.stages.map(s =>
            s.id === data.stageId ? { ...s, blocks: s.blocks.filter(b => b.uid !== data.uid) } : s
          ),
        };
      });
    }
  }

  function handleDropOnStage(e: React.DragEvent, targetStageId: string) {
    e.preventDefault();
    setDropHoverTarget(null);
    const data = parseDragPayload(e);
    if (!data) return;

    if (data.source === 'stage-card' && typeof data.stageId === 'string' && data.stageId !== targetStageId) {
      // Reorder stage timeline
      setComposition(prev => {
        const fromIdx = prev.stages.findIndex(s => s.id === data.stageId);
        const toIdx = prev.stages.findIndex(s => s.id === targetStageId);
        if (fromIdx < 0 || toIdx < 0) return prev;
        const copy = [...prev.stages];
        const [moved] = copy.splice(fromIdx, 1);
        copy.splice(toIdx, 0, moved);
        return { ...prev, stages: copy };
      });
      return;
    }
    if (data.source === 'dock' && data.block) {
      setActiveStageId(targetStageId);
      insertBlock(data.block as NewBlockTemplate, 'stage', targetStageId);
      return;
    }
    if (data.source === 'global-block' && typeof data.uid === 'string') {
      // Cross-slot move from Global -> Stage
      setComposition(prev => {
        const moving = prev.globalBlocks.find(b => b.uid === data.uid);
        if (!moving) return prev;
        return {
          ...prev,
          globalBlocks: prev.globalBlocks.filter(b => b.uid !== data.uid),
          stages: prev.stages.map(s =>
            s.id === targetStageId ? { ...s, blocks: [...s.blocks, moving] } : s
          ),
        };
      });
      return;
    }
    if (
      data.source === 'stage-block' &&
      typeof data.stageId === 'string' &&
      typeof data.uid === 'string' &&
      data.stageId !== targetStageId
    ) {
      // Move block from Stage A -> Stage B
      setComposition(prev => {
        const srcStage = prev.stages.find(s => s.id === data.stageId);
        const moving = srcStage?.blocks.find(b => b.uid === data.uid);
        if (!moving) return prev;
        return {
          ...prev,
          stages: prev.stages.map(s => {
            if (s.id === data.stageId) return { ...s, blocks: s.blocks.filter(b => b.uid !== data.uid) };
            if (s.id === targetStageId) return { ...s, blocks: [...s.blocks, moving] };
            return s;
          }),
        };
      });
    }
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
    return (
      <div
        key={b.uid}
        data-testid={`canvas-block-${b.uid}`}
        draggable
        onDragStart={e => {
          const payload = JSON.stringify(
            location === 'global'
              ? { source: 'global-block', uid: b.uid }
              : { source: 'stage-block', stageId, uid: b.uid }
          );
          e.dataTransfer.setData('application/x-ace-block', payload);
          e.dataTransfer.setData('text/plain', payload);
          e.dataTransfer.effectAllowed = 'move';
        }}
        className={`inline-flex items-center gap-1.5 rounded-lg border px-2 py-1 text-[11px] font-bold transition cursor-grab active:cursor-grabbing ${
          b.enabled ? 'text-white shadow-xs' : 'daw-block-muted border-slate-500 bg-slate-700 text-slate-300'
        }`}
        style={b.enabled ? { backgroundColor: color, borderColor: `${color}cc` } : undefined}
      >
        <button
          type="button"
          data-testid={`block-bypass-${b.uid}`}
          onClick={e => {
            e.stopPropagation();
            if (location === 'global') toggleGlobalBypass(b.uid);
            else if (stageId) toggleStageBlockBypass(stageId, b.uid);
          }}
          title={b.enabled ? 'Mute / Bypass' : 'Enable'}
          className="rounded-full bg-black/25 p-0.5 hover:bg-black/40"
        >
          <Power className="h-2.5 w-2.5" />
        </button>
        <span>{locale === 'zh-CN' ? b.labelZh : b.labelEn}</span>
        {b.role && (
          <span className="rounded bg-black/25 px-1 font-mono text-[9px] uppercase">{b.role}</span>
        )}
        <button
          type="button"
          onClick={e => {
            e.stopPropagation();
            if (location === 'global') removeGlobalBlock(b.uid);
            else if (stageId) removeStageBlock(stageId, b.uid);
          }}
          className="rounded-full p-0.5 hover:bg-white/25"
        >
          <X className="h-2.5 w-2.5" />
        </button>
      </div>
    );
  }

  const renderedSec = activeGenJob?.progress?.rendered_seconds || 0;
  const targetSec = activeGenJob?.progress?.target_seconds || composition.duration || 60;
  const pct = targetSec > 0 ? Math.min(100, Math.round((renderedSec / targetSec) * 100)) : 0;

  return (
    <div
      data-testid="studio-view"
      className="daw-grid-bg flex min-h-0 flex-1 flex-col overflow-hidden"
      style={{
        backgroundImage: `radial-gradient(ellipse 68% 34% at 32% 0%, ${activeAccent}18, transparent 70%)`,
      }}
    >
      {/* Unified DAW Toolbar: Dock Toggle + Hardware LCD + Save Custom Preset */}
      <div className="flex shrink-0 flex-wrap items-center justify-between gap-3 border-b border-slate-200/80 bg-white/90 px-4 py-2 backdrop-blur dark:border-slate-800 dark:bg-slate-950/90">
        <div className="flex items-center gap-2.5">
          <button
            type="button"
            data-testid="btn-toggle-dock"
            onClick={() => setDockOpen(o => !o)}
            className={`inline-flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-xs font-bold transition ${
              dockOpen
                ? 'border-sky-500/40 bg-sky-500/15 text-sky-700 hover:bg-sky-500/20 dark:text-sky-200 dark:hover:bg-sky-500/25'
                : 'border-slate-200 bg-white text-slate-700 hover:bg-slate-100 dark:border-slate-700 dark:bg-slate-900 dark:text-slate-200 dark:hover:bg-slate-800'
            }`}
          >
            {dockOpen ? <PanelLeftClose className="h-3.5 w-3.5" /> : <PanelLeftOpen className="h-3.5 w-3.5" />}
            <span>{dockOpen ? t('modular.dockOpen') : t('modular.dockClosed')}</span>
          </button>

          <input
            type="text"
            data-testid="input-track-title"
            value={composition.name}
            onChange={e => setComposition(prev => ({ ...prev, name: e.target.value }))}
            placeholder={t('studio.trackTitlePlaceholder')}
            className="w-56 rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 text-xs font-bold outline-none focus:border-sky-500 dark:border-slate-800 dark:bg-slate-900"
          />
        </div>

        {/* Hardware LCD Telemetry Readout */}
        <div className="daw-lcd flex items-center gap-3 rounded-xl px-3.5 py-1 font-mono text-[11px] text-slate-200">
          <div className="flex items-center gap-1.5">
            <span
              className="daw-beat-led h-2.5 w-2.5 rounded-full"
              style={{
                backgroundColor: activeAccent,
                boxShadow: `0 0 8px ${activeAccent}`,
                animationDuration: `${beatDurationSec}s`,
              }}
            />
            <span className="font-bold text-white">{composition.bpm || 'AUTO'}</span>
            <span className="text-[9.5px] text-slate-400">BPM</span>
          </div>
          <span className="h-3.5 w-px bg-slate-700" />
          <div>
            <span className="font-bold text-sky-300">{composition.keyscale || 'Auto Key'}</span>
            {activeModeBlock && (
              <span className="ml-1.5 rounded bg-slate-800 px-1 py-0.5 text-[9.5px] text-amber-300">
                {activeModeBlock.value.toUpperCase()}
              </span>
            )}
          </div>
          <span className="h-3.5 w-px bg-slate-700" />
          <span className="font-semibold text-emerald-300">
            {composition.timesignature === 6 ? '6/8' : `${composition.timesignature}/4`}
          </span>
          <span className="h-3.5 w-px bg-slate-700" />
          <span
            data-testid="lcd-duration"
            className={composition.duration == null ? 'font-bold text-amber-300' : 'text-slate-300'}
          >
            {composition.duration == null ? 'AUTO' : `${composition.duration}s`}
          </span>
        </div>

        {/* Save Preset / Clear / Showcase */}
        <div className="flex items-center gap-1.5">
          <button
            type="button"
            data-testid="btn-save-custom-preset"
            onClick={() => {
              setPresetNameInput(composition.name || '');
              setPresetIconInput(composition.icon || 'sparkles');
              setSaveModalOpen(true);
            }}
            className="inline-flex items-center gap-1 rounded-lg border border-amber-500/40 bg-amber-500/10 px-2.5 py-1.5 text-xs font-bold text-amber-700 hover:bg-amber-500/20 dark:text-amber-300"
          >
            <BookmarkPlus className="h-3.5 w-3.5" />
            <span>{t('modular.savePreset')}</span>
          </button>
          <button
            type="button"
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
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-semibold text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <Eraser className="h-3.5 w-3.5" />
            <span>{t('modular.clearBlocks')}</span>
          </button>
          <button
            type="button"
            onClick={onGoLibrary}
            className="inline-flex items-center gap-1 rounded-lg border border-slate-200 px-2.5 py-1.5 text-xs font-semibold text-slate-600 hover:bg-slate-100 dark:border-slate-700 dark:text-slate-300 dark:hover:bg-slate-800"
          >
            <Library className="h-3.5 w-3.5 text-violet-500" />
            <span>{t('studio.goLibrary')}</span>
          </button>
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

        {/* CENTER: Free-Form + Global Rack + Per-Stage Modular Canvas */}
        <section className="min-h-0 flex-1 overflow-y-auto p-4 space-y-4">
          {/* Engine not ready notice */}
          {!state.setup.ready_to_generate && (
            <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-300/60 bg-amber-50 px-3.5 py-2.5 text-xs text-amber-900 dark:border-amber-500/30 dark:bg-amber-500/10 dark:text-amber-200">
              <span>{t('studio.engineNotReadyHint')}</span>
              <button
                type="button"
                onClick={onGoSettings}
                className="inline-flex items-center gap-1 rounded-lg bg-amber-500 px-2.5 py-1 text-[11px] font-bold text-white hover:bg-amber-400"
              >
                <Settings className="h-3 w-3" />
                {t('studio.goSettings')}
              </button>
            </div>
          )}

          {/* Zone 1: Free Prompt + Vocal Controls + Hard Theory Parameters */}
          <div className="daw-rack-panel rounded-2xl border border-slate-200 bg-white/95 p-4 dark:border-slate-800 dark:bg-slate-900/80 space-y-3">
            <div className="flex flex-wrap items-center justify-between gap-2">
              <label className="text-xs font-extrabold text-slate-800 dark:text-slate-100">
                {t('modular.freePromptLabel')}
              </label>
              <div className="flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 text-[11px] dark:border-slate-800 dark:bg-slate-950">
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
                        stages: wasSfx ? createEmptyComposition().stages : prev.stages,
                      };
                    })
                  }
                  className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-bold transition ${
                    composition.creationMode !== 'sfx' && composition.instrumental
                      ? 'bg-white text-slate-900 shadow-xs dark:bg-sky-600 dark:text-white'
                      : 'text-slate-500'
                  }`}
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
                      };
                    })
                  }
                  className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-bold transition ${
                    composition.creationMode !== 'sfx' && !composition.instrumental
                      ? 'bg-white text-slate-900 shadow-xs dark:bg-rose-600 dark:text-white'
                      : 'text-slate-500'
                  }`}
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
                          : [{ id: makeUid('stg'), tag: 'SFX Impact', enabled: true, blocks: [], customCue: 'single crisp one-shot sound effect burst with clean decay', lyrics: '' }],
                    }))
                  }
                  className={`inline-flex items-center gap-1 rounded-md px-2.5 py-1 font-bold transition ${
                    composition.creationMode === 'sfx'
                      ? 'bg-white text-orange-700 shadow-xs dark:bg-orange-600 dark:text-white'
                      : 'text-slate-500'
                  }`}
                >
                  <Zap className="h-3 w-3" />
                  <span>{t('studio.modeSfx')}</span>
                </button>
              </div>
            </div>

            {composition.creationMode === 'sfx' && (
              <div
                data-testid="sfx-mode-banner"
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-orange-400/35 bg-orange-500/[0.07] px-3 py-1.5 text-[11px] font-semibold text-orange-700 dark:text-orange-300"
              >
                <span className="inline-flex items-center gap-1.5">
                  <Zap className="h-3.5 w-3.5" />
                  {t('studio.sfxModeBadge')}
                </span>
                <span className="font-mono text-[10px] opacity-85">WAV · ×{composition.takeCount} · ~3.5s/take</span>
              </div>
            )}

            <textarea
              rows={2}
              data-testid="input-prompt"
              value={composition.freePrompt}
              onChange={e => setComposition(prev => ({ ...prev, freePrompt: e.target.value }))}
              placeholder={t('modular.freePromptPlaceholder')}
              className="w-full resize-y rounded-xl border border-slate-200 bg-slate-50 p-2.5 text-xs leading-relaxed outline-none focus:border-sky-500 dark:border-slate-800 dark:bg-slate-950"
            />

            {/* Vocal Language + ZH/EN/JA Lyrics Skeleton Bar (when Vocal Mode) */}
            {!composition.instrumental && (
              <div className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-rose-500/25 bg-rose-500/[0.04] px-3 py-2">
                <div className="flex flex-wrap items-center gap-1.5">
                  <span className="text-[11px] font-bold text-rose-700 dark:text-rose-300">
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
                      className="rounded-md border border-rose-300/60 bg-white px-2 py-0.5 text-[10.5px] font-bold text-rose-700 hover:bg-rose-50 dark:border-rose-500/40 dark:bg-slate-900 dark:text-rose-300 dark:hover:bg-rose-950/60"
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
                    className="w-40 rounded-lg border border-slate-200 bg-white px-2 py-1 text-[11px] dark:border-slate-700 dark:bg-slate-900"
                  />
                  <select
                    data-testid="select-vocal-language"
                    value={composition.language}
                    onChange={e => setComposition(prev => ({ ...prev, language: e.target.value }))}
                    className="rounded-lg border border-slate-200 bg-white px-2 py-1 text-[11px] font-bold dark:border-slate-700 dark:bg-slate-900"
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

            {/* Hard Theory Controls Row */}
            <div className="grid grid-cols-2 gap-2.5 md:grid-cols-4">
              <div>
                <label className="block text-[10.5px] font-semibold text-slate-500">{t('studio.bpm')}</label>
                <input
                  type="number"
                  min={40}
                  max={220}
                  value={composition.bpm ?? ''}
                  onChange={e =>
                    setComposition(prev => ({ ...prev, bpm: e.target.value ? Number(e.target.value) : null }))
                  }
                  placeholder={t('studio.bpmAuto')}
                  className="mt-0.5 w-full rounded-lg border border-slate-200 bg-slate-50 px-2.5 py-1 font-mono text-xs dark:border-slate-800 dark:bg-slate-950"
                />
              </div>
              <div>
                <label className="block text-[10.5px] font-semibold text-slate-500">{t('studio.key')}</label>
                <select
                  value={composition.keyscale}
                  onChange={e => setComposition(prev => ({ ...prev, keyscale: e.target.value }))}
                  className="mt-0.5 w-full rounded-lg border border-slate-200 bg-slate-50 px-2 py-1 font-mono text-xs dark:border-slate-800 dark:bg-slate-950"
                >
                  {KEY_OPTIONS.map(k => (
                    <option key={k || 'auto'} value={k}>
                      {k || t('studio.keyAuto')}
                    </option>
                  ))}
                </select>
              </div>
              <div>
                <label className="block text-[10.5px] font-semibold text-slate-500">{t('studio.meter')}</label>
                <div className="mt-0.5 flex gap-1">
                  {[4, 3, 6].map(m => (
                    <button
                      key={m}
                      type="button"
                      onClick={() => setComposition(prev => ({ ...prev, timesignature: m }))}
                      className={`flex-1 rounded-lg border py-1 font-mono text-[11px] font-bold ${
                        composition.timesignature === m
                          ? 'border-sky-500 bg-sky-500/15 text-sky-700 dark:text-sky-200'
                          : 'border-slate-200 dark:border-slate-800'
                      }`}
                    >
                      {m === 6 ? '6/8' : `${m}/4`}
                    </button>
                  ))}
                </div>
              </div>
              <div>
                <div className="flex items-center justify-between gap-1 text-[10.5px] font-semibold text-slate-500 whitespace-nowrap">
                  <span className="shrink-0">{t('studio.duration')}</span>
                  <div className="flex shrink-0 items-center gap-1">
                    {composition.creationMode !== 'sfx' && (
                      <button
                        type="button"
                        data-testid="btn-lock-duration"
                        onClick={() => setLockDuration(v => !v)}
                        title={t('studio.lockDurationTip')}
                        className={`inline-flex shrink-0 items-center gap-0.5 rounded px-1 py-0.5 text-[9.5px] font-bold transition whitespace-nowrap ${
                          lockDuration
                            ? 'bg-sky-500/15 text-sky-600 dark:text-sky-300'
                            : 'bg-slate-100 text-slate-400 hover:text-slate-600 dark:bg-slate-800 dark:text-slate-400 dark:hover:text-slate-200'
                        }`}
                      >
                        {lockDuration ? <Lock className="h-2.5 w-2.5" /> : <Unlock className="h-2.5 w-2.5" />}
                        <span>{t('studio.lockDuration')}</span>
                      </button>
                    )}
                    <span
                      data-testid="label-duration-value"
                      className={`font-mono font-bold ${
                        composition.creationMode === 'sfx'
                          ? 'text-orange-500'
                          : composition.duration == null
                            ? 'text-amber-500'
                            : 'text-sky-500'
                      }`}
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
                    className="mt-1.5 w-full accent-orange-500"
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
                    className={`mt-1.5 w-full accent-sky-500 ${composition.duration == null ? 'opacity-50' : ''}`}
                  />
                )}
              </div>
            </div>

            {/* Quick Duration Presets + Auto Mode (adapts to Music vs SFX mode) */}
            <div className="flex flex-wrap items-center justify-between gap-2 border-t border-slate-100 pt-2 dark:border-slate-800/80">
              {composition.creationMode === 'sfx' ? (
                <div className="flex flex-wrap items-center gap-1">
                  {[1.5, 2, 3, 4, 6, 8].map(sec => (
                    <button
                      key={sec}
                      type="button"
                      data-testid={`btn-sfx-dur-${String(sec).replace('.', '_')}`}
                      onClick={() => setComposition(prev => ({ ...prev, duration: sec }))}
                      className={`rounded-md border px-2 py-0.5 font-mono text-[10.5px] font-bold transition ${
                        composition.duration === sec
                          ? 'border-orange-500 bg-orange-500/15 text-orange-700 dark:text-orange-300'
                          : 'border-slate-200 text-slate-500 hover:border-orange-400 dark:border-slate-800 dark:text-slate-400'
                      }`}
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
                      className={`rounded-md border px-2 py-0.5 text-[10.5px] font-bold transition ${
                        composition.duration == null
                          ? 'border-amber-500 bg-amber-500/15 text-amber-700 dark:text-amber-300'
                          : 'border-slate-200 text-slate-500 hover:border-amber-400 dark:border-slate-800 dark:text-slate-400'
                      }`}
                    >
                      {t('studio.durationAuto')}
                    </button>
                    {[30, 60, 90, 120, 180, 300].map(sec => (
                      <button
                        key={sec}
                        type="button"
                        data-testid={`btn-dur-${sec}`}
                        onClick={() => setComposition(prev => ({ ...prev, duration: sec }))}
                        className={`rounded-md border px-2 py-0.5 font-mono text-[10.5px] font-bold transition ${
                          composition.duration === sec
                            ? 'border-sky-500 bg-sky-500/15 text-sky-700 dark:text-sky-200'
                            : 'border-slate-200 text-slate-500 hover:border-sky-400 dark:border-slate-800 dark:text-slate-400'
                        }`}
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

          {/* Zone 2: Global Module Rack (Drop Zone) */}
          <div
            data-testid="global-drop-zone"
            onDragOver={e => {
              e.preventDefault();
              setDropHoverTarget('global');
            }}
            onDragLeave={() => setDropHoverTarget(t => (t === 'global' ? null : t))}
            onDrop={handleDropOnGlobal}
            className={`daw-rack-panel rounded-2xl border-2 border-dashed p-3.5 transition ${
              dropHoverTarget === 'global'
                ? 'daw-drop-active'
                : 'border-slate-200 bg-white/90 dark:border-slate-800 dark:bg-slate-900/75'
            }`}
          >
            <div className="mb-2 flex items-center justify-between gap-2">
              <span className="text-xs font-extrabold text-slate-800 dark:text-slate-100">
                {t('modular.globalRackTitle')}
              </span>
              <span className="font-mono text-[10.5px] text-slate-400">
                {composition.globalBlocks.filter(b => b.enabled).length} / {composition.globalBlocks.length} ON
              </span>
            </div>

            {composition.globalBlocks.length === 0 ? (
              <div className="rounded-xl bg-slate-50 px-3 py-3 text-center text-[11.5px] text-slate-400 dark:bg-slate-950/60">
                {t('modular.globalDropHint')}
              </div>
            ) : (
              <div className="flex flex-wrap gap-1.5">
                {composition.globalBlocks.map(b => renderBlockChip(b, 'global'))}
              </div>
            )}
          </div>

          {/* Zone 3: Stage Timeline Rack (Per-Stage Drag & Drop!) */}
          <div className="daw-rack-panel rounded-2xl border border-slate-200 bg-white/95 p-4 dark:border-slate-800 dark:bg-slate-900/80 space-y-3">
            <div className="flex items-center justify-between gap-2">
              <span className="text-xs font-extrabold text-slate-800 dark:text-slate-100">
                {t('modular.stageRackTitle')}
              </span>
              <button
                type="button"
                data-testid="btn-add-stage"
                onClick={addStage}
                className="inline-flex items-center gap-1 rounded-lg bg-slate-900 px-2.5 py-1 text-[11px] font-bold text-white hover:bg-slate-800 dark:bg-sky-600 dark:hover:bg-sky-500"
              >
                <Plus className="h-3 w-3" />
                <span>{t('musician.addSection')}</span>
              </button>
            </div>

            {/* Duration <-> Structure Real-Time Health Guard */}
            {compiled?.structure_health && compiled.structure_health.status !== 'ok' && (
              <div
                data-testid="structure-health-bar"
                className="flex flex-wrap items-center justify-between gap-2 rounded-xl border border-amber-400/50 bg-amber-500/10 px-3 py-2 text-[11px] text-amber-800 dark:text-amber-200"
              >
                <div className="flex items-center gap-1.5 min-w-0 flex-1">
                  <AlertTriangle className="h-3.5 w-3.5 shrink-0 text-amber-500" />
                  <span>{compiled.structure_health[locale]}</span>
                </div>
                <div className="flex shrink-0 items-center gap-1.5">
                  {catalog?.blueprints?.find(b => b.id === compiled.structure_health?.suggested_blueprint_id) && (
                    <button
                      type="button"
                      data-testid="btn-apply-suggested-blueprint"
                      onClick={() => {
                        const bp = catalog.blueprints?.find(
                          b => b.id === compiled.structure_health?.suggested_blueprint_id
                        );
                        if (bp) setComposition(prev => applyBlueprintToComposition(prev, bp));
                      }}
                      className="rounded-md bg-amber-500 px-2 py-1 text-[10.5px] font-bold text-white hover:bg-amber-400"
                    >
                      {t('studio.applyBlueprint')}
                    </button>
                  )}
                  <button
                    type="button"
                    data-testid="btn-sync-recommended-duration"
                    onClick={() =>
                      setComposition(prev => ({
                        ...prev,
                        duration: compiled.structure_health?.recommended_duration ?? prev.duration,
                      }))
                    }
                    className="rounded-md border border-amber-500/40 bg-white/80 px-2 py-1 text-[10.5px] font-bold text-amber-800 hover:bg-amber-100 dark:bg-slate-900 dark:text-amber-200 dark:hover:bg-slate-800"
                  >
                    {t('studio.syncRecDuration', { sec: compiled.structure_health.recommended_duration })}
                  </button>
                </div>
              </div>
            )}

            {/* Proportional Visual DAW Timeline Bar */}
            <div className="daw-lcd flex gap-1.5 rounded-xl p-2" data-testid="musician-timeline-bar">
              {composition.stages.map((stg, idx) => {
                const col = TIMELINE_COLORS[idx % TIMELINE_COLORS.length];
                const isActive = stg.id === activeStageId;
                return (
                  <button
                    key={`tl-${stg.id}`}
                    type="button"
                    onClick={() => setActiveStageId(stg.id)}
                    className={`flex-1 rounded-lg border px-2 py-1.5 text-left min-w-0 transition ${
                      !stg.enabled ? 'opacity-40' : ''
                    }`}
                    style={{
                      borderColor: isActive ? col : `${col}55`,
                      backgroundColor: isActive ? `${col}2e` : `${col}14`,
                    }}
                  >
                    <div className="truncate font-mono text-[10.5px] font-extrabold" style={{ color: col }}>
                      {idx + 1}. {stg.tag}
                    </div>
                    <div className="truncate text-[9.5px] text-slate-300">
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
                    onClick={() => setActiveStageId(stg.id)}
                    onDragOver={e => {
                      e.preventDefault();
                      setDropHoverTarget(stg.id);
                    }}
                    onDragLeave={() => setDropHoverTarget(t => (t === stg.id ? null : t))}
                    onDrop={e => handleDropOnStage(e, stg.id)}
                    className={`rounded-xl border-2 p-3 transition ${
                      isHover
                        ? 'daw-drop-active'
                        : isActive
                          ? 'border-sky-500/70 bg-sky-500/[0.04] dark:bg-sky-950/25'
                          : 'border-slate-200 bg-slate-50/70 dark:border-slate-800 dark:bg-slate-950/60'
                    } ${!stg.enabled ? 'opacity-50' : ''}`}
                  >
                    <div className="flex items-center gap-2">
                      <GripVertical className="h-4 w-4 shrink-0 cursor-grab text-slate-400" />
                      <button
                        type="button"
                        onClick={e => {
                          e.stopPropagation();
                          updateStage(stg.id, { enabled: !stg.enabled });
                        }}
                        className="rounded-full p-0.5"
                        style={{ color: stg.enabled ? col : '#64748b' }}
                        title="Toggle Stage"
                      >
                        <Power className="h-3.5 w-3.5" />
                      </button>
                      <input
                        type="text"
                        value={stg.tag}
                        onChange={e => updateStage(stg.id, { tag: e.target.value })}
                        className="w-28 rounded-md border border-slate-200 bg-white px-2 py-0.5 font-mono text-xs font-extrabold dark:border-slate-700 dark:bg-slate-900"
                      />
                      {isActive && (
                        <span className="rounded bg-sky-500/20 px-1.5 py-0.5 text-[10px] font-bold text-sky-700 dark:text-sky-300">
                          {t('modular.activeStageBadge')}
                        </span>
                      )}
                      <input
                        type="text"
                        value={stg.customCue}
                        onChange={e => updateStage(stg.id, { customCue: e.target.value })}
                        placeholder="Arrangement cue..."
                        className="flex-1 rounded-md border border-slate-200 bg-white px-2 py-0.5 text-xs dark:border-slate-700 dark:bg-slate-900"
                      />
                      <button
                        type="button"
                        onClick={e => {
                          e.stopPropagation();
                          removeStage(stg.id);
                        }}
                        className="rounded p-1 text-slate-400 hover:bg-rose-500/15 hover:text-rose-500"
                      >
                        <Trash2 className="h-3.5 w-3.5" />
                      </button>
                    </div>

                    {/* Local Stage Dropped Blocks */}
                    <div className="mt-2 flex flex-wrap items-center gap-1.5 rounded-lg border border-dashed border-slate-300/80 bg-white/60 px-2.5 py-1.5 dark:border-slate-800 dark:bg-slate-900/50">
                      {stg.blocks.length === 0 ? (
                        <span className="text-[10.5px] text-slate-400">{t('modular.stageDropHint')}</span>
                      ) : (
                        stg.blocks.map(b => renderBlockChip(b, 'stage', stg.id))
                      )}
                    </div>

                    {!composition.instrumental && (
                      <textarea
                        rows={2}
                        data-testid={idx === 1 || (idx === 0 && composition.stages.length === 1) ? 'input-lyrics' : `input-lyrics-${idx}`}
                        value={stg.lyrics}
                        onChange={e => updateStage(stg.id, { lyrics: e.target.value })}
                        placeholder={t('studio.lyricsPlaceholder')}
                        className="mt-2 w-full rounded-lg border border-slate-200 bg-white p-2 font-mono text-xs dark:border-slate-700 dark:bg-slate-900"
                      />
                    )}
                  </div>
                );
              })}
            </div>
          </div>
        </section>

        {/* RIGHT: Live Bilingual Compiler + Suno Dual-Take My Tracks + Generate CTA */}
        <aside className="flex w-[400px] shrink-0 flex-col border-l border-slate-200 bg-white/95 dark:border-slate-800 dark:bg-slate-950/90">
          {/* Right Panel Switcher */}
          <div className="shrink-0 border-b border-slate-200 p-3 dark:border-slate-800">
            <div className="grid grid-cols-2 gap-1 rounded-xl border border-slate-200 bg-slate-100 p-1 dark:border-slate-800 dark:bg-slate-900">
              <button
                type="button"
                data-testid="right-tab-compiler"
                onClick={() => setRightTab('compiler')}
                className={`rounded-lg py-1.5 text-xs font-bold transition ${
                  rightTab === 'compiler'
                    ? 'bg-white text-slate-900 shadow-xs dark:bg-sky-600 dark:text-white'
                    : 'text-slate-500 dark:text-slate-400'
                }`}
              >
                {t('modular.rightCompiler')}
              </button>
              <button
                type="button"
                data-testid="right-tab-tracks"
                onClick={() => setRightTab('tracks')}
                className={`inline-flex items-center justify-center gap-1.5 rounded-lg py-1.5 text-xs font-bold transition ${
                  rightTab === 'tracks'
                    ? 'bg-white text-slate-900 shadow-xs dark:bg-sky-600 dark:text-white'
                    : 'text-slate-500 dark:text-slate-400'
                }`}
              >
                <span>{t('modular.rightTracks')}</span>
                <span className="rounded-full bg-slate-200 px-1.5 py-0.2 font-mono text-[10px] text-slate-700 dark:bg-slate-800 dark:text-slate-200">
                  {state.tracks.length}
                </span>
              </button>
            </div>
          </div>

          {/* Right Panel Body */}
          <div className="min-h-0 flex-1 overflow-y-auto p-3.5 space-y-3">
            {/* Active Generation Banner */}
            {activeGenJob && (
              <div
                data-testid="active-generation-card"
                className="rounded-xl border border-sky-400/40 bg-gradient-to-r from-sky-500/10 via-indigo-500/10 to-violet-500/10 p-3"
              >
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="inline-flex items-center gap-1.5 font-bold">
                    <Loader2 className="h-3.5 w-3.5 animate-spin text-sky-500" />
                    {activeGenJob.label}
                  </span>
                  <span className="font-mono text-[10.5px] text-sky-500">{activeGenJob.message || `${pct}%`}</span>
                </div>
                <div className="mt-2 h-1.5 overflow-hidden rounded-full bg-slate-200 dark:bg-slate-800">
                  <div
                    className="h-full rounded-full bg-gradient-to-r from-sky-500 to-violet-500 transition-all"
                    style={{ width: `${Math.max(8, pct)}%` }}
                  />
                </div>
              </div>
            )}

            {/* TAB A: Live Bilingual Compiler + Conflict Guard */}
            {rightTab === 'compiler' && (
              <div className="space-y-3">
                <div
                  className={`flex items-center gap-1.5 rounded-lg border px-2.5 py-1.5 text-[11px] font-semibold ${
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
                  <ul className="space-y-1 text-[10.5px] text-amber-700 dark:text-amber-300">
                    {warnings.map((w, i) => (
                      <li key={i}>• {locale === 'zh-CN' ? w['zh-CN'] : w.en}</li>
                    ))}
                  </ul>
                )}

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
                  className="daw-lcd min-h-[96px] rounded-xl p-3 text-xs leading-relaxed text-slate-200"
                >
                  {activePrompt || t('studio.promptPlaceholder')}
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
                      onNotice(t('library.copiedPrompt'));
                    }}
                    className="inline-flex items-center gap-1 text-[11px] font-medium text-sky-600 hover:underline dark:text-sky-400"
                  >
                    <Copy className="h-3 w-3" />
                    <span>{t('musician.copyCompiled')}</span>
                  </button>
                </div>

                <pre
                  data-testid="musician-compiled-lyrics"
                  className="max-h-56 overflow-y-auto whitespace-pre-wrap rounded-xl border border-slate-200 bg-slate-50 p-3 font-mono text-[11px] text-slate-600 dark:border-slate-800 dark:bg-slate-900/90 dark:text-slate-300"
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
                    <Search className="pointer-events-none absolute top-2 left-2.5 h-3.5 w-3.5 text-slate-400" />
                    <input
                      type="text"
                      value={trackSearch}
                      onChange={e => setTrackSearch(e.target.value)}
                      placeholder={t('studio.searchPlaceholder')}
                      className="w-full rounded-lg border border-slate-200 bg-slate-50 py-1.5 pr-2 pl-8 text-xs dark:border-slate-800 dark:bg-slate-900"
                    />
                  </div>
                  <button
                    type="button"
                    onClick={() => setOnlyFav(f => !f)}
                    className={`rounded-lg border p-1.5 ${
                      onlyFav
                        ? 'border-rose-400 bg-rose-500/15 text-rose-500'
                        : 'border-slate-200 text-slate-500 dark:border-slate-800'
                    }`}
                  >
                    <Heart className={`h-3.5 w-3.5 ${onlyFav ? 'fill-current' : ''}`} />
                  </button>
                </div>

                {filteredTracks.length === 0 ? (
                  <div className="rounded-xl border border-dashed border-slate-200 p-8 text-center dark:border-slate-800">
                    <Music className="mx-auto mb-2 h-6 w-6 text-sky-500" />
                    <div className="text-xs font-bold">{t('studio.emptyTracksTitle')}</div>
                    <p className="mt-1 text-[11px] text-slate-500">{t('studio.emptyTracksDesc')}</p>
                  </div>
                ) : (
                  <div className="space-y-2.5">
                    {trackGroups.map(group => {
                      const isPair = group.items.length > 1;
                      const firstTrack = group.items[0].track;
                      return (
                        <div
                          key={group.key}
                          className={
                            isPair
                              ? 'rounded-xl border border-sky-500/30 bg-sky-500/[0.03] p-2 dark:border-sky-500/25 dark:bg-sky-950/20'
                              : ''
                          }
                        >
                          {isPair && (
                            <div className="mb-1.5 flex items-center justify-between gap-2 px-1">
                              <span className="truncate font-mono text-[10px] font-extrabold text-sky-600 dark:text-sky-300">
                                {t('studio.batchCompare')} · ×{group.items.length}
                              </span>
                              <button
                                type="button"
                                data-testid="btn-batch-swap-ab"
                                onClick={() => {
                                  const playingA = currentPlayable?.id === `track:${firstTrack.id}`;
                                  const targetIdx = playingA ? group.items[1].index : group.items[0].index;
                                  onPlayItem(queueItems[targetIdx], queueItems, playingA ? -1 : 0);
                                }}
                                className="inline-flex items-center gap-1 rounded-md border border-violet-400/40 bg-violet-500/15 px-2 py-0.5 text-[10px] font-bold text-violet-700 dark:text-violet-300"
                              >
                                <ArrowLeftRight className="h-3 w-3" />
                                <span>{t('studio.swapTakeAB')}</span>
                              </button>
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
                                  className="rounded-xl border border-slate-200 bg-white p-2.5 dark:border-slate-800 dark:bg-slate-900/90"
                                >
                                  <div className="flex items-start gap-2.5">
                                    <button
                                      type="button"
                                      data-testid={`btn-play-track-${i}`}
                                      onClick={() => onPlayItem(queueItems[i], queueItems)}
                                      className="mt-0.5 flex h-8 w-8 shrink-0 items-center justify-center rounded-lg bg-sky-500 text-white hover:bg-sky-400"
                                    >
                                      {isThisPlaying ? <Pause className="h-3.5 w-3.5" /> : <Play className="ml-0.5 h-3.5 w-3.5" />}
                                    </button>
                                    <div className="min-w-0 flex-1">
                                      <div className="flex items-center gap-1 min-w-0">
                                        {tr.take_label && (
                                          <span className="shrink-0 rounded bg-slate-900 px-1.5 py-0.2 font-mono text-[9.5px] font-bold text-white dark:bg-sky-500/20 dark:text-sky-200">
                                            {tr.take_label}
                                          </span>
                                        )}
                                        <div className="truncate text-xs font-bold">{tr.title}</div>
                                      </div>
                                      <div className="mt-1 flex flex-wrap gap-1 font-mono text-[9.5px] text-slate-500">
                                        <span>{tr.duration_seconds ?? tr.duration}s</span>
                                        {tr.bpm && <span>· {tr.bpm} BPM</span>}
                                        {tr.seed != null && <span>· seed {tr.seed}</span>}
                                      </div>
                                      <div className="mt-1.5 flex flex-wrap items-center gap-1">
                                        <button
                                          type="button"
                                          data-testid={`btn-fav-track-${i}`}
                                          onClick={() => onFavorite(tr.id)}
                                          className={`rounded p-1 ${tr.favorite ? 'text-rose-500' : 'text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800'}`}
                                        >
                                          <Heart className={`h-3 w-3 ${tr.favorite ? 'fill-current' : ''}`} />
                                        </button>
                                        {tr.seed != null && (
                                          <button
                                            type="button"
                                            onClick={() => onRemixTrack(tr, true)}
                                            className="inline-flex items-center gap-0.5 rounded px-1.5 py-0.5 text-[10px] font-semibold text-sky-600 hover:bg-sky-500/15 dark:text-sky-300"
                                          >
                                            <Lock className="h-2.5 w-2.5" />
                                            <span>{t('studio.lockSeed')}</span>
                                          </button>
                                        )}
                                        <button
                                          type="button"
                                          onClick={() => onRemixTrack(tr, false)}
                                          className="rounded p-1 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
                                          title={t('studio.remix')}
                                        >
                                          <RotateCcw className="h-3 w-3" />
                                        </button>
                                        {tr.score_abc && (
                                          <button
                                            type="button"
                                            onClick={() => setAbcTrack(tr)}
                                            className="rounded p-1 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
                                            title={t('studio.abcModalTitle')}
                                          >
                                            <FileMusic className="h-3 w-3" />
                                          </button>
                                        )}
                                        <button
                                          type="button"
                                          data-testid={`btn-export-track-${i}`}
                                          onClick={() => onExportTrack(tr)}
                                          className="rounded p-1 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
                                          title={t('studio.export')}
                                        >
                                          <Download className="h-3 w-3" />
                                        </button>
                                        <button
                                          type="button"
                                          onClick={() => window.aceStudio.reveal(tr.audio_path)}
                                          className="rounded p-1 text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800"
                                          title={t('studio.reveal')}
                                        >
                                          <FolderOpen className="h-3 w-3" />
                                        </button>
                                        <button
                                          type="button"
                                          data-testid={`btn-delete-track-${i}`}
                                          onClick={() => onDeleteTrack(tr.id)}
                                          className="ml-auto rounded p-1 text-slate-400 hover:bg-rose-500/15 hover:text-rose-500"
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

          {/* Pinned Suno x2 Generate Footer */}
          <div className="shrink-0 space-y-2 border-t border-slate-200 p-3.5 dark:border-slate-800">
            <div className="flex items-center justify-between gap-2 text-[11px]">
              <label className="flex cursor-pointer items-center gap-1.5 text-[11px] text-slate-600 dark:text-slate-300">
                <input
                  type="checkbox"
                  data-testid="toggle-abc"
                  checked={composition.abc}
                  onChange={e => setComposition(prev => ({ ...prev, abc: e.target.checked }))}
                  className="rounded accent-sky-500"
                />
                <span>{t('studio.abc')}</span>
              </label>
            </div>

            <div className="flex items-center justify-between gap-2 text-[11px]">
              <div className="inline-flex rounded-lg border border-slate-200 bg-slate-100 p-0.5 dark:border-slate-800 dark:bg-slate-900">
                {([1, 2, 4] as const).map(cnt => (
                  <button
                    key={cnt}
                    type="button"
                    data-testid={`studio-takes-${cnt}`}
                    onClick={() => setComposition(prev => ({ ...prev, takeCount: cnt }))}
                    className={`rounded-md px-2 py-0.5 font-mono text-[10.5px] font-bold transition ${
                      composition.takeCount === cnt
                        ? 'bg-sky-600 text-white'
                        : 'text-slate-600 hover:text-slate-900 dark:text-slate-400'
                    }`}
                  >
                    ×{cnt}
                  </button>
                ))}
              </div>
              {composition.takeCount > 1 && (
                <div className="inline-flex flex-1 rounded-lg border border-slate-200 bg-slate-100 p-0.5 dark:border-slate-800 dark:bg-slate-900">
                  <button
                    type="button"
                    onClick={() => setComposition(prev => ({ ...prev, takeStrategy: 'twin-seeds' }))}
                    className={`flex-1 rounded-md px-1.5 py-0.5 text-[10px] font-bold transition ${
                      composition.takeStrategy === 'twin-seeds'
                        ? 'bg-slate-900 text-white dark:bg-slate-700'
                        : 'text-slate-500'
                    }`}
                  >
                    {t('studio.takeStrategyTwin')}
                  </button>
                  <button
                    type="button"
                    onClick={() => setComposition(prev => ({ ...prev, takeStrategy: 'safe-vs-creative' }))}
                    className={`flex-1 rounded-md px-1.5 py-0.5 text-[10px] font-bold transition ${
                      composition.takeStrategy === 'safe-vs-creative' ? 'bg-amber-600 text-white' : 'text-slate-500'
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
              onClick={handleTriggerGenerate}
              className="flex w-full items-center justify-center gap-2 rounded-xl px-4 py-2.5 text-xs font-extrabold text-white shadow-md transition hover:brightness-110 disabled:cursor-not-allowed disabled:opacity-45"
              style={{
                background: `linear-gradient(135deg, ${activeAccent}, #2563eb)`,
                boxShadow: `0 4px 18px ${activeAccent}40`,
              }}
            >
              {activeGenJob || submitting ? <Loader2 className="h-4 w-4 animate-spin" /> : <Sparkles className="h-4 w-4" />}
              <span>
                {activeGenJob
                  ? t('studio.generatingBtn')
                  : composition.takeCount > 1
                    ? t('studio.generateTakesBtn', { count: composition.takeCount })
                    : t('studio.generateBtn')}
              </span>
            </button>
          </div>
        </aside>
      </div>

      {/* Save Custom Preset Modal */}
      {saveModalOpen && (
        <div
          data-testid="save-preset-modal"
          className="fixed inset-0 z-50 flex items-center justify-center bg-black/60 p-6 backdrop-blur-xs"
        >
          <div className="w-full max-w-md rounded-2xl border border-slate-200 bg-white p-5 shadow-2xl dark:border-slate-700 dark:bg-slate-900 space-y-3">
            <div className="flex items-center justify-between">
              <h3 className="text-sm font-extrabold">{t('modular.savePresetTitle')}</h3>
              <button
                type="button"
                onClick={() => setSaveModalOpen(false)}
                className="rounded-lg p-1 hover:bg-slate-100 dark:hover:bg-slate-800"
              >
                <X className="h-4 w-4" />
              </button>
            </div>
            <input
              type="text"
              data-testid="input-custom-preset-name"
              value={presetNameInput}
              onChange={e => setPresetNameInput(e.target.value)}
              placeholder={t('modular.presetNamePlaceholder')}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs font-semibold outline-none focus:border-sky-500 dark:border-slate-700 dark:bg-slate-950"
            />
            <input
              type="text"
              value={presetSummaryInput}
              onChange={e => setPresetSummaryInput(e.target.value)}
              placeholder={t('modular.presetSummaryPlaceholder')}
              className="w-full rounded-xl border border-slate-200 bg-slate-50 px-3 py-2 text-xs outline-none focus:border-sky-500 dark:border-slate-700 dark:bg-slate-950"
            />
            <div className="flex flex-wrap gap-1.5">
              {PRESET_ICONS.map(ic => (
                <button
                  key={ic}
                  type="button"
                  onClick={() => setPresetIconInput(ic)}
                  className={`flex h-8 w-8 items-center justify-center rounded-lg border transition ${
                    presetIconInput === ic
                      ? 'border-sky-500 bg-sky-500/20 text-sky-600 dark:text-sky-300'
                      : 'border-slate-200 text-slate-500 dark:border-slate-700'
                  }`}
                >
                  <DawIcon name={ic} className="h-4 w-4" />
                </button>
              ))}
            </div>
            <div className="flex justify-end gap-2 pt-2">
              <button
                type="button"
                onClick={() => setSaveModalOpen(false)}
                className="rounded-lg border border-slate-200 px-3 py-1.5 text-xs font-semibold dark:border-slate-700"
              >
                {t('status.cancel')}
              </button>
              <button
                type="button"
                data-testid="btn-confirm-save-preset"
                disabled={!presetNameInput.trim()}
                onClick={handleConfirmSavePreset}
                className="rounded-lg bg-sky-600 px-4 py-1.5 text-xs font-bold text-white hover:bg-sky-500 disabled:opacity-40"
              >
                {t('modular.savePreset')}
              </button>
            </div>
          </div>
        </div>
      )}

      {/* ABC Score Modal */}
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
