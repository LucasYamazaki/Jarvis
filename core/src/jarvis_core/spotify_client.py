"""Cliente da Web API do Spotify: token, aparelhos e volume durante a escuta."""

from __future__ import annotations

import asyncio
import contextlib
import logging
import time
from collections.abc import Callable
from dataclasses import replace
from typing import Any

import httpx

from .spotify_auth import TOKEN_URL, SpotifySession, load_session, save_session
from .tools.base import ToolError

log = logging.getLogger(__name__)

API = "https://api.spotify.com/v1"
LOGIN_HINT = "No Mac, na pasta core, rode: uv run jarvis spotify login"
DUCK_PERCENT = 15
MAX_RESTORE_TRIES = 3


class SpotifyClient:
    def __init__(
        self,
        default_device: str = "",
        transport: httpx.AsyncBaseTransport | None = None,
        load: Callable[[], SpotifySession | None] = load_session,
        save: Callable[[SpotifySession], None] = save_session,
    ) -> None:
        self.default_device = default_device
        self.transport = transport
        self._load, self._save = load, save
        self._access = ""
        self._access_until = 0.0
        self._token_lock = asyncio.Lock()
        self._volume_lock = asyncio.Lock()
        # (aparelho, volume a devolver) enquanto a música está baixa para o Jarvis ouvir.
        self._ducked: tuple[str, int] | None = None
        self._restore_tries = 0
        self.playing = False  # último estado conhecido, sem consultar a rede

    # ------------------------------------------------------------------ acesso
    def _http(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(timeout=10, transport=self.transport)

    async def _token(self, rejected: str = "") -> str:
        async with self._token_lock:  # o refresh token pode ser trocado: um pedido por vez
            if self._access and self._access != rejected and time.monotonic() < self._access_until:
                return self._access
            session = await asyncio.to_thread(self._load)
            if session is None:
                raise ToolError(f"O Spotify ainda não está conectado. {LOGIN_HINT}")
            async with self._http() as c:
                r = await c.post(
                    TOKEN_URL,
                    data={
                        "grant_type": "refresh_token",
                        "refresh_token": session.refresh_token,
                        "client_id": session.client_id,
                    },
                )
            if r.status_code in (400, 401):
                raise ToolError(f"O login do Spotify venceu ou foi revogado. {LOGIN_HINT}")
            if r.status_code != 200:
                raise ToolError("O Spotify não renovou o acesso agora. Tente de novo.")
            data = r.json()
            self._access = data["access_token"]
            self._access_until = time.monotonic() + int(data.get("expires_in", 3600)) - 60
            new = data.get("refresh_token")
            if new and new != session.refresh_token:
                await asyncio.to_thread(self._save, replace(session, refresh_token=new))
            return self._access

    async def request(
        self,
        method: str,
        path: str,
        params: dict[str, Any] | None = None,
        json: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        try:
            token = await self._token()
            async with self._http() as c:
                for attempt in range(2):
                    r = await c.request(
                        method,
                        API + path,
                        params=params,
                        json=json,
                        headers={"Authorization": f"Bearer {token}"},
                    )
                    if r.status_code != 401 or attempt:
                        break
                    token = await self._token(rejected=token)
        except httpx.HTTPError as e:
            raise ToolError("Não consegui falar com o Spotify. A internet está ok?") from e
        try:
            body = r.json() if r.content else {}
        except ValueError:  # alguns comandos do player respondem texto solto
            body = {}
        if not isinstance(body, dict):
            body = {}
        if r.status_code >= 400:
            raise _error(r, body)
        return body

    # ------------------------------------------------------------------ player
    async def player(self) -> dict[str, Any]:
        """Estado atual, ou {} se nenhum aparelho estiver em uso."""
        state = await self.request("GET", "/me/player")
        self.playing = bool(state.get("is_playing"))
        return state

    async def still_playing(self) -> bool:
        """Confere na rede só se a última notícia era de música tocando."""
        if self.playing:
            with contextlib.suppress(ToolError):
                await self.player()
        return self.playing

    async def devices(self) -> list[dict[str, Any]]:
        found = (await self.request("GET", "/me/player/devices")).get("devices") or []
        return [d for d in found if d.get("id") and not d.get("is_restricted")]

    async def _put_volume(self, percent: int, device_id: str) -> None:
        params = {"volume_percent": percent, "device_id": device_id}
        await self.request("PUT", "/me/player/volume", params=params)

    async def change_volume(self, *, to: int | None = None, by: int = 0) -> int:
        async with self._volume_lock:
            device = (await self.player()).get("device") or {}
            if not device.get("id"):
                raise ToolError("Não há nenhum aparelho tocando Spotify agora.")
            if device.get("supports_volume") is False:
                raise ToolError(f"O Spotify não controla o volume de “{device.get('name')}”.")
            ducked = self._ducked is not None and self._ducked[0] == device["id"]
            current = self._ducked[1] if ducked and self._ducked else device["volume_percent"] or 0
            target = max(0, min(100, current + by if to is None else to))
            if ducked:
                self._ducked = (device["id"], target)  # vale assim que a escuta terminar
            else:
                await self._put_volume(target, device["id"])
            return target

    # ------------------------------------------------------------------ escuta
    async def on_voice_state(self, state: str) -> None:
        """Abaixa a música enquanto o Jarvis ouve e devolve o volume no fim da conversa."""
        try:
            async with self._volume_lock:
                if state == "listening" and self._ducked is None:
                    await self._duck()
                elif state in ("waiting_wake", "mic_off") and self._ducked is not None:
                    await self._restore()
        except ToolError as e:
            log.info("volume do Spotify não ajustado: %s", e.message)

    async def _duck(self) -> None:
        if await asyncio.to_thread(self._load) is None:
            return
        state = await self.player()
        device = state.get("device") or {}
        volume = device.get("volume_percent") or 0
        if not self.playing or not device.get("id") or volume <= DUCK_PERCENT:
            return
        if device.get("supports_volume") is False or device.get("is_restricted"):
            return
        await self._put_volume(DUCK_PERCENT, device["id"])
        self._ducked, self._restore_tries = (device["id"], volume), 0

    async def _restore(self) -> None:
        assert self._ducked is not None
        device_id, volume = self._ducked
        self._restore_tries += 1
        try:
            await self._put_volume(volume, device_id)
        except ToolError:
            # O serviço de voz repete o estado a cada 10 s, então há nova tentativa.
            if self._restore_tries < MAX_RESTORE_TRIES:
                raise
        self._ducked = None


def _error(r: httpx.Response, body: dict[str, Any]) -> ToolError:
    err = body.get("error")
    err = err if isinstance(err, dict) else {}
    reason, message = str(err.get("reason", "")), str(err.get("message", "")).lower()
    if r.status_code == 401 or "scope" in message:
        return ToolError(f"O Spotify não aceitou o login atual. {LOGIN_HINT}")
    if reason == "PREMIUM_REQUIRED" or "premium" in message:
        return ToolError("O Spotify só permite esse controle em contas Premium.")
    if r.status_code == 404:
        return ToolError("O Spotify não encontrou o aparelho ou a música. Abra o app e repita.")
    if r.status_code == 429:
        return ToolError("O Spotify pediu para esperar: muitos comandos seguidos.")
    if r.status_code == 403:
        return ToolError("O Spotify recusou esse comando no aparelho atual.")
    return ToolError(f"O Spotify respondeu com erro {r.status_code}.")
