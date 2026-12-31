import React from 'react';
import { Loader2, Play, Settings } from 'lucide-react';
import { Button } from '../components/ui';
import type { AppState } from '../types';

export type MissingEnginePart = 'binary' | 'runtime' | 'models';

export type EngineLifecycleState =
  | { kind: 'ready' }
  | { kind: 'deploying' }
  | { kind: 'starting' }
  | { kind: 'failed' }
  | { kind: 'stopped' }
  | { kind: 'partial'; missing: MissingEnginePart[] }
  | { kind: 'not-deployed' };

type Translate = (key: string, vars?: Record<string, string | number>) => string;

/** Single source of truth classifying installation, deployment, and runtime startup state. */
export function classifyEngineStatus(
  state: AppState | null | undefined,
  startingEngine = false,
): EngineLifecycleState {
  if (!state) return { kind: 'not-deployed' };
  const { setup, jobs } = state;
  if (setup.fixture_mode) return { kind: 'ready' };

  const activeJobs = (jobs || []).filter(j => j.status === 'running' || j.status === 'queued');
  if (activeJobs.some(j => j.kind === 'deploy' || j.kind === 'upgrade')) {
    return { kind: 'deploying' };
  }
  const serviceJobRunning = activeJobs.some(j => j.kind === 'service');
  if (startingEngine || setup.service_readiness === 'warming' || serviceJobRunning) {
    return { kind: 'starting' };
  }
  if (setup.ready_to_generate) return { kind: 'ready' };
  if (setup.can_start) {
    return setup.service_readiness === 'failed' ? { kind: 'failed' } : { kind: 'stopped' };
  }

  const missing: MissingEnginePart[] = [];
  if (!setup.binary_ready) missing.push('binary');
  if (!setup.runtime_ready) missing.push('runtime');
  if (!setup.models_ready) missing.push('models');
  if (missing.length > 0 && missing.length < 3) {
    return { kind: 'partial', missing };
  }
  return { kind: 'not-deployed' };
}

export function formatMissingEngineParts(missing: MissingEnginePart[], t: Translate): string {
  const sep = t('engineStatus.listSep');
  return missing.map(part => t(`engineStatus.part.${part}`)).join(sep);
}

/** Concise faithful description for banners, tooltips, and blocked-action notices. */
export function describeEngineStatus(status: EngineLifecycleState, t: Translate): string | null {
  switch (status.kind) {
    case 'ready':
      return null;
    case 'deploying':
      return t('engineStatus.deploying');
    case 'starting':
      return t('engineStatus.starting');
    case 'failed':
      return t('engineStatus.failed');
    case 'stopped':
      return t('engineStatus.stopped');
    case 'partial':
      return t('engineStatus.partial', {
        missing: formatMissingEngineParts(status.missing, t),
      });
    case 'not-deployed':
      return t('engineStatus.notDeployed');
  }
}

/** Returns a blocking reason when generation cannot currently be queued (worker auto-starts when stopped/failed+can_start). */
export function engineBlockedReason(status: EngineLifecycleState, t: Translate): string | null {
  switch (status.kind) {
    case 'ready':
    case 'stopped':
    case 'failed':
      return null;
    case 'deploying':
    case 'starting':
      return describeEngineStatus(status, t);
    case 'partial':
    case 'not-deployed':
      return describeEngineStatus(status, t);
  }
}

export interface EngineStatusBannerProps {
  state: AppState;
  t: Translate;
  startingEngine?: boolean;
  onStartEngine?: () => void | Promise<void>;
  onOpenSettings: () => void;
  innerRef?: React.RefObject<HTMLDivElement | null>;
}

/**
 * Unified top-of-composer engine status notice shared by Quick Create and Musician DAW.
 * Faithfully reflects installed / partially-deployed / stopped / starting / failed states,
 * offering direct Start Engine when already deployed instead of misreporting "not deployed".
 */
export function EngineStatusBanner({
  state,
  t,
  startingEngine = false,
  onStartEngine,
  onOpenSettings,
  innerRef,
}: EngineStatusBannerProps): React.ReactElement | null {
  const status = classifyEngineStatus(state, startingEngine);
  if (status.kind === 'ready') return null;

  const message = describeEngineStatus(status, t);
  if (!message) return null;

  const isError = status.kind === 'failed';

  return (
    <div
      ref={innerRef}
      role={isError ? 'alert' : 'status'}
      data-testid="engine-status-banner"
      data-engine-status={status.kind}
      className={
        isError
          ? 'flex flex-wrap items-center justify-between gap-2 rounded-lg border border-destructive/40 bg-destructive/10 px-3 py-2 text-xs text-destructive'
          : 'flex flex-wrap items-center justify-between gap-2 rounded-lg border border-warning/35 bg-warning/10 px-3 py-2 text-xs text-warning-foreground'
      }
    >
      <span className="min-w-0 flex-1 leading-snug">{message}</span>
      <div className="flex shrink-0 items-center gap-1.5">
        {status.kind === 'starting' && (
          <Button variant="outline" size="xs" disabled data-testid="btn-banner-start-engine">
            <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
            <span>{t('statusBar.startingEngine')}</span>
          </Button>
        )}
        {status.kind === 'stopped' && onStartEngine && (
          <Button
            variant="outline"
            size="xs"
            data-testid="btn-banner-start-engine"
            onClick={() => void onStartEngine()}
          >
            <Play className="h-3 w-3" aria-hidden="true" />
            <span>{t('statusBar.startEngine')}</span>
          </Button>
        )}
        {status.kind === 'failed' && (
          <>
            {onStartEngine && (
              <Button
                variant="outline"
                size="xs"
                data-testid="btn-banner-start-engine"
                onClick={() => void onStartEngine()}
              >
                <Play className="h-3 w-3" aria-hidden="true" />
                <span>{t('engineStatus.retryStartBtn')}</span>
              </Button>
            )}
            <Button
              variant="outline"
              size="xs"
              data-testid="btn-banner-open-settings"
              onClick={onOpenSettings}
            >
              <Settings className="h-3 w-3" aria-hidden="true" />
              <span>{t('engineStatus.checkLogsBtn')}</span>
            </Button>
          </>
        )}
        {status.kind === 'deploying' && (
          <Button
            variant="outline"
            size="xs"
            data-testid="btn-banner-open-settings"
            onClick={onOpenSettings}
          >
            <Loader2 className="h-3 w-3 animate-spin" aria-hidden="true" />
            <span>{t('engineStatus.viewProgressBtn')}</span>
          </Button>
        )}
        {(status.kind === 'partial' || status.kind === 'not-deployed') && (
          <Button
            variant="outline"
            size="xs"
            data-testid="btn-banner-open-settings"
            onClick={onOpenSettings}
          >
            <Settings className="h-3 w-3" aria-hidden="true" />
            <span>
              {status.kind === 'partial' ? t('engineStatus.setupBtn') : t('engineStatus.deployBtn')}
            </span>
          </Button>
        )}
      </div>
    </div>
  );
}
