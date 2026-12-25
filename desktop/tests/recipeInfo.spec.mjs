import { test, expect } from '@playwright/test';
import { parseAbcSections } from '../ui/studio/recipeInfo.ts';
import {
  applyBlueprintToComposition,
  createEmptyComposition,
  libraryEntryToModular,
  trackToModular,
} from '../ui/modularUtils.ts';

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
    expect(next.loopPenalty).toBe(1.2);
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
  });
});
