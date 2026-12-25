import React, { useEffect, useRef } from 'react';
import { BANDS, spectrumAt } from './useAudioAnalysis';

/** The bands sounding now, measured from the decoded audio. Flat while nothing plays or is decoded. */
export function Spectrum({
  samples,
  playing,
  getTime,
}: {
  samples: Float32Array | null;
  playing: boolean;
  getTime: () => number;
}): React.ReactElement {
  const bars = useRef<HTMLDivElement | null>(null);
  const timeRef = useRef(getTime);
  timeRef.current = getTime;
  useEffect(() => {
    const show = (levels: number[]) =>
      levels.forEach((v, i) => {
        const bar = bars.current?.children[i] as HTMLElement | undefined;
        if (bar) bar.style.transform = `scaleY(${Math.max(0.08, v).toFixed(3)})`;
      });
    const flat = Array.from({ length: BANDS }, () => 0);
    if (!samples || !playing) {
      show(flat);
      return;
    }
    let levels = flat;
    const timer = window.setInterval(() => {
      if (document.hidden) return;
      // Falls more slowly than it rises, as a level meter does.
      levels = spectrumAt(samples, timeRef.current()).map((v, i) => Math.max(v, levels[i] - 0.12));
      show(levels);
    }, 60);
    return () => window.clearInterval(timer);
  }, [samples, playing]);

  return (
    <div className="daw-lcd hidden items-end rounded-md border border-border/60 px-2 py-1.5 lg:flex" aria-hidden="true" data-testid="player-spectrum">
      <div ref={bars} className="flex h-[18px] items-end gap-0.5">
        {Array.from({ length: BANDS }, (_, i) => (
          <span key={i} className="h-full w-1 origin-bottom rounded-xs bg-zinc-200" style={{ transform: 'scaleY(0.08)' }} />
        ))}
      </div>
    </div>
  );
}
