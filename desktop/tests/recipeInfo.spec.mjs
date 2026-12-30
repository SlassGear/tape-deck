import { test, expect } from '@playwright/test';
import {
  findDurationFormSuggestion,
  isAdvisoryStructureHealth,
  parseAbcSections,
  quickDurationFit,
  recipeChanges,
  visibleStructureHealth,
} from '../ui/studio/recipeInfo.ts';
import {
  applyBlueprintToComposition,
  createEmptyComposition,
  findPresetAndVariant,
  libraryEntryToModular,
  planStageMigration,
  presetAudioKey,
  presetToModular,
  resolvePresetVariant,
  trackToModular,
} from '../ui/modularUtils.ts';
import {
  applyPresetStyle,
  clearStyle,
  emptyComposition,
  normalizeComposition,
  quickStyle,
  setLyrics,
  withTakeSeed,
} from '../ui/studio/compositionOps.ts';
import { applyReverseStyle, trimReversePrompt } from '../ui/studio/reverseOps.ts';
import {
  QUALITY_TIERS,
  SAMPLER_DEFAULT_STEPS,
  changedSettings,
  countModifiedBasics,
  isBasicParamModified,
  isChiptuneComposition,
  isGroupModified,
  qualityTierOf,
  resetSettings,
  resolveEffectiveHissyfilter,
  settingIgnoredReason,
  settingValueLabel,
  settingsBaseline,
} from '../ui/studio/settingsMeta.ts';

test.describe('parseAbcSections unit tests', () => {
  test('multi-voice chord deduplication prefers Vocal and avoids doubling chords', () => {
    const abc = [
      'X:1',
      'M:4/4',
      'L:1/4',
      'Q:1/4=120',
      'V: Vocal clef=treble name="Vocal"',
      'V: Ins clef=treble name="Ins"',
      'K:Dm',
      '% Intro',
      'V: Ins',
      '"Dm" d2 a2 | "Bb" f2 d2 |',
      'V: Vocal',
      '"Dm" z4 | "C" z4 | "Bb" z4 | "A7" z4 |',
      '% Chorus',
      'V: Vocal',
      '"Dm" d4 | "C" c4 |',
      'V: Ins',
      '"Dm" d4 | "C" c4 |',
    ].join('\n');

    const sections = parseAbcSections(abc, 16);
    expect(sections).toHaveLength(2);
    expect(sections[0].name).toBe('Intro');
    expect(sections[0].chords).toEqual(['Dm', 'C', 'Bb', 'A7']);
    expect(sections[1].name).toBe('Chorus');
    expect(sections[1].chords).toEqual(['Dm', 'C']);
  });

  test('multi-voice without Vocal picks first voice carrying chords (no duplication)', () => {
    const abc = [
      'X:1',
      'M:4/4',
      'L:1/4',
      'Q:1/4=120',
      'V: 1 name="Lead"',
      'V: 2 name="Harmony"',
      'K:C',
      '% Theme A',
      'V: 1',
      '"C" c2 e2 | "G" d2 B2 | "Am" c2 A2 | "F" F2 A2 |',
      'V: 2',
      '"C" e2 g2 | "G" g2 d2 | "Am" e2 c2 | "F" A2 c2 |',
    ].join('\n');

    const sections = parseAbcSections(abc, 8);
    expect(sections).toHaveLength(1);
    expect(sections[0].chords).toEqual(['C', 'G', 'Am', 'F']);
  });

  test('indented % comments and lowercase k: do not shift section chord indices', () => {
    const abc = [
      'X:1',
      'T:Test',
      'k:not a real key header',
      'M:4/4',
      'L:1/4',
      'Q:1/4=120',
      'K:C',
      '% Intro',
      '   % indented comment should NOT start a new section',
      '"C" c4 | "G" g4 |',
      '% Chorus',
      '  % another indented comment',
      '"Am" a4 | "F" f4 |',
    ].join('\n');

    const sections = parseAbcSections(abc, 8);
    expect(sections).toHaveLength(2);
    expect(sections[0].name).toBe('Intro');
    expect(sections[0].chords).toEqual(['C', 'G']);
    expect(sections[1].name).toBe('Chorus');
    expect(sections[1].chords).toEqual(['Am', 'F']);
  });

  test('preserves % inside double-quoted strings and strips trailing % comments outside quotes', () => {
    const abc = [
      'X:1',
      'M:4/4',
      'L:1/4',
      'Q:1/4=120',
      'K:Dm',
      '% Verse',
      '"50% swing" "Dm7" d4 | "G7sus4" g4 | % "F#m" ignored comment chord',
    ].join('\n');

    const sections = parseAbcSections(abc, 4);
    expect(sections).toHaveLength(1);
    expect(sections[0].chords).toEqual(['Dm7', 'G7sus4']);
  });

  test('accepts extended chord symbols G7sus4, A9sus4, C6/9, Bm7(b5), Cm(maj7), C6/9/G', () => {
    const abc = [
      'X:1',
      'M:4/4',
      'L:1/4',
      'Q:1/4=120',
      'K:C',
      '% Bridge',
      '"G7sus4" g4 | "A9sus4" a4 | "C6/9" c4 | "Bm7(b5)" b4 | "Cm(maj7)" c4 | "C6/9/G" c4 |',
    ].join('\n');

    const sections = parseAbcSections(abc, 12);
    expect(sections).toHaveLength(1);
    expect(sections[0].chords).toEqual(['G7sus4', 'A9sus4', 'C6/9', 'Bm7(b5)', 'Cm(maj7)', 'C6/9/G']);
  });
});

test.describe('modularUtils V7.2 regression unit tests', () => {
  test('libraryEntryToModular preserves form_method, loop_mode, loopPenalty, abc, and resolves draftLyrics', () => {
    const catalog = {
      count: 1,
      categories: [],
      palettes: {
        instruments: { lead: [], harmony: [], bass: [], rhythm: [], texture: [] },
        emotions: [],
        dynamic_arcs: [],
        atmospheres: [],
        mixing_post: [],
      },
      draft_lyrics_templates: [
        {
          id: 'guofeng-battle-6',
          name: { 'zh-CN': '国风战曲', en: 'Guofeng Battle' },
          summary: { 'zh-CN': '摘要', en: 'Summary' },
          language: 'zh',
          recommended_duration: 100,
          lyrics: '[Intro]\n\n[Verse 1]\n黑云压城铁马破霜来',
        },
      ],
      presets: [
        {
          id: '56-guofeng-battle-anthem',
          category: 'world',
          name: { 'zh-CN': '破阵长歌', en: 'Battlefield Anthem' },
          summary: { 'zh-CN': '', en: '' },
          accent: '#dc2626',
          style: { 'zh-CN': '', en: '' },
          instruments: { lead: [], harmony: [], bass: [], rhythm: [], texture: [] },
          emotion: { 'zh-CN': '', en: '' },
          dynamic_arc: { 'zh-CN': '', en: '' },
          atmosphere: { 'zh-CN': '', en: '' },
          mixing_post: [],
          instrumental: true,
          vocal_style: { 'zh-CN': '', en: '' },
          language: '',
          bpm: 136,
          keyscale: 'D minor',
          timesignature: 4,
          duration: 100,
          seed: 7802,
          abc: true,
          lock_plan_caption: false,
          sections: [],
          form_method: 'vocal-score-transfer',
          draft_lyrics_template_id: 'guofeng-battle-6',
          loop_penalty: 1.25,
        },
      ],
    };

    const comp = libraryEntryToModular(
      {
        id: '56-guofeng-battle-anthem',
        revision: 1,
        kind: 'showcase',
        genre_index: 18,
        genre_key: 'guofeng-battle',
        genre: { 'zh-CN': '国风', en: 'Guofeng' },
        title: { 'zh-CN': '破阵长歌', en: 'Battlefield Anthem' },
        summary: { 'zh-CN': '', en: '' },
        accent: '#dc2626',
        variant: 'custom',
        tags: [],
        prompt: 'Epic guofeng battle',
        lyrics: '',
        instrumental: true,
        duration: 100,
        author: 'SG-03',
        license: 'MIT',
        source: 'bundled',
        audio_ready: true,
        preset_id: '56-guofeng-battle-anthem',
        form_method: 'vocal-score-transfer',
      },
      'zh-CN',
      catalog,
    );

    expect(comp.instrumentalStrategy).toBe('vocal-score-transfer');
    expect(comp.abc).toBe(true);
    expect(comp.loopMode).toBe(false);
    expect(comp.loopPenalty).toBe(1.25);
    expect(comp.draftLyrics).toContain('黑云压城铁马破霜来');
  });

  test('applyBlueprintToComposition clears loopMode and restores 1.18 penalty on non-loop blueprint', () => {
    const start = { ...createEmptyComposition(), loopMode: true, loopPenalty: 1.18 };
    const next = applyBlueprintToComposition(start, {
      id: 'epic-cinematic',
      mode: 'instrumental',
      icon: 'crown',
      accent: '#fff',
      name: { 'zh-CN': '史诗', en: 'Epic' },
      summary: { 'zh-CN': '', en: '' },
      recommended_duration: 90,
      min_duration: 60,
      max_duration: 120,
      stages: [{ tag: 'Intro', cue: '', lyrics: '' }],
    });
    expect(next.loopMode).toBe(false);
    expect(next.loopPenalty).toBe(1.25);
  });

  test('trackToModular sets loopPenalty 1.18 when track.loop_mode is true and abc matches score presence', () => {
    const comp = trackToModular({
      id: 'trk-loop',
      title: 'Loop BGM',
      prompt: 'Game loop',
      lyrics: '',
      instrumental: true,
      genre_key: 'game-retro',
      audio_path: '/tmp/a.mp3',
      filename: 'a.mp3',
      format: 'mp3',
      duration: 50,
      loop_mode: true,
      created_at: new Date().toISOString(),
    });
    expect(comp.loopMode).toBe(true);
    expect(comp.loopPenalty).toBe(1.18);
    expect(comp.abc).toBe(false);
    expect(comp.sampler).toBe('midpoint');
    expect(comp.steps).toBe(16);
    expect(comp.hissyfilter).toBeUndefined();
  });
});

