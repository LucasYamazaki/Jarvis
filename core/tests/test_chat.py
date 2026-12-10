import pytest

from jarvis_core.models import AuditEvent, Message
from jarvis_core.providers import ProviderError


def _new_conv(client, auth):
    r = client.post("/api/conversations", headers=auth)
    assert r.status_code == 201
    return r.json()["id"]


def test_chat_with_mock_is_marked_simulated(client, auth):
    cid = _new_conv(client, auth)
    r = client.post(f"/api/conversations/{cid}/messages", json={"text": "Olá Jarvis"}, headers=auth)
    assert r.status_code == 200
    body = r.json()
    assert body["user"]["content"] == "Olá Jarvis"
    assert body["assistant"]["simulated"] is True
    assert "simulada" in body["assistant"]["content"].lower()

    msgs = client.get(f"/api/conversations/{cid}/messages", headers=auth).json()
    assert [m["role"] for m in msgs] == ["user", "assistant"]
    convs = client.get("/api/conversations", headers=auth).json()
    assert convs[0]["title"] == "Olá Jarvis"


def test_empty_message_rejected(client, auth):
    cid = _new_conv(client, auth)
    r = client.post(f"/api/conversations/{cid}/messages", json={"text": "   "}, headers=auth)
    assert r.status_code == 422


def test_unknown_conversation(client, auth):
    r = client.post("/api/conversations/nao-existe/messages", json={"text": "oi"}, headers=auth)
    assert r.status_code == 404


class FailingProvider:
    name = "falho"
    model = "x"

    async def chat(self, messages, system):
        raise ProviderError("IA fora do ar")

    async def health(self):
        raise AssertionError


@pytest.mark.parametrize("provider", [FailingProvider()])
def test_provider_failure_never_fakes_reply(client, auth, db):
    cid = _new_conv(client, auth)
    r = client.post(f"/api/conversations/{cid}/messages", json={"text": "oi"}, headers=auth)
    assert r.status_code == 502
    assert r.json()["detail"] == "IA fora do ar"
    with db.sessionmaker() as s:
        roles = [m.role for m in s.query(Message).all()]
        assert roles == ["user"]  # nenhuma resposta inventada
        ev = s.query(AuditEvent).filter_by(kind="provider.chat").one()
        assert ev.outcome == "error"


def test_monthly_limit(client, auth, settings):
    settings.monthly_request_limit = 1
    cid = _new_conv(client, auth)
    url = f"/api/conversations/{cid}/messages"
    assert client.post(url, json={"text": "um"}, headers=auth).status_code == 200
    r = client.post(url, json={"text": "dois"}, headers=auth)
    assert r.status_code == 429


def test_history_is_sent_to_provider(settings, db, auth):
    from fastapi.testclient import TestClient

    from jarvis_core.api import create_app
    from jarvis_core.providers import ProviderResult

    seen = []

    class Spy:
        name, model = "spy", "spy"

        async def chat(self, messages, system):
            seen.append(([m.content for m in messages], system))
            return ProviderResult("ok", "spy", "spy")

        async def health(self):
            raise AssertionError

    with TestClient(create_app(settings, db, Spy())) as c:
        cid = c.post("/api/conversations", headers=auth).json()["id"]
        c.post(f"/api/conversations/{cid}/messages", json={"text": "a"}, headers=auth)
        c.post(f"/api/conversations/{cid}/messages", json={"text": "b"}, headers=auth)
    assert seen[-1][0] == ["a", "ok", "b"]
    assert "Jarvis" in seen[-1][1]
    assert "Nunca afirme que executou" in seen[-1][1]


def test_delete_conversation(client, auth):
    cid = _new_conv(client, auth)
    assert client.delete(f"/api/conversations/{cid}", headers=auth).status_code == 204
    assert client.get(f"/api/conversations/{cid}/messages", headers=auth).status_code == 404


def test_status_and_switch_provider(client, auth):
    st = client.get("/api/status", headers=auth).json()
    assert st["provider"] == "mock" and st["simulated"] is True
    r = client.put("/api/settings/provider", json={"provider": "gemini"}, headers=auth)
    assert r.status_code == 200
    assert r.json()["provider"] == "gemini"
    bad = client.put("/api/settings/provider", json={"provider": "pago"}, headers=auth)
    assert bad.status_code == 422
