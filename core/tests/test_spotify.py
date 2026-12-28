import asyncio
import json
import threading
from urllib.parse import parse_qs, urlparse

import httpx
import pytest
from fastapi.testclient import TestClient

from jarvis_core import spotify_auth as auth_mod
from jarvis_core.api import create_app
from jarvis_core.providers import ProviderResult
from jarvis_core.spotify_auth import SpotifySession
from jarvis_core.spotify_client import SpotifyClient
from jarvis_core.tools import ToolContext, ToolError
from jarvis_core.tools.spotify import ControlArgs, NoArgs, PlayArgs, _control, _now_playing, _play

MAC = {"id": "m1", "name": "MacBook Pro", "type": "Computer", "volume_percent": 60}
ECHO = {"id": "e1", "name": "3f9c0a7b", "type": "Speaker", "volume_percent": 40}
DJAVAN = {"type": "artist", "name": "Djavan", "uri": "spotify:artist:dj"}
OCEANO = {
    "type": "track",
    "name": "Oceano",
    "uri": "spotify:track:oc",
    "artists": [{"name": "Djavan"}],
}


class FakeSpotify:
    """Imita accounts.spotify.com e api.spotify.com, guardando os comandos recebidos."""

    def __init__(self) -> None:
        self.devices = [dict(MAC), dict(ECHO)]
        self.active: str | None = None
        self.is_playing = False
        self.search: dict = {"best_match": {"items": [DJAVAN]}, "tracks": {"items": [OCEANO]}}
        self.playlists: list[dict] = []
        self.valid = "acesso-1"
        self.refreshes = 0
        self.fail: dict[str, httpx.Response] = {}
        self.calls: list[tuple[str, str, dict, dict]] = []

    def device(self, id_: str | None) -> dict | None:
        return next((d for d in self.devices if d["id"] == id_), None)

    def sent(self, path: str) -> list[tuple[dict, dict]]:
        return [(q, b) for m, p, q, b in self.calls if p == path and m != "GET"]

    def __call__(self, req: httpx.Request) -> httpx.Response:
        if req.url.host == "accounts.spotify.com":
            form = {k: v[0] for k, v in parse_qs(req.content.decode()).items()}
            assert form["client_id"] == "cid" and "authorization" not in req.headers
            if form["refresh_token"] == "vencido":
                return httpx.Response(400, json={"error": "invalid_grant"})
            self.refreshes += 1
            self.valid = f"acesso-{self.refreshes}"
            return httpx.Response(
                200,
                json={"access_token": self.valid, "expires_in": 3600, "refresh_token": "novo"},
            )
        if req.headers["authorization"] != f"Bearer {self.valid}":
            return httpx.Response(401, json={"error": {"status": 401, "message": "expired"}})
        path, query = req.url.path.removeprefix("/v1"), dict(req.url.params)
        body = json.loads(req.content) if req.content else {}
        self.calls.append((req.method, path, query, body))
        if path in self.fail:
            return self.fail[path]
        if path == "/search":
            return httpx.Response(200, json=self.search)
        if path == "/me/playlists":
            return httpx.Response(200, json={"items": self.playlists, "next": None})
        if path == "/me/tracks":
            return httpx.Response(200, json={"items": [{"track": OCEANO}]})
        if path == "/me/player/devices":
            out = [{**d, "is_active": d["id"] == self.active} for d in self.devices]
            return httpx.Response(200, json={"devices": out})
        if path == "/me/player" and req.method == "GET":
            if self.active is None:
                return httpx.Response(204)
            device = self.device(self.active)
            return httpx.Response(
                200, json={"is_playing": self.is_playing, "device": device, "item": OCEANO}
            )
        if path == "/me/player/play":
            self.active, self.is_playing = query["device_id"], True
        elif path == "/me/player/pause":
            self.is_playing = False
        elif path == "/me/player/volume":
            device = self.device(query["device_id"])
            assert device is not None
            device["volume_percent"] = int(query["volume_percent"])
        return httpx.Response(200, text="ok-sem-json")


@pytest.fixture
def fake() -> FakeSpotify:
    return FakeSpotify()


@pytest.fixture
def saved() -> list[SpotifySession]:
    return [SpotifySession("cid", "antigo", "2026-12-27T00:00:00+00:00")]


@pytest.fixture
def sp(fake, saved) -> SpotifyClient:
    return SpotifyClient(
        transport=httpx.MockTransport(fake), load=lambda: saved[-1], save=saved.append
    )


@pytest.fixture
def ctx(sp) -> ToolContext:
    async def cannot_open(cmd):
        return 1

    return ToolContext([], [], run_command=cannot_open, spotify=sp, spotify_poll_s=0)


def run(coro):
    return asyncio.run(coro)


# ---------------------------------------------------------------- tocar


