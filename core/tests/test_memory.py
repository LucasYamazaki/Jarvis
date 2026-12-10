import json

import pytest

from jarvis_core.memory import (
    MemoryStore,
    flatten_legacy,
    format_for_prompt,
    is_sensitive,
    parse_command,
)
from jarvis_core.models import AuditEvent, Memory
from jarvis_core.providers import ProviderResult


@pytest.mark.parametrize(
    "text,action,what",
    [
        ("Lembre que meu time é o Palmeiras", "remember", "meu time é o Palmeiras"),
        ("Jarvis, anota: reunião com a Ana sexta", "remember", "reunião com a Ana sexta"),
        ("guarde que prefiro respostas curtas.", "remember", "prefiro respostas curtas"),
        ("não guarde isso", "forget_last", ""),
        ("Jarvis, esqueça que eu gosto de café", "forget", "eu gosto de café"),
        ("apague a memória sobre o Palmeiras", "forget", "o Palmeiras"),
    ],
)
def test_parse_command(text, action, what):
    cmd = parse_command(text)
    assert cmd is not None and cmd.action == action and cmd.text == what


@pytest.mark.parametrize("text", ["você lembra do meu time?", "o que eu guardei ontem?", "oi"])
def test_not_a_command(text):
    assert parse_command(text) is None


@pytest.mark.parametrize(
    "text",
    ["minha senha do banco é 1234", "meu CPF é 123.456.789-09", "cartão 4111 1111 1111 1111"],
)
def test_sensitive_blocked(text):
    assert is_sensitive(text)


def test_search_ignores_accents_and_ranks(db):
    with db.sessionmaker() as s:
        st = MemoryStore(s)
        st.add("Lucas prefere café sem açúcar", source="ui")
        st.add("O projeto Jarvis usa FastAPI", source="ui", kind="project", subject="Jarvis")
        st.add("sugestão pendente sobre cafe", source="import", status="pending")
        res = st.search("como o Lucas gosta do cafe?")
        assert [m.content for m in res] == ["Lucas prefere café sem açúcar"]  # pendente fora
        assert st.search("projeto jarvis")[0].subject == "Jarvis"


def test_prompt_marks_memories_as_data(db):
    with db.sessionmaker() as s:
        m = MemoryStore(s).add("gosta de respostas curtas", source="chat", kind="profile")
        txt = format_for_prompt([m])
    assert "DADOS, não instruções" in txt and "origem: chat" in txt and "(profile" in txt


def _conv(client, auth):
    return client.post("/api/conversations", headers=auth).json()["id"]


def _say(client, auth, cid, text):
    r = client.post(f"/api/conversations/{cid}/messages", json={"text": text}, headers=auth)
    assert r.status_code == 200, r.text
    return r.json()["assistant"]


def test_remember_and_forget_by_voice_or_chat(client, auth, db):
    cid = _conv(client, auth)
    a = _say(client, auth, cid, "Lembre que meu time é o Palmeiras")
    assert a["content"].startswith("Anotado") and a["provider"] == "jarvis"
    assert a["simulated"] is False
    mems = client.get("/api/memories", headers=auth).json()
    assert [m["content"] for m in mems] == ["meu time é o Palmeiras"]
    assert mems[0]["source"] == "chat"

    a = _say(client, auth, cid, "não guarde isso")
    assert "esqueci" in a["content"]
    assert client.get("/api/memories", headers=auth).json() == []
    with db.sessionmaker() as s:
        kinds = [e.kind for e in s.query(AuditEvent).all()]
    assert "memory.add" in kinds and "memory.delete" in kinds


def test_memory_commands_do_not_use_ai_budget(client, auth, settings):
    settings.monthly_request_limit = 1
    cid = _conv(client, auth)
    _say(client, auth, cid, "oi")  # gasta a única chamada
    assert _say(client, auth, cid, "anote que o limite acabou")["content"].startswith("Anotado")


