"""Provedor principal com reserva: se o principal estiver indisponível, a reserva responde.

A resposta sempre diz quem respondeu de verdade (``provider`` e ``model``). Problemas que o usuário
precisa resolver, como falta de login, não passam para a reserva: viram erro claro.
"""

from __future__ import annotations

import logging
from dataclasses import replace

from .base import ChatMessage, LLMProvider, ProviderError, ProviderHealth, ProviderResult
from .base import close as close_provider
from .base import warm as warm_provider

log = logging.getLogger(__name__)


class FallbackProvider:
    def __init__(self, primary: LLMProvider, backup: LLMProvider) -> None:
        self.primary, self.backup = primary, backup
        self.name, self.model = primary.name, primary.model

    async def chat(self, messages: list[ChatMessage], system: str) -> ProviderResult:
        try:
            return await self.primary.chat(messages, system)
        except ProviderError as e:
            if not e.use_backup:
                raise
            log.warning("%s Usando a reserva (%s).", e.user_message, self.backup.name)
            try:
                return await self.backup.chat(messages, system)
            except ProviderError as b:
                raise ProviderError(
                    f"{e.user_message} A reserva também falhou: {b.user_message}",
                    retryable=e.retryable or b.retryable,
                ) from b

    async def health(self) -> ProviderHealth:
        h = await self.primary.health()
        if h.ok:
            return h
        b = await self.backup.health()
        state = "pronta" if b.ok else "indisponível"
        return replace(h, detail=f"{h.detail} · reserva {self.backup.model} {state}")

    async def warm(self) -> None:
        await warm_provider(self.primary)

    async def close(self) -> None:
        await close_provider(self.primary)
