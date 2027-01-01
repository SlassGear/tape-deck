import { Environment, EnvironmentPage, bytes, type Bridge, type Text } from '@slassgear/libkakunouko-react';
import { Cpu, FolderInput } from 'lucide-react';
import React, { useEffect, useRef, useState } from 'react';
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
  ['engine', 'music-model', 'htdemucs-6s', 'htdemucs', 'tagger'].map(id => ({ id, title: both(`env.${id}`), note: both(`env.${id}.note`) })),
);

const NAMES: Record<string, Text> = {
  acemusic: { 'zh-CN': 'acemusic（Apache-2.0）', en: 'acemusic (Apache-2.0)' },
  'audiocpp-server': { 'zh-CN': 'audiocpp_server', en: 'audiocpp_server' },
  'ace-lm-int8-model': { 'zh-CN': 'LM INT8 主权重（2.5 GB）', en: 'LM INT8 Weights (2.5 GB)' },
  'ace-lm-int8-loop-weights': { 'zh-CN': 'LM 循环注意力权重', en: 'LM Loop Weights' },
  'ace-lm-int8-tok': { 'zh-CN': 'LM 分词器', en: 'LM Tokenizer' },
  'ace-lm-int8-config': { 'zh-CN': 'LM 模型配置', en: 'LM Config' },
  'ace-lm-int8-chat': { 'zh-CN': 'LM 对话模板', en: 'LM Chat Template' },
  'ace-lm-int8-preproc': { 'zh-CN': 'LM 预处理配置', en: 'LM Preprocessor Config' },
  'ace-lm-int8-proc': { 'zh-CN': 'LM 处理器配置', en: 'LM Processor Config' },
  'ace-lm-int8-tok-config': { 'zh-CN': 'LM 分词配置', en: 'LM Tokenizer Config' },
  'ace-lm-int8-loop-config': { 'zh-CN': 'LM 循环配置', en: 'LM Loop Config' },
  'ace-dit-weights': { 'zh-CN': 'DiT 扩散主权重（5.5 GB）', en: 'DiT Diffusion Weights (5.5 GB)' },
  'ace-dit-config': { 'zh-CN': 'DiT 模型配置', en: 'DiT Config' },
  'ace-dit-tok-json': { 'zh-CN': 'DiT 分词器', en: 'DiT Tokenizer' },
  'ace-dit-tok-vocab': { 'zh-CN': 'DiT 词表', en: 'DiT Vocab' },
  'ace-dit-tok-merges': { 'zh-CN': 'DiT BPE 合并表', en: 'DiT BPE Merges' },
  'ace-dit-tok-config': { 'zh-CN': 'DiT 分词配置', en: 'DiT Tokenizer Config' },
  'ace-decoder-weights': { 'zh-CN': '48 kHz 音频解码器（691 MB）', en: '48 kHz Audio Decoder (691 MB)' },
  'ace-decoder-config': { 'zh-CN': '解码器配置', en: 'Decoder Config' },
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
  focusBundleToken?: number;
  onApplyState?: (next: AppState) => void;
  t: Translate;
}

