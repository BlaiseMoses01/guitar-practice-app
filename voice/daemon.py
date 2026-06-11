#!/usr/bin/env python3
"""Always-on voice control: wake word -> STT -> headless Claude Code -> guitar MCP tools.

Run modes:
  uv run daemon.py                  # the real thing
  uv run daemon.py --list-devices   # show input devices + configured match
  uv run daemon.py --test-wake      # print wake detections, no STT/Claude
  uv run daemon.py --test-stt       # beep, capture an utterance, print transcript, repeat
  uv run daemon.py --once "pause"   # one typed command through the Claude session, no audio
"""

import argparse
import collections
import socket
import sys
import time
import tomllib
import urllib.request
from pathlib import Path

import numpy as np

VOICE_DIR = Path(__file__).resolve().parent
PROJECT_ROOT = VOICE_DIR.parent
MODELS_DIR = VOICE_DIR / "models"
SOUNDS_DIR = VOICE_DIR / "sounds"

SILERO_URL = "https://raw.githubusercontent.com/snakers4/silero-vad/v5.1.2/src/silero_vad/data/silero_vad.onnx"
SILERO_PATH = MODELS_DIR / "silero_vad.onnx"

log = lambda *a: print(*a, file=sys.stderr, flush=True)  # noqa: E731


def load_config() -> dict:
    with open(VOICE_DIR / "config.toml", "rb") as f:
        return tomllib.load(f)


def probe_bridge_port() -> None:
    """The guitar MCP server (port 8765) can only run in ONE session at a time."""
    try:
        socket.create_connection(("127.0.0.1", 8765), timeout=0.5).close()
    except OSError:
        return  # free — good
    sys.exit(
        "Port 8765 is already in use. Close your interactive Claude Code session "
        "(it runs the guitar MCP server) before starting the voice daemon."
    )


def ensure_models(cfg: dict) -> None:
    MODELS_DIR.mkdir(parents=True, exist_ok=True)
    if not SILERO_PATH.exists():
        log(f"downloading Silero VAD model -> {SILERO_PATH}")
        urllib.request.urlretrieve(SILERO_URL, SILERO_PATH)
    # openWakeWord pretrained + feature models live inside the package's resources dir (venv, gitignored)
    import openwakeword

    resources = Path(openwakeword.__file__).parent / "resources" / "models"
    if not (resources / "melspectrogram.onnx").exists():
        log("downloading openWakeWord models (one-time)")
        from openwakeword.utils import download_models

        download_models()
    wake_model = cfg["wake"]["model"]
    if wake_model.endswith(".onnx") and not (VOICE_DIR / wake_model).exists():
        sys.exit(f"Custom wake model {wake_model} not found under voice/ — train it or set wake.model = \"hey_jarvis\".")


def make_wake_model(cfg: dict):
    from openwakeword.model import Model

    name = cfg["wake"]["model"]
    spec = str(VOICE_DIR / name) if name.endswith(".onnx") else name
    kwargs = {"wakeword_models": [spec], "inference_framework": "onnx"}
    if cfg["wake"]["vad_gate"] > 0:
        kwargs["vad_threshold"] = cfg["wake"]["vad_gate"]
    return Model(**kwargs)


def capture_utterance(mic, vad, cfg: dict, preroll: list[np.ndarray]) -> np.ndarray | None:
    """Record until end-of-speech (trailing silence) or the cap; None if no speech at all."""
    cap = cfg["capture"]
    vad.reset()
    blocks: list[np.ndarray] = list(preroll)
    leftovers = np.empty(0, dtype=np.int16)
    speech_seen = False
    last_speech = 0.0
    started = time.monotonic()

    while True:
        try:
            block = mic.get(timeout=1.0)
        except Exception:
            continue
        blocks.append(block)
        leftovers = np.concatenate([leftovers, block])
        while len(leftovers) >= 512:
            frame, leftovers = leftovers[:512], leftovers[512:]
            if vad.prob(frame) >= cap["vad_threshold"]:
                speech_seen = True
                last_speech = time.monotonic()
        now = time.monotonic()
        duration = now - started
        if duration >= cap["max_utterance_s"]:
            break
        if not speech_seen:
            if duration > 3.0:
                return None
            continue
        if duration >= cap["min_utterance_s"] and (now - last_speech) * 1000 >= cap["silence_ms"]:
            break
    return np.concatenate(blocks)


def transcribe(whisper, samples: np.ndarray, cfg: dict) -> str:
    segments, _info = whisper.transcribe(
        samples.astype(np.float32) / 32768.0,
        language="en",
        beam_size=2,
        initial_prompt=cfg["stt"]["initial_prompt"],
    )
    return " ".join(s.text.strip() for s in segments).strip()


def load_whisper(cfg: dict):
    from faster_whisper import WhisperModel

    log(f"loading whisper {cfg['stt']['model']} ({cfg['stt']['compute_type']}, cpu)...")
    return WhisperModel(cfg["stt"]["model"], device="cpu", compute_type=cfg["stt"]["compute_type"])


def speak_or_beep(cfg: dict, result_text: str | None, cue: str) -> None:
    import audio

    if cfg["feedback"]["mode"] == "tts" and result_text and cue == "ack":
        try:
            import subprocess

            piper = subprocess.run(
                ["piper", "--model", cfg["feedback"]["tts_voice"], "--output_file", "-"],
                input=result_text.encode(),
                capture_output=True,
            )
            subprocess.run(["pw-play", "-"], input=piper.stdout, capture_output=True)
            return
        except FileNotFoundError:
            log("piper not installed (uv sync --extra tts) — falling back to beep")
    audio.play(SOUNDS_DIR / f"{cue}.wav")


