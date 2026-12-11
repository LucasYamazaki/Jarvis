"""Provedor simulado para testes e para usar a interface sem nenhuma IA configurada.

Toda resposta é marcada como ``simulated=True`` e a interface mostra isso.
"""

from __future__ import annotations

from .base import ChatMessage, ProviderHealth, ProviderResult


class MockProvider:
    name = "mock"
    model = "simulado"

    async def chat(self, messages: list[ChatMessage], system: str) -> ProviderResult:
        last = next((m.content for m in reversed(messages) if m.role == "user"), "")
        text = (
            "[Resposta simulada] Recebi: “" + last[:200] + "”. "
            "Nenhum modelo de IA está configurado; veja o README para ativar o Ollama ou o Gemini."
        )
        return ProviderResult(text=text, provider=self.name, model=self.model, simulated=True)

    async def health(self) -> ProviderHealth:
        return ProviderHealth(
            ok=True, provider=self.name, model=self.model, detail="Modo simulado", simulated=True
        )
