"""Ollama: modelos locais e gratuitos rodando no próprio Mac (https://ollama.com)."""

from __future__ import annotations

import httpx

from .base import ChatMessage, ProviderError, ProviderHealth, ProviderResult


class OllamaProvider:
    name = "ollama"

    def __init__(
        self,
        base_url: str,
        model: str,
        timeout_s: float = 90.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self.model = model
        self.timeout_s = timeout_s
        self.transport = transport

    async def chat(self, messages: list[ChatMessage], system: str) -> ProviderResult:
        payload = {
            "model": self.model,
            "stream": False,
            "messages": [{"role": "system", "content": system}]
            + [{"role": m.role, "content": m.content} for m in messages],
        }
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout_s, transport=self.transport
            ) as client:
                r = await client.post(f"{self.base_url}/api/chat", json=payload)
        except httpx.TimeoutException as e:
            raise ProviderError(
                "O modelo local demorou demais para responder.", retryable=True
            ) from e
        except httpx.HTTPError as e:
            raise ProviderError(
                "Não consegui falar com o Ollama. Inicie com: brew services start ollama",
                retryable=True,
            ) from e
        if r.status_code == 404:
            raise ProviderError(
                f"O modelo '{self.model}' não está instalado. Rode: ollama pull {self.model}"
            )
        if r.status_code >= 400:
            raise ProviderError(f"O Ollama recusou o pedido (HTTP {r.status_code}).")
        data = r.json()
        text = (data.get("message") or {}).get("content", "").strip()
        if not text:
            raise ProviderError("O modelo local devolveu uma resposta vazia.", retryable=True)
        return ProviderResult(text=_strip_thinking(text), provider=self.name, model=self.model)

    async def health(self) -> ProviderHealth:
        try:
            async with httpx.AsyncClient(timeout=5, transport=self.transport) as client:
                r = await client.get(f"{self.base_url}/api/tags")
            r.raise_for_status()
        except httpx.HTTPError:
            return ProviderHealth(False, self.name, self.model, "Ollama não está rodando")
        names = {m.get("name") for m in r.json().get("models", [])}
        if self.model not in names and f"{self.model}:latest" not in names:
            return ProviderHealth(
                False, self.name, self.model, f"Modelo não instalado: ollama pull {self.model}"
            )
        return ProviderHealth(True, self.name, self.model, "Pronto (local)")


def _strip_thinking(text: str) -> str:
    """Alguns modelos locais devolvem o raciocínio entre <think>...</think>."""
    if "<think>" in text and "</think>" in text:
        return text.split("</think>", 1)[1].strip()
    return text
