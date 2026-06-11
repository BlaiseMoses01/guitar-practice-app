"""Minimal streaming wrapper around the Silero VAD ONNX model (v5).

Used directly with onnxruntime to avoid the silero-vad pip package's
PyTorch dependency (~800 MB) — openWakeWord already needs onnxruntime.
"""

import numpy as np

FRAME = 512  # 32 ms at 16 kHz — the frame size the v5 model expects


class SileroVAD:
    def __init__(self, model_path: str):
        import onnxruntime as ort

        opts = ort.SessionOptions()
        opts.log_severity_level = 3
        self._session = ort.InferenceSession(str(model_path), sess_options=opts, providers=["CPUExecutionProvider"])
        self._input_names = {i.name for i in self._session.get_inputs()}
        if "state" not in self._input_names:
            raise RuntimeError(
                f"Unexpected Silero VAD model inputs {sorted(self._input_names)} — expected the v5 model "
                "(inputs: input, state, sr). Re-download voice/models/silero_vad.onnx."
            )
        self.reset()

    def reset(self) -> None:
        self._state = np.zeros((2, 1, 128), dtype=np.float32)

    def prob(self, frame: np.ndarray) -> float:
        """Speech probability for one 512-sample int16 frame."""
        if len(frame) != FRAME:
            raise ValueError(f"expected {FRAME} samples, got {len(frame)}")
        feeds = {
            "input": (frame.astype(np.float32) / 32768.0).reshape(1, -1),
            "state": self._state,
        }
        if "sr" in self._input_names:
            feeds["sr"] = np.array(16000, dtype=np.int64)
        out, self._state = self._session.run(None, feeds)
        return float(out[0, 0])
