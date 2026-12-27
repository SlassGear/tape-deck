import React, { useCallback, useEffect, useMemo, useState } from 'react';
import { Columns2, Copy, Loader2, Music2, Pause, Play, Redo2, SlidersHorizontal, Undo2 } from 'lucide-react';
import { Button, SegmentedTabs, Sheet } from '../../components/ui';
import type { Translate } from '../musicianModel';
import { isTextField } from '../useCompositionHistory';
import { PianoRoll } from './PianoRoll';
import { ScoreSheet } from './ScoreSheet';
import { useScorePlayer } from './useScorePlayer';

type View = 'sheet' | 'roll' | 'abc';

export interface ScoreDialogProps {
  title: string;
  abc: string;
  t: Translate;
  /** Of the main player, which also stops while a score plays and the other way round. */
  volume: number;
  mainPlaying: boolean;
  onPauseMain: () => void;
  onClose: () => void;
  onNotice: (message: string) => void;
  /** The score of the song being edited. Without it the score only is looked at. */
  onChange?: (abc: string) => void;
  onUndo?: () => void;
  onRedo?: () => void;
  /** Take this score into the editor. */
  onContinue?: () => void;
  /** Move Vocal melody notes to Ins while keeping chords and switch to Instrumental. */
  onToInstrumental?: () => void;
  convertingInstrumental?: boolean;
}

/** Strip an unquoted `% ...` comment from a music line (matching backend score_transfer.py). */
function stripInlineComment(line: string): string {
  let inQuote = false;
  for (let i = 0; i < line.length; i += 1) {
    const ch = line[i];
    if (ch === '\\' && inQuote) {
      i += 1;
      continue;
    }
    if (ch === '"') {
      inQuote = !inQuote;
    } else if (ch === '%' && !inQuote) {
      return line.slice(0, i);
    }
  }
  return line;
}

/** Detect whether an ABC score has pitched melody notes under `V: Vocal`. */
export function hasVocalMelody(abc: string): boolean {
  if (!abc) return false;
  let inBody = false;
  let inVocal = false;
  let inLyrics = false;
  for (const rawLine of abc.split(/\r?\n/)) {
    const line = rawLine.trim();
    if (!line || line.startsWith('%')) {
      if (!line) inLyrics = false;
      continue;
    }
    if (!inBody) {
      if (/^K:/i.test(line)) inBody = true;
      continue;
    }
    if (/^[wW]:/.test(line)) {
      inLyrics = line.endsWith('\\');
      continue;
    }
    if (line.startsWith('$')) continue;
    if (line.startsWith('+:')) {
      inLyrics = line.endsWith('\\');
      continue;
    }
    if (inLyrics) {
      inLyrics = line.endsWith('\\');
      continue;
    }
    const voiceMatch = /^V:\s*([^\s%]+)/i.exec(line);
    if (voiceMatch) {
      inVocal = voiceMatch[1].toLowerCase() === 'vocal';
      continue;
    }
    if (/^[A-Za-z]:/.test(line)) continue;

    const cleanLine = stripInlineComment(line);
    const segments = cleanLine.split(/(\[V:[^\]]*\])/i);
    for (const seg of segments) {
      const inlineVoice = /^\[V:\s*([^\s\]%]+)/i.exec(seg);
      if (inlineVoice) {
        inVocal = inlineVoice[1].toLowerCase() === 'vocal';
        continue;
      }
      if (!inVocal) continue;
      const stripped = seg
        .replace(/"(?:\\.|[^"\\])*"/g, '')
        .replace(/%.*$/, '')
        .replace(/\[[A-Za-z]:[^\]]*\]/g, '')
        .replace(/\{[^}]*\}/g, '')
        .replace(/![^!]*!/g, '')
        .replace(/\+[^+]*\+/g, '');
      if (/[A-Ga-g]/.test(stripped)) return true;
    }
  }
  return false;
}

