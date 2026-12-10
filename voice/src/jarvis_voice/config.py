"""Configuração do serviço de voz (variáveis ``JARVIS_VOICE_*``)."""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


def default_dir() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Jarvis" / "voice"
    return Path.home() / ".jarvis" / "voice"


class VoiceSettings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="JARVIS_VOICE_", env_file=".env", extra="ignore")

    core_url: str = "http://127.0.0.1:8765"
    data_dir: Path = Field(default_factory=default_dir)

    # Palavra-chave: modelo ONNX do livekit-wakeword (padrão: "hey jarvis").
    wake_model: Path | None = None
    wake_threshold: float = 0.5

    # Fala para texto: "apple" (SpeechTranscriber via `yap`, no aparelho) ou "whisper" (local).
    stt: Literal["apple", "whisper"] = "apple"
    whisper_model: str = "small"
    locale: str = "pt-BR"

    # Texto para fala: comando `say` do macOS.
    tts_voice: str | None = None  # ex.: "Luciana (Enhanced)"; vazio = voz pt-BR padrão
    tts_rate: int = 190  # palavras por minuto

    # Captura e fim de fala
    input_device: str | None = None
    start_timeout_s: float = 6.0  # tempo para começar a falar após a palavra-chave
    follow_up_s: float = 6.0  # janela de continuidade após o Jarvis responder
    silence_ms: int = 900  # silêncio que encerra o turno
    max_utterance_s: float = 20.0
    new_conversation_after_s: float = 600.0
    chime: bool = True

    @property
    def wake_model_path(self) -> Path:
        return self.wake_model or (self.data_dir / "models" / "hey_jarvis.onnx")