def test_play_artist_on_mac_by_default(ctx, fake):
    r = run(_play(PlayArgs(pedido="Djavan"), ctx))
    assert r == {"tocando": "Djavan", "tipo": "artista", "aparelho": "MacBook Pro"}
    assert fake.sent("/me/player/play") == [
        ({"device_id": "m1"}, {"context_uri": "spotify:artist:dj"})
    ]


def test_play_track_on_echo_even_with_code_as_name(ctx, fake):
    fake.search = {"tracks": {"items": [None, OCEANO]}}
    r = run(_play(PlayArgs(pedido="Oceano Djavan", tipo="musica", onde="Echo"), ctx))
    assert r["tocando"] == "Oceano, de Djavan" and r["aparelho"] == "3f9c0a7b"
    assert fake.sent("/me/player/play") == [({"device_id": "e1"}, {"uris": ["spotify:track:oc"]})]


def test_active_device_and_configured_default(ctx, sp, fake):
    fake.active = "e1"
    assert run(_play(PlayArgs(pedido="Djavan"), ctx))["aparelho"] == "3f9c0a7b"
    sp.default_device = "mac"
    assert run(_play(PlayArgs(pedido="Djavan"), ctx))["aparelho"] == "MacBook Pro"


def test_own_playlist_wins_over_search(ctx, fake):
    mine = {"type": "playlist", "name": "Treino Pesado", "uri": "spotify:playlist:x"}
    fake.playlists = [{"type": "playlist", "name": "Sono", "uri": "spotify:playlist:s"}, mine]
    assert run(_play(PlayArgs(pedido="treino", tipo="playlist"), ctx))["tocando"] == "Treino Pesado"
    assert not [c for c in fake.calls if c[1] == "/search"]


def test_liked_songs_and_queue(ctx, fake):
    assert "curtidas" in run(_play(PlayArgs(tipo="curtidas"), ctx))["tocando"]
    fake.search = {"tracks": {"items": [OCEANO]}}
    assert run(_play(PlayArgs(pedido="Oceano", na_fila=True), ctx))["na_fila"].startswith("Oceano")
    assert fake.sent("/me/player/queue")[0][0] == {"uri": "spotify:track:oc", "device_id": "m1"}


def test_opens_spotify_app_when_nothing_is_available(ctx, fake):
    fake.devices, ran = [], []

    async def open_app(cmd):
        ran.append(cmd)
        fake.devices = [dict(MAC)]
        return 0

    ctx.run_command = open_app
    assert run(_play(PlayArgs(pedido="Djavan"), ctx))["aparelho"] == "MacBook Pro"
    assert ran == [["open", "-g", "-a", "Spotify"]]


def test_clear_errors(ctx, fake):
    with pytest.raises(ToolError, match="não está vendo “tv da sala”"):
        run(_play(PlayArgs(pedido="Djavan", onde="tv da sala"), ctx))
    fake.search = {}
    with pytest.raises(ToolError, match="Não encontrei"):
        run(_play(PlayArgs(pedido="xyz"), ctx))
    fake.devices = []
    fake.search = {"best_match": {"items": [DJAVAN]}}
    with pytest.raises(ToolError, match="Abra o Spotify no Mac"):
        run(_play(PlayArgs(pedido="Djavan"), ctx))
    fake.fail["/search"] = httpx.Response(
        403, json={"error": {"status": 403, "reason": "PREMIUM_REQUIRED", "message": "x"}}
    )
    with pytest.raises(ToolError, match="Premium"):
        run(_play(PlayArgs(pedido="Djavan"), ctx))


# ---------------------------------------------------------------- controlar


def test_controls(ctx, sp, fake):
    with pytest.raises(ToolError, match="nada tocando"):
        run(_control(ControlArgs(acao="proxima"), ctx))
    fake.active, fake.is_playing = "m1", True
    run(_control(ControlArgs(acao="proxima"), ctx))
    assert len(fake.sent("/me/player/next")) == 1
    run(_control(ControlArgs(acao="pausar"), ctx))
    run(_control(ControlArgs(acao="pausar"), ctx))  # já pausada: não manda de novo
    assert len(fake.sent("/me/player/pause")) == 1 and sp.playing is False
    run(_control(ControlArgs(acao="continuar"), ctx))
    assert fake.is_playing and sp.playing
    assert run(_control(ControlArgs(acao="aumentar"), ctx)) == {"volume": 75}
    assert run(_control(ControlArgs(acao="volume", volume=30), ctx)) == {"volume": 30}
    run(_control(ControlArgs(acao="transferir", onde="alexa"), ctx))
    assert fake.sent("/me/player")[0][1] == {"device_ids": ["e1"], "play": True}
    assert run(_now_playing(NoArgs(), ctx))["musica"] == "Oceano, de Djavan"


# ---------------------------------------------------------------- acesso


