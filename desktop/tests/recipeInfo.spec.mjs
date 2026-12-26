import { test, expect } from '@playwright/test';
import { parseAbcSections, recipeChanges } from '../ui/studio/recipeInfo.ts';
import {
  applyBlueprintToComposition,
  createEmptyComposition,
  libraryEntryToModular,
  presetToModular,
  trackToModular,
} from '../ui/modularUtils.ts';
import { emptyComposition, quickStyle } from '../ui/studio/compositionOps.ts';
import { applyReverseStyle } from '../ui/studio/reverseOps.ts';
import {
  SAMPLER_DEFAULT_STEPS,
  changedSettings,
  resetSettings,
  resolveEffectiveHissyfilter,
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

  test('applyBlueprintToComposition clears loopMode and restores 1.05 penalty on non-loop blueprint', () => {
    const start = { ...createEmptyComposition(), loopMode: true, loopPenalty: 1.05 };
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

  test('trackToModular sets loopPenalty 1.05 when track.loop_mode is true', () => {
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
    expect(comp.loopPenalty).toBe(1.05);
    expect(comp.abc).toBe(true);
    expect(comp.sampler).toBe('euler50');
    expect(comp.steps).toBe(50);
    expect(comp.hissyfilter).toBeUndefined();
  });
});

test.describe('V7.3 quality defaults & smart hissyfilter unit tests', () => {
  const t = (key) => key;

  test('createEmptyComposition vs emptyComposition(sfx) defaults are cleanly isolated', () => {
    const music = createEmptyComposition();
    expect(music.abc).toBe(true);
    expect(music.sampler).toBe('euler50');
    expect(music.steps).toBe(50);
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

  test('applyBlueprintToComposition isolates SFX and restores music quality defaults on return', () => {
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
    expect(backToMusic.abc).toBe(true);
    expect(backToMusic.sampler).toBe('euler50');
    expect(backToMusic.steps).toBe(50);
    expect(backToMusic.loopPenalty).toBe(1.25);
    expect(backToMusic.hissyfilter).toBeUndefined();
    expect(backToMusic.lockPlanCaption).toBe(false);
  });

  test('presetToModular and libraryEntryToModular preserve lock_plan_caption and V7.3 defaults', () => {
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
    expect(fromPreset.sampler).toBe('euler50');
    expect(fromPreset.steps).toBe(50);
    expect(fromPreset.loopPenalty).toBe(1.05);
    expect(fromPreset.hissyfilter).toBeUndefined();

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
    expect(fromLib.abc).toBe(true);
    expect(fromLib.lockPlanCaption).toBe(true);
    expect(fromLib.sampler).toBe('euler50');
    expect(fromLib.steps).toBe(50);
    expect(fromLib.loopPenalty).toBe(1.05);
    expect(fromLib.hissyfilter).toBeUndefined();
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

  test('applyReverseStyle preserves V7.3 music & SFX defaults cleanly', () => {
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
    expect(musicComp.abc).toBe(true);
    expect(musicComp.sampler).toBe('euler50');
    expect(musicComp.steps).toBe(50);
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

  test('resetSettings syncs steps when resetting sampler unless user overrode steps manually', () => {
    expect(SAMPLER_DEFAULT_STEPS).toEqual({ euler50: 50, midpoint: 16, ab3: 15, euler16: 16 });
    const baseline = emptyComposition('instrumental');
    const switched = { ...baseline, sampler: 'midpoint', steps: 16 };
    expect(changedSettings(switched, baseline, true)).toEqual(['sampler', 'steps']);

    const synced = resetSettings(switched, baseline, ['sampler']);
    expect(synced.sampler).toBe('euler50');
    expect(synced.steps).toBe(50);
    expect(changedSettings(synced, baseline, true)).toEqual([]);

    const manualSteps = { ...baseline, sampler: 'midpoint', steps: 32 };
    const keptManual = resetSettings(manualSteps, baseline, ['sampler']);
    expect(keptManual.sampler).toBe('euler50');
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
    expect(musicComp.sampler).toBe('euler50');
    expect(musicComp.steps).toBe(50);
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
      sampler: 'midpoint',
      sections: [],
    };
    const fromPreset = presetToModular(lockedPreset, undefined, 'en');
    expect(fromPreset.takeStrategy).toBe('twin-seeds');
    expect(fromPreset.sampler).toBe('midpoint');
    expect(fromPreset.steps).toBe(16);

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
    expect(fromLib.sampler).toBe('midpoint');
    expect(fromLib.steps).toBe(16);

    const quickDefault = emptyComposition('instrumental');
    expect(quickDefault.takeStrategy).toBe('safe-vs-creative');
    const quickLoaded = quickStyle(quickDefault, fromPreset, catalog, 'en');
    expect(quickLoaded.lockPlanCaption).toBe(true);
    expect(quickLoaded.takeStrategy).toBe('twin-seeds');
  });
});
