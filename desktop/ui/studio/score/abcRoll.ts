/**
 * ABC score <-> piano roll. Reads the part of ABC the engine writes (one note at a time per voice) and
 * keeps the place of every note in the text, so an edit replaces that note and leaves the rest as it was:
 * chord names, section comments, the other voice. A bar with anything else in it is shown, not edited.
 */

/** Ticks in a whole note. */
export const WHOLE = 1536;

export interface RollItem {
  /** Text of the note itself, without what stands before it. */
  start: number;
  end: number;
  bar: number;
  at: number;
  len: number;
  /** MIDI number; null for a rest. */
  pitch: number | null;
  /** Held into the next note of the same pitch. */
  tie: boolean;
}

export interface RollBar {
  at: number;
  len: number;
  editable: boolean;
  /** Ticks where a chord name stands: a note cannot grow over one, or the name would be lost. */
  marks: number[];
  sharps: number;
  /** Ticks of the length "1". */
  unit: number;
  /** Repeat signs around this bar, and the ending ("1", "2") that begins with it. */
  repeatFrom?: boolean;
  repeatTo?: boolean;
  ending?: number;
}

export interface RollVoice {
  id: string;
  name: string;
  items: RollItem[];
  bars: RollBar[];
  len: number;
}

export interface RollScore {
  voices: RollVoice[];
  sections: Array<{ at: number; name: string }>;
  /** Quarter notes a minute, when the score says so. */
  tempo: number | null;
}

const LETTERS: Record<string, number> = { C: 0, D: 2, E: 4, F: 5, G: 7, A: 9, B: 11 };
const SHARP_ORDER = 'FCGDAEB';
const MODES: Record<string, number> = { maj: 0, ion: 0, mix: -1, dor: -2, m: -3, min: -3, aeo: -3, phr: -4, loc: -5, lyd: 1 };
const FIFTHS: Record<string, number> = { F: -1, C: 0, G: 1, D: 2, A: 3, E: 4, B: 5 };
const ACCIDENTALS: Record<string, number> = { '': 0, '^': 1, '^^': 2, _: -1, __: -2, '=': 0 };

