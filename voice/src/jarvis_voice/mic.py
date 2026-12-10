from __future__ import annotations

import contextlib
import queue
from typing import Protocol

import numpy as np

from .endpoint import FRAME, RATE


class Mic(Protocol):
    def read(self) -> np.ndarray: ...
    def open(self) -> None: ...
    def close(self) -> None: ...
    @property
    def is_open(self) -> bool: ...


class SoundDeviceMic:
    """Microfone a 16 kHz mono, blocos de 80 ms. Nada é gravado em disco."""

    def __init__(self, device: str | None = None) -> None:
        self.device = device
        self._q: queue.Queue[np.ndarray] = queue.Queue(maxsize=200)
        self._stream: object | None = None

    @property
    def is_open(self) -> bool:
        return self._stream is not None

    def open(self) -> None:
        import sounddevice as sd

        def cb(indata, frames, time, status):  # type: ignore[no-untyped-def]
            with contextlib.suppress(queue.Full):
                self._q.put_nowait(indata[:, 0].copy())

        stream = sd.InputStream(
            samplerate=RATE,
            channels=1,
            dtype="int16",
            blocksize=FRAME,
            device=self.device,
            callback=cb,
        )
        stream.start()
        self._stream = stream

    def read(self) -> np.ndarray:
        return self._q.get(timeout=2)

    def close(self) -> None:
        if self._stream is not None:
            self._stream.stop()  # type: ignore[attr-defined]
            self._stream.close()  # type: ignore[attr-defined]
            self._stream = None
        while not self._q.empty():
            self._q.get_nowait()
