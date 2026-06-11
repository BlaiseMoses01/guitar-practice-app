import { z } from 'zod';
import type { McpServer } from '@modelcontextprotocol/sdk/server/mcp.js';
import { metronomeStart, metronomeStop } from '../metronome/controller.js';
import { ok, handler } from './util.js';

export function registerMetronomeTools(server: McpServer): void {
  server.registerTool(
    'metronome_start',
    {
      description:
        'Start (or retune) the standalone metronome — a detached audio process independent of the browser. ' +
        'Idempotent: calling while running changes tempo/signature live without a restart. ' +
        'BPM = clicks per minute; the time signature numerator = clicks per bar, with beat 1 accented ' +
        '(so "3/2 at 50" means 50 half-note clicks/min, 3 per bar).',
      inputSchema: {
        bpm: z.number().min(20).max(400).describe('Clicks per minute'),
        time_signature: z.string().default('4/4').describe('e.g. "4/4", "3/4", "3/2", "7/8"'),
      },
    },
    handler(async ({ bpm, time_signature }) => ok(await metronomeStart(bpm, time_signature))),
  );

  server.registerTool(
    'metronome_stop',
    { description: 'Stop the metronome.', inputSchema: {} },
    handler(async () => ok(await metronomeStop())),
  );
}
