import React, { useCallback, useEffect, useState } from 'react';
import { Copy, Pause, Play, Redo2, SlidersHorizontal, Undo2 } from 'lucide-react';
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
}: ScoreDialogProps): React.ReactElement {
  const [view, setView] = useState<View>('sheet');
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
          <Button variant="action" size="sm" data-testid="btn-score-play" disabled={!player.ready} onClick={player.toggle}>
            {player.playing ? <Pause className="h-3.5 w-3.5" /> : <Play className="h-3.5 w-3.5" />}
            <span>{t(player.playing ? 'takes.pause' : 'score.play')}</span>
          </Button>
          <span className="text-[11px] text-muted-foreground">{t('score.toneNote')}</span>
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
        {view === 'sheet' && (
          <div className="grid gap-3 xl:grid-cols-[minmax(0,1.6fr)_minmax(280px,1fr)]">
            <div className="min-w-0">
              <ScoreSheet abc={abc} player={player} t={t} />
            </div>
            <div className="hidden xl:block">{text}</div>
          </div>
        )}
        {view === 'roll' && <PianoRoll abc={abc} onChange={onChange} player={player} t={t} />}
        {view === 'abc' && text}
      </div>
    </Sheet>
  );
}
