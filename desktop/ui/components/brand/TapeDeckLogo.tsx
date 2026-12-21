import React from 'react';
import { Pixels, PixelSvg } from './pixel';

// SG-03 Tape Deck pixel identity:
// - 20x18 cut-corner micro-cartridge with smoked glass, top-right oscilloscope
//   green (#4ADE80) LED, dual stepped-gear tape reels, 3 vertical green VU bars,
//   and bottom gold pins.
// - 7-row lowercase pixel wordmark "tape deck." with oscilloscope-green period.
// - 32x32 Plan A slot-insertion loading cartridge + 36x8 dark-steel dock slot.
// - 12x12 pixel Seed Lock padlock echoing SG-03's central latch.

export const MARK_W = 20;
export const MARK_H = 18;
export const FULL_MARK_SIZE = 32;

// 20x18 micro-cartridge shell (45° top-left chamfer, top grip groove,
// top-right LED bay, smoked glass with 45° glint, bottom gold edge pins).
export const MICRO_CART_SHELL = [
  '....OOOOOOOOOOOOOOO.',
  '...OHHHHHHHHHHHHHHSO',
  '..OHSSOOOOOOSOOOOOSO',
  '.OHSSSSSSSSSSOOOOOSO',
  'OHOOOOOOOOOOOOOOOOSO',
  'OSGRGGGGGGGGGGGGGGSO',
  'OSRGGGGGGGGGGGGGGGSO',
  'OSGGGGGGGGGGGGGGGGSO',
  'OSGGGGGGGGGGGGGGGGSO',
  'OSGGGGGGGGGGGGGGGGSO',
  'OSGGGGGGGGGGGGGGGGSO',
  'OSGGGGGGGGGGGGGGGGSO',
  'OSGGGGGGGGGGGGGGGGSO',
  'OSGGGGGGGGGGGGGGGGSO',
  'OSOOOOOOOOOOOOOOOOSO',
  'OSSSSSSSSSSSSSSSSSSO',
  'OOSSOPOPOPOPOPOPSSOO',
  '.OOOOOOOOOOOOOOOOOO.',
];

// 5x5 dual gear reels inside the 20x18 micro-cartridge (crisp integer step frames)
const MICRO_REEL_A = [
  '..N..',
  '.NNN.',
  'NN.NN',
  '.NNN.',
  '..N..',
];

const MICRO_REEL_B = [
  'N...N',
  '.NNN.',
  '.N.N.',
  '.NNN.',
  'N...N',
];

// 32x32 full SG-03 Tape Deck cartridge (45° chamfer, 3 grip grooves, 3 top-right
// oscilloscope green LEDs, smoked glass window, lower-left exposed steel gear,
// lower-right "03" engraving, and bottom gold contact fingers).
export const FULL_CART_SHELL = [
  '................................',
  '........OOOOOOOOOOOOOOOOOOOOO...',
  '.......OHHHHHHHHHHHHHHHHHHHHSO..',
  '......OHSSOOOOOOOSOOOOOOOOOOSO..',
  '.....OHSSSSSSSSSSSOOOOOOOOOOSO..',
  '....OHSSSSOOOOOOOSOOOOOOOOOOSO..',
  '...OHSSSSSSSSSSSSSOOOOOOOOOOSO..',
  '..OHSSSSSSOOOOOOOSSSSSSSSSSSSO..',
  '..OHSSOOOOOOOOOOOOOOOOOOOOSSSO..',
  '..OSSOGGRGRGGGGGGGGGGGGGGGOSSO..',
  '..OSOGGRGRGGGGGGGGGGGGGGGGGOSO..',
  '..OSOGGRGGGGGGGGGGGGGGGGGGGOSO..',
  '..OSOGGGGGGGGGGGGGGGGGGGGGGOSO..',
  '..OSOGGGGGGGGGGGGGGGGGGGGGGOSO..',
  '..OSOGGGGGGGGGGGGGGGGGGGGGGOSO..',
  '..OSOGGGGGGGGGGGGGGGGGGGGGGOSO..',
  '..OSOGGGGGGGGGGGGGGGGGGGGGGOSO..',
  '..OSOGGGGGGGGGGGGGGGGGGGGGGOSO..',
  '..OSOGGGGGGGGGGGGGGGGGGGGGGOSO..',
  '..OSOGTGTGGGGGGHHHHHHHHHHHHOSO..',
  '..OSOGTGTGGGGGGHOOOOOOOOOOOOSO..',
  '..OSOTTTTTTGGGHOSOTTTTOTTTTO.O..',
  '..OSOTHOTTTTGOSSOTOOTOOOOTOSSO..',
  '..OSOTTOOTTTGOSSOTOOTOTTTTOSSO..',
  '..OSOTHOTTTTGOSSOTOOTOOOOTOSSO..',
  '..OSOTTTTTTGGSSSOTOOTOOOOTOSSO..',
  '..OSOGTGTGGGGSSSOTTTTOTTTTOSSO..',
  '..OSSSSSSSSSSSSSSOOOOOOOOOOSSO..',
  '..OSSSSSOPPOPPOPPOPPOPPOSSSSSO..',
  '...OSSSSOPPOPPOPPOPPOPPOSSSSO...',
  '....OOOOOOOOOOOOOOOOOOOOOOOO....',
  '................................',
];

