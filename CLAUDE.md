# Guitar Practice App

Voice/typed control of YouTube practice videos + a standalone metronome, orchestrated by Claude Code via the `guitar` MCP server. Overview and setup: `README.md`; original spec: `prompts/practice-app-plan.md`.

## Architecture

```
Claude Code ──stdio──▶ server/ (MCP, Node/TS)
                         ├── node:sqlite → data/practice.db        (videos + timestamps)
                         ├── ws://127.0.0.1:8765 ◀── extension/    (MV3, controls the <video> element)
                         └── detached mpv + JSON IPC               (metronome, /tmp/guitar-metronome/)
```

## Build & run

- `npm install && npm run build` at the repo root (workspaces: `server`, `extension`).
- The `guitar` MCP server is registered in `.mcp.json` and runs `server/dist/index.js` — **rebuild the server, then restart Claude Code** (or `/mcp` reconnect) to pick up changes.
- Extension: load unpacked from `extension/dist` (chrome://extensions → Developer mode → Load unpacked). **Manually click reload on the extension after every rebuild.**
- Metronome requires mpv: `sudo apt install mpv`.
- Test the bridge without Chrome: `node scripts/fake-extension.mjs` (mock extension that acks all commands), or run the full smoke test `node scripts/mcp-poke.mjs` (spawns server + fake extension, exercises every tool over real MCP stdio).

## Conventions & gotchas

- **Never write to stdout in server code** — stdout is the MCP stdio transport; log with `console.error`.
- The content script only reads/writes `<video>` element properties — never automate YouTube UI clicks, scraping, or rapid navigation (bot-safety).
- Loops run in the content script and `loop_section` returns immediately with an ETA — do not poll or sleep waiting for loops to finish.
- All time inputs accept "90", "1:30", "1m30s", "1:02:03"; speeds accept "0.75x"; volume accepts 0–100 or "+10"/"-10".
- A timestamp with `end_seconds` is a loopable section; otherwise `loop_section` pairs "...start"/"...end" labels.
- Voice daemon (`voice/`, Python 3.12 via uv): wake word (openWakeWord "hey_jarvis" — NEVER Picovoice/Porcupine, free keys die 2026-06-30) → Silero VAD → faster-whisper → persistent `claude -p` stream-json session. See `voice/README.md`.
- **One guitar-MCP session at a time**: the voice daemon and an interactive Claude Code session both spawn the guitar MCP server (port 8765). The daemon probes and refuses at startup; close the interactive session first.
