# Voice daemon

Always-on hands-free control: **"hey jarvis" → record → local Whisper STT → persistent headless Claude Code → guitar MCP tools.**

## Run

```bash
cd voice
uv sync                       # one-time: creates the Python 3.12 venv
uv run daemon.py --list-devices   # confirm the C270 mic is matched
uv run daemon.py --test-wake      # wake word only (say "hey jarvis")
uv run daemon.py --test-stt       # speak after the beep, see transcripts
uv run daemon.py --once "pause the video"   # typed command, no audio
uv run daemon.py                  # the real thing
```

**One guitar-MCP session at a time:** the daemon and an interactive Claude Code session both spawn the guitar MCP server, which binds port 8765. The daemon checks at startup and tells you to close the interactive session.

First run downloads models: Silero VAD (~2 MB, pinned v5.1.2), openWakeWord pretrained models, and the Whisper `base.en` weights (~75 MB, to `~/.cache/huggingface`).

## Do NOT use Picovoice/Porcupine

Picovoice free-tier AccessKeys **stop working June 30, 2026** (no non-commercial tier planned). Old tutorials recommend it — don't. openWakeWord is free, local, keyless, no expiry.

## Tuning (config.toml)

| Symptom | Fix |
|---|---|
| False wakes while music plays | raise `wake.threshold` (→0.6–0.7), `wake.patience` (→3), set `wake.vad_gate = 0.3` |
| Missed wakes | lower `wake.threshold`; point the mic at you, away from speakers |
| Cuts you off mid-sentence | raise `capture.silence_ms` |
| Mishears guitar terms | extend `stt.initial_prompt`; upgrade `stt.model` to `"small.en"` |
| Slow responses | set `claude.model = "haiku"` |

System-level option for loud rooms: PipeWire's `module-echo-cancel` (cancel the speaker sink out of the mic source) — not built in, see PipeWire docs.

## Custom "hey claude" wake word (later)

Train via the openWakeWord Colab notebook (free, <1 hour, synthetic speech): https://github.com/dscripka/openWakeWord#training-new-models — train the two-word phrase **"hey claude"** (a bare "claude" false-triggers badly). Drop the `.onnx` into `voice/models/` and set `wake.model = "models/hey_claude.onnx"`. Check https://github.com/fwartner/home-assistant-wakewords-collection first — someone may have trained one already.

## systemd --user unit (optional, once stable)

`~/.config/systemd/user/guitar-voice.service`:

```ini
[Unit]
Description=Guitar practice voice daemon
After=pipewire.service default.target

[Service]
WorkingDirectory=/home/blaise-moses/guitar-practice-app/voice
ExecStart=/snap/bin/uv run daemon.py
Restart=on-failure

[Install]
WantedBy=default.target
```

## Notes

- TTS replies: `uv sync --extra tts`, set `feedback.mode = "tts"` (piper packaging on py3.12 unverified — beep mode is the default).
- Headless `claude -p` on subscription plans draws from a separate Agent SDK credit starting 2026-06-15 — keep an eye on usage.
- `claude-stderr.log` in this directory captures the headless session's stderr for debugging.