// 7x7 gear reels for the 32x32 full cartridge (4-step rotation via 2 tooth frames)
const FULL_REEL_A = [
  '..NNN..',
  '.NNNNN.',
  'NN...NN',
  'NN.N.NN',
  'NN...NN',
  '.NNNNN.',
  '..NNN..',
];

const FULL_REEL_B = [
  'N..N..N',
  '.NNNNN.',
  '.N...N.',
  'NN.N.NN',
  '.N...N.',
  '.NNNNN.',
  'N..N..N',
];

// 36x8 stationary dark-steel dock slot for Plan A insertion animation.
export const DOCK_SLOT = [
  '.OOOOO........................OOOOO.',
  'OHSSSO........................OSSSHO',
  'OSSSSOOOOOOOOOOOOOOOOOOOOOOOOOOSSSSO',
  'OSSHSSSSSSSSSSSSSSSSSSSSSSSSSSSSSSSO',
  'OSSSSSSSSSSSSSSSSSSSSSSSSSSSSSSSSSSO',
  'OSOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOSO',
  '.OOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOOO.',
  '....................................',
];

// 12x12 pixel Seed Lock padlock (echoes SG-03's central oscilloscope-green latch)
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

// Lowercase pixel font (ascenders in rows 0-1, 5-row x-height in rows 2-6,
// descenders such as 'p' extend cleanly into rows 7-8 inside MARK_H=18).
export const GLYPHS: Record<string, string[]> = {
  ' ': ['..', '..', '..', '..', '..', '..', '..'],
  a: ['....', '....', '.##.', '...#', '.###', '#..#', '.###'],
  c: ['....', '....', '.###', '#...', '#...', '#...', '.###'],
  d: ['...#', '...#', '.###', '#..#', '#..#', '#..#', '.###'],
  e: ['....', '....', '.##.', '#..#', '####', '#...', '.###'],
  k: ['#...', '#...', '#..#', '#.#.', '##..', '#.#.', '#..#'],
  p: ['....', '....', '###.', '#..#', '#..#', '#..#', '###.', '#...', '#...'],
  t: ['.#..', '.#..', '####', '.#..', '.#..', '.#..', '..##'],
};

export function wordmark(word: string): { x: number; glyph: string[] }[] {
  let x = 0;
  return [...word].map(ch => {
    const glyph = GLYPHS[ch];
    const at = { x, glyph };
    x += glyph[0].length + 1;
    return at;
  });
}

const SHELL_COLORS = {
  O: 'var(--cart-outline)',
  S: 'var(--cart-shell)',
  H: 'var(--cart-bevel)',
  G: 'var(--cart-glass)',
  R: 'var(--cart-glint)',
  T: 'var(--cart-steel)',
  P: 'var(--cart-pin)',
};

const GREEN_COLORS = {
  N: 'var(--cart-green)',
  L: 'var(--cart-green)',
};

const DIM_GREEN_COLORS = {
  N: 'var(--cart-green-dim)',
  L: 'var(--cart-green-dim)',
};

const ERROR_LED_COLORS = {
  L: 'var(--destructive)',
};

