def test_voice_state_flow(client, auth):
    r = client.get("/api/voice/state", headers=auth).json()
    assert r["state"] == "offline" and r["online"] is False

    r = client.put("/api/voice/state", json={"state": "waiting_wake"}, headers=auth)
    assert r.status_code == 200 and r.json()["online"] is True
    assert client.get("/api/voice/state", headers=auth).json()["state"] == "waiting_wake"

    bad = client.put("/api/voice/state", json={"state": "hackeado"}, headers=auth)
    assert bad.status_code == 422


def test_mute_control_is_audited(client, auth):
    assert client.get("/api/voice/control", headers=auth).json() == {"muted": False}
    assert client.put("/api/voice/control", json={"muted": True}, headers=auth).json()["muted"]
    assert client.get("/api/voice/control", headers=auth).json() == {"muted": True}
    kinds = [e["kind"] for e in client.get("/api/audit", headers=auth).json()]
    assert "voice.mute" in kinds


def test_voice_requires_auth(client):
    assert client.get("/api/voice/state").status_code == 401
    assert client.put("/api/voice/control", json={"muted": True}).status_code == 401
