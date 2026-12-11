import asyncio
import json

import httpx
import pytest

from jarvis_core.providers import ChatMessage, ProviderError
from jarvis_core.providers.gemini import GeminiProvider
from jarvis_core.providers.ollama import OllamaProvider

MSGS = [ChatMessage("user", "oi"), ChatMessage("assistant", "olá"), ChatMessage("user", "tudo?")]


def run(coro):
    return asyncio.run(coro)


def test_ollama_ok():
    def handler(req: httpx.Request) -> httpx.Response:
        body = json.loads(req.content)
        assert body["messages"][0]["role"] == "system"
        assert [m["role"] for m in body["messages"][1:]] == ["user", "assistant", "user"]
        return httpx.Response(200, json={"message": {"content": "<think>x</think>Tudo ótimo."}})

    p = OllamaProvider("http://x", "gemma3:4b", transport=httpx.MockTransport(handler))
    r = run(p.chat(MSGS, "sys"))
    assert r.text == "Tudo ótimo." and r.simulated is False


def test_ollama_model_missing():
    p = OllamaProvider(
        "http://x", "m", transport=httpx.MockTransport(lambda r: httpx.Response(404))
    )
    with pytest.raises(ProviderError, match="ollama pull m"):
        run(p.chat(MSGS, "sys"))


def test_ollama_offline():
    def handler(req):
        raise httpx.ConnectError("recusado")

    p = OllamaProvider("http://x", "m", transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderError, match="Ollama"):
        run(p.chat(MSGS, "sys"))
    assert run(p.health()).ok is False


def test_ollama_health_checks_model():
    tags = {"models": [{"name": "gemma3:4b"}]}
    t = httpx.MockTransport(lambda r: httpx.Response(200, json=tags))
    assert run(OllamaProvider("http://x", "gemma3:4b", transport=t).health()).ok
    assert not run(OllamaProvider("http://x", "outro", transport=t).health()).ok


def test_gemini_without_key():
    with pytest.raises(ProviderError, match="chave"):
        run(GeminiProvider(None, "g").chat(MSGS, "sys"))
    assert run(GeminiProvider(None, "g").health()).ok is False


def test_gemini_ok_and_roles():
    def handler(req: httpx.Request) -> httpx.Response:
        assert req.headers["x-goog-api-key"] == "k"
        assert "key=" not in str(req.url)  # chave nunca na URL
        body = json.loads(req.content)
        assert [c["role"] for c in body["contents"]] == ["user", "model", "user"]
        return httpx.Response(200, json={"candidates": [{"content": {"parts": [{"text": "Oi!"}]}}]})

    p = GeminiProvider("k", "g", transport=httpx.MockTransport(handler))
    assert run(p.chat(MSGS, "sys")).text == "Oi!"


def test_gemini_rate_limited():
    p = GeminiProvider("k", "g", transport=httpx.MockTransport(lambda r: httpx.Response(429)))
    with pytest.raises(ProviderError, match="gratuito"):
        run(p.chat(MSGS, "sys"))
