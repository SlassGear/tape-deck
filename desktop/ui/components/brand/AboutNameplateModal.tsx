import React, { useEffect } from 'react';
import { ExternalLink, X } from 'lucide-react';
import type { Locale } from '../../types';
import { UNIT, UNITS, UnitLogo, UnitPlate } from '../../slassgear-vi';

interface AboutNameplateModalProps {
  open: boolean;
  appVersion: string;
  locale: Locale;
  t: (key: string, values?: Record<string, string | number>) => string;
  onClose: () => void;
  onOpenExternal: (url: string) => void;
}

const SITE = 'https://slassgear.com';

export function AboutNameplateModal({
  open,
  appVersion,
  locale,
  t,
  onClose,
  onOpenExternal,
}: AboutNameplateModalProps) {
  useEffect(() => {
    if (!open) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onClose();
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [open, onClose]);

  if (!open) return null;

  return (
    <div
      data-testid="about-nameplate-modal"
      role="dialog"
      aria-modal="true"
      aria-label="SG-03 Tape Deck"
      className="fixed inset-0 z-50 flex items-center justify-center bg-black/65 p-4 backdrop-blur-xs"
      onClick={onClose}
    >
      <div
        className="max-h-full w-full max-w-[600px] overflow-x-hidden overflow-y-auto rounded-xl border border-border bg-card text-card-foreground shadow-2xl"
        onClick={e => e.stopPropagation()}
      >
        <div className="flex items-center justify-between border-b border-border bg-muted/50 px-4 py-2.5">
          <h2 className="text-sm font-bold tracking-tight text-foreground">
            SG-03 Tape Deck{' '}
            <span className="ml-1 font-mono text-xs font-normal text-muted-foreground">v{appVersion}</span>
          </h2>
          <button
            type="button"
            data-testid="btn-close-about"
            onClick={onClose}
            aria-label={t('about.close')}
            className="rounded-md p-1 text-muted-foreground transition-colors hover:bg-accent hover:text-foreground cursor-pointer"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        <div className="flex flex-col gap-4 p-4">
          <UnitPlate lang={locale === 'zh-CN' ? 'zh' : 'en'} />

          <div className="min-w-0 space-y-2">
            <div className="flex flex-wrap items-center gap-1.5">
              <span className="rounded border border-border bg-muted px-2 py-0.5 text-[11px] font-medium text-foreground">
                {t('about.role')}
              </span>
              <button
                type="button"
                onClick={() => onOpenExternal('https://acemusic.ai')}
                className="rounded border border-[#4ADE80]/35 bg-[#4ADE80]/10 px-2 py-0.5 font-mono text-[10.5px] font-medium text-[#15803d] hover:underline dark:text-[#4ADE80]"
              >
                Powered by ACE-Music-V1-Flash · ACE Music
              </button>
            </div>

            <p className="text-xs leading-relaxed text-muted-foreground">
              {t('about.archiveLine1')}
            </p>
            <p className="text-xs leading-relaxed text-muted-foreground">
              {t('about.archiveLine2')}
            </p>

            <div className="pt-1 font-mono text-[10.5px] tracking-wide text-muted-foreground">
              FSL-1.1-MIT · Offline-First
            </div>
            <p className="text-[11px] leading-relaxed text-muted-foreground">{t('about.licenseNote')}</p>
          </div>
        </div>

        {/* The other units */}
        <div className="border-t border-border bg-muted/35 px-4 py-3">
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {UNITS.map(unit => (
              <button
                key={unit.id}
                type="button"
                data-testid={`about-unit-sg-${unit.id}`}
                disabled={unit.id === UNIT}
                onClick={() => onOpenExternal(SITE)}
                className={`sg-host flex items-center gap-2 rounded-lg border px-2 py-1.5 text-left transition-colors ${
                  unit.id === UNIT
                    ? 'border-[#4ADE80]/60 bg-[#4ADE80]/10 text-foreground cursor-default'
                    : 'border-border bg-card/80 text-muted-foreground hover:border-foreground/30 hover:text-foreground cursor-pointer'
                }`}
              >
                <UnitLogo id={unit.id} size={24} still />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-1 font-mono text-[10px] font-semibold">
                    <span style={{ color: unit.c }}>SG-{unit.id}</span>
                    {unit.id !== UNIT && <ExternalLink className="h-2.5 w-2.5 opacity-60" />}
                  </div>
                  <div className="truncate text-[10.5px] font-medium text-foreground">
                    {unit.name}
                  </div>
                  <div className="truncate text-[9.5px] text-muted-foreground">
                    {locale === 'zh-CN' ? unit.zh : unit.en.role}
                  </div>
                </div>
              </button>
            ))}
          </div>

          <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 border-t border-border/60 pt-2 font-mono text-[10.5px] text-muted-foreground">
            <span>SlassGear · winkidney</span>
            <button
              type="button"
              onClick={() => onOpenExternal(SITE)}
              className="inline-flex items-center gap-1 text-muted-foreground transition-colors hover:text-foreground cursor-pointer"
            >
              <span>slassgear.com</span>
              <ExternalLink className="h-3 w-3" />
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
