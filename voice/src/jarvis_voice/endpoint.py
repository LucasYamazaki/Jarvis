"""Detecção de início e fim de fala por energia, com piso de ruído adaptativo.

Simples, sem dependências e suficiente para um ambiente doméstico; pode ser trocado por
Silero VAD no futuro sem mudar o agente.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from enum import Enum

import numpy as np

FRAME = 1280  # 80 ms a 16 kHz
RATE = 16000
FRAME_MS = 80


def dbfs(frame: np.ndarray) -> float:
    x = frame.astype(np.float32) / 32768.0
    rms = float(np.sqrt(np.mean(x * x)) + 1e-9)
    return 20 * np.log10(rms)


class Event(Enum):
    NONE = 0
    STARTED = 1
    ENDED = 2
    TIMEOUT = 3
    TOO_LONG = 4


@dataclass
class Endpointer:
    start_timeout_ms: int = 6000
    silence_ms: int = 900
    max_ms: int = 20000
    margin_db: float = 10.0
    min_speech_db: float = -50.0
    noise_db: float = -60.0
    _speaking: bool = False
    _hot: int = 0
    _quiet_ms: int = 0
    _elapsed_ms: int = 0
    frames: list[np.ndarray] = field(default_factory=list)

    @property
    def speaking(self) -> bool:
        return self._speaking

    def feed(self, frame: np.ndarray) -> Event:
        level = dbfs(frame)
        self._elapsed_ms += FRAME_MS
        loud = level > max(self.noise_db + self.margin_db, self.min_speech_db)
        if not self._speaking:
            self.frames = (self.frames + [frame])[-4:]  # pré-roll de 320 ms
            if loud:
                self._hot += 1
                if self._hot >= 2:
                    self._speaking = True
                    return Event.STARTED
            else:
                self._hot = 0
                self.noise_db = 0.9 * self.noise_db + 0.1 * level
            if self._elapsed_ms >= self.start_timeout_ms:
                return Event.TIMEOUT
            return Event.NONE
        self.frames.append(frame)
        self._quiet_ms = 0 if loud else self._quiet_ms + FRAME_MS
        if self._quiet_ms >= self.silence_ms:
            return Event.ENDED
        if len(self.frames) * FRAME_MS >= self.max_ms:
            return Event.TOO_LONG
        return Event.NONE

    def audio(self) -> np.ndarray:
        return np.concatenate(self.frames) if self.frames else np.zeros(0, dtype=np.int16)
