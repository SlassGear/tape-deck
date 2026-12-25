import React, { useEffect, useMemo, useRef, useState } from 'react';
import { Minus, Plus, Trash2 } from 'lucide-react';
import { Button, cn } from '../../components/ui';
import type { Translate } from '../musicianModel';
import { WHOLE, addNote, heldTogether, playedAt, readAbc, removeNote, setLength, setPitch, writtenAt, type RollScore, type RollVoice } from './abcRoll';
import type { ScorePlayer } from './useScorePlayer';

const ROW = 14;
const RULER = 22;
const PX = 176 / WHOLE;
const GRIDS = [4, 8, 16, 32];
const NAMES = ['C', 'C♯', 'D', 'E♭', 'E', 'F', 'F♯', 'G', 'A♭', 'A', 'B♭', 'B'];
const BLACK = new Set([1, 3, 6, 8, 10]);

export const pitchName = (pitch: number) => `${NAMES[pitch % 12]}${Math.floor(pitch / 12) - 1}`;

interface Note {
  /** Its first item in the voice. */
  index: number;
  at: number;
  len: number;
  pitch: number;
  editable: boolean;
}

function notesOf(voice: RollVoice): Note[] {
  const out: Note[] = [];
  for (let i = 0; i < voice.items.length; ) {
    const item = voice.items[i];
    const group = item.pitch === null ? [i] : heldTogether(voice, i);
    if (item.pitch !== null) {
      out.push({
        index: i,
        at: item.at,
        len: group.reduce((sum, g) => sum + voice.items[g].len, 0),
        pitch: item.pitch,
        editable: group.every(g => voice.bars[voice.items[g].bar].editable),
      });
    }
    i += group.length;
  }
  return out;
}

const busiestOf = (score: RollScore): RollVoice | undefined =>
  [...score.voices].sort((a, b) => b.items.filter(i => i.pitch !== null).length - a.items.filter(i => i.pitch !== null).length)[0];

export interface PianoRollProps {
  abc: string;
  /** Left out: only to look at. */
  onChange?: (abc: string) => void;
  player: ScorePlayer;
  t: Translate;
}