/** One score in three forms: sheet music, piano roll and the ABC text they come from. */
export function ScoreDialog({
  title,
  abc,
  t,
  volume,
  mainPlaying,
  onPauseMain,
  onClose,
  onNotice,
  onChange,
  onUndo,
  onRedo,
  onContinue,
  onToInstrumental,
  convertingInstrumental = false,
}: ScoreDialogProps): React.ReactElement {
  const [view, setView] = useState<View>('sheet');
  const [splitAbc, setSplitAbc] = useState(false);
  const editable = Boolean(onChange);
  const showToInstrumental = useMemo(
    () => Boolean(onToInstrumental) && hasVocalMelody(abc),
    [onToInstrumental, abc],
  );
  const pauseMain = useCallback(() => onPauseMain(), [onPauseMain]);
  const player = useScorePlayer(abc, volume, pauseMain);
  useEffect(() => {
    if (mainPlaying) player.stop();
  }, [mainPlaying]);

  // The studio's own shortcuts are off while this is open: they would go on past this score.
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const key = e.key.toLowerCase();
      if (!(e.ctrlKey || e.metaKey) || e.altKey || isTextField(e.target) || (key !== 'z' && key !== 'y')) return;
      e.preventDefault();
      if (key === 'y' || e.shiftKey) onRedo?.();
      else onUndo?.();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [onUndo, onRedo]);

  const text = (
    <textarea
      data-testid="score-abc"
      aria-label={t('score.view.abc')}
      readOnly={!onChange}
      spellCheck={false}
      value={abc}
      onChange={e => onChange?.(e.target.value)}
      className="h-[52vh] w-full resize-none rounded-lg border border-input bg-background p-3 font-mono text-xs leading-relaxed outline-none focus:ring-2 focus:ring-ring"
    />
  );

  return (
    <Sheet open wide onClose={onClose} title={title} description={t(onChange ? 'score.editHint' : 'score.lookHint')}>
      <div className="space-y-3" data-testid="score-dialog">
        <div className="flex flex-wrap items-center gap-2">
          <Button
            variant="action"
            size="sm"
            data-testid="btn-score-play"
            title={t('score.toneNote')}
            disabled={!player.ready}
            onClick={player.toggle}
          >
            {player.playing ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
            <span>{t(player.playing ? 'takes.pause' : 'score.play')}</span>
          </Button>
          <div className="ml-auto flex flex-wrap items-center gap-2">
            {onUndo && (
              <Button variant="ghost" size="icon" className="h-7 w-7" data-testid="btn-score-undo" aria-label={t('notice.undo')} title={t('notice.undo')} onClick={onUndo}>
                <Undo2 className="h-3.5 w-3.5" />
              </Button>
            )}
            {onRedo && (
              <Button variant="ghost" size="icon" className="h-7 w-7" aria-label={t('pro.redo')} title={t('pro.redo')} onClick={onRedo}>
                <Redo2 className="h-3.5 w-3.5" />
              </Button>
            )}
            {editable && view === 'sheet' && (
              <Button
                variant={splitAbc ? 'secondary' : 'ghost'}
                size="xs"
                data-testid="btn-score-split-abc"
                aria-pressed={splitAbc}
                onClick={() => setSplitAbc(v => !v)}
                className="hidden lg:inline-flex"
              >
                <Columns2 className="h-3 w-3" />
                <span>{t('score.splitAbc')}</span>
              </Button>
            )}
            <Button
              variant="ghost"
              size="xs"
              onClick={() => {
                navigator.clipboard
                  .writeText(abc)
                  .then(() => onNotice(t('score.copied')))
                  .catch(() => {});
              }}
            >
              <Copy className="h-3 w-3" />
              <span>{t('score.copy')}</span>
            </Button>
            {showToInstrumental && (
              <Button
                variant="outline"
                size="xs"
                data-testid="btn-score-to-instrumental"
                title={t('score.toInstrumentalHint')}
                disabled={convertingInstrumental}
                onClick={onToInstrumental}
              >
                {convertingInstrumental ? <Loader2 className="h-3 w-3 animate-spin" /> : <Music2 className="h-3 w-3" />}
                <span>{t(convertingInstrumental ? 'score.convertingInstrumental' : 'score.toInstrumental')}</span>
              </Button>
            )}
            {onContinue && (
              <Button variant="outline" size="xs" data-testid="btn-score-continue" onClick={onContinue}>
                <SlidersHorizontal className="h-3 w-3" />
                <span>{t('takes.continueScore')}</span>
              </Button>
            )}
            <SegmentedTabs<View>
              value={view}
              onValueChange={setView}
              items={(['sheet', 'roll', 'abc'] as const).map(value => ({ value, label: t(`score.view.${value}`), testId: `score-view-${value}` }))}
            />
          </div>
        </div>
        {view === 'sheet' &&
          (editable && splitAbc ? (
            <div className="grid gap-3 lg:grid-cols-[minmax(0,1.6fr)_minmax(280px,1fr)]">
              <div className="min-w-0">
                <ScoreSheet abc={abc} player={player} t={t} />
              </div>
              <div className="hidden lg:block">{text}</div>
            </div>
          ) : (
            <div className="min-w-0">
              <ScoreSheet abc={abc} player={player} t={t} />
            </div>
          ))}
        {view === 'roll' && <PianoRoll abc={abc} onChange={onChange} player={player} t={t} />}
        {view === 'abc' && text}
      </div>
    </Sheet>
  );
}
