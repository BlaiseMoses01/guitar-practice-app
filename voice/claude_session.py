"""Persistent headless Claude Code session over stream-json stdio."""

import json
import queue
import subprocess
import threading
import time
import uuid
from pathlib import Path


class ClaudeSession:
    def __init__(self, project_root: Path, voice_dir: Path, model: str = ""):
        self.project_root = project_root
        self.voice_dir = voice_dir
        self.model = model
        self.session_id = str(uuid.uuid4())
        self.proc: subprocess.Popen | None = None
        self._events: queue.Queue[dict] = queue.Queue()
        self._stderr_log = open(voice_dir / "claude-stderr.log", "a")

    def _command(self, resume: bool) -> list[str]:
        cmd = [
            "claude", "-p",
            "--input-format", "stream-json",
            "--output-format", "stream-json",
            "--verbose",
            "--strict-mcp-config",
            "--mcp-config", str(self.voice_dir / "mcp-config.json"),
            "--allowedTools", "mcp__guitar",
            "--disallowedTools", "Bash", "Edit", "Write", "NotebookEdit", "WebFetch", "WebSearch", "Task",
            "--append-system-prompt-file", str(self.voice_dir / "system-prompt.txt"),
        ]
        cmd += ["--resume", self.session_id] if resume else ["--session-id", self.session_id]
        if self.model:
            cmd += ["--model", self.model]
        return cmd

    def start(self, resume: bool = False) -> None:
        self._events = queue.Queue()  # discard events from a dead process
        self.proc = subprocess.Popen(
            self._command(resume),
            stdin=subprocess.PIPE,
            stdout=subprocess.PIPE,
            stderr=self._stderr_log,
            cwd=self.project_root,
            text=True,
            bufsize=1,
        )
        threading.Thread(target=self._reader, args=(self.proc,), daemon=True).start()

    def _reader(self, proc: subprocess.Popen) -> None:
        for line in proc.stdout:
            try:
                event = json.loads(line)
            except json.JSONDecodeError:
                continue
            if isinstance(event.get("session_id"), str):
                self.session_id = event["session_id"]
            self._events.put(event)
        self._events.put({"type": "_eof"})

    def alive(self) -> bool:
        return self.proc is not None and self.proc.poll() is None

    def send(self, text: str, timeout: float = 90.0) -> dict:
        """Send one user message; block until the turn's result event.

        Raises TimeoutError or RuntimeError (process died) — caller respawns
        with start(resume=True) and signals the user.
        """
        if not self.alive():
            self.start(resume=True)
        message = {"type": "user", "message": {"role": "user", "content": [{"type": "text", "text": text}]}}
        self.proc.stdin.write(json.dumps(message) + "\n")
        self.proc.stdin.flush()
        deadline = time.monotonic() + timeout
        while True:
            remaining = deadline - time.monotonic()
            if remaining <= 0:
                raise TimeoutError(f"no result from Claude within {timeout}s")
            try:
                event = self._events.get(timeout=remaining)
            except queue.Empty:
                raise TimeoutError(f"no result from Claude within {timeout}s")
            if event.get("type") == "result":
                return event
            if event.get("type") == "_eof":
                raise RuntimeError("claude process exited mid-turn")

    def stop(self) -> None:
        if not self.alive():
            return
        try:
            self.proc.stdin.close()
            self.proc.wait(timeout=5)
        except (subprocess.TimeoutExpired, OSError):
            self.proc.kill()
