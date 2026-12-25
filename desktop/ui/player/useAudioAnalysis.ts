import { useEffect, useState } from 'react';

/** Enough for the bars shown, and a quarter of the memory of the full rate. */
const RATE = 22050;
export const PEAKS = 480;
const FFT_SIZE = 1024;
export const BANDS = 14;

export interface AudioAnalysis {
  /** Loudest sample of each slice, 0 to 1, for the whole length. */
  peaks: Float32Array;
  /** One channel, for the spectrum. Only of the piece in the player. */
  samples: Float32Array | null;
}

const knownPeaks = new Map<string, Float32Array>();

function peaksOf(samples: Float32Array): Float32Array {
  const out = new Float32Array(PEAKS);
  let top = 0;
  for (let i = 0; i < PEAKS; i += 1) {
    const end = Math.floor(((i + 1) * samples.length) / PEAKS);
    for (let j = Math.floor((i * samples.length) / PEAKS); j < end; j += 1) out[i] = Math.max(out[i], Math.abs(samples[j]));
    top = Math.max(top, out[i]);
  }
  return top > 0 ? out.map(v => v / top) : out;
}

/** Decodes the audio in the player. Null until that is done, and when it cannot be done. */
export function useAudioAnalysis(audioPath: string | undefined): AudioAnalysis | null {
  const [found, setFound] = useState<{ path: string; analysis: AudioAnalysis } | null>(null);
  useEffect(() => {
    if (!audioPath) return;
    const stop = new AbortController();
    const known = knownPeaks.get(audioPath);
    setFound(known ? { path: audioPath, analysis: { peaks: known, samples: null } } : null);
    const timer = window.setTimeout(async () => {
      try {
        const res = await fetch(window.aceStudio.assetUrl(audioPath), { signal: stop.signal });
        if (!res.ok) return;
        const audio = await new OfflineAudioContext(1, 1, RATE).decodeAudioData(await res.arrayBuffer());
        if (stop.signal.aborted) return;
        const samples = audio.getChannelData(0).slice();
        for (let c = 1; c < audio.numberOfChannels; c += 1) {
          const other = audio.getChannelData(c);
          for (let i = 0; i < samples.length; i += 1) samples[i] += other[i];
        }
        for (let i = 0; i < samples.length; i += 1) samples[i] /= audio.numberOfChannels;
        const peaks = known || peaksOf(samples);
        if (knownPeaks.size > 100) knownPeaks.clear();
        knownPeaks.set(audioPath, peaks);
        setFound({ path: audioPath, analysis: { peaks, samples } });
      } catch {
        // The player keeps its plain progress bar.
      }
    }, 200);
    return () => {
      stop.abort();
      window.clearTimeout(timer);
    };
  }, [audioPath]);
  return found && found.path === audioPath ? found.analysis : null;
}

/** In-place radix-2 FFT. */
function fft(re: Float32Array, im: Float32Array): void {
  const n = re.length;
  for (let i = 1, j = 0; i < n; i += 1) {
    let bit = n >> 1;
    for (; j & bit; bit >>= 1) j ^= bit;
    j ^= bit;
    if (i < j) {
      [re[i], re[j]] = [re[j], re[i]];
      [im[i], im[j]] = [im[j], im[i]];
    }
  }
  for (let size = 2; size <= n; size *= 2) {
    const angle = (-2 * Math.PI) / size;
    for (let start = 0; start < n; start += size) {
      for (let k = 0; k < size / 2; k += 1) {
        const [cos, sin] = [Math.cos(angle * k), Math.sin(angle * k)];
        const a = start + k;
        const b = a + size / 2;
        const x = re[b] * cos - im[b] * sin;
        const y = re[b] * sin + im[b] * cos;
        re[b] = re[a] - x;
        im[b] = im[a] - y;
        re[a] += x;
        im[a] += y;
      }
    }
  }
}

/** Loudness of the bands from 60 Hz to 10 kHz at one moment, 0 to 1 over a range of 60 dB. */
export function spectrumAt(samples: Float32Array, seconds: number): number[] {
  const from = Math.max(0, Math.min(samples.length - FFT_SIZE, Math.round(seconds * RATE) - FFT_SIZE / 2));
  const re = new Float32Array(FFT_SIZE);
  const im = new Float32Array(FFT_SIZE);
  for (let i = 0; i < FFT_SIZE; i += 1) {
    re[i] = (samples[from + i] || 0) * (0.5 - 0.5 * Math.cos((2 * Math.PI * i) / (FFT_SIZE - 1)));
  }
  fft(re, im);
  const binOf = (band: number) => (60 * (10000 / 60) ** (band / BANDS) * FFT_SIZE) / RATE;
  return Array.from({ length: BANDS }, (_, band) => {
    const lo = Math.max(1, Math.floor(binOf(band)));
    const hi = Math.max(lo + 1, Math.ceil(binOf(band + 1)));
    let power = 0;
    for (let i = lo; i < hi; i += 1) power = Math.max(power, re[i] ** 2 + im[i] ** 2);
    const db = 10 * Math.log10(power / (FFT_SIZE / 4) ** 2 + 1e-12);
    return Math.max(0, Math.min(1, (db + 60) / 60));
  });
}
