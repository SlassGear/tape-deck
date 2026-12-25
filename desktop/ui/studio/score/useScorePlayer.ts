import { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import type { TuneObject } from 'abcjs';
import { readAbc } from './abcRoll';

interface SoundNote {
  /** Seconds from the start. */
  at: number;
  len: number;
  pitch: number;
  volume: number;
}

export interface ScorePlayer {
  ready: boolean;
  playing: boolean;
  toggle: () => void;
  stop: () => void;
  /** Go to a place, in whole notes from the start. */
  seek: (at: number) => void;
  /** Called with the place while playing and after a seek; null when it stops at the end. */
  onPosition: (listener: (at: number | null) => void) => () => void;
}

/** Sheet music code is large and rarely needed: loaded with the first score that is opened. */
export const loadAbcjs = () => import('abcjs').then(m => m.default ?? m);

const AHEAD = 0.6;

function soundOf(tune: TuneObject, secondsPerWhole: number): SoundNote[] {
  const audio = tune.setUpAudio({}) as unknown as {
    tracks: Array<Array<{ cmd: string; pitch: number; start: number; duration: number; volume: number }>>;
  };
  return audio.tracks
    .flatMap(track => track.filter(e => e.cmd === 'note'))
    .map(e => ({
      at: e.start * secondsPerWhole,
      len: e.duration * secondsPerWhole,
      pitch: e.pitch,
      volume: e.volume / 127,
    }))
    .sort((a, b) => a.at - b.at);
}

/**
 * Plays the notes of a score with a plain synthesized tone. abcjs has a player, but it downloads its
 * instruments, and Tape Deck works offline.
 */
export function useScorePlayer(abc: string, volume: number, onStart: () => void): ScorePlayer {
  const [playing, setPlaying] = useState(false);
  const [notes, setNotes] = useState<SoundNote[] | null>(null);
  const secondsPerWhole = useMemo(() => 240 / (readAbc(abc).tempo || 120), [abc]);
  const listeners = useRef(new Set<(at: number | null) => void>());
  const place = useRef(0);
  const run = useRef<{ context: AudioContext; out: GainNode; timer: number; frame: number } | null>(null);
  const tell = (at: number | null) => listeners.current.forEach(fn => fn(at));

  const halt = useCallback(() => {
    const now = run.current;
    run.current = null;
    if (now) {
      window.clearInterval(now.timer);
      cancelAnimationFrame(now.frame);
      void now.context.close();
    }
    setPlaying(false);
  }, []);

  useEffect(() => {
    let alive = true;
    halt();
    const timer = window.setTimeout(() => {
      loadAbcjs()
        .then(abcjs => {
          const tune = abcjs.parseOnly(abc)[0];
          if (alive) setNotes(tune ? soundOf(tune, secondsPerWhole) : []);
        })
        .catch(() => alive && setNotes([]));
    }, 150);
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [abc, secondsPerWhole, halt]);

  useEffect(() => halt, [halt]);
  useEffect(() => {
    if (run.current) run.current.out.gain.value = volume * 0.3;
  }, [volume]);

  const start = useCallback(() => {
    if (!notes?.length) return;
    halt();
    onStart();
    const end = Math.max(...notes.map(n => n.at + n.len));
    const from = place.current >= end - 0.05 ? 0 : place.current;
    const context = new AudioContext();
    const out = context.createGain();
    out.gain.value = volume * 0.3;
    out.connect(context.destination);
    const zero = context.currentTime + 0.05 - from;
    let next = notes.findIndex(n => n.at >= from - 0.001);
    if (next < 0) next = notes.length;

    const schedule = () => {
      while (next < notes.length && notes[next].at + zero < context.currentTime + AHEAD) {
        const note = notes[next];
        next += 1;
        const begin = Math.max(context.currentTime, note.at + zero);
        const tone = context.createOscillator();
        const level = context.createGain();
        tone.type = 'triangle';
        tone.frequency.value = 440 * 2 ** ((note.pitch - 69) / 12);
        level.gain.setValueAtTime(0, begin);
        level.gain.linearRampToValueAtTime(note.volume, begin + 0.012);
        level.gain.exponentialRampToValueAtTime(Math.max(0.01, note.volume * 0.4), begin + Math.max(0.05, note.len));
        level.gain.linearRampToValueAtTime(0, begin + note.len + 0.06);
        tone.connect(level).connect(out);
        tone.start(begin);
        tone.stop(begin + note.len + 0.08);
      }
    };
    const follow = () => {
      const now = run.current;
      if (!now) return;
      place.current = Math.max(from, context.currentTime - zero);
      if (place.current >= end) {
        place.current = 0;
        halt();
        tell(null);
        return;
      }
      tell(place.current / secondsPerWhole);
      now.frame = requestAnimationFrame(follow);
    };
    schedule();
    run.current = { context, out, timer: window.setInterval(schedule, 120), frame: requestAnimationFrame(follow) };
    setPlaying(true);
  }, [notes, secondsPerWhole, volume, halt, onStart]);

  const seek = useCallback(
    (at: number) => {
      place.current = Math.max(0, at * secondsPerWhole);
      if (run.current) start();
      else tell(at);
    },
    [secondsPerWhole, start],
  );
  const onPosition = useCallback((listener: (at: number | null) => void) => {
    listeners.current.add(listener);
    return () => void listeners.current.delete(listener);
  }, []);

  return useMemo(
    () => ({ ready: Boolean(notes?.length), playing, toggle: playing ? halt : start, stop: halt, seek, onPosition }),
    [notes, playing, halt, start, seek, onPosition],
  );
}