def test_token_is_reused_rotated_and_renewed_after_401(ctx, fake, saved):
    run(_play(PlayArgs(pedido="Djavan"), ctx))
    assert fake.refreshes == 1 and saved[-1].refresh_token == "novo"
    assert saved[-1].authorized_at == saved[0].authorized_at  # renovar não estende os 6 meses
    fake.valid = "outro"
    run(_play(PlayArgs(pedido="Djavan"), ctx))
    assert fake.refreshes == 2


def test_not_connected_and_expired(ctx, sp, saved):
    saved.append(SpotifySession("cid", "vencido", saved[0].authorized_at))
    with pytest.raises(ToolError, match="venceu.*spotify login"):
        run(_play(PlayArgs(pedido="Djavan"), ctx))
    saved.append(None)
    with pytest.raises(ToolError, match="ainda não está conectado"):
        run(_play(PlayArgs(pedido="Djavan"), ctx))


# ---------------------------------------------------------------- volume durante a escuta


def test_music_is_lowered_while_listening(ctx, sp, fake):
    async def scene():
        fake.active, fake.is_playing = "m1", True
        await sp.on_voice_state("listening")
        await sp.on_voice_state("listening")
        assert fake.device("m1")["volume_percent"] == 15
        assert await sp.change_volume(by=15) == 75  # parte do volume real, não do reduzido
        assert fake.device("m1")["volume_percent"] == 15
        await sp.on_voice_state("waiting_wake")
        assert fake.device("m1")["volume_percent"] == 75
        fake.is_playing = False
        await sp.on_voice_state("listening")
        assert fake.device("m1")["volume_percent"] == 75

    run(scene())


def test_restore_is_retried_and_never_raises(sp, fake):
    async def scene():
        fake.active, fake.is_playing = "m1", True
        await sp.on_voice_state("listening")
        fake.fail["/me/player/volume"] = httpx.Response(500)
        await sp.on_voice_state("waiting_wake")
        fake.fail.clear()
        await sp.on_voice_state("waiting_wake")
        assert fake.device("m1")["volume_percent"] == 60

    run(scene())


# ---------------------------------------------------------------- pela API do Jarvis


class Script:
    name, model = "script", "script"

    def __init__(self, *replies: str) -> None:
        self.replies = list(replies)
        self.systems: list[str] = []

    async def chat(self, messages, system):
        self.systems.append(system)
        return ProviderResult(self.replies.pop(0), "script", "script")


def test_chat_plays_without_confirmation_and_blocks_follow_up(settings, db, auth, ctx, fake):
    call = {"name": "spotify_tocar", "args": {"pedido": "Djavan"}}
    p = Script(f"<tool>{json.dumps(call)}</tool>", "Tocando Djavan.")
    with TestClient(create_app(settings, db, p, tool_ctx=ctx)) as c:
        assert c.get("/api/voice/follow-up", headers=auth).json() == {"allowed": True}
        cid = c.post("/api/conversations", headers=auth).json()["id"]
        r = c.post(f"/api/conversations/{cid}/messages", json={"text": "toca Djavan"}, headers=auth)
        assert r.json()["assistant"]["content"] == "Tocando Djavan."
        assert c.get("/api/voice/follow-up", headers=auth).json() == {"allowed": False}
        c.put("/api/voice/state", json={"state": "listening"}, headers=auth)
        assert fake.device("m1")["volume_percent"] == 15
        fake.is_playing = False  # pausada pelo celular, sem o Jarvis saber
        assert c.get("/api/voice/follow-up", headers=auth).json() == {"allowed": True}
    assert "spotify_tocar(" in p.systems[0] and fake.sent("/me/player/play")


# ---------------------------------------------------------------- login


def test_login_callback_and_exchange():
    verifier = auth_mod.new_verifier()
    url = urlparse(auth_mod.authorize_url("cid", verifier, "estado"))
    q = {k: v[0] for k, v in parse_qs(url.query).items()}
    assert q["redirect_uri"] == "http://127.0.0.1:8766/callback"
    assert q["code_challenge_method"] == "S256" and verifier not in url.query

    server = auth_mod.make_callback_server(port=0)
    base = f"http://127.0.0.1:{server.server_port}"

    def browser():
        with httpx.Client(trust_env=False) as c:
            c.get(f"{base}/favicon.ico")
            c.get(f"{base}/callback?code=falso&state=errado")
            c.get(f"{base}/callback?code=abc&state=estado")

    t = threading.Thread(target=browser)
    t.start()
    with server:
        assert auth_mod.wait_for_code(server, "estado", timeout_s=10) == "abc"
    t.join()

    def accounts(req: httpx.Request) -> httpx.Response:
        form = parse_qs(req.content.decode())
        assert form["code_verifier"] == [verifier] and form["code"] == ["abc"]
        return httpx.Response(200, json={"access_token": "a", "refresh_token": "r"})

    s = auth_mod.exchange_code("cid", "abc", verifier, httpx.MockTransport(accounts))
    assert s.refresh_token == "r" and s.client_id == "cid"
