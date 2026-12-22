import React, { useEffect, useMemo, useRef, useState } from 'react';
import {
  ArrowRight,
  AudioLines,
  BookOpen,
  CheckCircle2,
  Dice5,
  FileText,
  GripVertical,
  Loader2,
  Mic2,
  Music,
  Settings,
  SlidersHorizontal,
  Sparkles,
  TriangleAlert,
  Wand2,
  X,
  Zap,
} from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardDescription,
  CardHeader,
  CardTitle,
  SegmentedTabs,
  Separator,
} from './components/ui';
import { PixelSeedLock, TapeDeckLoading } from './components/brand';
import { DropZone, InspirationBar, StyleReverseCard, TakeCompareCard } from './components/daw';
import { ReferenceTapePill } from './components/daw/StyleReverseCard';
import {
  DND_MIME_VIBE,
  getDroppedAudioFilePath,
  hasDraggedAudioFiles,
  readDndPayload,
  readDroppedTextFile,
  writeDndPayload,
} from './dndUtils';
import { pickLocalized } from './i18n';
import { DawIcon } from './icons';
import {
  BLOCK_KIND_COLORS,
  createEmptyComposition,
  makeUid,
  parseLyricsIntoStages,
  presetToModular,
  trackToModular,
} from './modularUtils';
import type {
  ActiveReferenceTape,
  AppState,
  CreationMode,
  JobRecord,
  LibraryEntry,
  Locale,
  ModularComposition,
  ModularStage,
  MusicBlock,
  MusicianCompiledResult,
  MusicianPreset,
  ReverseVariationMode,
  StyleReverseAnalyzeOptions,
  StyleReverseInstrumentRole,
  StyleReverseResult,
  StyleReverseVariationResult,
  TrackRecord,
} from './types';