test.describe('V7.4 quality defaults, quality tiers, baseStageCues & structure health unit tests', () => {
  const t = (key) => key;

  test('createEmptyComposition vs emptyComposition(sfx) defaults are cleanly isolated with midpoint/16 baseline', () => {
    const music = createEmptyComposition();
    expect(music.abc).toBe(false);
    expect(music.sampler).toBe('midpoint');
    expect(music.steps).toBe(16);
    expect(music.loopPenalty).toBe(1.25);
    expect(music.hissyfilter).toBeUndefined();
    expect(music.lockPlanCaption).toBe(false);

    const sfx = emptyComposition('sfx');
    expect(sfx.abc).toBe(false);
    expect(sfx.sampler).toBe('midpoint');
    expect(sfx.steps).toBe(16);
    expect(sfx.loopPenalty).toBe(1.2);
    expect(sfx.hissyfilter).toBe(0);
    expect(sfx.lockPlanCaption).toBe(true);
  });

  test('QUALITY_TIERS and qualityTierOf classify fast/default/high/custom accurately', () => {
    expect(QUALITY_TIERS).toEqual({
      fast: { sampler: 'ab3', steps: 15 },
      default: { sampler: 'midpoint', steps: 16 },
      high: { sampler: 'euler50', steps: 50 },
    });
    expect(qualityTierOf('ab3', 15)).toBe('fast');
    expect(qualityTierOf('midpoint', 16)).toBe('default');
    expect(qualityTierOf('euler50', 50)).toBe('high');
    expect(qualityTierOf('midpoint', 32)).toBe('custom');
    expect(qualityTierOf('euler16', 16)).toBe('custom');
    expect(qualityTierOf('euler50', 30)).toBe('custom');
  });

  test('applyBlueprintToComposition isolates SFX and restores music midpoint/16 defaults on return', () => {
    const music = createEmptyComposition();
    const toSfx = applyBlueprintToComposition(music, {
      id: 'sfx-oneshot',
      mode: 'sfx',
      icon: 'zap',
      accent: '#f59e0b',
      name: { 'zh-CN': '音效', en: 'SFX' },
      summary: { 'zh-CN': '', en: '' },
      recommended_duration: 3,
      min_duration: 1,
      max_duration: 8,
      stages: [{ tag: 'SFX Impact', cue: '', lyrics: '' }],
    });
    expect(toSfx.creationMode).toBe('sfx');
    expect(toSfx.abc).toBe(false);
    expect(toSfx.sampler).toBe('midpoint');
    expect(toSfx.steps).toBe(16);
    expect(toSfx.loopPenalty).toBe(1.2);
    expect(toSfx.hissyfilter).toBe(0);
    expect(toSfx.lockPlanCaption).toBe(true);

    const backToMusic = applyBlueprintToComposition(toSfx, {
      id: 'epic-cinematic',
      mode: 'instrumental',
      icon: 'crown',
      accent: '#fff',
      name: { 'zh-CN': '史诗', en: 'Epic' },
      summary: { 'zh-CN': '', en: '' },
      recommended_duration: 90,
      min_duration: 60,
      max_duration: 120,
      stages: [{ tag: 'Intro', cue: '', lyrics: '' }],
    });
    expect(backToMusic.creationMode).toBe('instrumental');
    expect(backToMusic.abc).toBe(false);
    expect(backToMusic.sampler).toBe('midpoint');
    expect(backToMusic.steps).toBe(16);
    expect(backToMusic.loopPenalty).toBe(1.25);
    expect(backToMusic.hissyfilter).toBeUndefined();
    expect(backToMusic.lockPlanCaption).toBe(false);
  });

  test('presetToModular and libraryEntryToModular preserve lock_plan_caption, midpoint/16 defaults, and baseStageCues', () => {
    const lockedPreset = {
      id: '61-8bit-nes-pure-chip',
      category: 'game-retro',
      name: { 'zh-CN': 'NES 纯芯片', en: 'NES Pure Chip' },
      summary: { 'zh-CN': '', en: '' },
      accent: '#38bdf8',
      style: { 'zh-CN': '', en: '' },
      instruments: { lead: [], harmony: [], bass: [], rhythm: [], texture: [] },
      emotion: { 'zh-CN': '', en: '' },
      dynamic_arc: { 'zh-CN': '', en: '' },
      atmosphere: { 'zh-CN': '', en: '' },
      mixing_post: [],
      instrumental: true,
      vocal_style: { 'zh-CN': '', en: '' },
      language: '',
      bpm: 138,
      keyscale: 'C major',
      timesignature: 4,
      duration: 60,
      seed: 0,
      abc: true,
      lock_plan_caption: true,
      loop_mode: true,
      sections: [],
    };
    const fromPreset = presetToModular(lockedPreset, undefined, 'en');
    expect(fromPreset.abc).toBe(true);
    expect(fromPreset.lockPlanCaption).toBe(true);
    expect(fromPreset.sampler).toBe('midpoint');
    expect(fromPreset.steps).toBe(16);
    expect(fromPreset.loopPenalty).toBe(1.18);
    expect(fromPreset.hissyfilter).toBeUndefined();
    expect(fromPreset.baseStageCues).toBeUndefined();

    const catalog = {
      count: 1,
      categories: [],
      palettes: {
        instruments: { lead: [], harmony: [], bass: [], rhythm: [], texture: [] },
        emotions: [],
        dynamic_arcs: [],
        atmospheres: [],
        mixing_post: [],
      },
      presets: [lockedPreset],
    };
    const fromLib = libraryEntryToModular(
      {
        id: '61-8bit-nes-pure-chip',
        revision: 1,
        kind: 'showcase',
        genre_index: 1,
        genre_key: 'game-retro',
        genre: { 'zh-CN': '游戏', en: 'Game' },
        title: { 'zh-CN': 'NES 纯芯片', en: 'NES Pure Chip' },
        summary: { 'zh-CN': '', en: '' },
        accent: '#38bdf8',
        variant: 'custom',
        tags: [],
        prompt: 'Authentic NES 2A03 chiptune',
        lyrics: '[Intro - square wave arpeggio]\n\n[Main Theme - full 2A03 groove]\n\n[Outro - clean fade]',
        instrumental: true,
        duration: 60,
        author: 'SG-03',
        license: 'MIT',
        source: 'bundled',
        audio_ready: true,
        preset_id: '61-8bit-nes-pure-chip',
      },
      'en',
      catalog,
    );
    expect(fromLib.abc).toBe(true);
    expect(fromLib.lockPlanCaption).toBe(true);
    expect(fromLib.sampler).toBe('midpoint');
    expect(fromLib.steps).toBe(16);
    expect(fromLib.loopPenalty).toBe(1.18);
    expect(fromLib.hissyfilter).toBeUndefined();
    expect(fromLib.baseStageCues).toEqual([
      'square wave arpeggio',
      'full 2A03 groove',
      'clean fade',
    ]);

    // Replacing stages via blueprint or clearStyle clears baseStageCues
    const afterBp = applyBlueprintToComposition(fromLib, {
      id: 'epic-cinematic',
      mode: 'instrumental',
      icon: 'crown',
      accent: '#fff',
      name: { 'zh-CN': '史诗', en: 'Epic' },
      summary: { 'zh-CN': '', en: '' },
      recommended_duration: 90,
      min_duration: 60,
      max_duration: 120,
      stages: [{ tag: 'Intro', cue: 'solo strings', lyrics: '' }],
    });
    expect(afterBp.baseStageCues).toBeUndefined();
    expect(clearStyle(fromLib).baseStageCues).toBeUndefined();
    expect(setLyrics(fromLib, '[Verse 1]\nHello world').baseStageCues).toBeUndefined();

    // withStyle (via quickStyle) clears baseStageCues when existing vocal stages replace incoming style stages
    const vocalWithLyrics = setLyrics(emptyComposition('vocal'), '[Verse 1]\nExisting line');
    expect(quickStyle(vocalWithLyrics, fromLib, catalog, 'en').baseStageCues).toBeUndefined();

    // SFX showcase entry never sets baseStageCues
    const sfxFromLib = libraryEntryToModular(
      {
        id: '40-sfx-cinema-boom',
        revision: 1,
        kind: 'showcase',
        genre_index: 40,
        genre_key: 'sfx-cinema-film',
        genre: { 'zh-CN': '音效', en: 'SFX' },
        title: { 'zh-CN': '电影重击', en: 'Cinema Boom' },
        summary: { 'zh-CN': '', en: '' },
        accent: '#f59e0b',
        variant: 'sfx',
        tags: [],
        prompt: 'Massive trailer sub-bass impact',
        lyrics: '[SFX Impact - heavy boom]',
        instrumental: true,
        duration: 3,
        author: 'SG-03',
        license: 'MIT',
        source: 'bundled',
        audio_ready: true,
        preset_id: '40-sfx-cinema-boom',
      },
      'en',
      catalog,
    );
    expect(sfxFromLib.creationMode).toBe('sfx');
    expect(sfxFromLib.baseStageCues).toBeUndefined();

    // normalizeComposition preserves valid string baseStageCues and sanitizes malformed input
    expect(normalizeComposition(fromLib).baseStageCues).toEqual([
      'square wave arpeggio',
      'full 2A03 groove',
      'clean fade',
    ]);
    expect(
      normalizeComposition({
        ...fromLib,
        baseStageCues: ['valid cue', 42, null, undefined, { bad: true }, 'second cue'],
      }).baseStageCues,
    ).toEqual(['valid cue', 'second cue']);
    expect(
      normalizeComposition({
        ...fromLib,
        baseStageCues: 'not-an-array',
      }).baseStageCues,
    ).toBeUndefined();
  });

  test('smart hissyfilter 25% default causes zero false changed settings and resets cleanly', () => {
    const comp = emptyComposition('instrumental');
    const baseline = settingsBaseline(comp, undefined, 'en');

    expect(resolveEffectiveHissyfilter(comp, true)).toBe(0.25);
    expect(resolveEffectiveHissyfilter(comp, false)).toBe(0);
    expect(settingValueLabel(comp, 'hissyfilter', t, true)).toBe('25%');
    expect(settingValueLabel(comp, 'hissyfilter', t, false)).toBe('0%');
    expect(changedSettings(comp, baseline, true)).toEqual([]);
    expect(changedSettings(comp, baseline, false)).toEqual([]);

    const disabled = { ...comp, hissyfilter: 0 };
    expect(resolveEffectiveHissyfilter(disabled, true)).toBe(0);
    expect(settingValueLabel(disabled, 'hissyfilter', t, true)).toBe('0%');
    expect(changedSettings(disabled, baseline, true)).toEqual(['hissyfilter']);

    const restored = resetSettings(disabled, baseline, ['hissyfilter']);
    expect(restored.hissyfilter).toBeUndefined();
    expect(resolveEffectiveHissyfilter(restored, true)).toBe(0.25);
    expect(changedSettings(restored, baseline, true)).toEqual([]);

    const sfx = emptyComposition('sfx');
    expect(resolveEffectiveHissyfilter(sfx, true)).toBe(0);
    expect(changedSettings(sfx, settingsBaseline(sfx, undefined, 'en'), true)).toEqual([]);
  });

  test('applyReverseStyle preserves V7.4 music & SFX defaults cleanly', () => {
    const musicResult = {
      source_path: '/tmp/ref.mp3',
      filename: 'ref-piano.mp3',
      duration_seconds: 65,
      bpm: 112,
      key_label: 'C major',
      recommended_mode: 'instrumental',
      recommended_duration: 60,
      prompt_en: 'Warm solo piano melody',
      prompt_zh: '温暖独奏钢琴旋律',
      analyzer: 'local',
    };
    const musicComp = applyReverseStyle(
      { presetId: '', prompt: 'Warm solo piano melody', result: musicResult },
      undefined,
      'en',
    );
    expect(musicComp.creationMode).toBe('instrumental');
    expect(musicComp.abc).toBe(false);
    expect(musicComp.sampler).toBe('midpoint');
    expect(musicComp.steps).toBe(16);
    expect(musicComp.hissyfilter).toBeUndefined();
    expect(musicComp.loopPenalty).toBe(1.25);

    const sfxResult = {
      source_path: '/tmp/boom.wav',
      filename: 'sci-fi-boom.wav',
      duration_seconds: 3.5,
      bpm: 0,
      key_label: '',
      recommended_mode: 'sfx',
      recommended_duration: 3.5,
      prompt_en: 'Sub-bass sci-fi impact',
      prompt_zh: '科幻低音冲击',
      analyzer: 'local',
    };
    const sfxComp = applyReverseStyle(
      { presetId: '', prompt: 'Sub-bass sci-fi impact', result: sfxResult },
      undefined,
      'en',
    );
    expect(sfxComp.creationMode).toBe('sfx');
    expect(sfxComp.abc).toBe(false);
    expect(sfxComp.sampler).toBe('midpoint');
    expect(sfxComp.steps).toBe(16);
    expect(sfxComp.hissyfilter).toBe(0);
    expect(sfxComp.loopPenalty).toBe(1.2);
    expect(sfxComp.lockPlanCaption).toBe(true);
    expect(sfxComp.takeStrategy).toBe('twin-seeds');
  });

  test('trimReversePrompt and applyReverseStyle respect keep.vocals & QA Rule 3 vocal contract', () => {
    const profile = {
      ensemble: 'choir',
      delivery: 'liturgical-chant',
      space: 'wet-cathedral',
      prompt_en: 'epic mixed choir liturgical chant in cavernous cathedral hall reverb',
      prompt_zh: '宏大混声合唱圣咏（教堂大厅混响）',
    };
    const promptEn = `Gothic boss theme at 126 BPM. ${profile.prompt_en}.`;
    const stripped = trimReversePrompt(promptEn, { bpm: true, key: true, instruments: true, sections: true, vocals: false }, 'faithful', profile);
    expect(stripped).toContain('instrumental.');
    expect(stripped).not.toContain('liturgical chant');

    const vocalResult = {
      source_path: '/tmp/boss.mp3',
      filename: 'souls-boss.mp3',
      duration_seconds: 95,
      bpm: 126,
      key_label: 'D minor',
      recommended_mode: 'vocal',
      recommended_duration: 95,
      prompt_en: promptEn,
      prompt_zh: `哥特 Boss 战。${profile.prompt_zh}。`,
      analyzer: 'local',
      vocal_detection: {
        has_vocals: true,
        confidence: 0.42,
        label: 'choir',
        profile,
      },
      suggested_sections: [
        { tag: 'Chorus 1', cue: 'fortissimo Latin choir', lyrics: 'Di-es i-rae, sanc-tus do-mi-nus' },
      ],
    };

    // Strip vocals (keep.vocals = false) -> instrumental mode, empty lyrics, empty vocalStyle, stripped prompt
    const strippedComp = applyReverseStyle(
      { presetId: '', prompt: stripped, result: vocalResult, keep: { bpm: true, key: true, instruments: true, sections: true, vocals: false } },
      undefined,
      'en',
    );
    expect(strippedComp.creationMode).toBe('instrumental');
    expect(strippedComp.instrumental).toBe(true);
    expect(strippedComp.vocalStyle).toBe('');
    expect(strippedComp.language).toBe('');
    expect(strippedComp.stages.every(s => s.lyrics === '')).toBe(true);
    expect(strippedComp.styleEn).toContain('instrumental');

    // Keep vocals with real lyrics -> vocal mode with explicit language (Rule 3) & vocalStyle
    const vocalWithLyrics = applyReverseStyle(
      { presetId: '', prompt: promptEn, result: vocalResult, keep: { bpm: true, key: true, instruments: true, sections: true, vocals: true } },
      undefined,
      'en',
    );
    expect(vocalWithLyrics.creationMode).toBe('vocal');
    expect(vocalWithLyrics.instrumental).toBe(false);
    expect(vocalWithLyrics.language).toBe('en');
    expect(vocalWithLyrics.vocalStyle).toBe(profile.prompt_en);

    // Keep vocals WITHOUT stage lyrics -> does NOT violate Rule 3 (stays instrumental while preserving vocalStyle)
    const vocalNoLyrics = applyReverseStyle(
      {
        presetId: '',
        prompt: promptEn,
        result: { ...vocalResult, suggested_sections: [{ tag: 'Chorus 1', cue: 'choir swell', lyrics: '' }] },
        keep: { bpm: true, key: true, instruments: true, sections: true, vocals: true },
      },
      undefined,
      'en',
    );
    expect(vocalNoLyrics.creationMode).toBe('instrumental');
    expect(vocalNoLyrics.instrumental).toBe(true);
    expect(vocalNoLyrics.vocalStyle).toBe(profile.prompt_en);
  });

  test('recipeChanges diffs hissyfilter accurately when hissyReady is true vs false', () => {
    const base = emptyComposition('instrumental');
    const explicitOff = { ...base, hissyfilter: 0 };

    const withReady = recipeChanges(base, explicitOff, 'en', t, true);
    expect(withReady).toEqual([
      { id: 'hissyfilter', label: 'setting.hissyfilter', from: '25%', to: '0%' },
    ]);

    const withoutReady = recipeChanges(base, explicitOff, 'en', t, false);
    expect(withoutReady.find(c => c.id === 'hissyfilter')).toBeUndefined();
  });

  test('resetSettings syncs steps when resetting sampler to midpoint/16 unless user overrode steps manually', () => {
    expect(SAMPLER_DEFAULT_STEPS).toEqual({ midpoint: 16, ab3: 15, euler50: 50, euler16: 16 });
    const baseline = emptyComposition('instrumental');
    const switchedHigh = { ...baseline, sampler: 'euler50', steps: 50 };
    expect(changedSettings(switchedHigh, baseline, true)).toEqual(['sampler', 'steps']);

    const synced = resetSettings(switchedHigh, baseline, ['sampler']);
    expect(synced.sampler).toBe('midpoint');
    expect(synced.steps).toBe(16);
    expect(changedSettings(synced, baseline, true)).toEqual([]);

    const manualSteps = { ...baseline, sampler: 'euler50', steps: 32 };
    const keptManual = resetSettings(manualSteps, baseline, ['sampler']);
    expect(keptManual.sampler).toBe('midpoint');
    expect(keptManual.steps).toBe(32);
  });

  test('applyBlueprintToComposition SFX to Music clears basePresetId and restores format/takes for 0 changedSettings', () => {
    const sfxComp = {
      ...emptyComposition('sfx'),
      basePresetId: '40-sfx-cinema-boom',
      format: 'wav',
      takeCount: 4,
      takeStrategy: 'twin-seeds',
    };
    const musicComp = applyBlueprintToComposition(sfxComp, {
      id: 'epic-cinematic',
      mode: 'instrumental',
      icon: 'crown',
      accent: '#fff',
      name: { 'zh-CN': '史诗', en: 'Epic' },
      summary: { 'zh-CN': '', en: '' },
      recommended_duration: 90,
      min_duration: 60,
      max_duration: 120,
      stages: [{ tag: 'Intro', cue: '', lyrics: '' }],
    });

    expect(musicComp.creationMode).toBe('instrumental');
    expect(musicComp.basePresetId).toBeNull();
    expect(musicComp.format).toBe('mp3');
    expect(musicComp.takeCount).toBe(2);
    expect(musicComp.takeStrategy).toBe('safe-vs-creative');
    expect(musicComp.sampler).toBe('midpoint');
    expect(musicComp.steps).toBe(16);
    expect(musicComp.hissyfilter).toBeUndefined();
    expect(changedSettings(musicComp, settingsBaseline(musicComp, undefined, 'en'), true)).toEqual([]);
  });

  test('locked presets default to twin-seeds, quickStyle preserves twin-seeds, and sampler without steps resolves SAMPLER_DEFAULT_STEPS', () => {
    const lockedPreset = {
      id: '61-8bit-nes-pure-chip',
      category: 'game-retro',
      name: { 'zh-CN': 'NES 纯芯片', en: 'NES Pure Chip' },
      summary: { 'zh-CN': '', en: '' },
      accent: '#38bdf8',
      style: { 'zh-CN': '', en: '' },
      instruments: { lead: [], harmony: [], bass: [], rhythm: [], texture: [] },
      emotion: { 'zh-CN': '', en: '' },
      dynamic_arc: { 'zh-CN': '', en: '' },
      atmosphere: { 'zh-CN': '', en: '' },
      mixing_post: [],
      instrumental: true,
      vocal_style: { 'zh-CN': '', en: '' },
      language: '',
      bpm: 138,
      keyscale: 'C major',
      timesignature: 4,
      duration: 60,
      seed: 0,
      abc: true,
      lock_plan_caption: true,
      loop_mode: true,
      sampler: 'euler50',
      sections: [],
    };
    const fromPreset = presetToModular(lockedPreset, undefined, 'en');
    expect(fromPreset.takeStrategy).toBe('twin-seeds');
    expect(fromPreset.sampler).toBe('euler50');
    expect(fromPreset.steps).toBe(50);

    const catalog = {
      count: 1,
      categories: [],
      palettes: {
        instruments: { lead: [], harmony: [], bass: [], rhythm: [], texture: [] },
        emotions: [],
        dynamic_arcs: [],
        atmospheres: [],
        mixing_post: [],
      },
      presets: [lockedPreset],
    };
    const fromLib = libraryEntryToModular(
      {
        id: '61-8bit-nes-pure-chip',
        revision: 1,
        kind: 'showcase',
        genre_index: 1,
        genre_key: 'game-retro',
        genre: { 'zh-CN': '游戏', en: 'Game' },
        title: { 'zh-CN': 'NES 纯芯片', en: 'NES Pure Chip' },
        summary: { 'zh-CN': '', en: '' },
        accent: '#38bdf8',
        variant: 'custom',
        tags: [],
        prompt: 'Authentic NES 2A03 chiptune',
        lyrics: '',
        instrumental: true,
        duration: 60,
        author: 'SG-03',
        license: 'MIT',
        source: 'bundled',
        audio_ready: true,
        preset_id: '61-8bit-nes-pure-chip',
      },
      'en',
      catalog,
    );
    expect(fromLib.takeStrategy).toBe('twin-seeds');
    expect(fromLib.sampler).toBe('euler50');
    expect(fromLib.steps).toBe(50);

    const quickDefault = emptyComposition('instrumental');
    expect(quickDefault.takeStrategy).toBe('safe-vs-creative');
    const quickLoaded = quickStyle(quickDefault, fromPreset, catalog, 'en');
    expect(quickLoaded.lockPlanCaption).toBe(true);
    expect(quickLoaded.takeStrategy).toBe('twin-seeds');

    // V8.8 regression: switching from a locked preset back to an unlocked preset must NOT leak twin-seeds
    const unlockedPreset = {
      ...lockedPreset,
      id: '01-8bit-virtuoso',
      lock_plan_caption: false,
      loop_mode: false,
      sampler: 'midpoint',
    };
    const fromUnlocked = presetToModular(unlockedPreset, undefined, 'en');
    expect(fromUnlocked.lockPlanCaption).toBe(false);
    expect(fromUnlocked.takeStrategy).toBe('safe-vs-creative');
    const switchedBack = quickStyle(quickLoaded, fromUnlocked, catalog, 'en');
    expect(switchedBack.lockPlanCaption).toBe(false);
    expect(switchedBack.takeStrategy).toBe('safe-vs-creative');
  });

  test('visibleStructureHealth surfaces both advisory and warning while hiding ok; quickDurationFit detects vocal & Method 2 mismatches', () => {
    const inst = emptyComposition('instrumental');
    expect(
      visibleStructureHealth(inst, {
        status: 'ok',
        severity: 'ok',
        recommended_min: 55,
        recommended_max: 130,
        recommended_duration: 90,
        suggested_blueprint_id: 'cinematic-epic',
        'zh-CN': 'ok',
        en: 'ok',
      }),
    ).toBeUndefined();

    const advisory = {
      status: 'too_short_for_structure',
      severity: 'advisory',
      structure_enforced: false,
      recommended_min: 55,
      recommended_max: 130,
      recommended_duration: 75,
      suggested_blueprint_id: 'game-bgm-loop',
      'zh-CN': '编排较密',
      en: 'Dense arrangement',
    };
    expect(visibleStructureHealth(inst, advisory)).toEqual(advisory);
    expect(isAdvisoryStructureHealth(advisory)).toBe(true);

    const warning = {
      status: 'too_short_for_structure',
      severity: 'warning',
      structure_enforced: true,
      recommended_min: 85,
      recommended_max: 130,
      recommended_duration: 100,
      suggested_blueprint_id: 'cinematic-epic',
      'zh-CN': '时长偏短',
      en: 'Too short',
    };
    expect(visibleStructureHealth(inst, warning)).toEqual(warning);
    expect(isAdvisoryStructureHealth(warning)).toBe(false);

    // Quick Create duration fit: silent on empty vocal or organic-arc, flags cramped Method 2 & vocal lyrics
    expect(quickDurationFit(inst)).toBeNull();
    const vocalEmpty = emptyComposition('vocal');
    expect(quickDurationFit({ ...vocalEmpty, duration: 30 })).toBeNull();

    const method2Short = {
      ...inst,
      instrumentalStrategy: 'vocal-score-transfer',
      duration: 45,
      draftLyrics:
        '[Intro]\n\n[Verse 1]\nLine 1\nLine 2\nLine 3\nLine 4\n[Chorus 1]\nLine 5\nLine 6\nLine 7\nLine 8\n[Bridge]\nLine 9\nLine 10\nLine 11\n[Final Chorus]\nLine 12\nLine 13\nLine 14\nLine 15\n[Outro]',
    };
    const fitShort = quickDurationFit(method2Short);
    expect(fitShort).toEqual({
      status: 'too_short',
      sections: 6,
      min: 85,
      max: 135,
      recommendedDuration: 100,
    });
    expect(quickDurationFit({ ...method2Short, duration: null })).toBeNull();
    expect(quickDurationFit({ ...method2Short, duration: 105 })).toBeNull();

    // Method 2 1:1 backend parity: 4-section draft (8 lines) -> 50..100s, ok at 90s, too_long at 120s
    const method2FourSec = {
      ...inst,
      instrumentalStrategy: 'vocal-score-transfer',
      draftLyrics:
        '[Intro]\n[Verse 1]\nL1\nL2\nL3\nL4\n[Chorus 1]\nL5\nL6\nL7\nL8\n[Outro]',
    };
    expect(quickDurationFit({ ...method2FourSec, duration: 90 })).toBeNull();
    expect(quickDurationFit({ ...method2FourSec, duration: 120 })).toEqual({
      status: 'too_long',
      sections: 4,
      min: 50,
      max: 100,
      recommendedDuration: 70,
    });

    // Method 2 12-line threshold on 4-section draft promotes range to 85..135s / 100s
    const method2TwelveLines = {
      ...inst,
      instrumentalStrategy: 'vocal-score-transfer',
      draftLyrics:
        '[Intro]\n[Verse 1]\nL1\nL2\nL3\nL4\nL5\nL6\n[Chorus 1]\nL7\nL8\nL9\nL10\nL11\nL12\n[Outro]',
    };
    expect(quickDurationFit({ ...method2TwelveLines, duration: 60 })).toEqual({
      status: 'too_short',
      sections: 4,
      min: 85,
      max: 135,
      recommendedDuration: 100,
    });
    expect(quickDurationFit({ ...method2TwelveLines, duration: 160 })).toEqual({
      status: 'too_long',
      sections: 4,
      min: 85,
      max: 135,
      recommendedDuration: 100,
    });

    // Method 2 headerless draft estimates stages = clamp(2..8, floor((lines+3)/4)) and ignores empty []
    const method2Headerless8 = {
      ...inst,
      instrumentalStrategy: 'vocal-score-transfer',
      draftLyrics: '[]\nL1\nL2\nL3\nL4\nL5\nL6\nL7',
    };
    // 8 non-header lines ("[]" counts as non-header just like backend len(ln) > 2 guard) -> floor((8+3)/4) = 2 stages -> 25..60s / 35s
    expect(quickDurationFit({ ...method2Headerless8, duration: 90 })).toEqual({
      status: 'too_long',
      sections: 2,
      min: 25,
      max: 60,
      recommendedDuration: 35,
    });

    // Method 2 20-line draft (headerless or 6-section) -> 85..135s / 100s and warns too_long at 160s
    const twentyLines = Array.from({ length: 20 }, (_, i) => `Line ${i + 1}`).join('\n');
    const method2TwentyLines = {
      ...inst,
      instrumentalStrategy: 'vocal-score-transfer',
      draftLyrics: twentyLines,
    };
    expect(quickDurationFit({ ...method2TwentyLines, duration: 50 })).toEqual({
      status: 'too_short',
      sections: 5,
      min: 85,
      max: 135,
      recommendedDuration: 100,
    });
    expect(quickDurationFit({ ...method2TwentyLines, duration: 160 })).toEqual({
      status: 'too_long',
      sections: 5,
      min: 85,
      max: 135,
      recommendedDuration: 100,
    });

    // Vocal too_long branch (2-stage vocal draft at 90s -> 15..50s / 30s)
    const vocalShortLyrics = setLyrics(vocalEmpty, '[Verse 1]\nLine 1\nLine 2\n[Outro]\nLine 3');
    expect(quickDurationFit({ ...vocalShortLyrics, duration: 90 })).toEqual({
      status: 'too_long',
      sections: 2,
      min: 15,
      max: 50,
      recommendedDuration: 30,
    });
  });

  test('applyReverseStyle maps modal_profile.primary_mode into a mode block when keep.key is true and omits it when false', () => {
    const catalog = {
      count: 0,
      categories: [],
      palettes: {
        instruments: { lead: [], harmony: [], bass: [], rhythm: [], texture: [] },
        emotions: [],
        dynamic_arcs: [],
        atmospheres: [],
        mixing_post: [],
        mode_flavors: [
          { id: 'dorian', en: 'Dorian', 'zh-CN': '多利亚调式' },
          { id: 'phrygian', en: 'Phrygian', 'zh-CN': '弗里吉亚调式' },
          { id: 'japanese-hirajoshi', en: 'Japanese Hirajoshi', 'zh-CN': '日本平调子' },
        ],
      },
      presets: [],
    };

    for (const [modeId, labelEn, labelZh] of [
      ['dorian', 'Dorian', '多利亚调式'],
      ['phrygian', 'Phrygian', '弗里吉亚调式'],
      ['japanese-hirajoshi', 'Japanese Hirajoshi', '日本平调子'],
    ]) {
      const result = {
        source_path: `/tmp/${modeId}.mp3`,
        filename: `${modeId}.mp3`,
        analyzer: 'local+onnx',
        duration_seconds: 64,
        recommended_mode: 'instrumental',
        recommended_preset_id: '',
        recommended_duration: 60,
        bpm: 132,
        bpm_confidence: 0.9,
        key_root: 'D',
        key_scale: 'minor',
        key_label: 'D minor',
        suggested_mode: 'minor',
        key_confidence: 0.85,
        metrics: {},
        descriptors: {},
        top_presets: [],
        suggested_blocks: [],
        prompt_en: 'Modal game ost theme',
        prompt_zh: '调式游戏配乐主题',
        modal_profile: {
          primary_mode: modeId,
          primary_label_en: labelEn,
          primary_label_zh: labelZh,
          in_scale_pct: 84.2,
          lift_pct: 16.0,
        },
      };

      const kept = applyReverseStyle(
        {
          presetId: '',
          prompt: result.prompt_en,
          result,
          keep: { bpm: true, key: true, sections: true, instruments: true, vocals: true },
        },
        catalog,
        'en',
      );
      const modeBlocks = kept.globalBlocks.filter(b => b.kind === 'mode');
      expect(modeBlocks).toHaveLength(1);
      expect(modeBlocks[0].value).toBe(modeId);
      expect(modeBlocks[0].labelEn).toBe(labelEn);
      expect(modeBlocks[0].labelZh).toBe(labelZh);

      const dropped = applyReverseStyle(
        {
          presetId: '',
          prompt: result.prompt_en,
          result,
          keep: { bpm: true, key: false, sections: true, instruments: true, vocals: true },
        },
        catalog,
        'en',
      );
      expect(dropped.globalBlocks.filter(b => b.kind === 'mode')).toEqual([]);
      expect(dropped.keyscale).toBe('');
    }
  });
});

