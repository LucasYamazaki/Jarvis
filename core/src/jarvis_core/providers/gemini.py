"""Gemini pela API REST, usando o plano gratuito do Google AI Studio.

Atenção (documentado em docs/security.md): no plano gratuito o Google pode usar o
conteúdo enviado para melhorar seus produtos.
"""

from __future__ import annotations

import httpx

from .base import ChatMessage, ProviderError, ProviderHealth, ProviderResult

API = "https://generativelanguage.googleapis.com/v1beta"


class GeminiProvider:
    name = "gemini"

    def __init__(
        self,
        api_key: str | None,
        model: str,
        timeout_s: float = 90.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self.api_key = api_key
        self.model = model
        self.timeout_s = timeout_s
        self.transport = transport

    async def chat(self, messages: list[ChatMessage], system: str) -> ProviderResult:
        if not self.api_key:
            raise ProviderError("Falta a chave do Gemini. Rode: jarvis secret set gemini_api_key")
        body = {
            "systemInstruction": {"parts": [{"text": system}]},
            "contents": [
                {
                    "role": "model" if m.role == "assistant" else "user",
                    "parts": [{"text": m.content}],
                }
                for m in messages
            ],
        }
        try:
            async with httpx.AsyncClient(
                timeout=self.timeout_s, transport=self.transport
            ) as client:
                r = await client.post(
                    f"{API}/models/{self.model}:generateContent",
                    json=body,
                    headers={"x-goog-api-key": self.api_key},
                )
        except httpx.TimeoutException as e:
            raise ProviderError("O Gemini demorou demais para responder.", retryable=True) from e
        except httpx.HTTPError as e:
            raise ProviderError(
                "Sem conexão com o Gemini. Verifique a internet.", retryable=True
            ) from e
        if r.status_code == 429:
            raise ProviderError("Limite do plano gratuito do Gemini atingido. Tente mais tarde.")
        if r.status_code in (401, 403):
            raise ProviderError("O Gemini recusou a chave. Confira a chave cadastrada.")
        if r.status_code == 404:
            raise ProviderError(f"Modelo do Gemini não encontrado: {self.model}.")
        if r.status_code >= 400:
            raise ProviderError(f"O Gemini recusou o pedido (HTTP {r.status_code}).")
        data = r.json()
        try:
            parts = data["candidates"][0]["content"]["parts"]
            text = "".join(p.get("text", "") for p in parts).strip()
        except (KeyError, IndexError) as e:
            raise ProviderError(
                "O Gemini não devolveu texto (pode ter bloqueado a resposta)."
            ) from e
        if not text:
            raise ProviderError("O Gemini devolveu uma resposta vazia.", retryable=True)
        return ProviderResult(text=text, provider=self.name, model=self.model)

    async def health(self) -> ProviderHealth:
        if not self.api_key:
            return ProviderHealth(False, self.name, self.model, "Chave do Gemini não cadastrada")
        return ProviderHealth(True, self.name, self.model, "Chave cadastrada (nuvem, plano grátis)")
