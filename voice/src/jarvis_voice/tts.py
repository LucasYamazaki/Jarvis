"""Texto para fala com o comando ``say`` do macOS (vozes locais, gratuitas, interrompíveis)."""

from __future__ import annotations

import subprocess
from typing import Protocol


class TTS(Protocol):
    def speak(self, text: str) -> None: ...
    def is_speaking(self) -> bool: ...
    def stop(self) -> None: ...


class SayTTS:
    def __init__(self, voice: str | None = None, rate: int = 190, binary: str = "say") -> None:
        self.voice, self.rate, self.binary = voice, rate, binary
        self._proc: subprocess.Popen[bytes] | None = None

    def command(self, text: str) -> list[str]:
        cmd = [self.binary, "-r", str(self.rate)]
        if self.voice:
            cmd += ["-v", self.voice]
        return [*cmd, "--", text]

    def speak(self, text: str) -> None:
        self.stop()
        self._proc = subprocess.Popen(self.command(text))

    def is_speaking(self) -> bool:
        return self._proc is not None and self._proc.poll() is None

    def stop(self) -> None:
        if self.is_speaking() and self._proc is not None:
            self._proc.terminate()
            try:
                self._proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                self._proc.kill()
        self._proc = None


def list_pt_voices(binary: str = "say") -> list[str]:
    out = subprocess.run([binary, "-v", "?"], capture_output=True, text=True).stdout
    return [line.split("  ")[0].strip() for line in out.splitlines() if "pt_BR" in line]


def chime() -> None:
    """Som curto avisando que o Jarvis está ouvindo."""
    subprocess.Popen(["afplay", "/System/Library/Sounds/Tink.aiff"])
