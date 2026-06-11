"""Mic capture, device selection, and audio cue (beep) playback."""

import math
import queue
import subprocess
import wave
from pathlib import Path

import numpy as np

SAMPLE_RATE = 16000
BLOCK = 1280  # 80 ms — the chunk size openWakeWord expects


def _sd():
    """Lazy import: sounddevice needs libportaudio2 (apt), but beeps/--once don't need a mic."""
    try:
        import sounddevice
        return sounddevice
    except OSError as e:
        raise RuntimeError(f"{e} — install it with: sudo apt install libportaudio2") from e


def input_devices() -> list[tuple[int, str]]:
    sd = _sd()
    return [(i, d["name"]) for i, d in enumerate(sd.query_devices()) if d["max_input_channels"] > 0]


def list_devices(configured: str | int) -> None:
    try:
        match = resolve_device(configured)
    except RuntimeError:
        match = None
    for i, name in input_devices():
        marker = "  <-- configured match" if i == match else ""
        print(f"  [{i}] {name}{marker}")
    if match is None:
        print(f'\nNo input device matches "{configured}" — fix [audio].input_device in voice/config.toml.')


def resolve_device(spec: str | int) -> int:
    devices = input_devices()
    if isinstance(spec, int) or (isinstance(spec, str) and spec.isdigit()):
        idx = int(spec)
        if any(i == idx for i, _ in devices):
            return idx
        raise RuntimeError(f"Device index {idx} is not an input device. Inputs: {devices}")
    matches = [(i, name) for i, name in devices if spec.lower() in name.lower()]
    if len(matches) >= 1:
        return matches[0][0]
    raise RuntimeError(
        f'No input device matches "{spec}". Available inputs: '
        + (", ".join(f"[{i}] {name}" for i, name in devices) or "(none)")
    )


class MicStream:
    """16 kHz mono int16 input stream pushing 80 ms blocks into a queue."""

    def __init__(self, device: int):
        sd = _sd()
        self._queue: queue.Queue[np.ndarray] = queue.Queue()
        self._stream = sd.InputStream(
            device=device,
            samplerate=SAMPLE_RATE,
            channels=1,
            dtype="int16",
            blocksize=BLOCK,
            callback=self._callback,
        )

    def _callback(self, indata, _frames, _time, _status) -> None:
        self._queue.put(indata[:, 0].copy())

    def __enter__(self) -> "MicStream":
        self._stream.start()
        return self

    def __exit__(self, *_exc) -> None:
        self._stream.stop()
        self._stream.close()

    def get(self, timeout: float = 1.0) -> np.ndarray:
        return self._queue.get(timeout=timeout)

    def drain(self) -> None:
        """Drop everything captured so far (e.g. speaker bleed during a Claude turn)."""
        try:
            while True:
                self._queue.get_nowait()
        except queue.Empty:
            pass


# ---- audio cues -------------------------------------------------------------

CUES = {
    # name: list of (freq_hz, duration_s, gain) tones played back-to-back
    "listening": [(660, 0.12, 0.5), (880, 0.12, 0.5)],
    "ack": [(880, 0.10, 0.5)],
    "error": [(220, 0.25, 0.5)],
}


def ensure_sounds(sounds_dir: Path) -> None:
    sounds_dir.mkdir(parents=True, exist_ok=True)
    for name, tones in CUES.items():
        path = sounds_dir / f"{name}.wav"
        if not path.exists():
            _write_tones(path, tones)


def _write_tones(path: Path, tones: list[tuple[float, float, float]]) -> None:
    rate = 48000
    samples: list[int] = []
    for freq, dur, gain in tones:
        n = int(dur * rate)
        fade = int(0.005 * rate)
        for i in range(n):
            env = min(1.0, i / fade, (n - 1 - i) / fade)
            samples.append(int(gain * env * 32767 * math.sin(2 * math.pi * freq * i / rate)))
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(np.array(samples, dtype=np.int16).tobytes())


def play(sound_path: Path) -> None:
    """Fire-and-forget playback via PipeWire."""
    subprocess.Popen(["pw-play", str(sound_path)], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
