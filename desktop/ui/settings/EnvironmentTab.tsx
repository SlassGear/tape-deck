import { Environment, EnvironmentPage, bytes, type Bridge, type Text } from '@slassgear/libkakunouko-react';
import { FolderInput } from 'lucide-react';
import React, { useEffect, useState } from 'react';
import { Button, Card, CardContent, CardDescription, CardHeader, CardTitle } from '../components/ui';
import { createTranslator, jobText } from '../i18n';
import type { AppState, Locale } from '../types';

type Translate = (key: string, values?: Record<string, string | number>) => string;

let calls = 0;

const bridge: Bridge = {
  async call(method, params = {}, { progress, signal } = {}) {
    const id = ++calls;
    const cancel = () => window.aceStudio.kitCancel(id);
    signal?.addEventListener('abort', cancel, { once: true });
    try {
      const { result, problem } = await window.aceStudio.kit(id, method, params, step => progress?.(step));
      if (problem) throw problem;
      return result as never;
    } finally {
      signal?.removeEventListener('abort', cancel);
    }
  },
  chooseFolder: () => window.aceStudio.choose('folder'),
  chooseFile: () => window.aceStudio.choose('file'),
  saveFile: name => window.aceStudio.choose('saveFile', { defaultName: name }),
};

const both = (key: string): Text => ({ 'zh-CN': createTranslator('zh-CN')(key), en: createTranslator('en')(key) });

/** One for the whole window: a download goes on while the user is elsewhere. */
const environment = new Environment(
  bridge,
  ['engine', 'htdemucs-6s', 'htdemucs', 'tagger'].map(id => ({ id, title: both(`env.${id}`), note: both(`env.${id}.note`) })),
);

const NAMES: Record<string, Text> = {
  acemusic: { 'zh-CN': 'acemusic（Apache-2.0）', en: 'acemusic (Apache-2.0)' },
  'audiocpp-server': { 'zh-CN': 'audiocpp_server', en: 'audiocpp_server' },
  'htdemucs-6s': { 'zh-CN': 'HTDemucs 6 轨（MIT）', en: 'HTDemucs 6 stems (MIT)' },
  htdemucs: { 'zh-CN': 'HTDemucs 4 轨（MIT）', en: 'HTDemucs 4 stems (MIT)' },
  'panns-mnv2': { 'zh-CN': 'PANNs MobileNetV2（CC-BY-4.0）', en: 'PANNs MobileNetV2 (CC-BY-4.0)' },
  'ace-music-weights': both('env.weights'),
};
const APPS = { 'tape-deck': 'Tape Deck', 'rift-frame': 'Rift Frame', 'shot-rail': 'Shot Rail', 'silent-cartographer': 'The Silent Cartographer' };

export interface EnvironmentTabProps {
  state: AppState;
  locale: Locale;
  active: boolean;
  busy: boolean;
  onApplyState?: (next: AppState) => void;
  t: Translate;
}

export function EnvironmentTab({ state, locale, active, busy, onApplyState, t }: EnvironmentTabProps) {
  // The page asks kakunouko for everything when it appears, so not before the user looks at it.
  const [seen, setSeen] = useState(active);
  if (active && !seen) setSeen(true);

  useEffect(() => {
    let running = environment.snapshot.task;
    return environment.subscribe(() => {
      const task = environment.snapshot.task;
      if (running && !task) void window.aceStudio.call<AppState>('setup.check').then(onApplyState, () => {});
      running = task;
    });
  }, [onApplyState]);

  if (!seen) return null;
  return (
    <div className="space-y-5" data-testid="environment-page">
      <DataFolder state={state} busy={busy} onApplyState={onApplyState} t={t} />
      <EnvironmentPage env={environment} locale={locale} names={NAMES} apps={APPS} logs={[state.setup.service_log]} />
    </div>
  );
}

interface Place {
  path: string;
  home: string;
  free: number;
  /** Old data that is still there; `needed` when the copy of it is not complete. */
  left: string;
  needed: boolean;
}

function DataFolder({ state, busy, onApplyState, t }: Pick<EnvironmentTabProps, 'state' | 'busy' | 'onApplyState' | 't'>) {
  const [place, setPlace] = useState<Place | null>(null);
  const [target, setTarget] = useState<string | null>(null);
  const [moving, setMoving] = useState(false);
  const [problem, setProblem] = useState('');
  const job = state.jobs.find(j => j.kind === 'data' && j.status === 'running');

  useEffect(() => {
    window.aceStudio.call<Place>('data.get').then(setPlace, err => setProblem(String(err?.message ?? err)));
  }, []);

  async function choose() {
    setProblem('');
    setTarget(await window.aceStudio.choose('folder'));
  }

  async function move(path: string) {
    setMoving(true);
    setProblem('');
    try {
      setPlace(await window.aceStudio.call<Place>('data.move', { path }));
      setTarget(null);
      onApplyState?.(await window.aceStudio.call<AppState>('state'));
    } catch (err) {
      if ((err as Error).message !== 'Cancelled') setProblem((err as Error).message);
    } finally {
      setMoving(false);
    }
  }

  return (
    <Card data-testid="data-folder">
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2">
          <FolderInput className="h-4 w-4 text-muted-foreground" />
          <span>{t('data.title')}</span>
        </CardTitle>
        <CardDescription>{t('data.about')}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3 text-xs">
        {place && (
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="min-w-0">
              <p className="break-all font-mono text-foreground" data-testid="data-folder-path">{place.path}</p>
              <p className="mt-0.5 text-muted-foreground">{t('data.free', { size: bytes(place.free) })}</p>
            </div>
            {target === null && (
              <div className="flex gap-2">
                {place.path !== place.home && (
                  <Button type="button" variant="ghost" size="sm" disabled={busy} onClick={() => setTarget(place.home)}>
                    {t('data.back')}
                  </Button>
                )}
                <Button type="button" variant="outline" size="sm" disabled={busy} data-testid="btn-data-move" onClick={() => void choose()}>
                  {t('data.move')}
                </Button>
              </div>
            )}
          </div>
        )}
        {place?.left && (
          <p role="status" className="break-all text-muted-foreground" data-testid="data-folder-left">
            {t(place.needed ? 'data.needed' : 'data.left', { path: place.left })}
          </p>
        )}
        {target !== null && (
          <div className="space-y-2.5 rounded-lg bg-muted/60 p-3">
            <p className="break-all">{t('data.to', { path: target })}</p>
            <p className="text-muted-foreground">{t('data.note')}</p>
            {moving && <p role="status" className="tabular-nums">{jobText(t, job, 'message') || t('data.moving')}</p>}
            <div className="flex gap-2">
              {!moving && (
                <Button type="button" size="sm" data-testid="btn-data-confirm" onClick={() => void move(target)}>
                  {t('data.confirm')}
                </Button>
              )}
              <Button
                type="button"
                variant="ghost"
                size="sm"
                onClick={() => (moving ? job && void window.aceStudio.call('job.cancel', { job_id: job.id }) : setTarget(null))}
              >
                {t('data.cancel')}
              </Button>
            </div>
          </div>
        )}
        {problem && <p role="alert" className="break-words text-destructive">{problem}</p>}
      </CardContent>
    </Card>
  );
}
