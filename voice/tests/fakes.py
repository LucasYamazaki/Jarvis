from __future__ import annotations

import numpy as np

from jarvis_voice.core_client import CoreError
from jarvis_voice.endpoint import FRAME

rng = np.random.default_rng(1)


def silence() -> np.ndarray:
    return rng.normal(0, 20, FRAME).astype(np.int16)


def speech() -> np.ndarray:
    return rng.normal(0, 4000, FRAME).astype(np.int16)


class FakeMic:
    """Entrega quadros de um roteiro; depois, silêncio. Para o agente quando o roteiro acaba."""

    def __init__(self, script: list[str], agent_ref: list) -> None:
        self.script = list(script)
        self.agent_ref = agent_ref
        self.is_open = False
        self.reads = 0
        self.opened = 0

    def open(self) -> None:
        self.is_open = True
        self.opened += 1

    def close(self) -> None:
        self.is_open = False

    def read(self) -> np.ndarray:
        self.reads += 1
        if not self.script:
            self.agent_ref[0].running = False
            return silence()
        kind = self.script.pop(0)
        return {"s": silence, "v": speech, "W": speech}[kind]()

    def peek_marker(self) -> str | None:
        return None


class FakeWake:
    """Dispara quando o quadro lido pelo microfone foi marcado com 'W'."""

    def __init__(self, mic: FakeMic, full_script: list[str]) -> None:
        self.mic = mic
        self.full = full_script
        self.resets = 0

    def detect(self, frame) -> bool:
        idx = self.mic.reads - 1
        return 0 <= idx < len(self.full) and self.full[idx] == "W"

    def reset(self) -> None:
        self.resets += 1


class FakeSTT:
    def __init__(self, texts: list[str]) -> None:
        self.texts = list(texts)
        self.calls = 0

    def transcribe(self, audio) -> str:
        self.calls += 1
        assert len(audio) > 0
        return self.texts.pop(0) if self.texts else ""


class FakeTTS:
    """Fala dura `frames` leituras do microfone."""

    def __init__(self, mic: FakeMic, frames: int = 3) -> None:
        self.mic = mic
        self.frames = frames
        self.spoken: list[str] = []
        self.stops = 0
        self._until = -1

    def speak(self, text: str) -> None:
        self.spoken.append(text)
        self._until = self.mic.reads + self.frames

    def is_speaking(self) -> bool:
        return self.mic.reads < self._until

    def stop(self) -> None:
        if self.is_speaking():
            self.stops += 1
        self._until = -1


class FakeCore:
    def __init__(self, replies: list[str] | None = None, fail: str | None = None) -> None:
        self.replies = list(replies or [])
        self.fail = fail
        self.asked: list[str] = []
        self.states: list[str] = []
        self.mute = False
        self.music = False

    def ask(self, text: str) -> str:
        self.asked.append(text)
        if self.fail:
            raise CoreError(self.fail)
        return self.replies.pop(0) if self.replies else "ok"

    def report(self, state: str, detail: str = "") -> None:
        self.states.append(state)

    def follow_up(self) -> bool:
        return not self.music

    def muted(self) -> bool:
        return self.mute
