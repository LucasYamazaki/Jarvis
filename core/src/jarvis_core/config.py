"""Configuração do núcleo.

Valores vêm de variáveis de ambiente com prefixo ``JARVIS_`` ou de um arquivo ``.env``.
Segredos (chaves de API) NÃO ficam aqui: ficam no Keychain (ver ``secret_store.py``).
"""

from __future__ import annotations

import sys
from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict

ProviderName = Literal["claude", "ollama", "gemini", "mock"]


def default_data_dir() -> Path:
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "Jarvis"
    return Path.home() / ".jarvis"


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="JARVIS_", env_file=".env", extra="ignore")

    data_dir: Path = Field(default_factory=default_data_dir)
    host: str = "127.0.0.1"
    port: int = 8765

    # Provedor de IA. Nenhum cobra por uso: Claude (login do plano de assinatura), Ollama (local)
    # e Gemini (plano gratuito).
    provider: ProviderName = "claude"
    claude_model: str = "sonnet"  # apelido do Claude Code para o Sonnet mais novo
    claude_effort: Literal["low", "medium", "high", "xhigh", "max"] = "low"  # rápido, para voz
    claude_timeout_s: float = 30.0
    claude_backup: bool = True  # Ollama responde quando o limite acaba ou falta internet
    ollama_url: str = "http://127.0.0.1:11434"
    ollama_model: str = "gemma3:4b"
    gemini_model: str = "gemini-3.6-flash"
    provider_timeout_s: float = 90.0

    # Conversa
    history_turns: int = 20
    max_user_chars: int = 8000

    # Limite de uso: número máximo de chamadas ao provedor por mês (0 = sem limite).
    monthly_request_limit: int = 3000

    # Origem permitida para a interface web em modo de desenvolvimento (Vite).
    dev_cors_origin: str | None = None

    # Ferramentas (Fase 5)
    tools_enabled: bool = True
    max_tool_steps: int = 3
    allowed_dirs: list[Path] = Field(default_factory=lambda: [Path.home() / "Documents" / "Jarvis"])
    allowed_apps: list[str] = Field(
        default_factory=lambda: [
            "Safari",
            "Notes",
            "Notas",
            "Calendar",
            "Calendário",
            "Reminders",
            "Lembretes",
            "Music",
            "Música",
            "Maps",
            "Mapas",
            "Finder",
            "Calculator",
            "Calculadora",
            "Spotify",
            "Visual Studio Code",
        ]
    )

    # Aparelho em que o Spotify toca quando o pedido não diz onde (nome, "mac" ou "echo").
    # Vazio = o que já estiver em uso; se não houver, o Mac.
    spotify_device: str = ""

    # Pasta com a interface web compilada (web/dist). Vazio = procurar no repositório.
    web_dist: Path | None = None

    @property
    def db_path(self) -> Path:
        return self.data_dir / "jarvis.db"

    @property
    def log_dir(self) -> Path:
        return self.data_dir / "logs"

    def ensure_dirs(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        self.log_dir.mkdir(parents=True, exist_ok=True)


@lru_cache
def get_settings() -> Settings:
    return Settings()
