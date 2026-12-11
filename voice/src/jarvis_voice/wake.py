from __future__ import annotations

from pathlib import Path
from typing import Protocol

import numpy as np


class WakeDetector(Protocol):
    def detect(self, frame: np.ndarray) -> bool: ...
    def reset(self) -> None: ...


class LiveKitWake:
    """Palavra-chave 100% local (livekit-wakeword, ONNX, ~1 ms por bloco de 80 ms)."""

    def __init__(self, model_path: Path, threshold: float = 0.5) -> None:
        from livekit.wakeword import WakeWordModel

        if not model_path.exists():
            raise FileNotFoundError(
                f"Modelo da palavra-chave não encontrado em {model_path}. "
                "Rode: jarvis-voice download-model"
            )
        self.model = WakeWordModel(models=[str(model_path)])
        self.name = model_path.stem
        self.threshold = threshold

    def detect(self, frame: np.ndarray) -> bool:
        score = self.model.predict(frame).get(self.name, 0.0)
        if score > self.threshold:
            self.model.reset()
            return True
        return False

    def reset(self) -> None:
        self.model.reset()
