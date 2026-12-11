"""Contrato comum a todos os provedores de IA (adapter independente de fornecedor)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Protocol

Role = Literal["user", "assistant"]


@dataclass(frozen=True)
class ChatMessage:
    role: Role
    content: str


@dataclass(frozen=True)
class ProviderResult:
    text: str
    provider: str
    model: str
    simulated: bool = False


@dataclass(frozen=True)
class ProviderHealth:
    ok: bool
    provider: str
    model: str
    detail: str
    simulated: bool = False


class ProviderError(Exception):
    """Falha do provedor. ``user_message`` é seguro para mostrar ao usuário."""

    def __init__(self, user_message: str, *, retryable: bool = False) -> None:
        super().__init__(user_message)
        self.user_message = user_message
        self.retryable = retryable


class LLMProvider(Protocol):
    name: str
    model: str

    async def chat(self, messages: list[ChatMessage], system: str) -> ProviderResult: ...

    async def health(self) -> ProviderHealth: ...