/** One voice of the score as a piano roll: pitch up and down, time to the right. */
export function PianoRoll({ abc, onChange, player, t }: PianoRollProps): React.ReactElement {
  const score = useMemo(() => readAbc(abc), [abc]);
  // Picked once: an edit must not lead to another voice.
  const [chosenVoice, setChosenVoice] = useState(() => busiestOf(score)?.id);
  const voice = score.voices.find(v => v.id === chosenVoice) || busiestOf(score);
  const notes = useMemo(() => (voice ? notesOf(voice) : []), [voice]);
  const [grid, setGrid] = useState(16);
  const step = WHOLE / grid;
  /** Where the chosen note begins: an edit makes new notes, but not a new place. */
  const [chosenAt, setChosenAt] = useState<number | null>(null);
  const chosen = notes.find(n => n.at === chosenAt) || null;
  const [drag, setDrag] = useState<{ kind: 'pitch' | 'length'; note: Note; x: number; y: number; pitch: number; len: number } | null>(null);
  const scroller = useRef<HTMLDivElement | null>(null);
  const cursor = useRef<SVGLineElement | null>(null);

  // The range stays while notes are moved, or rows would slip away under the pointer.
  const [range, setRange] = useState<[number, number]>([55, 79]);
  useEffect(() => {
    const pitches = notes.map(n => n.pitch);
    if (!pitches.length) return;
    setRange(([low, high]) => {
      const need: [number, number] = [Math.min(...pitches) - 4, Math.max(...pitches) + 4];
      return need[0] >= low - 1 && need[1] <= high + 1 && high - low <= need[1] - need[0] + 14
        ? [Math.min(low, need[0]), Math.max(high, need[1])]
        : [Math.max(21, need[0]), Math.min(108, need[1])];
    });
  }, [notes]);
  const [low, high] = range;
  const rows = high - low + 1;
  const yOf = (pitch: number) => RULER + (high - pitch) * ROW;
  const width = Math.max(600, Math.ceil((voice?.len || WHOLE) * PX) + 24);
  const height = RULER + rows * ROW;

  useEffect(
    () =>
      player.onPosition(at => {
        const line = cursor.current;
        const box = scroller.current;
        if (!line || !box) return;
        line.style.display = at === null ? 'none' : '';
        if (at === null) return;
        const x = writtenAt(score, at * WHOLE) * PX;
        line.setAttribute('x1', String(x));
        line.setAttribute('x2', String(x));
        if (x < box.scrollLeft || x > box.scrollLeft + box.clientWidth - 80) box.scrollLeft = Math.max(0, x - 60);
      }),
    [player.onPosition, score],
  );

  function change(next: string): boolean {
    if (!onChange || next === abc) return false;
    onChange(next);
    return true;
  }
  const move = (by: number) => chosen && voice && change(setPitch(abc, voice, chosen.index, chosen.pitch + by));
  const stretch = (by: number) => chosen && voice && change(setLength(abc, voice, chosen.index, Math.max(Math.min(step, chosen.len), chosen.len + by)));
  const remove = () => chosen && voice && change(removeNote(abc, voice, chosen.index)) && setChosenAt(null);

  function choose(note: Note | undefined) {
    if (!note) return;
    setChosenAt(note.at);
    const box = scroller.current;
    const x = note.at * PX;
    if (box && (x < box.scrollLeft + 20 || x > box.scrollLeft + box.clientWidth - 80)) box.scrollLeft = Math.max(0, x - box.clientWidth / 3);
  }

  function onKeyDown(e: React.KeyboardEvent) {
    if (e.ctrlKey || e.metaKey || e.altKey) return;
    const at = chosen ? notes.indexOf(chosen) : -1;
    const keys: Record<string, () => void> = {
      ArrowUp: () => move(e.shiftKey ? 12 : 1),
      ArrowDown: () => move(e.shiftKey ? -12 : -1),
      ArrowRight: () => (e.shiftKey ? stretch(step) : choose(notes[at + 1])),
      ArrowLeft: () => (e.shiftKey ? stretch(-step) : choose(notes[Math.max(0, at - 1)])),
      Delete: remove,
      Backspace: remove,
    };
    if (!keys[e.key]) return;
    e.preventDefault();
    keys[e.key]();
  }

  const place = (e: { clientX: number; clientY: number; currentTarget: Element }) => {
    const svg = e.currentTarget.closest('svg')!;
    const box = svg.getBoundingClientRect();
    return { ticks: (e.clientX - box.left) / PX, y: e.clientY - box.top };
  };

  if (!voice?.items.length) return <p className="text-xs text-muted-foreground">{t('score.noNotes')}</p>;

  return (
    <div className="space-y-2" data-testid="piano-roll">
      <div className="flex flex-wrap items-center gap-x-4 gap-y-2 text-xs">
        {score.voices.length > 1 && (
          <label className="flex items-center gap-1.5">
            <span className="text-muted-foreground">{t('score.voice')}</span>
            <select
              data-testid="roll-voice"
              value={voice.id}
              onChange={e => {
                setChosenVoice(e.target.value);
                setChosenAt(null);
              }}
              className="h-7 rounded-md border border-input bg-background px-2 outline-none focus:ring-2 focus:ring-ring"
            >
              {score.voices.map(v => (
                <option key={v.id} value={v.id}>
                  {t(v.id === 'Vocal' ? 'score.voiceVocal' : v.id === 'Ins' ? 'score.voiceIns' : 'score.voiceOther', { name: v.name })}
                </option>
              ))}
            </select>
          </label>
        )}
        {onChange && (
          <>
            <div role="group" aria-label={t('score.grid')} className="flex items-center gap-1">
              <span className="text-muted-foreground">{t('score.grid')}</span>
              {GRIDS.map(n => (
                <button
                  key={n}
                  type="button"
                  aria-pressed={grid === n}
                  onClick={() => setGrid(n)}
                  className="rounded-md border border-input px-1.5 py-0.5 font-mono text-[11px] text-muted-foreground hover:text-foreground aria-pressed:border-selected-border aria-pressed:bg-selected aria-pressed:text-selected-foreground cursor-pointer"
                >
                  1/{n}
                </button>
              ))}
            </div>
            <div className="ml-auto flex items-center gap-1">
              <span data-testid="roll-chosen" aria-live="polite" className="mr-1 font-mono">
                {chosen ? `${pitchName(chosen.pitch)} · ${t('score.beats', { count: Number(((chosen.len / WHOLE) * 4).toFixed(3)) })}` : t('score.pickNote')}
              </span>
              <Button variant="outline" size="xs" disabled={!chosen?.editable} aria-label={t('score.shorter')} title={t('score.shorter')} onClick={() => stretch(-step)}>
                <Minus className="h-3 w-3" />
              </Button>
              <Button variant="outline" size="xs" disabled={!chosen?.editable} aria-label={t('score.longer')} title={t('score.longer')} onClick={() => stretch(step)}>
                <Plus className="h-3 w-3" />
              </Button>
              <Button variant="outline" size="xs" disabled={!chosen?.editable} data-testid="btn-roll-delete" onClick={remove}>
                <Trash2 className="h-3 w-3" />
                <span>{t('studio.delete')}</span>
              </Button>
            </div>
          </>
        )}
      </div>

      <div className="flex max-h-[52vh] overflow-y-auto rounded-lg border border-border bg-background">
        <svg width={44} height={height} className="sticky left-0 shrink-0 border-r border-border" aria-hidden="true">
          {Array.from({ length: rows }, (_, i) => high - i).map(p => (
            <g key={p}>
              <rect x={0} y={yOf(p)} width={44} height={ROW} className={BLACK.has(p % 12) ? 'fill-muted' : 'fill-raised'} />
              {p % 12 === 0 && (
                <text x={40} y={yOf(p) + ROW - 3} textAnchor="end" className="fill-muted-foreground font-mono text-[11px]">
                  {pitchName(p)}
                </text>
              )}
            </g>
          ))}
        </svg>
        <div
          ref={scroller}
          tabIndex={0}
          role="application"
          aria-label={t('score.rollLabel')}
          data-testid="roll-canvas"
          onKeyDown={onKeyDown}
          className="min-w-0 flex-1 overflow-x-auto overflow-y-hidden outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-ring"
        >
          <svg
            width={width}
            height={height}
            className="block touch-none select-none"
            onDoubleClick={e => {
              if (!onChange || (e.target as Element).closest('[data-note]')) return;
              const { ticks, y } = place(e);
              const at = Math.floor(ticks / step) * step;
              if (y > RULER && change(addNote(abc, voice, at, step, high - Math.floor((y - RULER) / ROW)))) setChosenAt(at);
            }}
          >
            {Array.from({ length: rows }, (_, i) => high - i).map(p => (
              <rect key={p} x={0} y={yOf(p)} width={width} height={ROW} className={BLACK.has(p % 12) ? 'fill-muted' : 'fill-transparent'} opacity={0.7} />
            ))}
            {voice.bars.map((bar, i) => (
              <g key={i}>
                {!bar.editable && onChange && (
                  <rect x={bar.at * PX} y={RULER} width={bar.len * PX} height={rows * ROW} className="fill-foreground" opacity={0.06}>
                    <title>{t('score.barLocked')}</title>
                  </rect>
                )}
                {Array.from({ length: Math.max(0, Math.ceil(bar.len / (WHOLE / 4)) - 1) }, (_, b) => bar.at + ((b + 1) * WHOLE) / 4).map(at => (
                  <line key={at} x1={at * PX} x2={at * PX} y1={RULER} y2={height} className="stroke-border" strokeDasharray="2 3" />
                ))}
                <line x1={bar.at * PX} x2={bar.at * PX} y1={8} y2={height} className="stroke-tertiary-foreground" opacity={0.6} />
                <text x={bar.at * PX + 4} y={15} className="fill-tertiary-foreground font-mono text-[11px]">
                  {i + 1}
                </text>
              </g>
            ))}
            {score.sections.map((s, i) => (
              <text key={i} x={s.at * PX + 26} y={15} className="fill-foreground text-[11px] font-medium">
                {s.name}
              </text>
            ))}
            <rect
              x={0}
              y={0}
              width={width}
              height={RULER}
              className="cursor-pointer fill-transparent"
              onClick={e => player.seek(playedAt(score, place(e).ticks) / WHOLE)}
            >
              <title>{t('score.seekHint')}</title>
            </rect>
            {notes.map(note => {
              const shown = drag?.note === note ? { ...note, pitch: drag.pitch, len: drag.len } : note;
              const isChosen = note === chosen;
              const begin = (kind: 'pitch' | 'length') => (e: React.PointerEvent<SVGElement>) => {
                if (e.button !== 0) return;
                scroller.current?.focus({ preventScroll: true });
                setChosenAt(note.at);
                if (!onChange || !note.editable) return;
                e.stopPropagation();
                e.currentTarget.setPointerCapture(e.pointerId);
                setDrag({ kind, note, x: e.clientX, y: e.clientY, pitch: note.pitch, len: note.len });
              };
              const events = {
                onPointerMove: (e: React.PointerEvent) => {
                  if (!drag || drag.note !== note) return;
                  if (drag.kind === 'pitch') {
                    const pitch = Math.max(low, Math.min(high, note.pitch - Math.round((e.clientY - drag.y) / ROW)));
                    if (pitch !== drag.pitch) setDrag({ ...drag, pitch });
                  } else {
                    const end = Math.round((note.at + note.len + (e.clientX - drag.x) / PX) / step) * step;
                    // A hand that shakes does not change a note that is off the grid.
                    const len = Math.abs(e.clientX - drag.x) < 4 ? note.len : Math.max(Math.min(step, note.len), end - note.at);
                    if (len !== drag.len) setDrag({ ...drag, len });
                  }
                },
                onPointerUp: () => {
                  if (!drag || drag.note !== note) return;
                  setDrag(null);
                  if (drag.kind === 'pitch') change(setPitch(abc, voice, note.index, drag.pitch));
                  else if (drag.len !== note.len) change(setLength(abc, voice, note.index, drag.len));
                },
                onPointerCancel: () => setDrag(null),
              };
              const w = Math.max(5, shown.len * PX - 1);
              return (
                <g key={note.at} data-note={note.at} data-pitch={shown.pitch} data-testid="roll-note">
                  <rect
                    x={note.at * PX}
                    y={yOf(shown.pitch) + 1}
                    width={w}
                    height={ROW - 2}
                    rx={2.5}
                    onPointerDown={begin('pitch')}
                    {...events}
                    className={cn(
                      isChosen ? 'fill-foreground stroke-ring' : note.editable || !onChange ? 'fill-tertiary-foreground' : 'fill-tertiary-foreground opacity-50',
                      onChange && note.editable && 'cursor-ns-resize',
                    )}
                  >
                    <title>{pitchName(shown.pitch)}</title>
                  </rect>
                  {onChange && note.editable && (
                    <rect
                      data-resize
                      x={note.at * PX + w - Math.min(7, w / 2)}
                      y={yOf(shown.pitch) + 1}
                      width={Math.min(7, w / 2)}
                      height={ROW - 2}
                      onPointerDown={begin('length')}
                      {...events}
                      className="cursor-ew-resize fill-transparent"
                    />
                  )}
                </g>
              );
            })}
            <line ref={cursor} y1={0} y2={height} className="stroke-action" strokeWidth={2} style={{ display: 'none' }} />
          </svg>
        </div>
      </div>
      {onChange && <p className="text-[11px] text-muted-foreground">{t('score.rollHint')}</p>}
    </div>
  );
}
