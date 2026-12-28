"""Contrato de ferramenta (spec 7.1): nome, descrição, schema, risco, confirmação, timeout,
repetição e auditoria."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass, field
from enum import StrEnum
from pathlib import Path
from typing import TYPE_CHECKING, Any

import httpx
from pydantic import BaseModel

if TYPE_CHECKING:
    from ..spotify_client import SpotifyClient


class Risk(StrEnum):
    LOW = "baixo"  # pode executar sem confirmação
    MEDIUM = "medio"  # confirmação configurável (padrão: pedir)
    HIGH = "alto"  # sempre confirma, mostrando ação e destino
    CRITICAL = "critico"  # bloqueado no MVP


class ToolError(Exception):
    """Falha esperada; ``message`` é segura para mostrar ao usuário."""

    def __init__(self, message: str, retryable: bool = False) -> None:
        super().__init__(message)
        self.message = message
        self.retryable = retryable


@dataclass
class ToolContext:
    allowed_dirs: list[Path]
    allowed_apps: list[str]
    timezone: str = "America/Sao_Paulo"
    transport: httpx.AsyncBaseTransport | None = None
    run_command: Callable[[list[str]], Awaitable[int]] | None = None
    spotify: SpotifyClient | None = None
    spotify_poll_s: float = 1.0  # intervalo de espera até o app aberto aparecer

    def http(self, timeout: float = 15) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=timeout,
            transport=self.transport,
            headers={"User-Agent": "Jarvis-assistente-pessoal/0.5"},
            follow_redirects=True,
        )


@dataclass
class ToolSpec:
    name: str
    description: str
    params: type[BaseModel]
    risk: Risk
    run: Callable[[Any, ToolContext], Awaitable[dict[str, Any]]]
    timeout_s: float = 20
    retries: int = 0  # só para ferramentas de leitura (idempotentes)
    mac_only: bool = False
    examples: list[str] = field(default_factory=list)

    def describe(self) -> dict[str, Any]:
        return {
            "name": self.name,
            "description": self.description,
            "risk": self.risk.value,
            "timeout_s": self.timeout_s,
            "parameters": self.params.model_json_schema(),
        }

    def prompt_line(self) -> str:
        props = self.params.model_json_schema().get("properties", {})
        args = ", ".join(f"{k}: {v.get('type', 'string')}" for k, v in props.items())
        return f"- {self.name}({args}): {self.description} [risco {self.risk.value}]"