// Header brand lockup: 20x18 dynamic micro-cartridge + "tape deck." 7-row pixel
// wordmark with oscilloscope-green period + restrained clickable [SG-03] badge.
export function TapeDeckLockup({
  scale = 2,
  onOpenAbout,
  badgeTitle,
}: {
  scale?: number;
  onOpenAbout: () => void;
  badgeTitle?: string;
}) {
  const letters = wordmark('tape deck');
  const last = letters[letters.length - 1];
  const textX = MARK_W + 3;
  const width = textX + last.x + last.glyph[0].length + 1 + 2;
  const textY = 6;

  return (
    <div className="td-brand-lockup inline-flex items-center gap-2 select-none">
      <div className="td-brand-mark inline-flex items-center" title="SG-03 Tape Deck">
        <PixelSvg w={width} h={MARK_H} scale={scale} label="Tape Deck" className="td-logo">
          <Pixels grid={MICRO_CART_SHELL} palette={SHELL_COLORS} />
          {/* Top-right oscilloscope green status LED */}
          <Pixels grid={['LL', 'LL']} palette={DIM_GREEN_COLORS} x={15} y={2} />
          <Pixels
            grid={['LL', 'LL']}
            palette={GREEN_COLORS}
            x={15}
            y={2}
            className="td-led-flash"
          />

          {/* Dual 5x5 gear tape reels (step-rotate on hover via crisp frame swap) */}
          <Pixels grid={MICRO_REEL_A} palette={GREEN_COLORS} x={4} y={5} className="td-reel-a" />
          <Pixels grid={MICRO_REEL_B} palette={GREEN_COLORS} x={4} y={5} className="td-reel-b" />
          <Pixels grid={MICRO_REEL_A} palette={GREEN_COLORS} x={11} y={5} className="td-reel-a" />
          <Pixels grid={MICRO_REEL_B} palette={GREEN_COLORS} x={11} y={5} className="td-reel-b" />

          {/* 3 vertical oscilloscope-green VU bars (base + hover beat bounce) */}
          <g className="td-vu-bar td-vu-1">
            <Pixels grid={['NN', 'NN']} palette={GREEN_COLORS} x={6} y={12} />
          </g>
          <g className="td-vu-bar td-vu-2">
            <Pixels grid={['NN', 'NN', 'NN']} palette={GREEN_COLORS} x={9} y={11} />
          </g>
          <g className="td-vu-bar td-vu-3">
            <Pixels grid={['NN']} palette={GREEN_COLORS} x={12} y={13} />
          </g>

          {/* 7-row lowercase pixel wordmark "tape deck." */}
          {letters.map((l, i) => (
            <Pixels
              key={i}
              grid={l.glyph}
              palette={{ '#': 'currentColor' }}
              x={textX + l.x}
              y={textY}
            />
          ))}
          <Pixels
            grid={['NN', 'NN']}
            palette={GREEN_COLORS}
            x={width - 2}
            y={textY + 5}
          />
        </PixelSvg>
      </div>

      <button
        type="button"
        data-testid="btn-about-sg03"
        onClick={onOpenAbout}
        title={badgeTitle || 'SG-03 Tape Deck'}
        className="rounded border border-border/80 bg-muted/40 px-1.5 py-0.5 font-mono text-[10px] font-medium tracking-wider text-muted-foreground transition-colors hover:border-[#4ADE80]/50 hover:text-foreground cursor-pointer"
      >
        [SG-03]
      </button>
    </div>
  );
}

