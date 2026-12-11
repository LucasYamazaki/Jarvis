from jarvis_core.auth import revoke_device
from jarvis_core.models import Device


def test_health_is_public(client):
    r = client.get("/api/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_requires_token(client):
    assert client.get("/api/conversations").status_code == 401
    assert client.get("/api/status").status_code == 401


def test_rejects_wrong_token(client, token):
    r = client.get("/api/conversations", headers={"Authorization": "Bearer jv_errado"})
    assert r.status_code == 401


def test_token_stored_only_as_hash(db, token):
    with db.sessionmaker() as s:
        dev = s.query(Device).one()
        assert token not in dev.token_hash
        assert len(dev.token_hash) == 64


def test_revoked_token_rejected(client, db, auth):
    assert client.get("/api/conversations", headers=auth).status_code == 200
    with db.sessionmaker() as s:
        revoke_device(s, s.query(Device).one().id)
    assert client.get("/api/conversations", headers=auth).status_code == 401
