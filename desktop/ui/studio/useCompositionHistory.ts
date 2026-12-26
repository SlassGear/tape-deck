import { useCallback, useEffect, useMemo, useReducer } from 'react';
import type { ActiveReferenceTape, ModularComposition } from '../types';
import { emptyComposition } from './compositionOps';

/** What the studio edits: the composition and the reference it came from, undone together. */
export interface StudioDoc {
  composition: ModularComposition;
  reference: ActiveReferenceTape | null;
}

const LIMIT = 50;
const MERGE_MS = 900;
/** Fields changed by typing or dragging a slider: a run of changes is one step. */
const CONTINUOUS = new Set<keyof ModularComposition>([
  'name', 'freePrompt', 'vocalStyle', 'seed', 'score', 'bpm', 'duration', 'steps',
  'musicTemperature', 'loopPenalty', 'cfgScale', 'hissyfilter', 'scoreSemitones', 'scoreOctaves',
]);

interface History {
  past: StudioDoc[];
  present: StudioDoc;
  future: StudioDoc[];
  mergeKey: string | null;
  at: number;
}

export interface HistorySetOptions {
  merge?: boolean;
}

type Update = (doc: StudioDoc) => StudioDoc;
type Action = { type: 'set'; update: Update; at: number; merge: boolean } | { type: 'undo' } | { type: 'redo' };

/** Name of the one text or number being edited, or null when the change is a step of its own. */
function mergeKeyOf(prev: StudioDoc, next: StudioDoc): string | null {
  if (prev.reference !== next.reference) return null;
  const a = prev.composition;
  const b = next.composition;
  const keys = new Set([...Object.keys(a), ...Object.keys(b)]) as Set<keyof ModularComposition>;
  const changed = [...keys].filter(k => a[k] !== b[k]);
  if (changed.length !== 1) return null;
  if (CONTINUOUS.has(changed[0])) return changed[0];
  if (changed[0] !== 'stages' || a.stages.length !== b.stages.length) return null;
  const edited = b.stages.filter((s, i) => s !== a.stages[i]);
  if (edited.length !== 1) return null;
  const old = a.stages.find(s => s.id === edited[0].id);
  if (!old || old.blocks !== edited[0].blocks || old.enabled !== edited[0].enabled) return null;
  const field = (['tag', 'customCue', 'lyrics'] as const).filter(f => old[f] !== edited[0][f]);
  return field.length === 1 ? `${old.id}:${field[0]}` : null;
}

function reducer(state: History, action: Action): History {
  if (action.type === 'undo') {
    const prev = state.past[state.past.length - 1];
    if (!prev) return state;
    return { past: state.past.slice(0, -1), present: prev, future: [state.present, ...state.future], mergeKey: null, at: 0 };
  }
  if (action.type === 'redo') {
    const next = state.future[0];
    if (!next) return state;
    return { past: [...state.past, state.present], present: next, future: state.future.slice(1), mergeKey: null, at: 0 };
  }
  const next = action.update(state.present);
  if (next === state.present || (next.composition === state.present.composition && next.reference === state.present.reference)) {
    return state;
  }
  const mergeKey = action.merge ? mergeKeyOf(state.present, next) : null;
  if (mergeKey && mergeKey === state.mergeKey && action.at - state.at < MERGE_MS) {
    return { ...state, present: next, future: [], at: action.at };
  }
  return { past: [...state.past, state.present].slice(-LIMIT), present: next, future: [], mergeKey, at: action.at };
}

export function isTextField(target: EventTarget | null): boolean {
  if (!(target instanceof HTMLElement)) return false;
  if (target.isContentEditable || target instanceof HTMLTextAreaElement) return true;
  return target instanceof HTMLInputElement && !['checkbox', 'radio', 'range', 'button'].includes(target.type);
}

export type SetComposition = (
  next: ModularComposition | ((prev: ModularComposition) => ModularComposition),
  options?: HistorySetOptions,
) => void;

export function useCompositionHistory(shortcutsOn: boolean) {
  const [state, dispatch] = useReducer(reducer, null, () => ({
    past: [],
    present: { composition: emptyComposition(), reference: null },
    future: [],
    mergeKey: null,
    at: 0,
  }));

  const setDoc = useCallback(
    (update: Update, options?: HistorySetOptions) =>
      dispatch({ type: 'set', update, at: Date.now(), merge: options?.merge ?? true }),
    [],
  );
  const setComposition = useCallback<SetComposition>(
    (next, options) =>
      setDoc(
        doc => ({
          ...doc,
          composition: typeof next === 'function' ? next(doc.composition) : next,
        }),
        options,
      ),
    [setDoc],
  );
  const undo = useCallback(() => dispatch({ type: 'undo' }), []);
  const redo = useCallback(() => dispatch({ type: 'redo' }), []);

  useEffect(() => {
    if (!shortcutsOn) return;
    const onKey = (e: KeyboardEvent) => {
      if (!(e.ctrlKey || e.metaKey) || e.altKey || isTextField(e.target)) return;
      const key = e.key.toLowerCase();
      if (key !== 'z' && key !== 'y') return;
      e.preventDefault();
      if (key === 'y' || e.shiftKey) redo();
      else undo();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [shortcutsOn, undo, redo]);

  return useMemo(
    () => ({
      composition: state.present.composition,
      reference: state.present.reference,
      setComposition,
      setDoc,
      undo,
      redo,
      canUndo: state.past.length > 0,
      canRedo: state.future.length > 0,
    }),
    [state, setComposition, setDoc, undo, redo],
  );
}