// Full 32x32 SG-03 cartridge body used by Plan A loading & generation indicators.
function FullSg03Cartridge({
  x = 0,
  y = 0,
  animated = true,
  error = false,
}: {
  x?: number;
  y?: number;
  animated?: boolean;
  error?: boolean;
}) {
  const ledPalette = error ? ERROR_LED_COLORS : GREEN_COLORS;
  const ledPositions = [19, 22, 25];

  return (
    <g transform={x || y ? `translate(${x} ${y})` : undefined}>
      <Pixels grid={FULL_CART_SHELL} palette={SHELL_COLORS} />

      {/* Dim LED sockets underneath so stepped sequence & error blink remain crisp */}
      {ledPositions.map((lx, i) => (
        <Pixels
          key={`dim-${i}`}
          grid={['LL', 'LL']}
          palette={DIM_GREEN_COLORS}
          x={lx}
          y={4}
        />
      ))}
      {ledPositions.map((lx, i) => (
        <Pixels
          key={`led-${i}`}
          grid={['LL', 'LL']}
          palette={ledPalette}
          x={lx}
          y={4}
          className={animated ? `td-led td-led-${i + 1}` : undefined}
        />
      ))}

      {/* Dual 7x7 oscilloscope-green gear reels */}
      <g className="td-full-reels">
        <Pixels
          grid={FULL_REEL_A}
          palette={error ? DIM_GREEN_COLORS : GREEN_COLORS}
          x={7}
          y={10}
          className={animated && !error ? 'td-spin-a' : undefined}
        />
        {!error && (
          <Pixels
            grid={FULL_REEL_B}
            palette={GREEN_COLORS}
            x={7}
            y={10}
            className={animated ? 'td-spin-b' : 'opacity-0'}
          />
        )}
        <Pixels
          grid={FULL_REEL_A}
          palette={error ? DIM_GREEN_COLORS : GREEN_COLORS}
          x={18}
          y={10}
          className={animated && !error ? 'td-spin-a' : undefined}
        />
        {!error && (
          <Pixels
            grid={FULL_REEL_B}
            palette={GREEN_COLORS}
            x={18}
            y={10}
            className={animated ? 'td-spin-b' : 'opacity-0'}
          />
        )}
      </g>

      {/* 3 vertical oscilloscope-green VU bars (4px max height, stepped beat bounce) */}
      <g className="td-full-vu">
        {/* Bar 1 (left) */}
        <Pixels
          grid={['NN', 'NN', 'NN']}
          palette={error ? DIM_GREEN_COLORS : GREEN_COLORS}
          x={11}
          y={16}
          className={animated && !error ? 'td-full-vu-1' : undefined}
        />
        {/* Bar 2 (center) */}
        <Pixels
          grid={['NN', 'NN', 'NN', 'NN']}
          palette={error ? DIM_GREEN_COLORS : GREEN_COLORS}
          x={15}
          y={15}
          className={animated && !error ? 'td-full-vu-2' : undefined}
        />
        {/* Bar 3 (right) */}
        <Pixels
          grid={['NN', 'NN']}
          palette={error ? DIM_GREEN_COLORS : GREEN_COLORS}
          x={19}
          y={17}
          className={animated && !error ? 'td-full-vu-3' : undefined}
        />
      </g>
    </g>
  );
}

// Plan A Slot-Insertion Loading & Music Generation Animation (36x40 integer grid):
// - mode="boot": cyclic slot insertion -> 3 green LEDs -> dual reels spin + 3 VU bars beat.
// - mode="generating": seats cleanly into slot, then continuously spins reels & bounces VU bars.
// - mode="error": cartridge half-ejected (-3px), 3 red LEDs slow blink, reels frozen.
export function TapeDeckLoading({
  scale = 2,
  mode = 'boot',
  label,
}: {
  scale?: number;
  mode?: 'boot' | 'generating' | 'error';
  label?: string;
}) {
  const isError = mode === 'error';
  const modeClass =
    mode === 'error'
      ? 'is-error'
      : mode === 'generating'
        ? 'is-generating'
        : 'is-boot';

  return (
    <PixelSvg
      w={36}
      h={40}
      scale={scale}
      label={label}
      className={`td-cart-loading ${modeClass}`}
    >
      <g className="td-cart-body">
        <FullSg03Cartridge x={2} y={4} animated error={isError} />
      </g>
      <Pixels grid={DOCK_SLOT} palette={SHELL_COLORS} x={0} y={32} />
      <Pixels
        grid={['NNNNNNNNNNNNNNNN']}
        palette={GREEN_COLORS}
        x={10}
        y={34}
        className="td-dock-spark"
      />
    </PixelSvg>
  );
}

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

// Tiny 12x12 SlassGear mini-cartridge icon for the 4-unit footer bar in About modal.
const MINI_UNIT_SHELL = [
  '..OOOOOOOOO.',
  '.OHHHHHHHHSO',
  'OHSSOOSSLLSO',
  'OSGGGGGGGGSO',
  'OSGGCCCCGGSO',
  'OSGGCCCCGGSO',
  'OSGGGGGGGGSO',
  'OSOOOOOOOOOO',
  'OSSSSSSSSSSO',
  '.OOPOPOPOO..',
  '..OOOOOOO...',
  '............',
];

export function MiniSlassGearCart({
  signalColor,
  scale = 1.5,
}: {
  signalColor: string;
  scale?: number;
}) {
  return (
    <PixelSvg w={12} h={12} scale={scale}>
      <Pixels
        grid={MINI_UNIT_SHELL}
        palette={{
          ...SHELL_COLORS,
          L: signalColor,
          C: signalColor,
        }}
      />
    </PixelSvg>
  );
}