export interface SimpleStudioViewProps {
  state: AppState;
  locale: Locale;
  t: (key: string, vars?: Record<string, string | number>) => string;
  composition: ModularComposition;
  onChangeComposition: (next: ModularComposition) => void;
  onLoadPreset: (preset: MusicianPreset) => void;
  onApplyLibraryEntry: (entry: LibraryEntry) => void;
  onPlayLibraryEntry: (entry: LibraryEntry) => void;
  onGenerate: (payload: Record<string, unknown>) => Promise<void>;
  onOpenProMode: () => void;
  onOpenLibrary: () => void;
  onOpenKnowledge: () => void;
  onOpenSettings: () => void;
  onOpenReverseSettings?: () => void;
  playingId: string | null;
  onPlayTrack: (track: TrackRecord) => void;
  onToggleFavorite: (id: string) => void;
  onRenameTrack: (id: string, title: string) => void;
  onDeleteTrack: (id: string) => void;
  onExportTrack: (track: TrackRecord) => void;
  onLockSeed?: (track: TrackRecord) => void;
  reverseResult?: StyleReverseResult | null;
  reverseInitialMode?: ReverseVariationMode;
  activeReference?: ActiveReferenceTape | null;
  playingRefPath?: string | null;
  reversingAudio?: boolean;
  transcribingCover?: boolean;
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

interface CuratedVibeMeta {
  presetId: string;
  icon: string;
  labelZh: string;
  labelEn: string;
  tagZh: string;
  tagEn: string;
}

const CURATED_VIBES: CuratedVibeMeta[] = [
  {
    presetId: '01-8bit-virtuoso',
    icon: 'gamepad',
    labelZh: '像素冒险 8-bit',
    labelEn: '8-bit Adventure',
    tagZh: '复古游戏',
    tagEn: 'Retro Game',
  },
  {
    presetId: '08-lofi-tokyo-rain',
    icon: 'cloud-rain',
    labelZh: '雨夜专注 Lofi',
    labelEn: 'Rainy Tokyo Lo-fi',
    tagZh: '放松学习',
    tagEn: 'Chill Study',
  },
  {
    presetId: '13-orchestra-epic-symphony',
    icon: 'crown',
    labelZh: '史诗电影交响',
    labelEn: 'Epic Symphony',
    tagZh: '电影配乐',
    tagEn: 'Cinematic',
  },
  {
    presetId: '21-guofeng-vocal-zh',
    icon: 'flower',
    labelZh: '国风抒情女声',
    labelEn: 'Guofeng Ballad',
    tagZh: '古风演唱',
    tagEn: 'Vocal',
  },
  {
    presetId: '23-anime-pop-punk',
    icon: 'flame',
    labelZh: '热血动漫 OP',
    labelEn: 'Anime Pop-Punk',
    tagZh: '高燃青春',
    tagEn: 'High Energy',
  },
  {
    presetId: '25-cafe-jazz-trio',
    icon: 'coffee',
    labelZh: '午后咖啡爵士',
    labelEn: 'Café Jazz Trio',
    tagZh: '惬意微醺',
    tagEn: 'Warm Lounge',
  },
  {
    presetId: '34-cyberpunk-synthwave',
    icon: 'zap',
    labelZh: '霓虹赛博夜驰',
    labelEn: 'Neon Synthwave',
    tagZh: '科幻电子',
    tagEn: 'Retro Sci-Fi',
  },
  {
    presetId: '37-sfx-cinema-boom-braam',
    icon: 'waves',
    labelZh: '电影重击音效',
    labelEn: 'Cinema Boom SFX',
    tagZh: '预告片 SFX',
    tagEn: 'Trailer SFX',
  },
];

const SURPRISE_PROMPTS: Record<CreationMode, Record<Locale, string[]>> = {
  instrumental: {
    'zh-CN': [
      '黄昏的海边小镇，温暖的木吉他与海浪轻拍声，让人卸下疲惫的治愈纯音乐',
      '雨夜东京街头的便利店，微醺的电钢琴、轻柔黑胶噪点与舒缓鼓点',
      '雪夜古堡的告别场景，弦乐渐渐升腾，中段留出孤独而温柔的钢琴独奏',
      '清晨阳光洒满像素农场，欢快灵动的红白机芯片旋律，充满出发的期待感',
      '午夜霓虹高架桥疾驰，复古模拟合成器脉冲低音与充满画面感的电音主旋律',
    ],
    en: [
      'Sunset coastal town with warm acoustic guitar, soft breeze, and healing nostalgic melody',
      'Rainy midnight Tokyo corner cafe with warm Rhodes electric piano and gentle vinyl crackle',
      'Farewell at a snowy castle with sweeping strings and an intimate solo piano turn in the middle',
      'Sunny morning pixel farm adventure with joyful retro chiptune lead and bouncy bassline',
      'Midnight highway drive under neon lights with pulsing analog synth bass and soaring retro lead',
    ],
  },
  vocal: {
    'zh-CN': [
      '温柔治愈的中文流行情歌，清澈女声配合温暖钢琴与木吉他，副歌情绪自然爆发',
      '夏夜晚风中的国风抒情歌，竹笛与古筝轻伴，主歌浅吟低唱，副歌深情荡气回肠',
      '青春热血的日系摇滚动漫主题曲，清亮主唱配失真电吉他，副歌让人忍不住跟着哼唱',
    ],
    en: [
      'Warm indie pop ballad with clear expressive female vocals, intimate piano, and a soaring uplifting chorus',
      'Dreamy neon synth-pop anthem with shimmering keyboards, crisp groove, and catchy dual-chorus hook',
      'Sunlit acoustic folk-pop song with heartfelt vocals, fingerpicked guitar, and warm harmonies',
    ],
  },
  sfx: {
    'zh-CN': [
      '科幻大片预告片震撼低音铜管重击，金属共鸣震颤后干净收尾',
      '高速镜头切换的电影级疾风掠过音效，由远及近瞬间穿耳',
      '奇幻魔法传送门开启的能量脉冲，清脆晶莹的高频闪烁伴随深沉低频涌动',
    ],
    en: [
      'Hollywood sci-fi trailer sub-bass braam impact with metallic resonance and clean tail',
      'Fast cinematic camera transition whoosh sweeping cleanly across stereo field',
      'Fantasy magic portal ignition energy surge with crystalline shimmer and deep low-end swell',
    ],
  },
};

const SIMPLE_VOCAL_TEMPLATES: Record<'zh' | 'en' | 'ja', string> = {
  zh: `[Intro - Soft Piano, Gentle Strings]

[Verse 1 - Tender Vocal, Sparse Accompaniment]
夜风轻拂过安静的窗台
远处灯火像星辰慢慢铺开
旧时光在琴键上轻声徘徊
谁的笑颜仍留在回忆之外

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
  en: `[Intro - Shimmering Synth Arpeggio, Soft Kick]

[Verse 1 - Expressive Lead Vocal, Warm Bass]
City lights are melting into silver rain
Every midnight echo softly calls your name
Reflections dancing on the avenue tonight
Chasing silhouettes beneath the neon light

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
  ja: `[Intro - Bright Guitar Riff, Energetic Piano]

[Verse 1 - Clear Vocal, Driving Rhythm]
青い空の向こうへ走り出すよ
胸の奥で鳴り響くメロディー
昨日までの迷いを風に預けて
新しい朝が今始まるから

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
};

function stagesToLyricsText(stages: ModularStage[]): string {
  const withLyrics = stages.filter((s) => s.lyrics.trim().length > 0);
  if (withLyrics.length === 0) return '';
  return stages
    .filter((s) => s.enabled !== false)
    .map((s) => {
      const header = s.customCue.trim() ? `[${s.tag} - ${s.customCue.trim()}]` : `[${s.tag}]`;
      return s.lyrics.trim() ? `${header}\n${s.lyrics.trim()}` : header;
    })
    .join('\n\n');
}

function snapToNearest(val: number | null | undefined, choices: readonly number[], fallback: number): number {
  if (val == null || !Number.isFinite(val) || val <= 0) return fallback;
  let best = choices[0];
  let bestDiff = Math.abs(val - best);
  for (let i = 1; i < choices.length; i += 1) {
    const diff = Math.abs(val - choices[i]);
    if (diff < bestDiff) {
      best = choices[i];
      bestDiff = diff;
    }
  }
  return best;
}

function normalizeFlatKeyLabel(raw?: string | null): string {
  if (!raw || !raw.trim()) return '';
  return raw
    .trim()
    .replace(/♯/g, '#')
    .replace(/\bBb\b/i, 'B♭')
    .replace(/\bEb\b/i, 'E♭')
    .replace(/\bAb\b/i, 'A♭')
    .replace(/\bDb\b/i, 'C#')
    .replace(/\bGb\b/i, 'F#')
    .replace(/\bD#\b/i, 'E♭')
    .replace(/\bG#\b/i, 'A♭')
    .replace(/\bA#\b/i, 'B♭');
}

function stripLrcTimestamps(raw: string): string {
  return raw
    .split(/\r?\n/)
    .map((line) => line.replace(/\[\d{1,2}:\d{2}(?:[.:]\d{1,3})?\]/g, '').trimEnd())
    .filter((line) => !/^\[(ti|ar|al|by|offset):/i.test(line.trim()))
    .join('\n')
    .trim();
}

function pickDiverseShowcases(entries: LibraryEntry[]): LibraryEntry[] {
  const playable = entries.filter((e) => Boolean(e.audio_local_path || e.audio));
  const pool = playable.length > 0 ? playable : entries;
  const preferredGenres = [
    '8bit-bgm',
    'lofi-chill',
    'cinematic-orchestral',
    'guofeng-traditional',
    'cafe-jazz',
    'sfx-cinema-film',
    'cyberpunk-synthwave',
    'sfx-game-film',
  ];
  const picked: LibraryEntry[] = [];
  const usedIds = new Set<string>();

  for (const gk of preferredGenres) {
    if (picked.length >= 6) break;
    const match =
      pool.find((e) => e.genre_key === gk && e.variant === 'ambient' && !usedIds.has(e.id)) ||
      pool.find((e) => e.genre_key === gk && !usedIds.has(e.id));
    if (match) {
      picked.push(match);
      usedIds.add(match.id);
    }
  }
  for (const entry of pool) {
    if (picked.length >= 6) break;
    if (!usedIds.has(entry.id)) {
      picked.push(entry);
      usedIds.add(entry.id);
    }
  }
  return picked;
}

export function SimpleStudioView({
  state,
  locale,
  t,
  composition,
  onChangeComposition,
  onLoadPreset,
  onApplyLibraryEntry,
  onPlayLibraryEntry,
  onGenerate,
  onOpenProMode,
  onOpenLibrary,
  onOpenKnowledge,
  onOpenSettings,
  onOpenReverseSettings,
  playingId,
  onPlayTrack,
  onToggleFavorite,
  onRenameTrack,
  onDeleteTrack,
  onExportTrack,
  onLockSeed,
  reverseResult,
  reverseInitialMode = 'faithful',
  activeReference = null,
  playingRefPath = null,
  reversingAudio = false,
  transcribingCover = false,
  onAnalyzeReferenceAudio,
  onDismissReverse,
  onPlayReference,
  onSetActiveReference,
  onReopenReverse,
  onClearReference,
  onTranscribeCover,
  onRetakeTrack,
}: SimpleStudioViewProps): React.ReactElement {
  const [dropActive, setDropActive] = useState(false);
  const [audioDropActive, setAudioDropActive] = useState(false);
  const [dropFeedback, setDropFeedback] = useState<string | null>(null);
  const [submitting, setSubmitting] = useState(false);

  const creationMode: CreationMode =
    composition.creationMode || (composition.instrumental ? 'instrumental' : 'vocal');
  const isSfx = creationMode === 'sfx';
  const isVocal = creationMode === 'vocal';

  const derivedLyrics = useMemo(() => stagesToLyricsText(composition.stages), [composition.stages]);
  const [lyricsDraft, setLyricsDraft] = useState<string>(derivedLyrics);
  const localLyricsEditRef = useRef(false);

  useEffect(() => {
    if (localLyricsEditRef.current) {
      localLyricsEditRef.current = false;
      return;
    }
    setLyricsDraft(derivedLyrics);
  }, [composition.stages, derivedLyrics]);

  useEffect(() => {
    if (!dropFeedback) return;
    const timer = setTimeout(() => setDropFeedback(null), 4000);
    return () => clearTimeout(timer);
  }, [dropFeedback]);

  const runningJob: JobRecord | undefined = state.jobs.find(
    (j) =>
      (j.kind === 'generate' || j.kind === 'retake') &&
      (j.status === 'running' || j.status === 'queued'),
  );

  const presetsById = useMemo(() => {
    const map = new Map<string, MusicianPreset>();
    for (const p of state.musician?.presets || []) {
      map.set(p.id, p);
    }
    return map;
  }, [state.musician?.presets]);

  const curatedVibes = useMemo(
    () =>
      CURATED_VIBES.map((meta) => ({
        meta,
        preset: presetsById.get(meta.presetId),
      })).filter((item): item is { meta: CuratedVibeMeta; preset: MusicianPreset } => Boolean(item.preset)),
    [presetsById],
  );

  const showcases = useMemo(
    () => pickDiverseShowcases(state.library.entries),
    [state.library.entries],
  );

  const activeStyleName =
    composition.name.trim() ||
    (composition.basePresetId
      ? (() => {
          const p = presetsById.get(composition.basePresetId);
          return p ? pickLocalized(p.name, locale) : '';
        })()
      : '');

  const hasLoadedStyle = Boolean(
    activeStyleName || composition.globalBlocks.length > 0 || composition.basePresetId,
  );

  const activeVocalLang: 'zh' | 'en' | 'ja' =
    composition.language === 'en' || composition.language === 'ja' || composition.language === 'zh'
      ? composition.language
      : locale === 'zh-CN'
        ? 'zh'
        : 'en';

  const canGenerate =
    Boolean(composition.freePrompt.trim() || hasLoadedStyle) && !runningJob && !submitting;

  function handleModeChange(nextMode: CreationMode) {
    const prevMode = creationMode;
    if (nextMode === prevMode) return;
    const nextIsSfx = nextMode === 'sfx';
    const nextIsVocal = nextMode === 'vocal';
    const enteringOrLeavingSfx = nextIsSfx || prevMode === 'sfx';

    const loadedPreset = composition.basePresetId
      ? presetsById.get(composition.basePresetId)
      : undefined;
    const loadedPresetMode: CreationMode | null = loadedPreset
      ? loadedPreset.creation_mode || (loadedPreset.instrumental ? 'instrumental' : 'vocal')
      : null;
    const hasConflictingPreset = Boolean(
      (loadedPresetMode && loadedPresetMode !== nextMode) ||
        (!loadedPreset && composition.basePresetId && prevMode !== nextMode),
    );
    const shouldResetStyle = enteringOrLeavingSfx || hasConflictingPreset;

    const fresh = createEmptyComposition();
    const defaultStages: ModularStage[] = nextIsSfx
      ? [
          {
            id: makeUid('stg'),
            tag: 'SFX Impact',
            enabled: true,
            blocks: [],
            customCue: 'single crisp one-shot sound effect burst with clean decay',
            lyrics: '',
          },
        ]
      : fresh.stages;

    let nextDuration = composition.duration;
    if (shouldResetStyle) {
      nextDuration = nextIsSfx ? 4 : 60;
    } else if (nextIsSfx) {
      nextDuration = nextDuration && nextDuration <= 8 ? nextDuration : 4;
    } else if (nextDuration !== null && nextDuration <= 10) {
      nextDuration = 60;
    }

    localLyricsEditRef.current = false;

    if (shouldResetStyle) {
      onChangeComposition({
        ...composition,
        basePresetId: null,
        name: '',
        styleEn: '',
        styleZh: '',
        globalBlocks: [],
        bpm: null,
        keyscale: '',
        creationMode: nextMode,
        instrumental: !nextIsVocal,
        duration: nextDuration,
        format: nextIsSfx ? 'wav' : 'mp3',
        takeCount: nextIsSfx ? 4 : 2,
        takeStrategy: nextIsSfx ? 'twin-seeds' : 'safe-vs-creative',
        language: nextIsVocal ? composition.language || (locale === 'zh-CN' ? 'zh' : 'en') : '',
        lockPlanCaption: nextIsSfx,
        abc: nextIsSfx ? false : composition.abc,
        stages: defaultStages,
      });
      return;
    }

    onChangeComposition({
      ...composition,
      creationMode: nextMode,
      instrumental: !nextIsVocal,
      duration: nextDuration,
      format: nextIsSfx ? 'wav' : 'mp3',
      takeCount: nextIsSfx ? 4 : 2,
      takeStrategy: nextIsSfx ? 'twin-seeds' : 'safe-vs-creative',
      language: nextIsVocal ? composition.language || (locale === 'zh-CN' ? 'zh' : 'en') : '',
      lockPlanCaption: nextIsSfx,
    });
  }

  function handleSurpriseMe() {
    const pool = SURPRISE_PROMPTS[creationMode][locale] || SURPRISE_PROMPTS.instrumental.en;
    const others = pool.filter((item) => item !== composition.freePrompt.trim());
    const chosen = others.length > 0
      ? others[Math.floor(Math.random() * others.length)]
      : pool[0];
    if (chosen) {
      onChangeComposition({
        ...composition,
        freePrompt: chosen,
      });
    }
  }

  function handleClearStyle() {
    const fresh = createEmptyComposition();
    onChangeComposition({
      ...fresh,
      creationMode,
      instrumental: !isVocal,
      freePrompt: composition.freePrompt,
      duration: composition.duration,
      language: isVocal ? composition.language : '',
      format: isSfx ? 'wav' : 'mp3',
      takeCount: isSfx ? 4 : 2,
      stages: isVocal ? composition.stages : fresh.stages,
    });
  }

  function handleLyricsChange(nextText: string) {
    localLyricsEditRef.current = true;
    setLyricsDraft(nextText);
    onChangeComposition({
      ...composition,
      creationMode: 'vocal',
      instrumental: false,
      stages: parseLyricsIntoStages(nextText),
    });
  }

  function handleInsertVocalTemplate() {
    const tpl = SIMPLE_VOCAL_TEMPLATES[activeVocalLang] || SIMPLE_VOCAL_TEMPLATES.zh;
    localLyricsEditRef.current = false;
    setLyricsDraft(tpl);
    onChangeComposition({
      ...composition,
      creationMode: 'vocal',
      instrumental: false,
      language: activeVocalLang,
      duration: composition.duration && composition.duration >= 60 ? composition.duration : 120,
      stages: parseLyricsIntoStages(tpl),
    });
  }

  async function handleChooseReferenceAudio() {
    if (reversingAudio) return;
    const picked = await window.aceStudio?.choose('audioFile');
    if (picked) {
      await onAnalyzeReferenceAudio?.(picked);
    }
  }

  function resolveSuggestedBlock(rawValue: string): MusicBlock | null {
    const catalog = state.musician;
    const trimmed = rawValue.trim();
    if (!trimmed || !catalog) return null;
    const low = trimmed.toLowerCase();

    const ens = catalog.ensembles?.find((e) => e.id.toLowerCase() === low);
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

    const modeOpt = catalog.palettes.mode_flavors?.find((m) => m.id.toLowerCase() === low);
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

    const mixingOpt = catalog.palettes.mixing_post?.find((m) => m.en.toLowerCase() === low);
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
      const inst = catalog.palettes.instruments?.[role]?.find((x) => x.en.toLowerCase() === low);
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
      const hit = grp.items?.find((x) => x.en.toLowerCase() === low);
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
    const catalog = state.musician;
    const roles: Array<'lead' | 'harmony' | 'bass' | 'rhythm' | 'texture'> = [
      'lead',
      'harmony',
      'bass',
      'rhythm',
      'texture',
    ];
    if (catalog) {
      for (const r of roles) {
        const hit = catalog.palettes.instruments?.[r]?.find((x) => x.en.toLowerCase() === low);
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
    variation?: StyleReverseVariationResult | null,
  ) {
    const nextMode: CreationMode = res.recommended_mode === 'sfx' ? 'sfx' : 'instrumental';
    const nextIsSfx = nextMode === 'sfx';
    const variationMode: ReverseVariationMode = variation?.variation_mode || 'faithful';
    const matchedPreset = presetId ? presetsById.get(presetId) : undefined;
    const base = matchedPreset
      ? presetToModular(matchedPreset, state.musician, locale)
      : createEmptyComposition();

    const recDur =
      typeof variation?.recommended_duration === 'number' &&
      Number.isFinite(variation.recommended_duration) &&
      variation.recommended_duration > 0
        ? variation.recommended_duration
        : typeof res.recommended_duration === 'number' &&
            Number.isFinite(res.recommended_duration) &&
            res.recommended_duration > 0
          ? res.recommended_duration
          : res.duration_seconds;
    const nextDuration = nextIsSfx
      ? snapToNearest(recDur, [2, 4, 6], 4)
      : typeof variation?.recommended_duration === 'number' &&
          Number.isFinite(variation.recommended_duration) &&
          variation.recommended_duration >= 15
        ? Math.round(variation.recommended_duration)
        : recDur && Number.isFinite(recDur) && recDur >= 15
          ? snapToNearest(recDur, [30, 60, 120], 60)
          : snapToNearest(composition.duration, [30, 60, 120], 60);

    const sourceSections =
      !nextIsSfx && Array.isArray(variation?.suggested_sections) && variation.suggested_sections.length > 0
        ? variation.suggested_sections
        : Array.isArray(res.suggested_sections)
          ? res.suggested_sections
          : [];
    const revSections = sourceSections.filter((s) => s && typeof s.tag === 'string' && s.tag.trim());
    const useReversedStages =
      !nextIsSfx &&
      revSections.length > 0 &&
      (Boolean(variation?.suggested_sections?.length) ||
        !matchedPreset ||
        res.analyzer === 'multimodal+mir' ||
        revSections.length > base.stages.length);
    const resolvedMusicStages: ModularStage[] = useReversedStages
      ? revSections.map((s) => ({
          id: makeUid('stg'),
          tag: s.tag.trim(),
          enabled: true,
          blocks: [],
          customCue: (s.cue || '').trim(),
          lyrics: (s.lyrics || '').trim(),
        }))
      : base.stages.map((s) => ({ ...s, blocks: [...s.blocks] }));

    if (!nextIsSfx && variationMode === 'fresh-twist' && variation?.bridge_solo?.trim()) {
      const soloBlock = buildInstrumentBlock(variation.bridge_solo.trim(), 'lead');
      const bridgeIdx = resolvedMusicStages.findIndex((s) => /bridge|solo|break/i.test(s.tag));
      const targetIdx = bridgeIdx >= 0 ? bridgeIdx : Math.floor(resolvedMusicStages.length / 2);
      if (resolvedMusicStages[targetIdx]) {
        const exists = resolvedMusicStages[targetIdx].blocks.some(
          (b) => b.kind === 'instrument' && b.value.toLowerCase() === soloBlock.value.toLowerCase(),
        );
        if (!exists) {
          resolvedMusicStages[targetIdx] = {
            ...resolvedMusicStages[targetIdx],
            blocks: [...resolvedMusicStages[targetIdx].blocks, soloBlock],
          };
        }
      }
    }

    let nextGlobalBlocks = [...base.globalBlocks];

    if (!nextIsSfx) {
      if (variationMode === 'mashup' && variation?.target_ensemble_id) {
        nextGlobalBlocks = nextGlobalBlocks.filter(
          (b) => b.kind !== 'ensemble' && b.kind !== 'instrument' && b.kind !== 'mixing',
        );
        const ens = state.musician?.ensembles?.find((e) => e.id === variation.target_ensemble_id);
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

      const instrumentRoles: StyleReverseInstrumentRole[] =
        Array.isArray(variation?.detected_instrument_roles) &&
        variation.detected_instrument_roles.length > 0
          ? variation.detected_instrument_roles
          : Array.isArray(res.detected_instrument_roles) && res.detected_instrument_roles.length > 0
            ? res.detected_instrument_roles
            : (variation?.detected_instruments || res.detected_instruments || []).map((name, i) => ({
                name,
                role: i === 0 ? 'lead' : 'harmony',
              }));

      if (instrumentRoles.length > 0) {
        nextGlobalBlocks = nextGlobalBlocks.filter((b) => b.kind !== 'instrument');
        for (const inst of instrumentRoles) {
          if (!inst.name?.trim()) continue;
          const blk = buildInstrumentBlock(inst.name, inst.role);
          const dup = nextGlobalBlocks.some(
            (b) => b.kind === 'instrument' && b.value.toLowerCase() === blk.value.toLowerCase(),
          );
          if (!dup) nextGlobalBlocks.push(blk);
        }
      }
    }

    if (!nextIsSfx && res.suggested_mode && state.musician?.palettes.mode_flavors) {
      const modeOpt = state.musician.palettes.mode_flavors.find(
        (m) => m.id.toLowerCase() === res.suggested_mode.toLowerCase(),
      );
      if (modeOpt) {
        nextGlobalBlocks = [
          ...nextGlobalBlocks.filter((b) => b.kind !== 'mode'),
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

    const blocksToApply = variation?.suggested_blocks?.length
      ? variation.suggested_blocks
      : res.suggested_blocks || [];
    for (const rawBlock of blocksToApply) {
      const resolved = resolveSuggestedBlock(rawBlock);
      if (!resolved) continue;
      if (nextIsSfx && resolved.kind === 'mode') continue;
      if (resolved.kind === 'instrument') continue;
      if (resolved.kind === 'mode') {
        nextGlobalBlocks = [...nextGlobalBlocks.filter((b) => b.kind !== 'mode'), resolved];
        continue;
      }
      const dupInGlobal = nextGlobalBlocks.some(
        (b) => b.kind === resolved.kind && b.value.toLowerCase() === resolved.value.toLowerCase(),
      );
      const dupInStages = resolvedMusicStages.some((s) =>
        s.blocks.some(
          (b) => b.kind === resolved.kind && b.value.toLowerCase() === resolved.value.toLowerCase(),
        ),
      );
      if (dupInGlobal || dupInStages) continue;
      if (
        resolved.kind === 'ensemble' &&
        nextGlobalBlocks.some((b) => b.kind === 'ensemble')
      ) {
        continue;
      }
      nextGlobalBlocks.push(resolved);
    }

    const normalizedKey = normalizeFlatKeyLabel(res.key_label) || base.keyscale || '';
    const fallbackName = res.filename.replace(/\.[^.]+$/, '');
    const resolvedTakeStrategy: 'twin-seeds' | 'safe-vs-creative' = nextIsSfx
      ? 'twin-seeds'
      : variation?.take_strategy || (variationMode === 'faithful' ? 'twin-seeds' : 'safe-vs-creative');
    const resolvedLoopPenalty = nextIsSfx
      ? base.loopPenalty
      : typeof variation?.loop_penalty === 'number' && Number.isFinite(variation.loop_penalty)
        ? variation.loop_penalty
        : resolvedMusicStages.length >= 4
          ? Math.max(base.loopPenalty || 1.15, 1.25)
          : base.loopPenalty;

    localLyricsEditRef.current = false;
    onChangeComposition({
      ...base,
      basePresetId: matchedPreset ? matchedPreset.id : null,
      name: base.name.trim() ? base.name : fallbackName,
      styleEn: variation?.prompt_en || matchedPreset?.style?.en || res.prompt_en || '',
      styleZh: variation?.prompt_zh || matchedPreset?.style?.['zh-CN'] || res.prompt_zh || '',
      globalBlocks: nextGlobalBlocks,
      freePrompt: promptText || (locale === 'zh-CN' ? res.prompt_zh : res.prompt_en) || '',
      creationMode: nextMode,
      instrumental: true,
      duration: nextDuration,
      bpm: nextIsSfx
        ? null
        : typeof res.bpm === 'number' && Number.isFinite(res.bpm) && res.bpm > 0
          ? Math.round(res.bpm)
          : base.bpm || null,
      keyscale: nextIsSfx ? '' : normalizedKey,
      format: nextIsSfx ? 'wav' : 'mp3',
      takeCount: nextIsSfx ? 4 : 2,
      takeStrategy: resolvedTakeStrategy,
      language: '',
      lockPlanCaption: nextIsSfx,
      abc: nextIsSfx ? false : Boolean(variation?.recommended_abc ?? res.recommended_abc ?? base.abc),
      loopPenalty: resolvedLoopPenalty,
      stages: nextIsSfx
        ? matchedPreset
          ? base.stages
          : [
              {
                id: makeUid('stg'),
                tag: 'SFX Impact',
                enabled: true,
                blocks: [],
                customCue: 'single crisp one-shot sound effect burst with clean decay',
                lyrics: '',
              },
            ]
        : resolvedMusicStages,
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
    setDropFeedback(t('reverse.appliedToast', { name: res.filename }));
  }

  async function handleDropOnComposer(e: React.DragEvent) {
    e.preventDefault();
    setDropActive(false);
    setAudioDropActive(false);

    // Read internal DND payload and OS audio path SYNCHRONOUSLY BEFORE any await (DataTransfer clears after event dispatch)
    const payload = readDndPayload(e);
    const audioPath = getDroppedAudioFilePath(e);
    const hasDroppedFiles = Boolean(e.dataTransfer?.files && e.dataTransfer.files.length > 0);

    // 0. OS audio file drop -> Style Reverse
    if (audioPath) {
      await onAnalyzeReferenceAudio?.(audioPath);
      return;
    }

    // 1. OS .txt / .lrc lyrics file drop
    if (hasDroppedFiles) {
      const file = await readDroppedTextFile(e, ['.txt', '.lrc']);
      if (file && file.text.trim()) {
        const cleaned = file.ext === '.lrc' ? stripLrcTimestamps(file.text) : file.text.trim();
        localLyricsEditRef.current = false;
        setLyricsDraft(cleaned);
        onChangeComposition({
          ...composition,
          creationMode: 'vocal',
          instrumental: false,
          language: /[\u4e00-\u9fff]/.test(cleaned)
            ? 'zh'
            : /[\u3040-\u30ff]/.test(cleaned)
              ? 'ja'
              : 'en',
          stages: parseLyricsIntoStages(cleaned),
        });
        setDropFeedback(t('simple.dropLyricsToast', { name: file.name }));
        return;
      }
    }

    // 2. Internal DND payload (Showcase card or Vibe chip)
    if (!payload) return;

    if (payload.type === 'showcase' && typeof payload.entryId === 'string') {
      const entry = state.library.entries.find((item) => item.id === payload.entryId);
      if (entry) {
        onApplyLibraryEntry(entry);
        setDropFeedback(
          t('simple.dropShowcaseToast', { title: pickLocalized(entry.title, locale) }),
        );
      }
      return;
    }

    if (payload.type === 'vibe' && typeof payload.presetId === 'string') {
      const preset = presetsById.get(payload.presetId);
      if (preset) {
        onLoadPreset(preset);
        setDropFeedback(
          t('simple.dropVibeToast', { title: pickLocalized(preset.name, locale) }),
        );
      }
    }
  }

  async function handleSimpleGenerate() {
    if (!canGenerate) return;
    setSubmitting(true);
    try {
      let compiled: MusicianCompiledResult | null = null;
      const shouldCompile =
        composition.globalBlocks.length > 0 ||
        Boolean(composition.basePresetId) ||
        Boolean(composition.styleEn.trim()) ||
        composition.stages.some((s) => s.blocks.length > 0);
      if (shouldCompile) {
        try {
          compiled = await window.aceStudio.call<MusicianCompiledResult>(
            'musician.compileModular',
            {
              composition,
              prompt_lang: 'en',
            },
          );
        } catch {
          compiled = null;
        }
      }

      const opts = compiled?.engine_options || {};
      const prompt = String(
        opts.caption || compiled?.active_prompt || composition.freePrompt,
      ).trim();
      const lyrics = isSfx
        ? ''
        : String(opts.lyrics ?? compiled?.compiled_lyrics ?? (isVocal ? lyricsDraft : ''));
      const title =
        composition.freePrompt.trim().slice(0, 42) ||
        activeStyleName ||
        (isSfx ? 'SFX Asset' : 'Simple Studio Track');

      const payload: Record<string, unknown> = {
        title,
        prompt,
        lyrics,
        creation_mode: creationMode,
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
        language: isVocal ? activeVocalLang : null,
        format: isSfx ? 'wav' : 'mp3',
        seed: composition.seed.trim() ? Number(composition.seed) : null,
        abc: false,
        user_direction: composition.freePrompt.trim(),
        take_count: isSfx ? 4 : 2,
        take_strategy: isSfx ? 'twin-seeds' : 'safe-vs-creative',
        genre_key: isSfx ? 'sfx-cinema-film' : composition.basePresetId || 'simple',
        template_id: composition.basePresetId || null,
      };

      if ((isSfx || composition.lockPlanCaption) && prompt) {
        payload.plan_caption = prompt;
        payload.plan_caption_prompt = true;
      }

      await onGenerate(payload);
    } finally {
      setSubmitting(false);
    }
  }

  const normalizedLibPlayingId = playingId ? playingId.replace(/^lib:/, '') : null;

  const durationPills: Array<{ label: string; value: number | null }> = isSfx
    ? [
        { label: '2s', value: 2 },
        { label: '4s', value: 4 },
        { label: '6s', value: 6 },
      ]
    : [
        { label: t('simple.duration30'), value: 30 },
        { label: t('simple.duration60'), value: 60 },
        { label: t('simple.duration120'), value: 120 },
        { label: t('simple.durationAuto'), value: null },
      ];

  const promptPlaceholder = isSfx
    ? t('simple.promptPlaceholderSfx')
    : isVocal
      ? t('simple.promptPlaceholderVocal')
      : t('simple.promptPlaceholder');

  const progressPct =
    runningJob?.progress?.rendered_seconds && runningJob?.progress?.target_seconds
      ? Math.min(
          100,
          Math.round(
            (runningJob.progress.rendered_seconds / runningJob.progress.target_seconds) * 100,
          ),
        )
      : null;

  return (
    <div className="flex-1 overflow-y-auto px-5 py-5" data-testid="simple-studio-view">
      <div className="mx-auto max-w-7xl space-y-5">
        <div className="grid grid-cols-1 gap-5 lg:grid-cols-[minmax(0,1.2fr)_minmax(340px,0.8fr)]">
          {/* LEFT COLUMN: Beginner-Friendly Composer + Showcases */}
          <div className="space-y-4">
            <DropZone
              testId="simple-drop-zone"
              active={dropActive}
              hint={audioDropActive ? t('reverse.dropHint') : t('dnd.dropHere')}
              onDragOver={(e) => {
                e.preventDefault();
                e.dataTransfer.dropEffect = 'copy';
                const hasAudio = hasDraggedAudioFiles(e);
                if (hasAudio !== audioDropActive) setAudioDropActive(hasAudio);
                if (!dropActive) setDropActive(true);
              }}
              onDragLeave={(e) => {
                if (!e.currentTarget.contains(e.relatedTarget as Node | null)) {
                  setDropActive(false);
                  setAudioDropActive(false);
                }
              }}
              onDrop={handleDropOnComposer}
            >
              <Card className="overflow-hidden">
                <CardHeader className="pb-4">
                  <div className="flex flex-wrap items-start justify-between gap-3">
                    <div className="space-y-1">
                      <CardTitle className="text-base">{t('simple.title')}</CardTitle>
                      <CardDescription>{t('simple.subtitle')}</CardDescription>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <Button
                        variant="outline"
                        size="xs"
                        data-testid="btn-simple-reverse-audio"
                        disabled={Boolean(reversingAudio)}
                        onClick={handleChooseReferenceAudio}
                      >
                        {reversingAudio ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <AudioLines className="h-3.5 w-3.5" />
                        )}
                        <span>{t('reverse.button')}</span>
                      </Button>
                      <Button variant="ghost" size="xs" onClick={onOpenKnowledge}>
                        <BookOpen className="h-3.5 w-3.5" />
                        <span>{t('simple.openKnowledge')}</span>
                      </Button>
                    </div>
                  </div>

                  {/* 3-Way Creation Mode Tabs */}
                  <div className="pt-2">
                    <SegmentedTabs<CreationMode>
                      value={creationMode}
                      onValueChange={handleModeChange}
                      items={[
                        {
                          value: 'instrumental',
                          label: (
                            <span className="inline-flex items-center gap-1.5">
                              <Music className="h-3.5 w-3.5" />
                              {t('simple.modeInstrumental')}
                            </span>
                          ),
                          testId: 'simple-mode-instrumental',
                        },
                        {
                          value: 'vocal',
                          label: (
                            <span className="inline-flex items-center gap-1.5">
                              <Mic2 className="h-3.5 w-3.5" />
                              {t('simple.modeVocal')}
                            </span>
                          ),
                          testId: 'simple-mode-vocal',
                        },
                        {
                          value: 'sfx',
                          label: (
                            <span className="inline-flex items-center gap-1.5">
                              <Zap className="h-3.5 w-3.5" />
                              {t('simple.modeSfx')}
                            </span>
                          ),
                          testId: 'simple-mode-sfx',
                        },
                      ]}
                    />
                  </div>
                </CardHeader>

                <CardContent className="space-y-5">
                  {/* Drop Toast Feedback */}
                  {dropFeedback && (
                    <div
                      data-testid="simple-drop-feedback"
                      className="flex items-center justify-between gap-2 rounded-lg border border-emerald-500/30 bg-emerald-500/10 px-3 py-2 text-xs font-medium text-emerald-700 dark:text-emerald-300"
                    >
                      <span className="inline-flex items-center gap-1.5">
                        <CheckCircle2 className="h-3.5 w-3.5 shrink-0" />
                        <span>{dropFeedback}</span>
                      </span>
                      <button
                        type="button"
                        onClick={() => setDropFeedback(null)}
                        className="rounded p-0.5 hover:bg-emerald-500/15"
                      >
                        <X className="h-3 w-3" />
                      </button>
                    </div>
                  )}

                  {/* Reference Audio Style Reverse Analyzing Indicator */}
                  {reversingAudio && !reverseResult && (
                    <div
                      data-testid="simple-reversing-indicator"
                      className="flex items-center gap-2 rounded-lg border border-border bg-muted/50 px-3 py-2 text-xs font-medium text-foreground"
                    >
                      <Loader2 className="h-3.5 w-3.5 shrink-0 animate-spin text-primary" />
                      <span>{t('reverse.analyzing')}</span>
                    </div>
                  )}

                  {/* Reversed Style Analysis Card */}
                  {reverseResult && (
                    <StyleReverseCard
                      result={reverseResult}
                      lang={locale}
                      t={t}
                      catalog={state.musician}
                      initialMode={reverseInitialMode}
                      simpleMode
                      loadingMultimodal={Boolean(reversingAudio)}
                      transcribingCover={Boolean(transcribingCover)}
                      multimodalEnabled={Boolean(
                        (state.settings?.style_reverse_enabled
                          ? state.settings.style_reverse_enabled['openai-compatible']
                          : true) &&
                          state.settings?.style_reverse_api_base?.trim() &&
                          state.settings?.style_reverse_model?.trim(),
                      )}
                      reverseCapabilities={state.setup.reverse_capabilities ?? null}
                      isPlayingReference={Boolean(
                        playingRefPath && playingRefPath === reverseResult.source_path,
                      )}
                      onPlayReference={onPlayReference}
                      onApplyStyle={handleApplyReverseStyle}
                      onTranscribeCover={
                        onTranscribeCover
                          ? (audioPath) => {
                              void onTranscribeCover(audioPath);
                            }
                          : undefined
                      }
                      onReanalyzeMultimodal={
                        onAnalyzeReferenceAudio
                          ? (audioPath) => {
                              void onAnalyzeReferenceAudio(audioPath, {
                                useMultimodal: true,
                                providerOverride: 'openai-compatible',
                              });
                            }
                          : undefined
                      }
                      onReanalyzeWithCli={
                        onAnalyzeReferenceAudio
                          ? (audioPath, cliId) => {
                              void onAnalyzeReferenceAudio(audioPath, {
                                providerOverride: 'cli',
                                cliOverride:
                                  cliId === 'agy' || cliId === 'claude' || cliId === 'codex'
                                    ? cliId
                                    : 'auto',
                              });
                            }
                          : undefined
                      }
                      onOpenReverseSettings={onOpenReverseSettings}
                      onDismiss={() => onDismissReverse?.()}
                    />
                  )}

                  {/* Active Reference Tape Pill (when StyleReverseCard is collapsed after apply) */}
                  {activeReference && !reverseResult && (
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <ReferenceTapePill
                        reference={activeReference}
                        lang={locale}
                        t={t}
                        isPlaying={Boolean(
                          playingRefPath && playingRefPath === activeReference.sourcePath,
                        )}
                        onPlayReference={onPlayReference}
                        onReopenReverse={onReopenReverse}
                        onClearReference={onClearReference}
                      />
                    </div>
                  )}

                  {/* Main Prompt Textarea */}
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <label
                        htmlFor="simple-prompt-textarea"
                        className="text-xs font-semibold text-foreground"
                      >
                        {t('simple.promptLabel')}
                      </label>
                      <div className="flex items-center gap-2">
                        {composition.seed.trim() && (
                          <Badge
                            variant="outline"
                            data-testid="simple-locked-seed-badge"
                            className="gap-1.5 border-[#4ADE80]/50 bg-[#4ADE80]/10 pr-1 font-mono text-[10.5px] text-[#15803d] dark:text-[#4ADE80]"
                          >
                            <PixelSeedLock locked size={11} />
                            <span>#{composition.seed.trim()}</span>
                            <button
                              type="button"
                              onClick={() => onChangeComposition({ ...composition, seed: '' })}
                              className="rounded p-0.5 text-muted-foreground hover:bg-background hover:text-foreground cursor-pointer"
                              aria-label="Clear Seed Lock"
                            >
                              <X className="h-2.5 w-2.5" />
                            </button>
                          </Badge>
                        )}
                        {hasLoadedStyle && activeStyleName && (
                          <Badge variant="secondary" className="gap-1.5 pr-1">
                            <Sparkles className="h-3 w-3" />
                            <span>
                              {t('simple.activeStyle')}: {activeStyleName}
                            </span>
                            <button
                              type="button"
                              data-testid="btn-simple-clear-style"
                              onClick={handleClearStyle}
                              title={t('simple.clearStyle')}
                              className="ml-0.5 inline-flex items-center gap-0.5 rounded px-1 py-0.5 text-[10px] text-muted-foreground hover:bg-background hover:text-foreground cursor-pointer"
                            >
                              <X className="h-2.5 w-2.5" />
                              <span>{t('simple.clearStyle')}</span>
                            </button>
                          </Badge>
                        )}
                        <Button
                          variant="outline"
                          size="xs"
                          data-testid="btn-simple-surprise"
                          onClick={handleSurpriseMe}
                        >
                          <Dice5 className="h-3.5 w-3.5" />
                          <span>{t('simple.surpriseMe')}</span>
                        </Button>
                      </div>
                    </div>

                    <textarea
                      id="simple-prompt-textarea"
                      data-testid="simple-prompt-input"
                      rows={3}
                      value={composition.freePrompt}
                      onChange={(e) =>
                        onChangeComposition({
                          ...composition,
                          freePrompt: e.target.value,
                        })
                      }
                      placeholder={promptPlaceholder}
                      className="w-full resize-none rounded-lg border border-input bg-background px-3.5 py-2.5 text-sm leading-relaxed text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                    />
                  </div>

                  {/* Quick Vibe / Scene Chips (Click or Drag) */}
                  <div className="space-y-2">
                    <div className="flex items-center justify-between gap-2">
                      <span className="text-xs font-semibold text-foreground">
                        {t('simple.vibesTitle')}
                      </span>
                      <span className="text-[11px] text-muted-foreground">
                        {t('dnd.dropHint')}
                      </span>
                    </div>

                    <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
                      {curatedVibes.map(({ meta, preset }) => {
                        const selected = composition.basePresetId === preset.id;
                        return (
                          <button
                            key={preset.id}
                            type="button"
                            draggable
                            data-testid={`simple-vibe-${preset.id}`}
                            onDragStart={(e) =>
                              writeDndPayload(
                                e,
                                DND_MIME_VIBE,
                                { type: 'vibe', presetId: preset.id },
                                'copy',
                              )
                            }
                            onClick={() => onLoadPreset(preset)}
                            className={`group flex items-center gap-2 rounded-lg border px-2.5 py-2 text-left transition-all cursor-grab active:cursor-grabbing ${
                              selected
                                ? 'border-primary bg-primary/10 text-foreground ring-1 ring-primary/30'
                                : 'border-border bg-card text-foreground hover:border-foreground/30 hover:bg-accent/50'
                            }`}
                          >
                            <GripVertical className="h-3.5 w-3.5 shrink-0 text-muted-foreground/50 group-hover:text-foreground" />
                            <DawIcon
                              name={meta.icon}
                              className="h-4 w-4 shrink-0 text-foreground/80"
                            />
                            <div className="min-w-0 flex-1">
                              <div className="truncate text-xs font-semibold">
                                {locale === 'zh-CN' ? meta.labelZh : meta.labelEn}
                              </div>
                              <div className="truncate text-[10px] text-muted-foreground">
                                {locale === 'zh-CN' ? meta.tagZh : meta.tagEn}
                              </div>
                            </div>
                          </button>
                        );
                      })}
                    </div>
                  </div>

                  {/* Simple Duration Pills */}
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <span className="text-xs font-semibold text-foreground">
                      {t('simple.durationLabel')}
                    </span>
                    <div className="flex flex-wrap items-center gap-1.5">
                      {durationPills.map((pill) => {
                        const active = composition.duration === pill.value;
                        return (
                          <Button
                            key={String(pill.value)}
                            variant={active ? 'default' : 'outline'}
                            size="xs"
                            data-testid={`simple-duration-${pill.value ?? 'auto'}`}
                            onClick={() =>
                              onChangeComposition({
                                ...composition,
                                duration: pill.value,
                              })
                            }
                          >
                            {pill.label}
                          </Button>
                        );
                      })}
                    </div>
                  </div>

                  {/* Conditional Lyrics Box (ONLY visible in vocal mode) */}
                  {isVocal && (
                    <div
                      data-testid="simple-lyrics-panel"
                      className="space-y-2.5 rounded-lg border border-border bg-muted/40 p-3.5"
                    >
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <div className="flex items-center gap-2">
                          <FileText className="h-3.5 w-3.5 text-muted-foreground" />
                          <span className="text-xs font-semibold text-foreground">
                            {t('simple.lyricsLabel')}
                          </span>
                        </div>
                        <div className="flex flex-wrap items-center gap-1.5">
                          {(['zh', 'en', 'ja'] as const).map((langCode) => (
                            <Button
                              key={langCode}
                              variant={activeVocalLang === langCode ? 'default' : 'outline'}
                              size="xs"
                              data-testid={`simple-lang-${langCode}`}
                              onClick={() =>
                                onChangeComposition({
                                  ...composition,
                                  language: langCode,
                                })
                              }
                            >
                              {langCode === 'zh'
                                ? t('simple.langZh')
                                : langCode === 'en'
                                  ? t('simple.langEn')
                                  : t('simple.langJa')}
                            </Button>
                          ))}
                          <Button
                            variant="secondary"
                            size="xs"
                            data-testid="btn-simple-lyrics-template"
                            onClick={handleInsertVocalTemplate}
                          >
                            <Wand2 className="h-3 w-3" />
                            <span>{t('simple.insertTemplate')}</span>
                          </Button>
                        </div>
                      </div>

                      <textarea
                        data-testid="simple-lyrics-input"
                        rows={6}
                        value={lyricsDraft}
                        onChange={(e) => handleLyricsChange(e.target.value)}
                        placeholder={t('simple.lyricsPlaceholder')}
                        className="w-full resize-y rounded-lg border border-input bg-background px-3 py-2 text-xs leading-relaxed text-foreground placeholder:text-muted-foreground focus:outline-none focus:ring-2 focus:ring-ring"
                      />
                    </div>
                  )}

                  {/* Engine Status Notice (when local engine not yet running) */}
                  {!state.setup.ready_to_generate && (
                    <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg border border-amber-500/30 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-800 dark:text-amber-300">
                      <span className="inline-flex items-center gap-2">
                        <TriangleAlert className="h-4 w-4 shrink-0" />
                        <span>{t('simple.engineNotReady')}</span>
                      </span>
                      <Button variant="outline" size="xs" onClick={onOpenSettings}>
                        <Settings className="h-3 w-3" />
                        <span>{t('simple.openSettings')}</span>
                      </Button>
                    </div>
                  )}

                  {/* Primary Generate CTA */}
                  <Button
                    variant="default"
                    size="lg"
                    data-testid="btn-simple-generate"
                    disabled={!canGenerate}
                    onClick={handleSimpleGenerate}
                    className="w-full text-sm font-semibold"
                  >
                    {runningJob || submitting ? (
                      <>
                        <Loader2 className="h-4 w-4 animate-spin" />
                        <span>{t('simple.generating')}</span>
                      </>
                    ) : (
                      <>
                        <Sparkles className="h-4 w-4" />
                        <span>
                          {isSfx ? t('simple.generateSfx') : t('simple.generateMusic')}
                        </span>
                      </>
                    )}
                  </Button>

                  <Separator />

                  {/* Progressive Disclosure Footer Link */}
                  <div className="flex flex-wrap items-center justify-between gap-2 rounded-lg bg-muted/50 px-3.5 py-2.5">
                    <span className="text-xs text-muted-foreground">
                      {t('simple.proFooterPrompt')}
                    </span>
                    <Button
                      variant="outline"
                      size="sm"
                      data-testid="btn-switch-to-pro"
                      onClick={onOpenProMode}
                    >
                      <SlidersHorizontal className="h-3.5 w-3.5" />
                      <span>{t('simple.switchToPro')}</span>
                      <ArrowRight className="h-3.5 w-3.5" />
                    </Button>
                  </div>
                </CardContent>
              </Card>
            </DropZone>

            {/* Inline Showcase Audition & Drag-to-Load Bar */}
            {showcases.length > 0 && (
              <InspirationBar
                entries={showcases}
                locale={locale}
                playingId={normalizedLibPlayingId}
                onPlay={onPlayLibraryEntry}
                onLoad={onApplyLibraryEntry}
                title={t('simple.showcaseTitle')}
                dragHint={t('dnd.dragToApply')}
                loadLabel={t('library.useTemplate')}
                listenLabel={t('musician.audition')}
                stopLabel={locale === 'zh-CN' ? '暂停' : 'Pause'}
                browseAllLabel={t('simple.browseAllLibrary')}
                onBrowseAll={onOpenLibrary}
              />
            )}
          </div>

          {/* RIGHT COLUMN: Live Job Progress + My Generated Works */}
          <div className="space-y-4 lg:sticky lg:top-0 lg:self-start">
            {runningJob && (
              <Card data-testid="simple-active-job" className="border-[#4ADE80]/45">
                <CardHeader className="pb-3">
                  <div className="flex items-center gap-3">
                    <TapeDeckLoading
                      scale={1.5}
                      mode="generating"
                      label={runningJob.label || t('studio.activeJob')}
                    />
                    <div className="min-w-0 flex-1">
                      <div className="flex items-center justify-between gap-2">
                        <CardTitle className="truncate text-sm">
                          {runningJob.label || t('studio.activeJob')}
                        </CardTitle>
                        <Badge variant="success" className="shrink-0">
                          {t('status.running')}
                        </Badge>
                      </div>
                      <CardDescription className="mt-1">
                        {runningJob.message || t('simple.generatingJob')}
                      </CardDescription>
                    </div>
                  </div>
                </CardHeader>
                {progressPct !== null && (
                  <CardContent className="pt-0">
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-muted">
                      <div
                        className="h-full rounded-full bg-[#4ADE80] transition-all duration-300"
                        style={{ width: `${progressPct}%` }}
                      />
                    </div>
                  </CardContent>
                )}
              </Card>
            )}

            <Card>
              <CardHeader className="pb-3">
                <div className="flex items-center justify-between gap-2">
                  <CardTitle className="text-sm">{t('simple.myWorks')}</CardTitle>
                  <Badge variant="outline">
                    {t('simple.worksCount', { count: state.tracks.length })}
                  </Badge>
                </div>
              </CardHeader>

              <CardContent className="space-y-3">
                {state.tracks.length === 0 ? (
                  <div
                    data-testid="simple-empty-works"
                    className="flex flex-col items-center justify-center rounded-xl border border-dashed border-border bg-muted/30 px-5 py-10 text-center"
                  >
                    <div className="mb-3 flex h-10 w-10 items-center justify-center rounded-full bg-secondary text-secondary-foreground">
                      <Sparkles className="h-5 w-5" />
                    </div>
                    <h4 className="text-sm font-semibold text-foreground">
                      {t('simple.emptyTitle')}
                    </h4>
                    <p className="mt-1.5 max-w-xs text-xs leading-relaxed text-muted-foreground">
                      {t('simple.emptyDesc')}
                    </p>
                  </div>
                ) : (
                  <div className="space-y-2.5">
                    {state.tracks.map((track, idx) => {
                      const isThisActive =
                        playingId === track.id || playingId === `track:${track.id}`;
                      return (
                        <div key={track.id} data-testid={`simple-track-card-${idx}`}>
                          <TakeCompareCard
                            track={track}
                            isPlaying={isThisActive}
                            isActive={isThisActive}
                            locale={locale}
                            t={t}
                            onPlay={() => onPlayTrack(track)}
                            onToggleFavorite={() => onToggleFavorite(track.id)}
                            onRename={(newTitle) => onRenameTrack(track.id, newTitle)}
                            onExport={() => onExportTrack(track)}
                            onDelete={() => onDeleteTrack(track.id)}
                            onRetake={onRetakeTrack}
                            onLockSeed={onLockSeed}
                            onUseAsStyleRef={
                              onAnalyzeReferenceAudio
                                ? (tr) => {
                                    void onAnalyzeReferenceAudio(tr.audio_path);
                                  }
                                : undefined
                            }
                            seedLocked={
                              track.seed != null &&
                              composition.seed.trim() === String(track.seed)
                            }
                            onOpenInPro={() => {
                              onChangeComposition(trackToModular(track, false));
                              onOpenProMode();
                            }}
                            labels={{
                              play: locale === 'zh-CN' ? '播放' : 'Play',
                              pause: locale === 'zh-CN' ? '暂停' : 'Pause',
                              export: t('studio.export'),
                              delete: t('studio.delete'),
                              openInPro: t('simple.tweakInPro'),
                              retake: t('retake.button'),
                              lockSeed: t('studio.lockSeed'),
                              useAsStyleRef: t('reverse.useAsStyleRef'),
                              sfxReady: locale === 'zh-CN' ? '剪辑直用 SFX' : 'NLE-Ready SFX',
                              score: 'ABC',
                            }}
                          />
                        </div>
                      );
                    })}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>
        </div>
      </div>
    </div>
  );
}
