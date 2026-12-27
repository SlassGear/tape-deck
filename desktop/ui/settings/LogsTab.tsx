import React, { useCallback, useEffect, useRef, useState } from 'react';
import { Activity, Copy, RefreshCw, Terminal } from 'lucide-react';
import {
  Badge,
  Button,
  Card,
  CardContent,
  CardHeader,
  CardTitle,
  cn,
} from '../components/ui';
import type { AppState } from '../types';

export interface LogsTabProps {
  state: AppState;
  active: boolean;
  onNotice?: (message: string) => void;
  t: (key: string, values?: Record<string, string | number>) => string;
}

export function LogsTab({ state, active, onNotice, t }: LogsTabProps) {
  const [logs, setLogs] = useState<string>('');
  const [loadingLogs, setLoadingLogs] = useState(false);
  const reqSeqRef = useRef(0);
  const mountedRef = useRef(true);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
      reqSeqRef.current += 1;
    };
  }, []);

  const refreshLogs = useCallback(async () => {
    const seq = ++reqSeqRef.current;
    setLoadingLogs(true);
    try {
      const res = await window.aceStudio.call<{ text: string }>('setup.logs', { tail: 100 });
      if (mountedRef.current && seq === reqSeqRef.current) {
        setLogs(res?.text || '');
      }
    } catch {
      // Keep previous logs if worker is temporarily unavailable
    } finally {
      if (mountedRef.current && seq === reqSeqRef.current) {
        setLoadingLogs(false);
      }
    }
  }, []);

  useEffect(() => {
    if (!active) return;
    void refreshLogs();
  }, [active, refreshLogs]);

  async function handleCopyLogs() {
    if (!logs) return;
    try {
      await navigator.clipboard.writeText(logs);
      onNotice?.(t('settings.logsCopied'));
    } catch {
      // Clipboard API unavailable in restricted environments
    }
  }

  const gpu = state.setup.hardware?.hardware?.gpus?.[0];
  const rec = state.setup.hardware?.recommended;
  const engineVersion = state.engine_capabilities?.version;
  const versionSummary = engineVersion
    ? `v${state.app_version} · ${engineVersion}`
    : `v${state.app_version}`;
  const serviceHost = state.setup.service_host || '127.0.0.1:23765';
  const modelsPath = state.setup.models.path || state.settings.models_dir || t('settings.missing');

  return (
    <div className="space-y-5">
      {/* 1. Environment Diagnostics Card */}
      <Card>
        <CardHeader className="pb-3">
          <CardTitle className="flex items-center gap-2">
            <Activity className="h-4 w-4 text-muted-foreground" />
            <span>{t('settings.diagnosticsTitle')}</span>
          </CardTitle>
        </CardHeader>
        <CardContent className="space-y-2 text-xs">
          <div className="flex items-center justify-between gap-3 rounded-lg border border-border bg-muted/40 px-3 py-2.5">
            <span className="shrink-0 text-muted-foreground">{t('settings.diagVersion')}</span>
            <span className="truncate font-mono text-[11px] font-medium text-foreground" title={versionSummary}>
              {versionSummary}
            </span>
          </div>

          <div className="flex items-center justify-between gap-3 rounded-lg border border-border bg-muted/40 px-3 py-2.5">
            <span className="shrink-0 text-muted-foreground">{t('settings.diagEndpoint')}</span>
            <div className="flex min-w-0 items-center gap-2">
              <span className="truncate font-mono text-[11px] text-foreground" title={serviceHost}>
                {serviceHost}
              </span>
              <Badge
                variant={state.setup.ready_to_generate ? 'success' : 'secondary'}
                className="shrink-0 font-mono text-[11px]"
              >
                {state.setup.service_readiness}
              </Badge>
            </div>
          </div>

          <div className="flex items-center justify-between gap-3 rounded-lg border border-border bg-muted/40 px-3 py-2.5">
            <span className="shrink-0 text-muted-foreground">{t('settings.diagModelsPath')}</span>
            <span
              className="truncate font-mono text-[11px] text-foreground"
              title={modelsPath}
            >
              {modelsPath}
            </span>
          </div>

          <div className="flex items-center justify-between gap-3 rounded-lg border border-border bg-muted/40 px-3 py-2.5">
            <span className="shrink-0 text-muted-foreground">{t('settings.gpuDetected')}</span>
            <span className="truncate font-medium text-foreground">
              {gpu
                ? `${gpu.name}${gpu.total_bytes ? ` (${(gpu.total_bytes / 1024 ** 3).toFixed(1)} GB)` : ''}`
                : t('settings.gpuNone')}
            </span>
          </div>

          {rec && (
            <div className="flex items-center justify-between gap-3 rounded-lg border border-border bg-muted/40 px-3 py-2.5">
              <span className="shrink-0 text-muted-foreground">{t('settings.recommended')}</span>
              <Badge variant="success" className="font-mono text-[11px]">
                {rec.runtime} · {rec.precision?.toUpperCase()} ·{' '}
                {rec.staged ? 'Staged' : 'Streamed'}
              </Badge>
            </div>
          )}
        </CardContent>
      </Card>

      {/* 2. Service Logs Card */}
      <Card>
        <CardHeader className="flex-row items-center justify-between space-y-0 pb-3">
          <CardTitle className="flex items-center gap-2">
            <Terminal className="h-4 w-4 text-muted-foreground" />
            <span>{t('settings.logsTitle')}</span>
          </CardTitle>
          <div className="flex items-center gap-2">
            <Button
              type="button"
              variant="outline"
              size="xs"
              data-testid="btn-copy-logs"
              disabled={!logs}
              onClick={() => void handleCopyLogs()}
            >
              <Copy className="h-3 w-3" />
              <span>{t('settings.copyLogs')}</span>
            </Button>
            <Button
              type="button"
              variant="outline"
              size="xs"
              data-testid="btn-refresh-logs"
              disabled={loadingLogs}
              onClick={() => void refreshLogs()}
            >
              <RefreshCw className={cn('h-3 w-3', loadingLogs && 'animate-spin')} />
              <span>{t('settings.refreshLogs')}</span>
            </Button>
          </div>
        </CardHeader>
        <CardContent>
          <pre
            data-testid="settings-logs-output"
            className="max-h-96 min-h-40 overflow-auto rounded-lg border border-border bg-muted/60 p-3 font-mono text-[11px] leading-relaxed text-foreground"
          >
            {logs || t('settings.noLogs')}
          </pre>
        </CardContent>
      </Card>
    </div>
  );
}
