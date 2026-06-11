import { spawn, spawnSync } from 'node:child_process';
import { mkdirSync, writeFileSync, readFileSync, rmSync } from 'node:fs';
import net from 'node:net';
import path from 'node:path';
import { generateClickWav } from './clickgen.js';

const DIR = '/tmp/guitar-metronome';
const SOCK = path.join(DIR, 'mpv.sock');
const STATE_FILE = path.join(DIR, 'state.json');

interface MetronomeState {
  bpm: number;
  timeSignature: string;
}

/** Send one command to mpv's JSON IPC socket and await its reply. */
function ipc(command: unknown[], timeoutMs = 1500): Promise<any> {
  return new Promise((resolve, reject) => {
    const sock = net.connect(SOCK);
    const timer = setTimeout(() => {
      sock.destroy();
      reject(new Error('mpv IPC timeout'));
    }, timeoutMs);
    let buf = '';
    sock.on('connect', () => sock.write(JSON.stringify({ command }) + '\n'));
    sock.on('data', (d) => {
      buf += d.toString();
      for (const line of buf.split('\n')) {
        if (!line.trim()) continue;
        try {
          const msg = JSON.parse(line);
          if ('error' in msg) {
            clearTimeout(timer);
            sock.end();
            resolve(msg);
            return;
          }
        } catch {
          // partial line; keep buffering
        }
      }
    });
    sock.on('error', (e) => {
      clearTimeout(timer);
      reject(e);
    });
  });
}

async function isRunning(): Promise<boolean> {
  try {
    await ipc(['get_property', 'mpv-version']);
    return true;
  } catch {
    return false;
  }
}

function parseSignature(timeSignature: string): number {
  const m = /^(\d{1,2})\s*\/\s*(\d{1,2})$/.exec(timeSignature.trim());
  if (!m || Number(m[1]) < 1) {
    throw new Error(`Cannot parse time signature "${timeSignature}" — use forms like "4/4", "3/4", "3/2", "7/8"`);
  }
  return Number(m[1]);
}

export async function metronomeStart(bpm: number, timeSignature = '4/4'): Promise<string> {
  if (!Number.isFinite(bpm) || bpm < 20 || bpm > 400) {
    throw new Error(`bpm must be between 20 and 400 (got ${bpm})`);
  }
  const beats = parseSignature(timeSignature);
  mkdirSync(DIR, { recursive: true });
  const wavPath = path.join(DIR, `click-${bpm}-${beats}.wav`);
  writeFileSync(wavPath, generateClickWav(bpm, beats));

  if (await isRunning()) {
    await ipc(['loadfile', wavPath, 'replace']);
  } else {
    const probe = spawnSync('mpv', ['--version'], { stdio: 'ignore' });
    if (probe.error) {
      throw new Error('mpv is not installed — run: sudo apt install mpv');
    }
    rmSync(SOCK, { force: true });
    const child = spawn(
      'mpv',
      ['--no-terminal', '--no-video', '--loop-file=inf', `--input-ipc-server=${SOCK}`, wavPath],
      { detached: true, stdio: 'ignore' },
    );
    child.unref();
    const deadline = Date.now() + 3000;
    while (!(await isRunning())) {
      if (Date.now() > deadline) throw new Error('mpv started but its IPC socket never came up');
      await new Promise((r) => setTimeout(r, 100));
    }
  }

  writeFileSync(STATE_FILE, JSON.stringify({ bpm, timeSignature } satisfies MetronomeState));
  return `Metronome running: ${bpm} bpm, ${timeSignature} (${beats} clicks per bar, accent on beat 1).`;
}

export async function metronomeStop(): Promise<string> {
  rmSync(STATE_FILE, { force: true });
  try {
    await ipc(['quit']);
    return 'Metronome stopped.';
  } catch {
    return 'Metronome was not running.';
  }
}

export async function metronomeStatus(): Promise<{ running: boolean; bpm?: number; timeSignature?: string }> {
  if (!(await isRunning())) return { running: false };
  try {
    const state = JSON.parse(readFileSync(STATE_FILE, 'utf8')) as MetronomeState;
    return { running: true, ...state };
  } catch {
    return { running: true };
  }
}