test.describe('V8.5 Preset Variants unit tests', () => {
  function makeV85Catalog() {
    const kageDefaultAudio = {
      sha256: '1'.repeat(64),
      size: 980_000,
      format: 'mp3',
      path: `/assets/music/${'1'.repeat(64)}.mp3`,
      filename: '70-kage-cyber-ninja-8bit.mp3',
    };
    const kageBossAudio = {
      sha256: '2'.repeat(64),
      size: 940_000,
      format: 'mp3',
      path: `/assets/music/${'2'.repeat(64)}.mp3`,
      filename: '70-kage-cyber-ninja-8bit@boss-phrygian.mp3',
    };
    const kageHdAudio = {
      sha256: '3'.repeat(64),
      size: 960_000,
      format: 'mp3',
      path: `/assets/music/${'3'.repeat(64)}.mp3`,
      filename: '70-kage-cyber-ninja-8bit@hd-stereo.mp3',
    };
    const nesLockedAudio = {
      sha256: '4'.repeat(64),
      size: 946_302,
      format: 'mp3',
      path: `/assets/music/${'4'.repeat(64)}.mp3`,
      filename: '01-8bit-virtuoso@nes-pure-locked.mp3',
    };

    const kagePreset = {
      id: '70-kage-cyber-ninja-8bit',
      category: 'game-retro',
      name: { 'zh-CN': '赤影战士 · 1990 红白机 D 多利亚忍者芯片 (锁词)', en: 'KAGE Shadow Ninja · Locked 1990 NES 2A03 Stage 1' },
      summary: { 'zh-CN': '156 BPM 原版 Stage 1', en: '156 BPM original Stage 1' },
      accent: '#22c55e',
      style: { 'zh-CN': '纯干硬件 NES 2A03 忍者芯片', en: 'Authentic dry NES 2A03 ninja chiptune' },
      instruments: {
        lead: ['NES 2A03 50% pulse-wave lead channel'],
        harmony: ['NES 2A03 25% square-wave counter-melody'],
        bass: ['NES 2A03 quantized triangle-wave bass channel'],
        rhythm: ['NES 2A03 LFSR noise-channel percussion'],
        texture: ['authentic dry NES hardware chip blip accents'],
      },
      emotion: { 'zh-CN': '英气疾走', en: 'heroic urgent' },
      dynamic_arc: { 'zh-CN': '立即切入主旋律', en: 'immediate soaring main theme' },
      atmosphere: { 'zh-CN': '雨夜港口要塞', en: 'rain-swept harbor fortress' },
      mixing_post: ['authentic dry console chip acoustics'],
      instrumental: true,
      vocal_style: { 'zh-CN': '', en: '' },
      language: '',
      bpm: 156,
      keyscale: 'D minor',
      timesignature: 4,
      duration: 55,
      seed: 19904,
      abc: true,
      lock_plan_caption: true,
      loop_mode: true,
      loop_penalty: 1.2,
      sections: [{ tag: 'Hook A1', cue: 'D minor ninja lead', lyrics: '' }],
      sample_audio: kageDefaultAudio,
      sample_audio_path: '/tmp/cache/70-kage-cyber-ninja-8bit.mp3',
      sample_audio_ready: true,
      variants: [
        {
          id: 'default',
          tag: { 'zh-CN': '原版 Stage 1', en: 'Stage 1 Pure 2A03' },
          is_default: true,
          audio_key: '70-kage-cyber-ninja-8bit',
          overrides: {},
          sample_audio: kageDefaultAudio,
          sample_audio_path: '/tmp/cache/70-kage-cyber-ninja-8bit.mp3',
          sample_audio_ready: true,
        },
        {
          id: 'boss-phrygian',
          tag: { 'zh-CN': '暗夜 Boss', en: 'Boss E Phrygian' },
          is_default: false,
          audio_key: '70-kage-cyber-ninja-8bit@boss-phrygian',
          overrides: {
            name: { 'zh-CN': '赤影战士 · 暗夜忍术 Boss 战', en: 'KAGE Shadow Shinobi · Boss E Phrygian' },
            accent: '#ef4444',
            bpm: 150,
            keyscale: 'E minor',
            mode_flavor: 'phrygian',
            lock_plan_caption: true,
            instruments: {
              lead: ['screaming bright NES 2A03 50% pulse-wave lead melody'],
            },
            sections: [{ tag: 'Hook A1', cue: 'E Phrygian b2 boss riff', lyrics: '' }],
          },
          sample_audio: kageBossAudio,
        },
        {
          id: 'hd-stereo',
          tag: { 'zh-CN': 'HD 轻立体声', en: 'HD Light-Stereo' },
          is_default: false,
          audio_key: '70-kage-cyber-ninja-8bit@hd-stereo',
          overrides: {
            name: { 'zh-CN': '赤影战士 · HD 合集轻立体声版', en: 'KAGE Shadow Ninja · HD OST Light-Stereo Edition' },
            accent: '#10b981',
            bpm: 156,
            keyscale: 'D minor',
            lock_plan_caption: false,
          },
          sample_audio: kageHdAudio,
          sample_audio_path: '/tmp/cache/70-kage-hd-stereo.mp3',
          sample_audio_ready: true,
        },
      ],
    };

    const virtuosoPreset = {
      id: '01-8bit-virtuoso',
      category: 'game-retro',
      name: { 'zh-CN': '8-bit 经典像素冒险', en: '8-Bit Classic Adventure' },
      summary: { 'zh-CN': '经典冒险芯片', en: 'Classic adventure chip' },
      accent: '#38bdf8',
      style: { 'zh-CN': '8-bit 经典冒险', en: '8-bit classic adventure' },
      instruments: { lead: ['pulse lead'], harmony: [], bass: ['triangle bass'], rhythm: [], texture: [] },
      emotion: { 'zh-CN': '明快', en: 'bright' },
      dynamic_arc: { 'zh-CN': '递进', en: 'building' },
      atmosphere: { 'zh-CN': '像素世界', en: 'pixel world' },
      mixing_post: [],
      instrumental: true,
      vocal_style: { 'zh-CN': '', en: '' },
      language: '',
      bpm: 128,
      keyscale: 'C major',
      timesignature: 4,
      duration: 75,
      seed: 7101,
      abc: true,
      lock_plan_caption: false,
      loop_mode: false,
      sections: [],
      variants: [
        {
          id: 'default',
          tag: { 'zh-CN': '经典冒险', en: 'Classic Adventure' },
          is_default: true,
          audio_key: '01-8bit-virtuoso',
          overrides: {},
        },
        {
          id: 'nes-pure-locked',
          tag: { 'zh-CN': 'NES 2A03 锁词', en: 'Locked NES 2A03' },
          is_default: false,
          audio_key: '01-8bit-virtuoso@nes-pure-locked',
          legacy_preset_id: '61-8bit-nes-pure-chip',
          overrides: {
            name: { 'zh-CN': '8-bit 纯血红白机 · 锁词芯片 (NES 2A03)', en: '8-Bit Pure NES 2A03 · Locked Chip' },
            bpm: 136,
            duration: 60,
            lock_plan_caption: true,
            loop_mode: true,
            loop_penalty: 1.05,
          },
          sample_audio: nesLockedAudio,
        },
      ],
    };

    const singlePreset = {
      id: '02-8bit-twilight-town',
      category: 'game-retro',
      name: { 'zh-CN': '黄昏小镇', en: 'Twilight Town' },
      summary: { 'zh-CN': '温柔怀旧', en: 'Nostalgic town' },
      accent: '#10b981',
      style: { 'zh-CN': '怀旧像素', en: 'Nostalgic pixel' },
      instruments: { lead: [], harmony: [], bass: [], rhythm: [], texture: [] },
      emotion: { 'zh-CN': '', en: '' },
      dynamic_arc: { 'zh-CN': '', en: '' },
      atmosphere: { 'zh-CN': '', en: '' },
      mixing_post: [],
      instrumental: true,
      vocal_style: { 'zh-CN': '', en: '' },
      language: '',
      bpm: 108,
      keyscale: 'G major',
      timesignature: 4,
      duration: 30,
      seed: 7102,
      abc: true,
      lock_plan_caption: false,
      sections: [],
    };

    const catalog = {
      count: 3,
      preset_aliases: {
        '61-8bit-nes-pure-chip': { preset_id: '01-8bit-virtuoso', variant_id: 'nes-pure-locked' },
      },
      categories: [],
      palettes: {
        instruments: { lead: [], harmony: [], bass: [], rhythm: [], texture: [] },
        emotions: [],
        dynamic_arcs: [],
        atmospheres: [],
        mixing_post: [],
      },
      presets: [kagePreset, virtuosoPreset, singlePreset],
    };

    return { catalog, kagePreset, virtuosoPreset, singlePreset, kageDefaultAudio, kageBossAudio, kageHdAudio };
  }

  test('resolvePresetVariant returns base fields for default and merges overrides/sample_audio without leaking stale parent sample_audio_path', () => {
    const { kagePreset, singlePreset, kageDefaultAudio, kageBossAudio, kageHdAudio } = makeV85Catalog();

    const baseDefault = resolvePresetVariant(kagePreset, 'default');
    expect(baseDefault.id).toBe('70-kage-cyber-ninja-8bit');
    expect(baseDefault.active_variant_id).toBe('default');
    expect(baseDefault.bpm).toBe(156);
    expect(baseDefault.keyscale).toBe('D minor');
    expect(baseDefault.lock_plan_caption).toBe(true);
    expect(baseDefault.sample_audio).toEqual(kageDefaultAudio);
    expect(baseDefault.sample_audio_path).toBe('/tmp/cache/70-kage-cyber-ninja-8bit.mp3');
    expect(baseDefault.sample_audio_ready).toBe(true);

    // Non-default variant with distinct online-only sample_audio must NOT inherit stale parent sample_audio_path
    const boss = resolvePresetVariant(kagePreset, 'boss-phrygian');
    expect(boss.id).toBe('70-kage-cyber-ninja-8bit');
    expect(boss.active_variant_id).toBe('boss-phrygian');
    expect(boss.bpm).toBe(150);
    expect(boss.keyscale).toBe('E minor');
    expect(boss.accent).toBe('#ef4444');
    expect(boss.instruments.lead).toEqual(['screaming bright NES 2A03 50% pulse-wave lead melody']);
    expect(boss.instruments.bass).toEqual(['NES 2A03 quantized triangle-wave bass channel']);
    expect(boss.sections).toEqual([{ tag: 'Hook A1', cue: 'E Phrygian b2 boss riff', lyrics: '' }]);
    expect(boss.sample_audio).toEqual(kageBossAudio);
    expect(boss.sample_audio_path).toBeNull();
    expect(boss.sample_audio_ready).toBe(false);

    // Non-default variant with explicit sample_audio_path retains its own cached path & overrides lock_plan_caption -> false
    const hd = resolvePresetVariant(kagePreset, 'hd-stereo');
    expect(hd.id).toBe('70-kage-cyber-ninja-8bit');
    expect(hd.active_variant_id).toBe('hd-stereo');
    expect(hd.bpm).toBe(156);
    expect(hd.lock_plan_caption).toBe(false);
    expect(hd.sample_audio).toEqual(kageHdAudio);
    expect(hd.sample_audio_path).toBe('/tmp/cache/70-kage-hd-stereo.mp3');
    expect(hd.sample_audio_ready).toBe(true);

    // Single-style preset without variants has active_variant_id: undefined
    expect(resolvePresetVariant(singlePreset, 'default').active_variant_id).toBeUndefined();
  });

  test('findPresetAndVariant resolves direct presetId, inline parent@variant, and legacy preset_aliases', () => {
    const { catalog, kagePreset, virtuosoPreset } = makeV85Catalog();

    const direct = findPresetAndVariant(catalog, '70-kage-cyber-ninja-8bit');
    expect(direct?.preset.id).toBe(kagePreset.id);
    expect(direct?.variantId).toBe('default');
    expect(direct?.resolved.bpm).toBe(156);

    const inlineBoss = findPresetAndVariant(catalog, '70-kage-cyber-ninja-8bit@boss-phrygian');
    expect(inlineBoss?.preset.id).toBe(kagePreset.id);
    expect(inlineBoss?.variantId).toBe('boss-phrygian');
    expect(inlineBoss?.resolved.bpm).toBe(150);
    expect(inlineBoss?.resolved.keyscale).toBe('E minor');

    const explicitHd = findPresetAndVariant(catalog, '70-kage-cyber-ninja-8bit', 'hd-stereo');
    expect(explicitHd?.preset.id).toBe(kagePreset.id);
    expect(explicitHd?.variantId).toBe('hd-stereo');
    expect(explicitHd?.resolved.lock_plan_caption).toBe(false);

    const legacyAlias = findPresetAndVariant(catalog, '61-8bit-nes-pure-chip');
    expect(legacyAlias?.preset.id).toBe(virtuosoPreset.id);
    expect(legacyAlias?.variantId).toBe('nes-pure-locked');
    expect(legacyAlias?.resolved.bpm).toBe(136);
    expect(legacyAlias?.resolved.lock_plan_caption).toBe(true);
    expect(legacyAlias?.resolved.loop_mode).toBe(true);

    // Also falls back to variant.legacy_preset_id even when preset_aliases is omitted
    const noAliasCatalog = { ...catalog, preset_aliases: undefined };
    const viaLegacyField = findPresetAndVariant(noAliasCatalog, '61-8bit-nes-pure-chip');
    expect(viaLegacyField?.preset.id).toBe('01-8bit-virtuoso');
    expect(viaLegacyField?.variantId).toBe('nes-pure-locked');
    expect(viaLegacyField?.resolved.bpm).toBe(136);

    expect(findPresetAndVariant(catalog, 'nonexistent-preset')).toBeNull();
  });

  test('presetAudioKey returns base id for default and parent@variant for non-default variants', () => {
    const { kagePreset, singlePreset } = makeV85Catalog();

    expect(presetAudioKey(kagePreset)).toBe('70-kage-cyber-ninja-8bit');
    expect(presetAudioKey(resolvePresetVariant(kagePreset, 'default'))).toBe('70-kage-cyber-ninja-8bit');
    expect(presetAudioKey(resolvePresetVariant(kagePreset, 'boss-phrygian'))).toBe('70-kage-cyber-ninja-8bit@boss-phrygian');
    expect(presetAudioKey(resolvePresetVariant(kagePreset, 'hd-stereo'))).toBe('70-kage-cyber-ninja-8bit@hd-stereo');
    expect(presetAudioKey(singlePreset)).toBe('02-8bit-twilight-town');
  });

  test('presetToModular and applyPresetStyle propagate baseVariantId accurately', () => {
    const { catalog, kagePreset, singlePreset } = makeV85Catalog();

    const defaultMod = presetToModular(resolvePresetVariant(kagePreset, 'default'), catalog, 'en');
    expect(defaultMod.basePresetId).toBe('70-kage-cyber-ninja-8bit');
    expect(defaultMod.baseVariantId).toBe('default');
    expect(defaultMod.bpm).toBe(156);

    const bossResolved = resolvePresetVariant(kagePreset, 'boss-phrygian');
    const bossMod = presetToModular(bossResolved, catalog, 'en');
    expect(bossMod.basePresetId).toBe('70-kage-cyber-ninja-8bit');
    expect(bossMod.baseVariantId).toBe('boss-phrygian');
    expect(bossMod.bpm).toBe(150);
    expect(bossMod.keyscale).toBe('E minor');
    expect(bossMod.lockPlanCaption).toBe(true);
    expect(bossMod.takeStrategy).toBe('twin-seeds');

    const singleMod = presetToModular(singlePreset, catalog, 'en');
    expect(singleMod.basePresetId).toBe('02-8bit-twilight-town');
    expect(singleMod.baseVariantId).toBeUndefined();

    // applyPresetStyle preserves user-written prompt, clears seed, and updates baseVariantId on live switch
    const start = { ...emptyComposition('instrumental'), freePrompt: 'Custom ninja boss cue' };
    const appliedBoss = applyPresetStyle(start, bossResolved, catalog, 'en');
    expect(appliedBoss.basePresetId).toBe('70-kage-cyber-ninja-8bit');
    expect(appliedBoss.baseVariantId).toBe('boss-phrygian');
    expect(appliedBoss.bpm).toBe(150);
    expect(appliedBoss.seed).toBe('');
    expect(appliedBoss.freePrompt).toBe('Custom ninja boss cue');

    const appliedHd = applyPresetStyle(appliedBoss, resolvePresetVariant(kagePreset, 'hd-stereo'), catalog, 'en');
    expect(appliedHd.basePresetId).toBe('70-kage-cyber-ninja-8bit');
    expect(appliedHd.baseVariantId).toBe('hd-stereo');
    expect(appliedHd.bpm).toBe(156);
    expect(appliedHd.lockPlanCaption).toBe(false);
    expect(appliedHd.freePrompt).toBe('Custom ninja boss cue');
  });
});