const NOTE = /(\^\^|\^|__|_|=)?([A-Ga-g])([,']*)(\d*)((?:\/\d*)*)(-?)/y;
const REST = /([zx])(\d*)((?:\/\d*)*)/y;
/** Silence for one whole bar, or for several written as one sign. */
const BAR_REST = /Z(\d*)/y;
const BAR = /:*\|+[\]:]*|\[\|:*|::/y;
/** Right after a bar line: the first or second ending of a repeat. */
const ENDING = /\[?(\d)[\d,-]*/y;
const INLINE_FIELD = /\[([A-Za-z]):([^\]]*)\]/y;
/** (3 or (p:q:r — the next r notes take the time of q instead of p. */
const TUPLET = /\((\d)(?::(\d*))?(?::(\d*))?/y;
/** a>b and a<b: one note gives half of its time to the other. */
const BROKEN = />+|<+/y;
const CHORD = /\[((?:"[^"]*"|\s|(?:\^\^|\^|__|_|=)?[A-Ga-g][,']*\d*(?:\/\d*)*-?)+)\](\d*)((?:\/\d*)*)(-?)/y;
const CHORD_NAME = /"[^"]*"/y;
/** What takes no time and is stepped over as a whole: decorations and grace notes. */
const OTHER = /\{[^}]*\}|![^!]*!|\+[^+]*\+|./y;

/** Sharps (+) or flats (-) of a K: field, or null when it says more than a key. */
export function keySharps(field: string): number | null {
  const m = /^([A-G])([#b♯♭]?)\s*([A-Za-z]*)\s*$/.exec(field.replace(/clef=\S+/g, '').trim());
  if (!m) return /^(none)?$/i.test(field.trim()) ? 0 : null;
  const mode = m[3] ? MODES[m[3].toLowerCase()] ?? MODES[m[3].slice(0, 3).toLowerCase()] : 0;
  if (mode === undefined) return null;
  return FIFTHS[m[1]] + (m[2] ? (/[#♯]/.test(m[2]) ? 7 : -7) : 0) + mode;
}

function keyAccidental(letter: string, sharps: number): number {
  const at = SHARP_ORDER.indexOf(letter);
  if (sharps > at) return 1;
  return -sharps > 6 - at ? -1 : 0;
}

function ticks(digits: string, slashes: string, unit: number): number {
  let len = unit * (digits ? Number(digits) : 1);
  for (const part of slashes.match(/\/\d*/g) || []) len /= part.length > 1 ? Number(part.slice(1)) : 2;
  return len;
}

function lengthText(len: number, unit: number): string {
  let [n, d] = [len, unit];
  for (let a = n, b = d; ; ) {
    if (b === 0) {
      n /= a;
      d /= a;
      break;
    }
    [a, b] = [b, a % b];
  }
  return `${n === 1 ? '' : n}${d === 1 ? '' : `/${d === 2 ? '' : d}`}`;
}

/** Lengths that one note can show: a plain or a dotted value. Others are held together from these. */
const NOTE_VALUES = [2, 1.5, 1, 0.75, 0.5, 0.375, 0.25, 0.1875, 0.125, 0.09375, 0.0625, 0.046875, 0.03125, 0.015625].map(
  n => n * WHOLE,
);

function values(len: number): number[] {
  const out: number[] = [];
  let left = len;
  for (const value of NOTE_VALUES) {
    while (left >= value) {
      out.push(value);
      left -= value;
    }
  }
  return left ? [len] : out;
}

const restText = (len: number, unit: number) => values(len).map(n => `z${lengthText(n, unit)}`).join('');

function heldText(note: string, len: number, unit: number, tie: boolean): string {
  // The sign is written once: a held note keeps it.
  return values(len).map(n => `${note}${lengthText(n, unit)}`).join('-') + (tie ? '-' : '');
}

/** Sharps and flats seen so far in a bar, in both readings: for that octave only, or for the letter. */
interface Altered {
  octave: Map<string, number>;
  letter: Map<string, number>;
}

function readings(letter: string, octave: number, sharps: number, altered: Altered): number[] {
  const key = keyAccidental(letter, sharps);
  return [altered.octave.get(`${letter}${octave}`) ?? key, altered.letter.get(letter) ?? key, key];
}

function noteOf(match: RegExpExecArray): { letter: string; octave: number; accidental: number | null } {
  const letter = match[2].toUpperCase();
  let octave = match[2] === letter ? 0 : 1;
  for (const c of match[3]) octave += c === ',' ? -1 : 1;
  return { letter, octave, accidental: match[1] ? ACCIDENTALS[match[1]] : null };
}

function remember(altered: Altered, letter: string, octave: number, accidental: number): void {
  altered.octave.set(`${letter}${octave}`, accidental);
  altered.letter.set(letter, accidental);
}

const noAlterations = (): Altered => ({ octave: new Map(), letter: new Map() });

export function readAbc(abc: string): RollScore {
  const voices = new Map<string, RollVoice>();
  const sections: RollScore['sections'] = [];
  let tempo: number | null = null;
  /** Until an L: field says so, the meter decides (when the key ends the header). */
  let unit: number | null = null;
  let meter = WHOLE;
  let meterTop = 4;
  let sharps: number | null = 0;
  let voice: RollVoice | null = null;
  let inBody = false;
  let altered = noAlterations();
  let open: RollBar | null = null;
  /** Signs read before the bar they belong to. */
  let signs: Pick<RollBar, 'repeatFrom' | 'ending'> = {};
  /** Bars begun but not finished, for each voice: a line may end in the middle of one. */
  const unfinished = new Map<RollVoice, { bar: RollBar; altered: Altered }>();

  /** 6/8, 9/8, 12/8: beats of three. */
  const compound = () => meterTop > 3 && meterTop % 3 === 0;
  const voiceOf = (id: string): RollVoice => {
    let found = voices.get(id);
    if (!found) {
      found = { id, name: id, items: [], bars: [], len: 0 };
      voices.set(id, found);
    }
    return found;
  };
  const switchTo = (next: RollVoice) => {
    if (voice === next) return;
    if (voice && open) unfinished.set(voice, { bar: open, altered });
    voice = next;
    const back = unfinished.get(next);
    unfinished.delete(next);
    open = back?.bar ?? null;
    // Its text is in two places, with another voice between them.
    if (open) open.editable = false;
    signs = {};
    altered = back?.altered ?? noAlterations();
  };
  const barNow = (v: RollVoice): RollBar => {
    if (!open) {
      open = { at: v.len, len: 0, editable: sharps !== null, marks: [], sharps: sharps ?? 0, unit: unit ?? WHOLE / 8, ...signs };
      if (signs.ending) open.editable = false;
      signs = {};
      v.bars.push(open);
      altered = noAlterations();
    }
    return open;
  };

  const readField = (letter: string, raw: string) => {
    const value = raw.trim();
    const fraction = /^\(?([\d\s+]+)\)?\/(\d+)/.exec(value);
    const size = fraction && (WHOLE * fraction[1].split('+').reduce((sum, n) => sum + Number(n), 0)) / Number(fraction[2]);
    // A bar keeps one key and one unit: with a change in the middle it is only shown.
    if (open?.len && 'KLM'.includes(letter)) open.editable = false;
    if (letter === 'L' && size) {
      unit = size;
      if (open && !open.len) open.unit = unit;
    } else if (letter === 'M') {
      meter = size || WHOLE;
      meterTop = fraction ? (meter * Number(fraction[2])) / WHOLE : 4;
    }
    else if (letter === 'Q') {
      const q = /(?:(\d+)\/(\d+)\s*=\s*)?(\d+)/.exec(value);
      if (q && (!inBody || tempo === null)) tempo = Number(q[3]) * (q[1] ? (4 * Number(q[1])) / Number(q[2]) : 1);
    } else if (letter === 'K') {
      sharps = keySharps(value);
      inBody = true;
      unit ??= meter < WHOLE * 0.75 ? WHOLE / 16 : WHOLE / 8;
      if (open && !open.len) {
        open.sharps = sharps ?? 0;
        if (sharps === null) open.editable = false;
      }
    } else if (letter === 'V') {
      const v = voiceOf(value.split(/\s+/)[0]);
      v.name = /name="([^"]*)"/.exec(value)?.[1] || v.name;
      if (inBody) switchTo(v);
    }
  };

  let offset = 0;
  for (const line of abc.split('\n')) {
    const from = offset;
    offset += line.length + 1;
    const text = line.replace(/\r$/, '');
    if (/^%%/.test(text) || !text.trim()) continue;
    if (text.startsWith('%')) {
      const at = Math.max(0, ...[...voices.values()].map(v => v.len));
      if (inBody) sections.push({ at, name: text.slice(1).trim() });
      continue;
    }
    const field = /^([A-Za-z]):\s*(.*)$/.exec(text);
    if (field) {
      readField(field[1], field[2].replace(/%.*$/, ''));
      continue;
    }
    if (!inBody) continue;
    if (!voice) switchTo([...voices.values()][0] || voiceOf('1'));
    let i = 0;
    let afterBar = false;
    /** Notes still to come of a tuplet, and how much of its written time each takes. */
    let tuplet = { left: 0, by: 1 };
    let broken = 1;
    const take = (re: RegExp): RegExpExecArray | null => {
      re.lastIndex = i;
      const m = re.exec(text);
      if (m) i = re.lastIndex;
      return m;
    };
    while (i < text.length) {
      const start = i;
      if (/\s/.test(text[i])) {
        i += 1;
        continue;
      }
      if (text[i] === '%') break;
      let m: RegExpExecArray | null;
      if ((m = take(INLINE_FIELD))) {
        readField(m[1], m[2]);
        continue;
      }
      const v: RollVoice = voice!;
      if ((m = take(BAR))) {
        if (open) {
          const bar: RollBar = open;
          bar.len = Math.round(bar.len);
          v.len = bar.at + bar.len;
          open = null;
        }
        const last = v.bars[v.bars.length - 1];
        if (last && /^:/.test(m[0])) last.repeatTo = true;
        signs = /:$/.test(m[0]) ? { repeatFrom: true } : {};
        afterBar = true;
        continue;
      }
      if (afterBar && (m = take(ENDING))) {
        signs.ending = Number(m[1]);
        continue;
      }
      afterBar = false;
      const bar = barNow(v);
      if (take(CHORD_NAME)) {
        bar.marks.push(bar.at + bar.len);
        continue;
      }
      if ((m = take(TUPLET))) {
        const p = Number(m[1]);
        const q = Number(m[2]) || ({ 2: 3, 3: 2, 4: 3, 6: 2, 8: 3 } as Record<number, number>)[p] || (compound() ? 3 : 2);
        tuplet = { left: Number(m[3]) || p, by: q / p };
        bar.editable = false;
        continue;
      }
      const before = v.items[v.items.length - 1];
      if (before && bar.len && (m = take(BROKEN))) {
        // Twice for the longer one, less what the shorter one keeps.
        const kept = 0.5 ** m[0].length;
        const [first, second] = m[0][0] === '>' ? [2 - kept, kept] : [kept, 2 - kept];
        bar.len += before.len * (first - 1);
        before.len *= first;
        v.len = bar.at + bar.len;
        broken = second;
        bar.editable = false;
        continue;
      }
      let item: Pick<RollItem, 'pitch' | 'tie' | 'len'> | null = null;
      if ((m = take(CHORD))) {
        // Shown as its highest note.
        const inner = [...m[1].replace(/"[^"]*"/g, '').matchAll(new RegExp(NOTE.source, 'g'))] as unknown as RegExpExecArray[];
        const pitches = inner.map(n => {
          const { letter, octave, accidental } = noteOf(n);
          if (accidental !== null) remember(altered, letter, octave, accidental);
          return 60 + LETTERS[letter] + 12 * octave + (accidental ?? readings(letter, octave, sharps ?? 0, altered)[0]);
        });
        item = {
          pitch: Math.max(...pitches),
          tie: m[4] === '-',
          len: (ticks(inner[0][4], inner[0][5], unit ?? WHOLE / 8) * ticks(m[2], m[3], WHOLE)) / WHOLE,
        };
        bar.editable = false;
      } else if ((m = take(NOTE))) {
        const { letter, octave, accidental } = noteOf(m);
        const natural = 60 + LETTERS[letter] + 12 * octave;
        // A held note keeps its sharp or flat over the bar line.
        const held = before?.tie && accidental === null && before.pitch !== null && Math.abs(before.pitch - natural) <= 2;
        const used = accidental ?? readings(letter, octave, sharps ?? 0, altered)[0];
        if (accidental !== null) remember(altered, letter, octave, accidental);
        item = { pitch: held ? before.pitch : natural + used, tie: m[6] === '-', len: ticks(m[4], m[5], unit ?? WHOLE / 8) };
      } else if ((m = take(REST))) {
        item = { pitch: null, tie: false, len: ticks(m[2], m[3], unit ?? WHOLE / 8) };
      } else if ((m = take(BAR_REST))) {
        const count = Number(m[1] || 1);
        // One sign for several bars cannot be changed in just one of them.
        if (count > 1) bar.editable = false;
        for (let n = 1; n < count; n += 1) {
          v.items.push({ pitch: null, tie: false, len: meter, start: from + start, end: from + i, bar: v.bars.length - 1, at: v.len });
          v.bars[v.bars.length - 1].len = meter;
          v.len += meter;
          open = { ...bar, at: v.len, len: 0, marks: [] };
          v.bars.push(open);
        }
        item = { pitch: null, tie: false, len: meter };
      }
      if (item && item.len > 0) {
        const now: RollBar = open!;
        item.len *= broken * (tuplet.left > 0 ? tuplet.by : 1);
        broken = 1;
        tuplet.left -= 1;
        if (!Number.isInteger(item.len)) now.editable = false;
        v.items.push({ ...item, start: from + start, end: from + i, bar: v.bars.length - 1, at: now.at + now.len });
        now.len += item.len;
        v.len = now.at + now.len;
      } else {
        // "&" goes back to the start of the bar for a second line of notes.
        if (!item && take(OTHER)?.[0] === '&') {
          bar.len = 0;
          v.len = bar.at;
        }
        bar.editable = false;
      }
    }
  }
  return { voices: [...voices.values()], sections, tempo };
}

/** Bars in the order they are played, with repeats and endings written out. */
function playedBars(score: RollScore): Array<{ at: number; from: number; len: number }> {
  const { bars } = [...score.voices].sort((a, b) => b.len - a.len)[0] || { bars: [] };
  const out: Array<{ at: number; from: number; len: number }> = [];
  let at = 0;
  const play = (bar: RollBar) => {
    out.push({ at, from: bar.at, len: bar.len });
    at += bar.len;
  };
  let start = 0;
  bars.forEach((bar, i) => {
    if (bar.repeatFrom) start = i;
    play(bar);
    if (!bar.repeatTo) return;
    const first = bars.findIndex((b, n) => n >= start && n <= i && b.ending === 1);
    // A second ending that is repeated as well has nothing more to play.
    if (!(bars.slice(start, i + 1).some(b => (b.ending ?? 0) > 1))) bars.slice(start, first < 0 ? i + 1 : first).forEach(play);
    if (bars[i + 1]?.ending === undefined) start = i + 1;
  });
  return out;
}

/** Total played duration of the score in ticks, including repeats and endings. */
export function playedLength(score: RollScore): number {
  return playedBars(score).reduce((sum, bar) => sum + bar.len, 0);
}

/** From a place in the playing to that place in the text, in ticks. */
export function writtenAt(score: RollScore, played: number): number {
  const bar = playedBars(score).filter(b => b.at <= played).pop();
  return bar ? bar.from + (played - bar.at) : played;
}

/** The first time a place in the text is played. */
export function playedAt(score: RollScore, written: number): number {
  const bar = playedBars(score).find(b => written >= b.from && written < b.from + b.len);
  return bar ? bar.at + (written - bar.from) : written;
}

/** How to write a pitch in this key, and whether it needs no sign of its own. */
function spell(pitch: number, sharps: number): { letter: string; octave: number; accidental: number } {
  const options = Object.keys(LETTERS).flatMap(letter =>
    [0, 1, -1].flatMap(accidental => {
      const steps = pitch - accidental - 60 - LETTERS[letter];
      return steps % 12 === 0 ? [{ letter, octave: steps / 12, accidental }] : [];
    }),
  );
  const cost = (o: (typeof options)[number]) =>
    o.accidental === keyAccidental(o.letter, sharps) ? 0 : o.accidental === 0 ? 1 : o.accidental > 0 === sharps >= 0 ? 2 : 3;
  return options.sort((a, b) => cost(a) - cost(b))[0];
}

function noteText(pitch: number, sharps: number, altered: Altered): string {
  const { letter, octave, accidental } = spell(pitch, sharps);
  // Without a sign only when every reading of the rules gives this pitch.
  const plain = readings(letter, octave, sharps, altered).every(r => r === accidental);
  if (!plain) remember(altered, letter, octave, accidental);
  const sign = plain ? '' : ['_', '=', '^'][accidental + 1];
  return `${sign}${octave > 0 ? letter.toLowerCase() : letter}${octave > 1 ? "'".repeat(octave - 1) : ','.repeat(Math.max(0, -octave))}`;
}

interface Draft {
  len: number;
  pitch: number | null;
  tie: boolean;
  /** The item this came from; only its length may differ when `same`. */
  from: RollItem | null;
  same: boolean;
  at: number;
}

function rewrite(abc: string, voice: RollVoice, drafts: Draft[], touched: Set<number>): string {
  // A tie only makes sense into the same pitch right after it.
  drafts.forEach((d, i) => {
    const next = drafts[i + 1];
    if (d.tie && (d.pitch === null || !next || next.pitch !== d.pitch)) {
      const was = d.from && voice.items[voice.items.indexOf(d.from) + 1];
      if (d.same && was && next?.from === was && next.same) return; // it was like that before
      d.tie = false;
      d.same = false;
      touched.add(barAt(voice, d.at));
    }
  });

  let out = abc;
  for (const index of [...touched].sort((a, b) => b - a)) {
    const bar = voice.bars[index];
    const old = voice.items.filter(it => it.bar === index);
    const now = drafts.filter(d => d.at >= bar.at && d.at < bar.at + bar.len);
    const altered = noAlterations();
    let text = '';
    now.forEach((d, i) => {
      const at = d.from ? old.indexOf(d.from) : -1;
      const first = d.from && now.findIndex(x => x.from === d.from) === i;
      // Spaces and chord names in front of a note stay in front of it.
      if (at > 0 && first) text += abc.slice(old[at - 1].end, old[at].start);
      if (d.pitch === null) {
        text += d.from && d.same && d.from.len === d.len ? abc.slice(d.from.start, d.from.end) : restText(d.len, bar.unit);
        return;
      }
      if (d.from && d.same) {
        NOTE.lastIndex = d.from.start;
        const m = NOTE.exec(abc)!;
        const { letter, octave, accidental } = noteOf(m);
        const reads = accidental !== null ? [accidental] : readings(letter, octave, bar.sharps, altered).slice(0, 2);
        const before = drafts[drafts.indexOf(d) - 1];
        const held = Boolean(before?.tie && before.pitch === d.pitch);
        if (held || reads.every(r => 60 + LETTERS[letter] + 12 * octave + r === d.pitch)) {
          if (accidental !== null) remember(altered, letter, octave, accidental);
          text += d.from.len === d.len
            ? abc.slice(d.from.start, d.from.end)
            : heldText(`${m[1] || ''}${m[2]}${m[3]}`, d.len, bar.unit, d.tie);
          return;
        }
      }
      text += heldText(noteText(d.pitch, bar.sharps, altered), d.len, bar.unit, d.tie);
    });
    out = out.slice(0, old[0].start) + text + out.slice(old[old.length - 1].end);
  }
  return out;
}

function barAt(voice: RollVoice, at: number): number {
  return voice.bars.findIndex(b => at >= b.at && at < b.at + b.len);
}

function draftsOf(voice: RollVoice): Draft[] {
  return voice.items.map(it => ({ len: it.len, pitch: it.pitch, tie: it.tie, from: it, same: true, at: it.at }));
}

/** The notes held together with this one, itself included. */
export function heldTogether(voice: RollVoice, index: number): number[] {
  const { items } = voice;
  const joins = (i: number) => Boolean(items[i]?.tie && items[i + 1] && items[i].pitch === items[i + 1].pitch);
  let first = index;
  while (first > 0 && joins(first - 1)) first -= 1;
  let last = index;
  while (joins(last)) last += 1;
  return Array.from({ length: last - first + 1 }, (_, i) => first + i);
}

const editable = (voice: RollVoice, indexes: number[]) => indexes.every(i => voice.bars[voice.items[i].bar].editable);

/** Every edit returns the new score, or the same text when it is not possible. */
export function setPitch(abc: string, voice: RollVoice, index: number, pitch: number): string {
  const item = voice.items[index];
  const group = heldTogether(voice, index);
  if (!item || item.pitch === null || item.pitch === pitch || pitch < 24 || pitch > 108 || !editable(voice, group)) return abc;
  const drafts = draftsOf(voice);
  for (const i of group) drafts[i] = { ...drafts[i], pitch, same: false };
  return rewrite(abc, voice, drafts, new Set(group.map(i => voice.items[i].bar)));
}

/**
 * Length of the whole held note. Longer takes the time from what follows, up to the end of the bar it ends
 * in; shorter leaves a rest.
 */
export function setLength(abc: string, voice: RollVoice, index: number, len: number): string {
  const group = heldTogether(voice, index);
  if (!voice.items[index] || voice.items[index].pitch === null || len <= 0 || !editable(voice, group)) return abc;
  const { pitch } = voice.items[index];
  const last = voice.items[group[group.length - 1]];
  const lastBar = voice.bars[last.bar];
  const limit = Math.min(lastBar.at + lastBar.len, ...lastBar.marks.filter(m => m > last.at));
  const end = Math.min(voice.items[group[0]].at + len, limit);
  if (end === last.at + last.len) return abc;

  const drafts = draftsOf(voice);
  const touched = new Set<number>();
  const out: Draft[] = drafts.slice(0, group[0]);
  let over = end - (last.at + last.len);
  drafts.slice(group[0]).forEach((d, i) => {
    const held = i < group.length;
    if (held && d.at + d.len > end) {
      // Cut: what is past the end becomes silence.
      touched.add(d.from!.bar);
      const kept = Math.max(0, end - d.at);
      if (kept) out.push({ ...d, len: kept, tie: false, same: true });
      out.push({ len: d.len - kept, pitch: null, tie: false, from: kept ? null : d.from, same: false, at: d.at + kept });
    } else if (held && d.from === last && over > 0) {
      touched.add(last.bar);
      out.push({ ...d, len: d.len + over });
    } else if (!held && over > 0) {
      const grown = out[out.length - 1];
      if (d.len > over) {
        out.push({ ...d, len: d.len - over, at: d.at + over });
        grown.tie = false;
        over = 0;
      } else {
        over -= d.len;
        grown.tie = over === 0 && d.tie && d.pitch === pitch;
      }
    } else {
      out.push(d);
    }
  });
  return rewrite(abc, voice, out, touched);
}

/** A rest of the same length takes the place of the note, and of what it was held into. */
export function removeNote(abc: string, voice: RollVoice, index: number): string {
  const group = heldTogether(voice, index);
  if (!voice.items[index] || voice.items[index].pitch === null || !editable(voice, group)) return abc;
  const drafts = draftsOf(voice);
  for (const i of group) drafts[i] = { ...drafts[i], pitch: null, tie: false, same: false };
  return rewrite(abc, voice, drafts, new Set(group.map(i => voice.items[i].bar)));
}

/** Notes only go where the voice is silent. */
export function addNote(abc: string, voice: RollVoice, at: number, len: number, pitch: number): string {
  const index = voice.items.findIndex(it => it.pitch === null && at >= it.at && at < it.at + it.len);
  if (index < 0 || pitch < 24 || pitch > 108 || !editable(voice, [index])) return abc;
  const rest = voice.items[index];
  const size = Math.min(len, rest.at + rest.len - at);
  const piece = (from: number, to: number, note: number | null): Draft[] =>
    to > from ? [{ len: to - from, pitch: note, tie: false, from: rest, same: false, at: from }] : [];
  const drafts = draftsOf(voice);
  drafts.splice(
    index,
    1,
    ...piece(rest.at, at, null),
    ...piece(at, at + size, pitch),
    ...piece(at + size, rest.at + rest.len, null),
  );
  return rewrite(abc, voice, drafts, new Set([rest.bar]));
}

const BARLINE_GLOBAL = /\|(?:\||\]|:)?|:\|/g;

function maskAbcLine(text: string): string {
  // Mask quoted chord names and strip inline trailing comments while preserving exact offsets.
  let masked = '';
  let inQuotes = false;
  for (let c = 0; c < text.length; c += 1) {
    const ch = text[c];
    if (ch === '"') {
      inQuotes = !inQuotes;
      masked += ' ';
    } else if (ch === '%' && !inQuotes) {
      break;
    } else {
      masked += inQuotes ? ' ' : ch;
    }
  }
  return masked;
}

/**
 * Slice the exact raw prefix of an ABC score ending right after the last barline (`|`, `]`, `:`)
 * before the `sectionIndex`-th body `% <section>` comment line (0-based).
 *
 * Returns `null` if `sectionIndex <= 0`, if fewer than `sectionIndex + 1` named body sections exist,
 * or if no music barline preceded by at least one note/rest precedes that section.
 */
export function sliceAbcPrefixBeforeSection(abc: string, sectionIndex: number): string | null {
  if (!abc || !Number.isInteger(sectionIndex) || sectionIndex <= 0) return null;

  const rawLines = abc.split('\n');
  let offset = 0;
  let inBody = false;
  let bodyStartLine = -1;
  let seenSections = 0;
  let targetLineIdx = -1;
  const lineStarts: number[] = [];

  for (let idx = 0; idx < rawLines.length; idx += 1) {
    const raw = rawLines[idx];
    lineStarts.push(offset);
    offset += raw.length + 1;

    const text = raw.replace(/\r$/, '');
    if (!text.trim() || /^%%/.test(text)) continue;

    if (text.startsWith('%')) {
      if (inBody && text.slice(1).trim().length > 0) {
        if (seenSections === sectionIndex) {
          targetLineIdx = idx;
          break;
        }
        seenSections += 1;
      }
      continue;
    }

    if (/^[A-Za-z]:/.test(text)) {
      if (text[0] === 'K') {
        inBody = true;
        if (bodyStartLine < 0) bodyStartLine = idx + 1;
      }
    }
  }

  if (targetLineIdx < 0 || bodyStartLine < 0) return null;

  const hasBodyNoteUpTo = (endLineIdx: number, endCol: number): boolean => {
    for (let l = bodyStartLine; l <= endLineIdx; l += 1) {
      const text = rawLines[l].replace(/\r$/, '');
      if (!text.trim() || text.startsWith('%') || /^[A-Za-z]:/.test(text)) continue;
      const masked = maskAbcLine(text);
      const slice = l === endLineIdx ? masked.slice(0, endCol) : masked;
      const withoutInlineFields = slice.replace(/\[[A-Za-z]:[^\]]*\]/g, ' ');
      if (/[A-Ga-gzZ]/.test(withoutInlineFields)) return true;
    }
    return false;
  };

  for (let idx = targetLineIdx - 1; idx >= bodyStartLine; idx -= 1) {
    const raw = rawLines[idx];
    const text = raw.replace(/\r$/, '');
    if (!text.trim() || text.startsWith('%') || /^[A-Za-z]:/.test(text)) continue;

    const masked = maskAbcLine(text);

    BARLINE_GLOBAL.lastIndex = 0;
    let lastEnd = -1;
    let m: RegExpExecArray | null;
    while ((m = BARLINE_GLOBAL.exec(masked)) !== null) {
      lastEnd = m.index + m[0].length;
    }
    if (lastEnd > 0) {
      if (!hasBodyNoteUpTo(idx, lastEnd)) continue;
      const prefix = abc.slice(0, lineStarts[idx] + lastEnd);
      if (/[|\]:]$/.test(prefix) && abc.startsWith(prefix)) {
        return prefix;
      }
    }
  }

  return null;
}
