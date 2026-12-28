import type { CreationMode, LibraryEntry, Locale } from '../types';

export interface CuratedVibeMeta {
  presetId: string;
  icon: string;
  labelZh: string;
  labelEn: string;
  tagZh: string;
  tagEn: string;
}

export const CURATED_VIBES: CuratedVibeMeta[] = [
  {
    presetId: '57-guofeng-changan-loop',
    icon: 'swords',
    labelZh: '国风游戏循环 BGM',
    labelEn: 'Guofeng Game Loop',
    tagZh: '游戏 BGM',
    tagEn: 'Game BGM',
  },
  {
    presetId: '01-8bit-virtuoso',
    icon: 'gamepad',
    labelZh: '像素冒险 8-bit',
    labelEn: '8-bit Adventure',
    tagZh: '复古芯片',
    tagEn: 'Retro Chip',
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

export const SURPRISE_PROMPTS: Record<CreationMode, Record<Locale, string[]>> = {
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

export const LYRICS_TEMPLATES: Record<'zh' | 'en' | 'ja', string> = {
  zh: `[Intro - Soft Piano, Gentle Strings]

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
  en: `[Intro - Shimmering Synth Arpeggio, Soft Kick]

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
  ja: `[Intro - Bright Guitar Riff, Energetic Piano]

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
};

/** Playable showcases for the example list, one per genre first. */
export function pickDiverseShowcases(entries: LibraryEntry[]): LibraryEntry[] {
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