test.describe('V8.8 repetition regression unit tests (withTakeSeed & chiptune hissyfilter)', () => {
  test('withTakeSeed sets 0.95/1.10 temperatures, preserves lockPlanCaption on safe take, and unlocks creative take', () => {
    const baseTrack = {
      id: 'trk-take',
      title: 'Take',
      prompt: '8-bit boss battle',
      lyrics: '',
      instrumental: true,
      genre_key: 'game-retro',
      audio_path: '/tmp/t.mp3',
      filename: 't.mp3',
      format: 'mp3',
      duration: 60,
      seed: 4242,
      created_at: new Date().toISOString(),
    };

    // Unlocked preset: safe take keeps lockPlanCaption=false and temperature=0.95
    const unlockedComp = { ...createEmptyComposition(), takeCount: 2, takeStrategy: 'safe-vs-creative', lockPlanCaption: false };
    const safeUnlocked = withTakeSeed(unlockedComp, { ...baseTrack, take_variant: 'safe' });
    expect(safeUnlocked.seed).toBe('4242');
    expect(safeUnlocked.takeStrategy).toBe('twin-seeds');
    expect(safeUnlocked.musicTemperature).toBe(0.95);
    expect(safeUnlocked.lockPlanCaption).toBe(false);

    // Explicitly locked preset: safe take preserves lockPlanCaption=true; creative take unlocks it at 1.10
    const lockedComp = { ...createEmptyComposition(), takeCount: 2, takeStrategy: 'safe-vs-creative', lockPlanCaption: true };
    const safeLocked = withTakeSeed(lockedComp, { ...baseTrack, take_variant: 'safe' });
    expect(safeLocked.musicTemperature).toBe(0.95);
    expect(safeLocked.lockPlanCaption).toBe(true);

    const creativeFromLocked = withTakeSeed(lockedComp, { ...baseTrack, take_variant: 'creative' });
    expect(creativeFromLocked.musicTemperature).toBe(1.1);
    expect(creativeFromLocked.lockPlanCaption).toBe(false);
    expect(creativeFromLocked.takeStrategy).toBe('twin-seeds');

    // Non-safe/creative variant only copies seed
    const twinTake = withTakeSeed(unlockedComp, { ...baseTrack, take_variant: 'twin' });
    expect(twinTake.seed).toBe('4242');
    expect(twinTake.takeStrategy).toBe('safe-vs-creative');

    // lockPlanCaption is active (not ignored) in safe-vs-creative mode
    expect(settingIgnoredReason(unlockedComp, 'lockPlanCaption')).toBeNull();
    expect(settingIgnoredReason(unlockedComp, 'musicTemperature')).toBe('effect.temperatureFixed');
  });

  test('isChiptuneComposition and resolveEffectiveHissyfilter skip auto-hissyfilter for 8-bit but keep 0.25 for 16-bit SNES and regular music', () => {
    const nesPreset = { ...createEmptyComposition(), basePresetId: '01-8bit-virtuoso' };
    const kagePreset = { ...createEmptyComposition(), basePresetId: '70-kage-cyber-ninja-8bit' };
    const gbVariant = { ...createEmptyComposition(), baseVariantId: 'gameboy-locked' };
    const nesEnsembleBlock = {
      ...createEmptyComposition(),
      globalBlocks: [{ uid: 'b1', kind: 'ensemble', value: 'nes-2a03-chip', label: 'NES 2A03', enabled: true, accent: '#fff' }],
    };
    const disabledNesBlock = {
      ...createEmptyComposition(),
      globalBlocks: [{ uid: 'b1', kind: 'ensemble', value: 'nes-2a03-chip', label: 'NES 2A03', enabled: false, accent: '#fff' }],
    };
    const snes16Bit = {
      ...createEmptyComposition(),
      basePresetId: '04-16bit-snes-fantasy',
      styleEn: '16-bit SNES JRPG fantasy orchestral overture',
    };
    const orchestra = {
      ...createEmptyComposition(),
      basePresetId: '13-orchestra-epic-symphony',
      freePrompt: 'Epic orchestral strings and brass',
    };

    expect(isChiptuneComposition(nesPreset)).toBe(true);
    expect(isChiptuneComposition(kagePreset)).toBe(true);
    expect(isChiptuneComposition(gbVariant)).toBe(true);
    expect(isChiptuneComposition(nesEnsembleBlock)).toBe(true);
    expect(isChiptuneComposition(disabledNesBlock)).toBe(false);
    expect(isChiptuneComposition(snes16Bit)).toBe(false);
    expect(isChiptuneComposition(orchestra)).toBe(false);

    // Smart auto-hissyfilter when addon is ready
    expect(resolveEffectiveHissyfilter(nesPreset, true)).toBe(0);
    expect(resolveEffectiveHissyfilter(kagePreset, true)).toBe(0);
    expect(resolveEffectiveHissyfilter(nesEnsembleBlock, true)).toBe(0);
    expect(resolveEffectiveHissyfilter(snes16Bit, true)).toBe(0.25);
    expect(resolveEffectiveHissyfilter(orchestra, true)).toBe(0.25);

    // Explicit user override still wins on both 8-bit and regular tracks
    expect(resolveEffectiveHissyfilter({ ...nesPreset, hissyfilter: 0.35 }, true)).toBe(0.35);
    expect(resolveEffectiveHissyfilter({ ...snes16Bit, hissyfilter: 0 }, true)).toBe(0);

    // Uninstalled addon or SFX always resolves to 0
    expect(resolveEffectiveHissyfilter(snes16Bit, false)).toBe(0);
    expect(resolveEffectiveHissyfilter(emptyComposition('sfx'), true)).toBe(0);
  });
});

