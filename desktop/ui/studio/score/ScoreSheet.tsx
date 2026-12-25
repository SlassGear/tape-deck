import React, { useEffect, useRef, useState } from 'react';
import type { NoteTimingEvent } from 'abcjs';
import type { Translate } from '../musicianModel';
import { loadAbcjs, type ScorePlayer } from './useScorePlayer';

/** abcjs marks the place of a problem with HTML; only the words are shown. */
function plainText(html: string): string {
  return new DOMParser().parseFromString(html, 'text/html').body.textContent || '';
}

/** The score as sheet music. A click on a note moves the playing position there. */
export function ScoreSheet({ abc, player, t }: { abc: string; player: ScorePlayer; t: Translate }): React.ReactElement {
  const paper = useRef<HTMLDivElement | null>(null);
  const timings = useRef<NoteTimingEvent[]>([]);
  /** abcjs times the sheet by its own idea of the tempo when the score gives none. */
  const secondsPerWhole = useRef(2);
  const [problems, setProblems] = useState<string[]>([]);
  const playerRef = useRef(player);
  playerRef.current = player;

  useEffect(() => {
    let alive = true;
    const timer = window.setTimeout(() => {
      void loadAbcjs().then(abcjs => {
        if (!alive || !paper.current) return;
        try {
          const [tune] = abcjs.renderAbc(paper.current, abc, {
            responsive: 'resize',
            add_classes: true,
            staffwidth: 900,
            foregroundColor: 'currentColor',
            selectionColor: 'currentColor',
            clickListener: element => {
              const hit = timings.current.find(e => e.startChar === element.startChar || (element.startChar !== undefined && e.startCharArray?.includes(element.startChar)));
              if (hit) playerRef.current.seek(hit.milliseconds / 1000 / secondsPerWhole.current);
            },
          });
          timings.current = tune ? new abcjs.TimingCallbacks(tune).noteTimings.filter(e => e.type === 'event') : [];
          if (tune) secondsPerWhole.current = tune.millisecondsPerMeasure() / 1000 / tune.getBarLength();
          setProblems((tune?.warnings || []).map(plainText));
        } catch (err) {
          timings.current = [];
          setProblems([err instanceof Error ? err.message : String(err)]);
        }
      });
    }, 200);
    return () => {
      alive = false;
      window.clearTimeout(timer);
    };
  }, [abc]);

  useEffect(() => {
    let shown: NoteTimingEvent | null = null;
    const mark = (event: NoteTimingEvent | null) => {
      if (event === shown) return;
      const elements = (e: NoteTimingEvent | null) => (e?.elements || []).flat() as unknown as Element[];
      elements(shown).forEach(el => el.classList.remove('score-now'));
      elements(event).forEach(el => el.classList.add('score-now'));
      if (event && event.top !== shown?.top) elements(event)[0]?.scrollIntoView({ block: 'center', behavior: 'smooth' });
      shown = event;
    };
    const stop = player.onPosition(at => {
      if (at === null) return mark(null);
      const ms = at * secondsPerWhole.current * 1000 + 1;
      let found: NoteTimingEvent | null = null;
      for (const event of timings.current) {
        if (event.milliseconds > ms) break;
        found = event;
      }
      mark(found);
    });
    return () => {
      stop();
      mark(null);
    };
  }, [abc, player.onPosition]);

  return (
    <div className="space-y-2">
      {problems.length > 0 && (
        <div data-testid="score-problems" role="status" className="rounded-lg border border-warning/35 bg-warning/10 p-2.5 text-xs text-warning-foreground">
          <p className="font-medium">{t('score.problems', { count: problems.length })}</p>
          <ul className="mt-1 list-inside list-disc">
            {problems.slice(0, 5).map((p, i) => (
              <li key={i}>{p}</li>
            ))}
          </ul>
        </div>
      )}
      <div ref={paper} data-testid="score-sheet" className="score-sheet rounded-lg border border-border bg-background p-2 text-foreground" />
    </div>
  );
}
