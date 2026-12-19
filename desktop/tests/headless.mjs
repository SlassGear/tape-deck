import { spawnSync } from 'node:child_process';
import { fileURLToPath } from 'node:url';
import path from 'node:path';

const desktopDir = path.resolve(path.dirname(fileURLToPath(import.meta.url)), '..');
const env = { ...process.env };
delete env.WAYLAND_DISPLAY;
delete env.ELECTRON_RUN_AS_NODE;

const pwBin = path.join(
  desktopDir,
  'node_modules',
  '.bin',
  process.platform === 'win32' ? 'playwright.cmd' : 'playwright'
);
const args = ['test', ...process.argv.slice(2)];

const res =
  process.platform === 'linux'
    ? spawnSync('xvfb-run', ['-a', '-s', '-screen 0 1440x920x24', pwBin, ...args], {
        cwd: desktopDir,
        env,
        stdio: 'inherit',
      })
    : spawnSync(pwBin, args, {
        cwd: desktopDir,
        env,
        stdio: 'inherit',
        shell: process.platform === 'win32',
      });

process.exit(res.status ?? 1);
