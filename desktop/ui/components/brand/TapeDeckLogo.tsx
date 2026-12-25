import React from 'react';
import { UnitLoading, UnitLockup } from '../../slassgear-vi';
import { Pixels, PixelSvg } from './pixel';

// Top bar: animated cartridge, pixel wordmark and the badge that opens the nameplate.
export function TapeDeckLockup({
  onOpenAbout,
  badgeTitle,
}: {
  onOpenAbout: () => void;
  badgeTitle?: string;
}) {
  return (
    <div className="sg-host inline-flex items-center gap-2 select-none">
      <UnitLockup />
      <button
        type="button"
        data-testid="btn-about-sg03"
        onClick={onOpenAbout}
        title={badgeTitle || 'SG-03 Tape Deck'}
        className="rounded border border-border/80 bg-muted/40 px-1.5 py-0.5 font-mono text-[11px] font-medium tracking-wider text-muted-foreground transition-colors hover:border-[#4ADE80]/50 hover:text-foreground cursor-pointer"
      >
        [SG-03]
      </button>
    </div>
  );
}

// The cartridge goes into its slot and the reels run until the work is done;
// on error it sits half ejected with red LEDs.
export function TapeDeckLoading({
  size = 120,
  error = false,
  label,
}: {
  size?: number;
  error?: boolean;
  label?: string;
}) {
  return <UnitLoading size={size} error={error} label={label} />;
}

const LOCK_SHACKLE_CLOSED = [
  '............',
  '...######...',
  '..##....##..',
  '..#......#..',
  '..#......#..',
  '............',
  '............',
  '............',
  '............',
  '............',
  '............',
  '............',
];

const LOCK_SHACKLE_OPEN = [
  '......####..',
  '.....##..##.',
  '.....#....#.',
  '..........#.',
  '..........#.',
  '............',
  '............',
  '............',
  '............',
  '............',
  '............',
  '............',
];

const LOCK_BODY = [
  '............',
  '............',
  '............',
  '............',
  '............',
  '.OOOOOOOOOO.',
  '.OBBBBBBBBO.',
  '.OBBBOOBBBO.',
  '.OBBBOOBBBO.',
  '.OBBBOBBBBO.',
  '.OBBBBBBBBO.',
  '.OOOOOOOOOO.',
];

// Crisp 12x12 pixel Seed Lock padlock (oscilloscope green #4ADE80 when locked).
export function PixelSeedLock({
  locked = true,
  size = 12,
  className,
}: {
  locked?: boolean;
  size?: number;
  className?: string;
}) {
  const scale = size / 12;
  return (
    <PixelSvg w={12} h={12} scale={scale} className={className}>
      <Pixels
        grid={locked ? LOCK_SHACKLE_CLOSED : LOCK_SHACKLE_OPEN}
        palette={{ '#': locked ? 'var(--cart-green)' : 'currentColor' }}
      />
      <Pixels
        grid={LOCK_BODY}
        palette={{
          O: locked ? 'var(--cart-outline)' : 'currentColor',
          B: locked ? 'var(--cart-green)' : 'transparent',
        }}
      />
    </PixelSvg>
  );
}