# ---- run modes ---------------------------------------------------------------


def cmd_test_wake(cfg: dict) -> None:
    import audio

    device = audio.resolve_device(cfg["audio"]["input_device"])
    oww = make_wake_model(cfg)
    threshold, patience = cfg["wake"]["threshold"], cfg["wake"]["patience"]
    streak = 0
    log(f"listening on device {device} for \"{cfg['wake']['model']}\" (threshold {threshold}) — Ctrl+C to stop")
    with audio.MicStream(device) as mic:
        while True:
            block = mic.get(timeout=5.0)
            score = max(oww.predict(block).values())
            streak = streak + 1 if score > threshold else 0
            if streak >= patience:
                log(f"WAKE detected (score {score:.2f})")
                audio.play(SOUNDS_DIR / "listening.wav")
                oww.reset()
                streak = 0


def cmd_test_stt(cfg: dict) -> None:
    import audio
    from vad import SileroVAD

    device = audio.resolve_device(cfg["audio"]["input_device"])
    vad = SileroVAD(SILERO_PATH)
    whisper = load_whisper(cfg)
    log("speak after each beep — Ctrl+C to stop")
    with audio.MicStream(device) as mic:
        while True:
            audio.play(SOUNDS_DIR / "listening.wav")
            mic.drain()
            samples = capture_utterance(mic, vad, cfg, preroll=[])
            if samples is None:
                log("(no speech detected)")
                continue
            t0 = time.monotonic()
            text = transcribe(whisper, samples, cfg)
            log(f"[{len(samples) / 16000:.1f}s audio, {time.monotonic() - t0:.1f}s stt] {text!r}")


def cmd_once(cfg: dict, text: str, probe: bool) -> None:
    from claude_session import ClaudeSession

    if probe:
        probe_bridge_port()
    session = ClaudeSession(PROJECT_ROOT, VOICE_DIR, model=cfg["claude"]["model"])
    session.start()
    log(f"session {session.session_id} -> {text!r}")
    result = session.send(text)
    print(result.get("result", "(no result text)"))
    session.stop()


def cmd_run(cfg: dict, probe: bool) -> None:
    import audio
    from claude_session import ClaudeSession
    from vad import SileroVAD

    if probe:
        probe_bridge_port()
    device = audio.resolve_device(cfg["audio"]["input_device"])
    vad = SileroVAD(SILERO_PATH)
    whisper = load_whisper(cfg)
    oww = make_wake_model(cfg)
    session = ClaudeSession(PROJECT_ROOT, VOICE_DIR, model=cfg["claude"]["model"])
    session.start()
    threshold, patience = cfg["wake"]["threshold"], cfg["wake"]["patience"]
    preroll: collections.deque[np.ndarray] = collections.deque(maxlen=5)  # ~0.4s
    streak = 0
    log(f"voice daemon ready — say \"{cfg['wake']['model'].replace('_', ' ')}\" (device {device}, session {session.session_id})")

    try:
        with audio.MicStream(device) as mic:
            while True:
                block = mic.get(timeout=5.0)
                preroll.append(block)
                score = max(oww.predict(block).values())
                streak = streak + 1 if score > threshold else 0
                if streak < patience:
                    continue

                streak = 0
                oww.reset()
                audio.play(SOUNDS_DIR / "listening.wav")
                samples = capture_utterance(mic, vad, cfg, preroll=list(preroll))
                preroll.clear()
                if samples is None:
                    speak_or_beep(cfg, None, "error")
                    continue
                text = transcribe(whisper, samples, cfg)
                if len(text) < 3:
                    log("(empty transcript)")
                    speak_or_beep(cfg, None, "error")
                    continue
                log(f"heard: {text!r}")
                try:
                    result = session.send(text)
                    reply = result.get("result", "")
                    log(f"claude: {reply!r}")
                    if result.get("subtype") == "success":
                        speak_or_beep(cfg, reply, "ack")
                    else:
                        speak_or_beep(cfg, None, "error")
                except (TimeoutError, RuntimeError) as e:
                    log(f"claude turn failed: {e} — respawning with --resume")
                    speak_or_beep(cfg, None, "error")
                    session.start(resume=True)
                mic.drain()  # drop speaker bleed heard during the turn
    finally:
        session.stop()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--list-devices", action="store_true")
    parser.add_argument("--test-wake", action="store_true")
    parser.add_argument("--test-stt", action="store_true")
    parser.add_argument("--once", metavar="TEXT", help="send one typed command through the Claude session")
    parser.add_argument("--no-probe", action="store_true", help="skip the port-8765 conflict check (dev only)")
    args = parser.parse_args()

    cfg = load_config()
    if args.list_devices:
        import audio

        audio.list_devices(cfg["audio"]["input_device"])
        return

    import audio

    audio.ensure_sounds(SOUNDS_DIR)
    if args.once:
        cmd_once(cfg, args.once, probe=not args.no_probe)
        return
    ensure_models(cfg)
    if args.test_wake:
        cmd_test_wake(cfg)
    elif args.test_stt:
        cmd_test_stt(cfg)
    else:
        cmd_run(cfg, probe=not args.no_probe)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        log("\nbye")