test.describe('V9.0 duration-form suggestion & modified-star metadata unit tests', () => {
  function makeStages(count, lyricsAt = {}) {
    return Array.from({ length: count }, (_, idx) => ({
      id: `st-${idx + 1}`,
      tag: `Section ${idx + 1}`,
      cue: '',
      lyrics: lyricsAt[idx] || '',
      blocks: [],
      enabled: true,
    }));
  }

  function makeBlueprint(id, mode, stageCount, minDuration, maxDuration, recommendedDuration) {
    return {
      id,
      mode,
      icon: 'layers',
      accent: '#38bdf8',
      name: { 'zh-CN': id, en: id },
      summary: { 'zh-CN': id, en: id },
      recommended_duration: recommendedDuration,
      min_duration: minDuration,
      max_duration: maxDuration,
      stages: Array.from({ length: stageCount }, (_, idx) => ({
        tag: `Stage ${idx + 1}`,
        cue: '',
        lyrics: '',
      })),
    };
  }

  function makeV9Catalog() {
    return {
      count: 0,
      categories: [],
      palettes: {
        instruments: { lead: [], harmony: [], bass: [], rhythm: [], texture: [] },
        emotions: [],
        dynamic_arcs: [],
        atmospheres: [],
        mixing_post: [],
      },
      presets: [],
      blueprints: [
        makeBlueprint('inst-short', 'instrumental', 2, 15, 45, 30),
        makeBlueprint('inst-medium', 'instrumental', 4, 40, 80, 60),
        makeBlueprint('inst-standard', 'instrumental', 6, 60, 135, 90),
        makeBlueprint('inst-epic', 'instrumental', 9, 140, 220, 180),
        makeBlueprint('vocal-short', 'vocal', 2, 15, 45, 30),
        makeBlueprint('vocal-standard', 'vocal', 6, 60, 130, 95),
        makeBlueprint('vocal-epic', 'vocal', 9, 140, 220, 180),
        makeBlueprint('sfx-oneshot', 'sfx', 1, 1, 10, 3),
      ],
    };
  }

  test('findDurationFormSuggestion returns null for auto/unchanged duration, SFX mode, locked ABC score, or missing blueprints', () => {
    const catalog = makeV9Catalog();
    const sixStageInst = {
      ...emptyComposition('instrumental'),
      duration: 90,
      stages: makeStages(6),
    };

    // Auto (null) or non-finite duration
    expect(findDurationFormSuggestion(sixStageInst, null, catalog)).toBeNull();
    expect(findDurationFormSuggestion(sixStageInst, Number.NaN, catalog)).toBeNull();

    // Unchanged duration (even if already cramped)
    const alreadyShort = { ...sixStageInst, duration: 30 };
    expect(findDurationFormSuggestion(alreadyShort, 30, catalog)).toBeNull();

    // SFX mode
    const sfxComp = {
      ...emptyComposition('sfx'),
      duration: 3,
      stages: makeStages(6),
    };
    expect(findDurationFormSuggestion(sfxComp, 30, catalog)).toBeNull();

    // Locked ABC score present
    const scoredComp = {
      ...sixStageInst,
      score: 'X:1\nM:4/4\nL:1/4\nK:C\nC D E F |',
    };
    expect(findDurationFormSuggestion(scoredComp, 30, catalog)).toBeNull();

    // Missing catalog or empty blueprints
    expect(findDurationFormSuggestion(sixStageInst, 30, undefined)).toBeNull();
    expect(findDurationFormSuggestion(sixStageInst, 30, { ...catalog, blueprints: [] })).toBeNull();
  });

  test('findDurationFormSuggestion detects too_short when a 6-stage composition is shortened to 30s', () => {
    const catalog = makeV9Catalog();
    const sixStageInst = {
      ...emptyComposition('instrumental'),
      duration: 90,
      stages: makeStages(6),
    };

    const instSuggestion = findDurationFormSuggestion(sixStageInst, 30, catalog);
    expect(instSuggestion).not.toBeNull();
    expect(instSuggestion.status).toBe('too_short');
    expect(instSuggestion.targetDuration).toBe(30);
    expect(instSuggestion.currentSections).toBe(6);
    expect(instSuggestion.currentMin).toBe(60);
    expect(instSuggestion.currentMax).toBe(135);
    expect(instSuggestion.blueprint.id).toBe('inst-short');
    expect(instSuggestion.blueprint.mode).toBe('instrumental');
    expect(instSuggestion.blueprint.stages.length).toBeLessThan(6);
    expect(instSuggestion.hasLyrics).toBe(false);

    const sixStageVocal = {
      ...emptyComposition('vocal'),
      duration: 95,
      stages: makeStages(6),
    };
    const vocalSuggestion = findDurationFormSuggestion(sixStageVocal, 30, catalog);
    expect(vocalSuggestion).not.toBeNull();
    expect(vocalSuggestion.status).toBe('too_short');
    expect(vocalSuggestion.blueprint.id).toBe('vocal-short');
    expect(vocalSuggestion.blueprint.mode).toBe('vocal');
    expect(vocalSuggestion.blueprint.stages.length).toBeLessThan(6);
    expect(vocalSuggestion.hasLyrics).toBe(false);
  });

  test('findDurationFormSuggestion detects too_long when a 2-stage composition is lengthened to 180s', () => {
    const catalog = makeV9Catalog();
    const twoStageInst = {
      ...emptyComposition('instrumental'),
      duration: 30,
      stages: makeStages(2),
    };

    const instSuggestion = findDurationFormSuggestion(twoStageInst, 180, catalog);
    expect(instSuggestion).not.toBeNull();
    expect(instSuggestion.status).toBe('too_long');
    expect(instSuggestion.targetDuration).toBe(180);
    expect(instSuggestion.currentSections).toBe(2);
    expect(instSuggestion.currentMin).toBe(15);
    expect(instSuggestion.currentMax).toBe(50);
    expect(instSuggestion.blueprint.id).toBe('inst-epic');
    expect(instSuggestion.blueprint.mode).toBe('instrumental');
    expect(instSuggestion.blueprint.stages.length).toBeGreaterThan(2);
    expect(instSuggestion.hasLyrics).toBe(false);

    const twoStageVocal = {
      ...emptyComposition('vocal'),
      duration: 30,
      stages: makeStages(2),
    };
    const vocalSuggestion = findDurationFormSuggestion(twoStageVocal, 180, catalog);
    expect(vocalSuggestion).not.toBeNull();
    expect(vocalSuggestion.status).toBe('too_long');
    expect(vocalSuggestion.blueprint.id).toBe('vocal-epic');
    expect(vocalSuggestion.blueprint.mode).toBe('vocal');
    expect(vocalSuggestion.blueprint.stages.length).toBeGreaterThan(2);
  });

  test('findDurationFormSuggestion returns null when nextDuration is within the comfortable range', () => {
    const catalog = makeV9Catalog();
    // 6-stage instrumental comfortable range is [60 - 10, 135 + 15] = [50, 150]
    const sixStageInst = {
      ...emptyComposition('instrumental'),
      duration: 90,
      stages: makeStages(6),
    };
    expect(findDurationFormSuggestion(sixStageInst, 50, catalog)).toBeNull();
    expect(findDurationFormSuggestion(sixStageInst, 75, catalog)).toBeNull();
    expect(findDurationFormSuggestion(sixStageInst, 120, catalog)).toBeNull();
    expect(findDurationFormSuggestion(sixStageInst, 150, catalog)).toBeNull();

    // 2-stage instrumental comfortable range is [15 - 10, 50 + 15] = [5, 65]
    const twoStageInst = {
      ...emptyComposition('instrumental'),
      duration: 30,
      stages: makeStages(2),
    };
    expect(findDurationFormSuggestion(twoStageInst, 20, catalog)).toBeNull();
    expect(findDurationFormSuggestion(twoStageInst, 45, catalog)).toBeNull();
    expect(findDurationFormSuggestion(twoStageInst, 65, catalog)).toBeNull();
  });

  test('findDurationFormSuggestion sets hasLyrics accurately for vocal vs instrumental stages', () => {
    const catalog = makeV9Catalog();

    const vocalWithLyrics = {
      ...emptyComposition('vocal'),
      duration: 95,
      stages: makeStages(6, { 1: 'First verse line\nSecond verse line' }),
    };
    const withLyricsRes = findDurationFormSuggestion(vocalWithLyrics, 30, catalog);
    expect(withLyricsRes).not.toBeNull();
    expect(withLyricsRes.hasLyrics).toBe(true);

    const vocalWhitespaceOnly = {
      ...emptyComposition('vocal'),
      duration: 95,
      stages: makeStages(6, { 1: '   \n\t  ' }),
    };
    const noLyricsRes = findDurationFormSuggestion(vocalWhitespaceOnly, 30, catalog);
    expect(noLyricsRes).not.toBeNull();
    expect(noLyricsRes.hasLyrics).toBe(false);

    // Lyrics only inside a disabled stage should not trigger hasLyrics
    const stagesWithDisabledLyrics = makeStages(7, { 6: 'Disabled lyric line' });
    stagesWithDisabledLyrics[6].enabled = false;
    const vocalDisabledLyrics = {
      ...emptyComposition('vocal'),
      duration: 95,
      stages: stagesWithDisabledLyrics,
    };
    const disabledLyricsRes = findDurationFormSuggestion(vocalDisabledLyrics, 30, catalog);
    expect(disabledLyricsRes).not.toBeNull();
    expect(disabledLyricsRes.hasLyrics).toBe(false);

    // Instrumental mode always reports hasLyrics: false
    const instWithStrayText = {
      ...emptyComposition('instrumental'),
      duration: 90,
      stages: makeStages(6, { 0: 'Stray note' }),
    };
    const instRes = findDurationFormSuggestion(instWithStrayText, 30, catalog);
    expect(instRes).not.toBeNull();
    expect(instRes.hasLyrics).toBe(false);
  });

  test('isBasicParamModified and countModifiedBasics return false / 0 when matching baseline and flag music parameter changes', () => {
    for (const mode of ['instrumental', 'vocal']) {
      const comp = emptyComposition(mode);
      const baseline = settingsBaseline(comp, undefined, 'en');

      expect(isBasicParamModified(comp, baseline, 'bpm')).toBe(false);
      expect(isBasicParamModified(comp, baseline, 'keyscale')).toBe(false);
      expect(isBasicParamModified(comp, baseline, 'timesignature')).toBe(false);
      expect(isBasicParamModified(comp, baseline, 'duration')).toBe(false);
      expect(countModifiedBasics(comp, baseline)).toBe(0);

      // Whitespace-only keyscale difference does not count as modified
      const paddedKey = { ...comp, keyscale: `  ${baseline.keyscale || ''}  ` };
      expect(isBasicParamModified(paddedKey, baseline, 'keyscale')).toBe(false);
      expect(countModifiedBasics(paddedKey, baseline)).toBe(0);

      // Individual basic param changes
      const bpmChanged = { ...comp, bpm: (baseline.bpm || 120) + 12 };
      expect(isBasicParamModified(bpmChanged, baseline, 'bpm')).toBe(true);
      expect(isBasicParamModified(bpmChanged, baseline, 'keyscale')).toBe(false);
      expect(countModifiedBasics(bpmChanged, baseline)).toBe(1);

      const keyChanged = { ...comp, keyscale: baseline.keyscale === 'D minor' ? 'C major' : 'D minor' };
      expect(isBasicParamModified(keyChanged, baseline, 'keyscale')).toBe(true);
      expect(countModifiedBasics(keyChanged, baseline)).toBe(1);

      const meterChanged = { ...comp, timesignature: baseline.timesignature === 3 ? 4 : 3 };
      expect(isBasicParamModified(meterChanged, baseline, 'timesignature')).toBe(true);
      expect(countModifiedBasics(meterChanged, baseline)).toBe(1);

      const durChanged = { ...comp, duration: baseline.duration === 90 ? 120 : 90 };
      expect(isBasicParamModified(durChanged, baseline, 'duration')).toBe(true);
      expect(countModifiedBasics(durChanged, baseline)).toBe(1);

      // All four changed together
      const allChanged = {
        ...comp,
        bpm: (baseline.bpm || 120) + 20,
        keyscale: 'F# minor',
        timesignature: 6,
        duration: 135,
      };
      expect(isBasicParamModified(allChanged, baseline, 'bpm')).toBe(true);
      expect(isBasicParamModified(allChanged, baseline, 'keyscale')).toBe(true);
      expect(isBasicParamModified(allChanged, baseline, 'timesignature')).toBe(true);
      expect(isBasicParamModified(allChanged, baseline, 'duration')).toBe(true);
      expect(countModifiedBasics(allChanged, baseline)).toBe(4);
    }
  });

  test('isBasicParamModified and countModifiedBasics ignore musical fields in SFX mode and only flag duration', () => {
    const sfx = emptyComposition('sfx');
    const baseline = settingsBaseline(sfx, undefined, 'en');

    expect(isBasicParamModified(sfx, baseline, 'bpm')).toBe(false);
    expect(isBasicParamModified(sfx, baseline, 'keyscale')).toBe(false);
    expect(isBasicParamModified(sfx, baseline, 'timesignature')).toBe(false);
    expect(isBasicParamModified(sfx, baseline, 'duration')).toBe(false);
    expect(countModifiedBasics(sfx, baseline)).toBe(0);

    const sfxMusicalEditsOnly = {
      ...sfx,
      bpm: 140,
      keyscale: 'E minor',
      timesignature: 3,
    };
    expect(isBasicParamModified(sfxMusicalEditsOnly, baseline, 'bpm')).toBe(false);
    expect(isBasicParamModified(sfxMusicalEditsOnly, baseline, 'keyscale')).toBe(false);
    expect(isBasicParamModified(sfxMusicalEditsOnly, baseline, 'timesignature')).toBe(false);
    expect(isBasicParamModified(sfxMusicalEditsOnly, baseline, 'duration')).toBe(false);
    expect(countModifiedBasics(sfxMusicalEditsOnly, baseline)).toBe(0);

    const sfxWithDuration = {
      ...sfxMusicalEditsOnly,
      duration: (baseline.duration ?? 3) + 5,
    };
    expect(isBasicParamModified(sfxWithDuration, baseline, 'bpm')).toBe(false);
    expect(isBasicParamModified(sfxWithDuration, baseline, 'keyscale')).toBe(false);
    expect(isBasicParamModified(sfxWithDuration, baseline, 'timesignature')).toBe(false);
    expect(isBasicParamModified(sfxWithDuration, baseline, 'duration')).toBe(true);
    expect(countModifiedBasics(sfxWithDuration, baseline)).toBe(1);
  });

  test('isGroupModified reports modified groups accurately and respects the hide list', () => {
    const comp = emptyComposition('instrumental');
    const baseline = settingsBaseline(comp, undefined, 'en');

    expect(changedSettings(comp, baseline, true)).toEqual([]);
    expect(isGroupModified([], 'takes')).toBe(false);
    expect(isGroupModified([], 'score')).toBe(false);
    expect(isGroupModified([], 'render')).toBe(false);
    expect(isGroupModified([], 'prompt')).toBe(false);

    // Only format changed -> lights up 'render' unless 'format' is hidden
    const formatChanged = changedSettings({ ...comp, format: 'wav' }, baseline, true);
    expect(formatChanged).toEqual(['format']);
    expect(isGroupModified(formatChanged, 'render')).toBe(true);
    expect(isGroupModified(formatChanged, 'takes')).toBe(false);
    expect(isGroupModified(formatChanged, 'score')).toBe(false);
    expect(isGroupModified(formatChanged, 'prompt')).toBe(false);
    expect(isGroupModified(formatChanged, 'render', ['format'])).toBe(false);

    // Another visible setting in 'render' still lights up the group when 'format' is hidden
    const formatAndCfg = changedSettings({ ...comp, format: 'wav', cfgScale: comp.cfgScale + 1 }, baseline, true);
    expect(formatAndCfg).toEqual(['cfgScale', 'format']);
    expect(isGroupModified(formatAndCfg, 'render', ['format'])).toBe(true);
    expect(isGroupModified(formatAndCfg, 'render', ['format', 'cfgScale'])).toBe(false);

    // Cross-group coverage (takes, score, prompt)
    const multiGroup = changedSettings(
      { ...comp, takeCount: 4, abc: !comp.abc, promptLang: 'zh-CN' },
      baseline,
      true,
    );
    expect(isGroupModified(multiGroup, 'takes')).toBe(true);
    expect(isGroupModified(multiGroup, 'score')).toBe(true);
    expect(isGroupModified(multiGroup, 'prompt')).toBe(true);
    expect(isGroupModified(multiGroup, 'render')).toBe(false);
    expect(isGroupModified(multiGroup, 'takes', ['takeCount'])).toBe(false);
    expect(isGroupModified(multiGroup, 'score', ['abc'])).toBe(false);
    expect(isGroupModified(multiGroup, 'prompt', ['promptLang'])).toBe(false);
  });
});