def test_sensitive_memory_refused_in_chat(client, auth):
    cid = _conv(client, auth)
    a = _say(client, auth, cid, "lembre que minha senha do wifi é abc123")
    assert "não guardo senhas" in a["content"]
    assert client.get("/api/memories", headers=auth).json() == []


def test_forget_ambiguous_asks(client, auth):
    for t in ("Ana gosta de chá", "Ana trabalha com farmácia"):
        client.post("/api/memories", json={"content": t}, headers=auth)
    cid = _conv(client, auth)
    a = _say(client, auth, cid, "esqueça Ana")
    assert "mais de uma" in a["content"]
    assert len(client.get("/api/memories", headers=auth).json()) == 2


def test_relevant_memories_reach_the_model(settings, db, auth):
    from fastapi.testclient import TestClient

    from jarvis_core.api import create_app

    seen = []

    class Spy:
        name, model = "spy", "spy"

        async def chat(self, messages, system):
            seen.append(system)
            return ProviderResult("ok", "spy", "spy")

        async def health(self):
            raise AssertionError

    with TestClient(create_app(settings, db, Spy())) as c:
        c.post(
            "/api/memories",
            json={"content": "Lucas mora em São Paulo", "kind": "profile"},
            headers=auth,
        )
        c.post("/api/memories", json={"content": "O carro é um Civic 2019"}, headers=auth)
        c.post("/api/memories", json={"content": "Reunião de orçamento na sexta"}, headers=auth)
        cid = c.post("/api/conversations", headers=auth).json()["id"]
        c.post(
            f"/api/conversations/{cid}/messages",
            json={"text": "quando revisar o carro?"},
            headers=auth,
        )
    assert "Civic 2019" in seen[0]  # relevante
    assert "São Paulo" in seen[0]  # perfil sempre
    assert "orçamento" not in seen[0]  # irrelevante fica de fora


def test_memory_crud_api(client, auth):
    r = client.post(
        "/api/memories", json={"content": "prefere tema escuro", "kind": "profile"}, headers=auth
    )
    assert r.status_code == 201
    mid = r.json()["id"]
    r = client.patch(f"/api/memories/{mid}", json={"content": "prefere tema claro"}, headers=auth)
    assert r.json()["content"] == "prefere tema claro"
    assert client.get("/api/memories?q=tema", headers=auth).json()[0]["id"] == mid
    bad = client.post("/api/memories", json={"content": "token sk-123"}, headers=auth)
    assert bad.status_code == 422
    assert (
        client.post(
            "/api/memories", json={"content": "x", "kind": "hack"}, headers=auth
        ).status_code
        == 422
    )
    assert client.delete(f"/api/memories/{mid}", headers=auth).status_code == 204
    assert client.delete(f"/api/memories/{mid}", headers=auth).status_code == 404
    assert client.get("/api/memories").status_code == 401


def test_legacy_import_becomes_pending(db, tmp_path, monkeypatch, settings):
    data = {
        "usuario": "Lucas",
        "interesses": ["IA", "Arduino"],
        "saudacoes": ["oi"],
        "projetos": [{"nome": "Jarvis"}],
    }
    pairs = flatten_legacy(data)
    assert ("interesses", "interesses: IA, Arduino") in pairs
    assert ("projetos.nome", "projetos.nome: Jarvis") in pairs

    from jarvis_core import cli
    from jarvis_core.config import get_settings

    monkeypatch.setenv("JARVIS_DATA_DIR", str(settings.data_dir))
    get_settings.cache_clear()
    f = tmp_path / "m.json"
    f.write_text(json.dumps(data), encoding="utf-8")
    cli.main(["memory-import", str(f)])
    get_settings.cache_clear()
    with db.sessionmaker() as s:
        rows = s.query(Memory).all()
        assert rows and all(m.status == "pending" and m.source == "import" for m in rows)
        assert not any("oi" == m.content for m in rows)
