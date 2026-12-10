"""Fala para texto, sempre local no Mac.

- ``apple``: SpeechTranscriber do macOS 26 através da CLI ``yap`` (brew install yap).
- ``whisper``: faster-whisper na CPU (extra ``[whisper]``).
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
import wave
from pathlib import Path
from typing import Protocol

import numpy as np

from .endpoint import RATE


class STTError(Exception):
    pass


class STT(Protocol):
    def transcribe(self, audio: np.ndarray) -> str: ...


def write_wav(path: Path, audio: np.ndarray, rate: int = RATE) -> None:
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(audio.astype(np.int16).tobytes())


class AppleSTT:
    def __init__(self, locale: str = "pt-BR", binary: str = "yap", timeout_s: float = 30) -> None:
        self.locale, self.binary, self.timeout_s = locale, binary, timeout_s

    def command(self, wav: Path) -> list[str]:
        return [self.binary, "transcribe", str(wav), "--locale", self.locale, "--txt"]

    def check(self) -> str | None:
        if shutil.which(self.binary) is None:
            return "CLI 'yap' não encontrada. Instale com: brew install yap"
        return None

    def transcribe(self, audio: np.ndarray) -> str:
        with tempfile.TemporaryDirectory() as d:  # áudio apagado logo após transcrever
            wav = Path(d) / "fala.wav"
            write_wav(wav, audio)
            try:
                r = subprocess.run(
                    self.command(wav), capture_output=True, text=True, timeout=self.timeout_s
                )
            except FileNotFoundError as e:
                raise STTError("CLI 'yap' não encontrada (brew install yap).") from e
            except subprocess.TimeoutExpired as e:
                raise STTError("A transcrição demorou demais.") from e
        if r.returncode != 0:
            raise STTError(f"Falha na transcrição: {r.stderr.strip()[:200]}")
        return " ".join(r.stdout.split())


class WhisperSTT:
    def __init__(self, model: str = "small", language: str = "pt") -> None:
        from faster_whisper import WhisperModel  # extra opcional

        self.model = WhisperModel(model, device="cpu", compute_type="int8")
        self.language = language

    def transcribe(self, audio: np.ndarray) -> str:
        segments, _ = self.model.transcribe(
            audio.astype(np.float32) / 32768.0, language=self.language, vad_filter=True
        )
        return " ".join(s.text.strip() for s in segments).strip()