test.describe('V9.1 stage block migration unit tests', () => {
  const makeBlock = (uid, value, kind = 'instrument') => ({
    uid,
    kind,
    value,
    labelZh: value,
    labelEn: value,
    enabled: true,
    accent: '#38bdf8',
  });

  const makeStage = (tag, { blocks = [], customCue = '', lyrics = '' } = {}) => ({
    id: `stg-${tag.toLowerCase().replace(/\s+/g, '-')}`,
    tag,
    enabled: true,
    blocks,
    customCue,
    lyrics,
  });

  test('1. exact tag match preserves blocks, customCue, and lyrics 1:1 with zero dropped blocks', () => {
    const bIntro = makeBlock('b1', 'warm analog pad', 'atmosphere');
    const bVerse1 = makeBlock('b2', 'fingerpicked acoustic guitar');
    const bVerse2 = makeBlock('b3', 'upright bass');
    const bChorus = makeBlock('b4', 'soaring strings');

    const oldStages = [
      makeStage('  intro ', { blocks: [bIntro], customCue: 'soft tape hiss', lyrics: '' }),
      makeStage('Verse 1', { blocks: [bVerse1, bVerse2], customCue: 'intimate close-mic', lyrics: 'Walking down the rain-lit street' }),
      makeStage('CHORUS', { blocks: [bChorus], customCue: '', lyrics: 'Lights rise above the skyline' }),
    ];

    const targets = [
      { tag: 'Intro', cue: 'default intro cue', lyrics: 'default intro lyric' },
      { tag: 'Verse 1', cue: 'default verse cue', lyrics: '' },
      { tag: 'Chorus', cue: 'default chorus cue', lyrics: '' },
    ];

    const plan = planStageMigration(oldStages, targets);

    expect(plan.fromCount).toBe(3);
    expect(plan.toCount).toBe(3);
    expect(plan.migratedBlockCount).toBe(4);
    expect(plan.droppedBlockCount).toBe(0);
    expect(plan.droppedStageNames).toEqual([]);
    expect(plan.hasLyricsLoss).toBe(false);
    expect(plan.nextStages).toHaveLength(3);

    expect(plan.nextStages[0].tag).toBe('Intro');
    expect(plan.nextStages[0].blocks).toEqual([bIntro]);
    expect(plan.nextStages[0].blocks).not.toBe(oldStages[0].blocks);
    expect(plan.nextStages[0].customCue).toBe('soft tape hiss');
    expect(plan.nextStages[0].lyrics).toBe('default intro lyric');

    expect(plan.nextStages[1].tag).toBe('Verse 1');
    expect(plan.nextStages[1].blocks).toEqual([bVerse1, bVerse2]);
    expect(plan.nextStages[1].customCue).toBe('intimate close-mic');
    expect(plan.nextStages[1].lyrics).toBe('Walking down the rain-lit street');

    expect(plan.nextStages[2].tag).toBe('Chorus');
    expect(plan.nextStages[2].blocks).toEqual([bChorus]);
    expect(plan.nextStages[2].customCue).toBe('default chorus cue');
    expect(plan.nextStages[2].lyrics).toBe('Lights rise above the skyline');
  });

  test('2. same-family match (Verse 1 -> Verse, Chorus 2 -> Chorus) migrates blocks cleanly with zero loss', () => {
    const bVerseA = makeBlock('bv1', 'muted Rhodes');
    const bVerseB = makeBlock('bv2', 'brushed snare');
    const bChorus = makeBlock('bc2', 'full brass stab');

    const oldStages = [
      makeStage('Verse 1', { blocks: [bVerseA, bVerseB], customCue: 'laid-back groove', lyrics: 'Verse line one' }),
      makeStage('Chorus 2', { blocks: [bChorus], customCue: 'explosive lift', lyrics: 'Chorus hook two' }),
    ];

    // Reversed target order proves matching uses Pass-2 family resolution rather than positional order
    const targets = [
      { tag: 'Chorus', cue: 'tpl chorus', lyrics: '' },
      { tag: 'Verse', cue: 'tpl verse', lyrics: '' },
    ];

    const plan = planStageMigration(oldStages, targets);

    expect(plan.fromCount).toBe(2);
    expect(plan.toCount).toBe(2);
    expect(plan.migratedBlockCount).toBe(3);
    expect(plan.droppedBlockCount).toBe(0);
    expect(plan.droppedStageNames).toEqual([]);
    expect(plan.hasLyricsLoss).toBe(false);

    expect(plan.nextStages[0].tag).toBe('Chorus');
    expect(plan.nextStages[0].blocks).toEqual([bChorus]);
    expect(plan.nextStages[0].customCue).toBe('explosive lift');
    expect(plan.nextStages[0].lyrics).toBe('Chorus hook two');

    expect(plan.nextStages[1].tag).toBe('Verse');
    expect(plan.nextStages[1].blocks).toEqual([bVerseA, bVerseB]);
    expect(plan.nextStages[1].customCue).toBe('laid-back groove');
    expect(plan.nextStages[1].lyrics).toBe('Verse line one');
  });

  test('3. expanding from 2 stages to 6 stages migrates 100% of blocks with zero loss', () => {
    const b1 = makeBlock('e1', 'solo cello');
    const b2 = makeBlock('e2', 'harp arpeggios');
    const b3 = makeBlock('e3', 'orchestral brass');
    const b4 = makeBlock('e4', 'taiko drums');
    const b5 = makeBlock('e5', 'cathedral reverb', 'mixing');

    const oldStages = [
      makeStage('Intro', { blocks: [b1, b2], customCue: 'sparse opening', lyrics: '' }),
      makeStage('Chorus', { blocks: [b3, b4, b5], customCue: 'full climax', lyrics: 'Rise into the storm' }),
    ];

    const sixTargets = [
      { tag: 'Intro', cue: 'tpl intro', lyrics: '' },
      { tag: 'Verse 1', cue: 'tpl verse 1', lyrics: '' },
      { tag: 'Pre-Chorus', cue: 'tpl pre', lyrics: '' },
      { tag: 'Chorus', cue: 'tpl chorus', lyrics: '' },
      { tag: 'Bridge', cue: 'tpl bridge', lyrics: '' },
      { tag: 'Outro', cue: 'tpl outro', lyrics: '' },
    ];

    const totalBlocks = 5;
    const plan = planStageMigration(oldStages, sixTargets);

    expect(plan.fromCount).toBe(2);
    expect(plan.toCount).toBe(6);
    expect(plan.migratedBlockCount).toBe(totalBlocks);
    expect(plan.droppedBlockCount).toBe(0);
    expect(plan.droppedStageNames).toEqual([]);
    expect(plan.hasLyricsLoss).toBe(false);
    expect(plan.nextStages).toHaveLength(6);

    expect(plan.nextStages[0].blocks).toEqual([b1, b2]);
    expect(plan.nextStages[0].customCue).toBe('sparse opening');
    expect(plan.nextStages[1].blocks).toEqual([]);
    expect(plan.nextStages[1].customCue).toBe('tpl verse 1');
    expect(plan.nextStages[2].blocks).toEqual([]);
    expect(plan.nextStages[3].blocks).toEqual([b3, b4, b5]);
    expect(plan.nextStages[3].customCue).toBe('full climax');
    expect(plan.nextStages[3].lyrics).toBe('Rise into the storm');
    expect(plan.nextStages[4].blocks).toEqual([]);
    expect(plan.nextStages[5].blocks).toEqual([]);
    expect(plan.nextStages[5].customCue).toBe('tpl outro');
  });

  test('4. shrinking from 6 stages to 2 stages reports exact droppedBlockCount, droppedStageNames, and hasLyricsLoss while preserving matched stages', () => {
    const bIntro = makeBlock('s1', 'music box celesta');
    const bChorus1 = makeBlock('s2', 'lead synth');
    const bChorus2 = makeBlock('s3', 'punchy kick');
    const bBridge1 = makeBlock('s4', 'half-time snare');
    const bBridge2 = makeBlock('s5', 'distortion guitar');
    const bChorusTwo = makeBlock('s6', 'choir pad');

    const oldStages = [
      makeStage('Intro', { blocks: [bIntro], customCue: 'delicate bell intro', lyrics: '' }),
      makeStage('Verse 1', { blocks: [], customCue: '', lyrics: '' }),
      makeStage('Chorus', { blocks: [bChorus1, bChorus2], customCue: 'wide hook', lyrics: 'Stay with the melody' }),
      makeStage('Verse 2', { blocks: [], customCue: '', lyrics: '' }),
      makeStage('Bridge', { blocks: [bBridge1, bBridge2], customCue: 'dramatic breakdown', lyrics: 'Bridge lyric that will drop' }),
      makeStage('Chorus 2', { blocks: [bChorusTwo], customCue: 'final reprise', lyrics: '' }),
    ];

    const twoTargets = [
      { tag: 'Intro', cue: 'tpl intro', lyrics: '' },
      { tag: 'Chorus', cue: 'tpl chorus', lyrics: '' },
    ];

    const plan = planStageMigration(oldStages, twoTargets);

    expect(plan.fromCount).toBe(6);
    expect(plan.toCount).toBe(2);
    expect(plan.migratedBlockCount).toBe(3);
    expect(plan.droppedBlockCount).toBe(3);
    expect(plan.droppedStageNames).toEqual(['Bridge', 'Chorus 2']);
    expect(plan.hasLyricsLoss).toBe(true);

    expect(plan.nextStages).toHaveLength(2);
    expect(plan.nextStages[0].tag).toBe('Intro');
    expect(plan.nextStages[0].blocks).toEqual([bIntro]);
    expect(plan.nextStages[0].customCue).toBe('delicate bell intro');
    expect(plan.nextStages[1].tag).toBe('Chorus');
    expect(plan.nextStages[1].blocks).toEqual([bChorus1, bChorus2]);
    expect(plan.nextStages[1].customCue).toBe('wide hook');
    expect(plan.nextStages[1].lyrics).toBe('Stay with the melody');

    // When dropped stages carry blocks but no lyrics, hasLyricsLoss stays false
    const noLyricsStages = oldStages.map(stg =>
      stg.tag === 'Bridge' ? { ...stg, lyrics: '   ' } : stg,
    );
    const planNoLyricsLoss = planStageMigration(noLyricsStages, twoTargets);
    expect(planNoLyricsLoss.droppedBlockCount).toBe(3);
    expect(planNoLyricsLoss.droppedStageNames).toEqual(['Bridge', 'Chorus 2']);
    expect(planNoLyricsLoss.hasLyricsLoss).toBe(false);
  });

  test('5. positional Pass-3 fallback prioritizes unused old stages carrying blocks or lyrics over empty ones', () => {
    const bIntro = makeBlock('p1', 'piano motif');
    const bSolo1 = makeBlock('p2', 'overdriven electric guitar');
    const bSolo2 = makeBlock('p3', 'crash cymbals');

    const oldStages = [
      makeStage('Intro', { blocks: [bIntro], customCue: 'quiet intro', lyrics: '' }),
      makeStage('Empty Slot A', { blocks: [], customCue: 'ignored empty cue A', lyrics: '' }),
      makeStage('Empty Slot B', { blocks: [], customCue: 'ignored empty cue B', lyrics: '' }),
      makeStage('Guitar Solo', { blocks: [bSolo1, bSolo2], customCue: 'soaring lead', lyrics: '' }),
      makeStage('Spoken Interlude', { blocks: [], customCue: '', lyrics: 'Whispered voiceover line' }),
    ];

    const targets = [
      { tag: 'Intro', cue: 'tpl intro', lyrics: '' },
      { tag: 'Theme A', cue: 'tpl theme A', lyrics: '' },
      { tag: 'Theme B', cue: 'tpl theme B', lyrics: '' },
    ];

    const plan = planStageMigration(oldStages, targets);

    expect(plan.fromCount).toBe(5);
    expect(plan.toCount).toBe(3);
    expect(plan.migratedBlockCount).toBe(3);
    expect(plan.droppedBlockCount).toBe(0);
    expect(plan.droppedStageNames).toEqual([]);
    expect(plan.hasLyricsLoss).toBe(false);

    // Pass 1 keeps Intro 1:1
    expect(plan.nextStages[0].tag).toBe('Intro');
    expect(plan.nextStages[0].blocks).toEqual([bIntro]);
    expect(plan.nextStages[0].customCue).toBe('quiet intro');

    // Pass 3 skips Empty Slot A/B and maps content-bearing stages in order: Guitar Solo -> Theme A, Spoken Interlude -> Theme B
    expect(plan.nextStages[1].tag).toBe('Theme A');
    expect(plan.nextStages[1].blocks).toEqual([bSolo1, bSolo2]);
    expect(plan.nextStages[1].customCue).toBe('soaring lead');

    expect(plan.nextStages[2].tag).toBe('Theme B');
    expect(plan.nextStages[2].blocks).toEqual([]);
    expect(plan.nextStages[2].customCue).toBe('tpl theme B');
    expect(plan.nextStages[2].lyrics).toBe('Whispered voiceover line');
  });

  test('6. applyBlueprintToComposition integrates planStageMigration so stage blocks survive blueprint switching consistently', () => {
    const bIntro = makeBlock('bp1', 'vinyl crackle', 'atmosphere');
    const bThemeA = makeBlock('bp2', 'warm Rhodes');
    const bBridge = makeBlock('bp3', 'string swell');
    const bOutro = makeBlock('bp4', 'soft piano tail');

    const start = createEmptyComposition();
    start.baseStageCues = ['stale cue'];
    start.stages = [
      makeStage('Intro', { blocks: [bIntro], customCue: 'lofi tape start', lyrics: '' }),
      makeStage('Theme A', { blocks: [bThemeA], customCue: 'gentle pulse', lyrics: '' }),
      makeStage('Theme B', { blocks: [], customCue: '', lyrics: '' }),
      makeStage('Bridge', { blocks: [bBridge], customCue: 'tension build', lyrics: '' }),
      makeStage('Theme A Reprise', { blocks: [], customCue: '', lyrics: '' }),
      makeStage('Outro', { blocks: [bOutro], customCue: 'fade to dusk', lyrics: '' }),
    ];

    const fourStageBp = {
      id: 'pop-compact-4',
      mode: 'vocal',
      icon: 'music',
      accent: '#22c55e',
      name: { 'zh-CN': '紧凑四段', en: 'Compact 4' },
      summary: { 'zh-CN': '', en: '' },
      recommended_duration: 60,
      min_duration: 45,
      max_duration: 90,
      stages: [
        { tag: 'Intro', cue: 'bp intro', lyrics: '' },
        { tag: 'Verse 1', cue: 'bp verse 1', lyrics: '' },
        { tag: 'Chorus 1', cue: 'bp chorus 1', lyrics: '' },
        { tag: 'Outro', cue: 'bp outro', lyrics: '' },
      ],
    };

    const switched = applyBlueprintToComposition(start, fourStageBp);

    expect(switched.duration).toBe(60);
    expect(switched.baseStageCues).toBeUndefined();
    expect(switched.stages).toHaveLength(4);
    // Exact matches preserve Intro & Outro; Pass 3 rescues Theme A & Bridge into Verse 1 & Chorus 1
    expect(switched.stages[0].tag).toBe('Intro');
    expect(switched.stages[0].blocks).toEqual([bIntro]);
    expect(switched.stages[0].customCue).toBe('lofi tape start');
    expect(switched.stages[1].tag).toBe('Verse 1');
    expect(switched.stages[1].blocks).toEqual([bThemeA]);
    expect(switched.stages[2].tag).toBe('Chorus 1');
    expect(switched.stages[2].blocks).toEqual([bBridge]);
    expect(switched.stages[3].tag).toBe('Outro');
    expect(switched.stages[3].blocks).toEqual([bOutro]);
    expect(switched.stages[3].customCue).toBe('fade to dusk');

    // Second consecutive blueprint switch verifies Pass-2 family matching preserves migrated blocks end-to-end
    const expandedBp = {
      id: 'vocal-anthem-6',
      mode: 'vocal',
      icon: 'mic',
      accent: '#a855f7',
      name: { 'zh-CN': '人声六段', en: 'Vocal Anthem 6' },
      summary: { 'zh-CN': '', en: '' },
      recommended_duration: 105,
      min_duration: 75,
      max_duration: 140,
      stages: [
        { tag: 'Intro', cue: 'anthem intro', lyrics: '' },
        { tag: 'Verse', cue: 'anthem verse', lyrics: '' },
        { tag: 'Pre-Chorus', cue: 'anthem pre', lyrics: '' },
        { tag: 'Chorus', cue: 'anthem chorus', lyrics: '' },
        { tag: 'Bridge', cue: 'anthem bridge', lyrics: '' },
        { tag: 'Outro', cue: 'anthem outro', lyrics: '' },
      ],
    };

    const switchedAgain = applyBlueprintToComposition(switched, expandedBp);
    expect(switchedAgain.duration).toBe(105);
    expect(switchedAgain.stages).toHaveLength(6);
    expect(switchedAgain.stages[0].blocks).toEqual([bIntro]);
    expect(switchedAgain.stages[1].blocks).toEqual([bThemeA]);
    expect(switchedAgain.stages[2].blocks).toEqual([]);
    expect(switchedAgain.stages[3].blocks).toEqual([bBridge]);
    expect(switchedAgain.stages[4].blocks).toEqual([]);
    expect(switchedAgain.stages[5].blocks).toEqual([bOutro]);

    // Original composition stages remain untouched (immutability check)
    expect(start.stages).toHaveLength(6);
    expect(start.stages[1].blocks).toEqual([bThemeA]);
  });
});
