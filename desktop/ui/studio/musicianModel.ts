import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type React from 'react';
import type { Locale, ModularComposition, ModularStage } from '../types';
import { findBlock, type LaneId, type NewBlockTemplate } from './compositionOps';

export type Translate = (key: string, vars?: Record<string, string | number>) => string;

/** What the inspector shows. */
export type Selection = { type: 'song' } | { type: 'stage'; id: string } | { type: 'block'; uid: string };

export const SONG: Selection = { type: 'song' };

/** The selection, or the whole song when the selected thing is gone. */
export function validSelection(comp: ModularComposition, selection: Selection): Selection {
  if (selection.type === 'stage' && !comp.stages.some(s => s.id === selection.id)) return SONG;
  if (selection.type === 'block' && !findBlock(comp, selection.uid)) return SONG;
  return selection;
}

/** Where a click in the library adds a module. */
export function laneOfSelection(comp: ModularComposition, selection: Selection): LaneId {
  if (selection.type === 'stage') return { stageId: selection.id };
  if (selection.type === 'block') return findBlock(comp, selection.uid)?.lane || 'global';
  return 'global';
}

// ---- Sections ----

export const SECTION_TYPES = ['Intro', 'Verse', 'Pre-Chorus', 'Chorus', 'Bridge', 'Solo', 'Breakdown', 'Outro'];

const SECTION_ZH: Record<string, string> = {
  intro: '前奏',
  verse: '主歌',
  'pre-chorus': '预副歌',
  chorus: '副歌',
  'final chorus': '最终副歌',
  bridge: '桥段',
  solo: '独奏',
  breakdown: '间奏',
  interlude: '间奏',
  outro: '尾奏',
  theme: '主题',
  hook: 'Hook',
};

/** Tags are English because the model reads them; common ones are shown translated. */
export function sectionLabel(tag: string, locale: Locale): string {
  if (locale !== 'zh-CN') return tag;
  const m = /^(.+?)(?:\s+(\d+|[A-Z]))?(\s+reprise)?$/i.exec(tag.trim());
  const name = m && SECTION_ZH[m[1].toLowerCase()];
  return name ? [name, m[2], m[3] && '再现'].filter(Boolean).join(' ') : tag;
}

export function laneName(comp: ModularComposition, lane: LaneId, locale: Locale, t: Translate): string {
  if (lane === 'global') return t('pro.song');
  return sectionLabel(comp.stages.find(s => s.id === lane.stageId)?.tag || '', locale);
}

/** "Verse" next to an existing "Verse 1" becomes "Verse 2". */
export function nextSectionTag(comp: ModularComposition, tag: string): string {
  const same = comp.stages.filter(s => s.tag.replace(/\s+\d+$/, '').toLowerCase() === tag.toLowerCase());
  return same.length ? `${tag} ${same.length + 1}` : tag;
}

/** Relative length by section type and lines of lyrics. The engine plans the real one. */
export function sectionWeight(stage: ModularStage): number {
  const base = /intro|outro|bridge|break|solo|pre-chorus|interlude/i.test(stage.tag) ? 8 : 14;
  return Math.max(base, stage.lyrics.split('\n').filter(line => line.trim()).length * 3);
}

// ---- Dragging ----

export type DragItem =
  | { kind: 'template'; block: NewBlockTemplate }
  | { kind: 'block'; uid: string }
  | { kind: 'stage'; id: string }
  | { kind: 'new-stage'; tag: string }
  | { kind: 'preset'; id: string }
  | { kind: 'files' };

export interface StudioDrag {
  item: DragItem | null;
  start: (e: React.DragEvent, item: DragItem) => void;
  /** A file from outside the window came in. */
  enterFiles: () => void;
  end: () => void;
}

/** Alt as in the shortcuts, Ctrl as in every file manager. */
export function isCopyDrag(e: React.DragEvent): boolean {
  return e.altKey || e.ctrlKey;
}

/**
 * The browser hides what is dragged until the drop, so the page keeps it: only then can it show
 * where the thing fits. Nothing is offered as text, or a text field would take it.
 */
export function useStudioDrag(): StudioDrag {
  const [item, setItem] = useState<DragItem | null>(null);
  const timer = useRef(0);

  const end = useCallback(() => {
    window.clearTimeout(timer.current);
    setItem(null);
  }, []);
  const start = useCallback((e: React.DragEvent, next: DragItem) => {
    const moves = next.kind === 'block' || next.kind === 'stage';
    e.dataTransfer.effectAllowed = moves ? 'copyMove' : 'copy';
    e.dataTransfer.setData('application/x-tape-deck', next.kind);
    // Changing the page inside `dragstart` makes Chromium drop the drag.
    timer.current = window.setTimeout(() => setItem(next), 0);
  }, []);
  const enterFiles = useCallback(() => setItem(prev => (prev?.kind === 'files' ? prev : { kind: 'files' })), []);

  useEffect(() => {
    // After the drop handlers, which still need the item.
    const later = () => window.setTimeout(end, 0);
    window.addEventListener('dragend', end);
    window.addEventListener('drop', later, true);
    return () => {
      window.removeEventListener('dragend', end);
      window.removeEventListener('drop', later, true);
    };
  }, [end]);

  return useMemo(() => ({ item, start, enterFiles, end }), [item, start, enterFiles, end]);
}

/** Insertion point under the pointer among the items of a row, a column or wrapped lines. */
export function insertionIndex(e: React.DragEvent, container: Element, selector: string, flow: 'x' | 'y' | 'wrap'): number {
  const rects = [...container.querySelectorAll(selector)].map(el => el.getBoundingClientRect());
  const at = rects.findIndex(r => {
    if (flow === 'x') return e.clientX < r.left + r.width / 2;
    if (flow === 'y') return e.clientY < r.top + r.height / 2;
    return e.clientY < r.top || (e.clientY <= r.bottom && e.clientX < r.left + r.width / 2);
  });
  return at < 0 ? rects.length : at;
}