export function EnvironmentTab({
  state,
  locale,
  active,
  busy,
  focusBundleToken = 0,
  onApplyState,
  t,
}: EnvironmentTabProps) {
  // The page asks kakunouko for everything when it appears, so not before the user looks at it.
  const [seen, setSeen] = useState(active);
  if (active && !seen) setSeen(true);
  const containerRef = useRef<HTMLDivElement | null>(null);
  const handledFocusTokenRef = useRef(0);

  useEffect(() => {
    let running = environment.snapshot.task;
    return environment.subscribe(() => {
      const task = environment.snapshot.task;
      if (running && !task) void window.aceStudio.call<AppState>('setup.check').then(onApplyState, () => {});
      running = task;
    });
  }, [onApplyState]);

  useEffect(() => {
    if (!active || !seen || !focusBundleToken || focusBundleToken === handledFocusTokenRef.current) return;
    const root = containerRef.current;
    if (!root) return;

    let done = false;
    let rafId = 0;
    let observer: MutationObserver | null = null;
    let timerId: number | null = null;

    const findAndFocus = (): boolean => {
      if (done) return true;
      const buttons = root.querySelectorAll<HTMLButtonElement>('button');
      for (const btn of buttons) {
        const label = (btn.textContent || '').trim();
        if (/导入离线包|Import.*bundle/i.test(label)) {
          done = true;
          handledFocusTokenRef.current = focusBundleToken;
          btn.scrollIntoView({ behavior: 'smooth', block: 'center' });
          btn.focus({ preventScroll: true });
          return true;
        }
      }
      return false;
    };

    const cleanup = () => {
      if (rafId) window.cancelAnimationFrame(rafId);
      observer?.disconnect();
      if (timerId !== null) window.clearTimeout(timerId);
    };

    rafId = window.requestAnimationFrame(() => {
      if (findAndFocus()) {
        cleanup();
        return;
      }
      observer = new MutationObserver(() => {
        if (findAndFocus()) cleanup();
      });
      observer.observe(root, { childList: true, subtree: true, characterData: true });
      timerId = window.setTimeout(() => {
        handledFocusTokenRef.current = focusBundleToken;
        cleanup();
      }, 1500);
    });

    return cleanup;
  }, [active, focusBundleToken, seen]);

  if (!seen) return null;
  return (
    <div ref={containerRef} className="space-y-5" data-testid="environment-page">
      <DataFolder state={state} busy={busy} onApplyState={onApplyState} t={t} />
      <GpuEnvironment state={state} busy={busy} onApplyState={onApplyState} t={t} />
      <EnvironmentPage env={environment} locale={locale} names={NAMES} apps={APPS} logs={[state.setup.service_log]} />
    </div>
  );
}

/** Kakunouko does not know this one: the engine keeps it in Tape Deck's data folder. */
function GpuEnvironment({ state, busy, onApplyState, t }: Pick<EnvironmentTabProps, 'state' | 'busy' | 'onApplyState' | 't'>) {
  const [problem, setProblem] = useState('');
  const job = state.jobs.find(j => j.kind === 'runtime');
  const running = job?.status === 'running';
  const ready = state.setup.runtime_ready;
  const failed = problem || (job?.status === 'failed' ? jobText(t, job, 'error') : '');

  async function install() {
    setProblem('');
    try {
      onApplyState?.(await window.aceStudio.call<AppState>('setup.runtime'));
    } catch (err) {
      setProblem((err as Error).message);
    }
  }

  return (
    <Card data-testid="gpu-environment">
      <CardHeader className="pb-3">
        <CardTitle className="flex items-center gap-2">
          <Cpu className="h-4 w-4 text-muted-foreground" />
          <span>{t('gpu.title')}</span>
        </CardTitle>
        <CardDescription>{t('gpu.about')}</CardDescription>
      </CardHeader>
      <CardContent className="space-y-3 text-xs">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <p className="min-w-0 break-all" data-testid="gpu-environment-state">
            {ready ? t('gpu.ready') : t('gpu.missing')}
          </p>
          {running ? (
            <Button type="button" variant="ghost" size="sm" onClick={() => void window.aceStudio.call('job.cancel', { job_id: job.id })}>
              {t('data.cancel')}
            </Button>
          ) : (
            <Button
              type="button"
              variant={ready ? 'outline' : 'default'}
              size="sm"
              disabled={busy || state.setup.service_readiness === 'ready'}
              data-testid="btn-gpu-environment"
              onClick={() => void install()}
            >
              {t(ready ? 'gpu.repair' : 'gpu.install')}
            </Button>
          )}
        </div>
        {running && <p role="status" className="break-words tabular-nums text-muted-foreground">{jobText(t, job, 'message') || t('gpu.working')}</p>}
        {!running && state.setup.service_readiness === 'ready' && <p className="text-muted-foreground">{t('gpu.stopFirst')}</p>}
        {!running && failed && <p role="alert" className="break-words text-destructive">{failed}</p>}
      </CardContent>
    </Card>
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
