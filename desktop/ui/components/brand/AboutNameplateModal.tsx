import React, { useEffect } from 'react';
import { ExternalLink, X } from 'lucide-react';
import sg03UnitSprite from '../../assets/sg-03-unit-64.png';
import type { Locale } from '../../types';
import { MiniSlassGearCart } from './TapeDeckLogo';

interface AboutNameplateModalProps {
  open: boolean;
  appVersion: string;
  locale: Locale;
  t: (key: string, values?: Record<string, string | number>) => string;
  onClose: () => void;
  onOpenExternal: (url: string) => void;
}

const SLASSGEAR_UNITS = [
  {
    code: 'SG-00',
    name: 'Magi Dock',
    roleZh: '代理指挥台',
    roleEn: 'Agent Dock',
    color: '#F59E0B',
    url: 'https://slassgear.com',
    current: false,
  },
  {
    code: 'SG-01',
    name: 'Rift Frame',
    roleZh: '像素角色工坊',
    roleEn: 'Pixel Rig',
    color: '#F43F5E',
    url: 'https://slassgear.com',
    current: false,
  },
  {
    code: 'SG-02',
    name: 'Null Matte',
    roleZh: '序列帧抠图工坊',
    roleEn: 'Sprite Matte',
    color: '#22D3EE',
    url: 'https://slassgear.com',
    current: false,
  },
  {
    code: 'SG-03',
    name: 'Tape Deck',
    roleZh: '本地作曲工坊',
    roleEn: 'Music Workshop',
    color: '#4ADE80',
    url: 'https://slassgear.com',
    current: true,
  },
] as const;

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
        className="w-full max-w-[540px] overflow-hidden rounded-xl border border-border bg-card text-card-foreground shadow-2xl"
        onClick={e => e.stopPropagation()}
      >
        {/* Top Engineering Blueprint Header */}
        <div className="flex items-center justify-between border-b border-border bg-muted/50 px-4 py-2.5">
          <div className="flex items-center gap-2 font-mono text-[11px] tracking-wider text-muted-foreground">
            <span className="inline-block h-2 w-2 rounded-xs bg-[#4ADE80]" />
            <span>SLASSGEAR // UNIT NAMEPLATE</span>
          </div>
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

        {/* Main Body: 2x Nearest-Neighbor 128x128 Unit Sprite + Dossier */}
        <div className="flex flex-col gap-4 p-5 sm:flex-row sm:items-center">
          <div className="relative flex h-[144px] w-[144px] shrink-0 items-center justify-center rounded-lg border border-[#323946] bg-[#14171D]">
            <span className="absolute top-1.5 left-2 font-mono text-[10px] font-semibold tracking-wider text-[#4ADE80]">
              [SG-03]
            </span>
            <img
              src={sg03UnitSprite}
              alt="SG-03 Tape Deck Unit"
              width={128}
              height={128}
              data-testid="about-unit-sprite"
              className="td-pixel-sprite block h-[128px] w-[128px]"
            />
          </div>

          <div className="min-w-0 flex-1 space-y-2">
            <div className="flex flex-wrap items-baseline gap-2">
              <h2 className="text-base font-bold tracking-tight text-foreground">
                SG-03 Tape Deck
              </h2>
              <span className="font-mono text-xs text-muted-foreground">v{appVersion}</span>
            </div>

            <div className="flex flex-wrap items-center gap-1.5">
              <span className="rounded border border-border bg-muted px-2 py-0.5 text-[11px] font-medium text-foreground">
                {t('about.role')}
              </span>
              <span className="rounded border border-[#4ADE80]/35 bg-[#4ADE80]/10 px-2 py-0.5 font-mono text-[10.5px] font-medium text-[#15803d] dark:text-[#4ADE80]">
                Powered by ACE-Music-V1-Flash
              </span>
            </div>

            <p className="text-xs leading-relaxed text-muted-foreground">
              {t('about.archiveLine1')}
            </p>
            <p className="text-xs leading-relaxed text-muted-foreground">
              {t('about.archiveLine2')}
            </p>

            <div className="pt-1 font-mono text-[10.5px] tracking-wide text-muted-foreground">
              MIT License · Offline-First · formerly ACE Music Studio
            </div>
          </div>
        </div>

        {/* SlassGear 4-Unit Series Dock */}
        <div className="border-t border-border bg-muted/35 px-4 py-3">
          <div className="grid grid-cols-2 gap-2 sm:grid-cols-4">
            {SLASSGEAR_UNITS.map(unit => (
              <button
                key={unit.code}
                type="button"
                data-testid={`about-unit-${unit.code.toLowerCase()}`}
                disabled={unit.current}
                onClick={() => {
                  if (!unit.current) onOpenExternal(unit.url);
                }}
                className={`flex items-center gap-2 rounded-lg border px-2 py-1.5 text-left transition-colors ${
                  unit.current
                    ? 'border-[#4ADE80]/60 bg-[#4ADE80]/10 text-foreground cursor-default'
                    : 'border-border bg-card/80 text-muted-foreground hover:border-foreground/30 hover:text-foreground cursor-pointer'
                }`}
              >
                <MiniSlassGearCart signalColor={unit.color} scale={1.5} />
                <div className="min-w-0 flex-1">
                  <div className="flex items-center gap-1 font-mono text-[10px] font-semibold">
                    <span style={{ color: unit.color }}>{unit.code}</span>
                    {!unit.current && <ExternalLink className="h-2.5 w-2.5 opacity-60" />}
                  </div>
                  <div className="truncate text-[10.5px] font-medium text-foreground">
                    {unit.name}
                  </div>
                  <div className="truncate text-[9.5px] text-muted-foreground">
                    {locale === 'zh-CN' ? unit.roleZh : unit.roleEn}
                  </div>
                </div>
              </button>
            ))}
          </div>

          <div className="mt-2.5 flex flex-wrap items-center justify-between gap-2 border-t border-border/60 pt-2 font-mono text-[10.5px] text-muted-foreground">
            <span>SlassGear · winkidney</span>
            <button
              type="button"
              onClick={() => onOpenExternal('https://slassgear.com')}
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
