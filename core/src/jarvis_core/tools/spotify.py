"""Ferramentas do Spotify: tocar, controlar e dizer o que está tocando."""

from __future__ import annotations

import asyncio
import sys
import unicodedata
from typing import TYPE_CHECKING, Any, Literal

from pydantic import BaseModel, Field

from .base import Risk, ToolContext, ToolError, ToolSpec
from .builtin import NoArgs, _default_run

if TYPE_CHECKING:
    from ..spotify_client import SpotifyClient

VOLUME_STEP = 15
SEARCH_TYPES = {
    "auto": "track,artist,album,playlist",
    "musica": "track",
    "artista": "artist",
    "album": "album",
    "playlist": "playlist",
}
TYPE_NAMES = {"track": "música", "artist": "artista", "album": "álbum", "playlist": "playlist"}
DEVICE_ALIASES = {
    "Computer": {"mac", "macbook", "computador", "notebook"},
    "Smartphone": {"celular", "iphone", "telefone"},
    "Speaker": {"echo", "echo dot", "alexa", "caixa", "caixa de som", "caixinha"},
}


def _client(ctx: ToolContext) -> SpotifyClient:
    if ctx.spotify is None:
        raise ToolError("O Spotify não está disponível nesta instalação.")
    return ctx.spotify


def _norm(text: str) -> str:
    plain = unicodedata.normalize("NFKD", text).encode("ascii", "ignore").decode()
    return " ".join(plain.lower().split())


def _label(item: dict[str, Any]) -> str:
    artists = ", ".join(a["name"] for a in item.get("artists") or [] if a.get("name"))
    return f"{item.get('name', '?')}, de {artists}" if artists else str(item.get("name", "?"))


# ---------------------------------------------------------------- aparelho


def _match_device(devices: list[dict[str, Any]], wanted: str) -> dict[str, Any] | None:
    want = _norm(wanted)
    if not want:
        return None
    for d in devices:
        if want in _norm(d.get("name") or ""):
            return d
    # O Echo às vezes aparece com um código no lugar do nome: vale o tipo do aparelho.
    for kind, names in DEVICE_ALIASES.items():
        if want in names:
            return next((d for d in devices if d.get("type") == kind), None)
    return None


async def _open_on_mac(sp: SpotifyClient, ctx: ToolContext) -> dict[str, Any] | None:
    """Abre o app do Spotify no Mac, sem trazê-lo para a frente, e espera ele aparecer."""
    if sys.platform != "darwin" and ctx.run_command is None:
        return None
    if await (ctx.run_command or _default_run)(["open", "-g", "-a", "Spotify"]) != 0:
        return None
    for _ in range(8):
        await asyncio.sleep(ctx.spotify_poll_s)
        device = _match_device(await sp.devices(), "mac")
        if device:
            return device
    return None


async def _pick_device(sp: SpotifyClient, ctx: ToolContext, wanted: str) -> dict[str, Any]:
    devices = await sp.devices()
    if wanted:
        device = _match_device(devices, wanted)
        if device is None and _norm(wanted) in DEVICE_ALIASES["Computer"]:
            device = await _open_on_mac(sp, ctx)
        if device is None:
            names = ", ".join(str(d.get("name")) for d in devices) or "nenhum"
            raise ToolError(
                f"O Spotify não está vendo “{wanted}”. Aparelhos disponíveis: {names}. "
                "Um Echo pode só aparecer depois de tocar Spotify nele uma vez."
            )
        return device
    device = (
        _match_device(devices, sp.default_device)
        or next((d for d in devices if d.get("is_active")), None)
        or _match_device(devices, "mac")
        or await _open_on_mac(sp, ctx)
        or next(iter(devices), None)
    )
    if device is None:
        raise ToolError("Nenhum aparelho com Spotify aberto. Abra o Spotify no Mac e repita.")
    return device


# ---------------------------------------------------------------- tocar


class PlayArgs(BaseModel):
    pedido: str = Field(default="", max_length=200, description="O que tocar, ex.: Djavan")
    tipo: Literal["auto", "musica", "artista", "album", "playlist", "curtidas"] = "auto"
    onde: str = Field(default="", max_length=80, description="Aparelho, só se o usuário disser")
    na_fila: bool = Field(default=False, description="Põe a música na fila em vez de tocar já")


async def _my_playlist(sp: SpotifyClient, name: str) -> dict[str, Any] | None:
    want, partial = _norm(name), None
    for page in range(4):
        data = await sp.request("GET", "/me/playlists", {"limit": 50, "offset": page * 50})
        for p in data.get("items") or []:
            have = _norm((p or {}).get("name") or "")
            if have == want:
                return p  # type: ignore[no-any-return]
            if partial is None and have and want in have:
                partial = p
        if not data.get("next"):
            break
    return partial


async def _find(sp: SpotifyClient, query: str, kind: str) -> dict[str, Any]:
    if kind == "playlist" and (mine := await _my_playlist(sp, query)):
        return mine
    types = SEARCH_TYPES[kind]
    params = {"q": query, "type": types, "limit": 5, "best_match": "true"}
    data = await sp.request("GET", "/search", params)
    groups = {
        t: [i for i in (data.get(f"{t}s") or {}).get("items") or [] if i] for t in types.split(",")
    }
    best = [i for i in (data.get("best_match") or {}).get("items") or [] if i]
    if best and best[0].get("type") in groups and best[0].get("uri"):
        return best[0]  # type: ignore[no-any-return]
    for artist in groups.get("artist", []):
        if _norm(artist["name"]) == _norm(query):
            return artist  # type: ignore[no-any-return]
    for items in groups.values():
        if items:
            return items[0]  # type: ignore[no-any-return]
    raise ToolError(f"Não encontrei “{query}” no Spotify.")


async def _play(a: PlayArgs, ctx: ToolContext) -> dict[str, Any]:
    sp = _client(ctx)
    query = a.pedido.strip()
    body: dict[str, Any]
    if a.na_fila:
        if not query:
            raise ToolError("Falta dizer qual música pôr na fila.")
        track = await _find(sp, query, "musica")
        device = await _pick_device(sp, ctx, a.onde)
        params = {"uri": track["uri"], "device_id": device["id"]}
        await sp.request("POST", "/me/player/queue", params)
        return {"na_fila": _label(track), "aparelho": device.get("name")}
    if a.tipo == "curtidas":
        saved = (await sp.request("GET", "/me/tracks", {"limit": 50})).get("items") or []
        uris = [s["track"]["uri"] for s in saved if s.get("track")]
        if not uris:
            raise ToolError("Não há músicas curtidas nessa conta.")
        body, label, kind = {"uris": uris}, "suas músicas curtidas mais recentes", "curtidas"
    elif not query:
        raise ToolError("Falta dizer o que tocar. Para retomar, use spotify_controlar.")
    else:
        item = await _find(sp, query, a.tipo)
        is_track = item["type"] == "track"
        body = {"uris": [item["uri"]]} if is_track else {"context_uri": item["uri"]}
        label, kind = _label(item), TYPE_NAMES.get(item["type"], item["type"])
    device = await _pick_device(sp, ctx, a.onde)
    await sp.request("PUT", "/me/player/play", {"device_id": device["id"]}, body)
    sp.playing = True
    return {"tocando": label, "tipo": kind, "aparelho": device.get("name")}


# ---------------------------------------------------------------- controlar


class ControlArgs(BaseModel):
    acao: Literal[
        "pausar",
        "continuar",
        "proxima",
        "anterior",
        "aumentar",
        "diminuir",
        "volume",
        "aleatorio",
        "em_ordem",
        "transferir",
    ]
    volume: int = Field(default=-1, ge=-1, le=100, description="0 a 100, só com acao=volume")
    onde: str = Field(default="", max_length=80, description="Aparelho, só com acao=transferir")


async def _control(a: ControlArgs, ctx: ToolContext) -> dict[str, Any]:
    sp = _client(ctx)
    if a.acao == "volume":
        if a.volume < 0:
            raise ToolError("Falta dizer o volume, de 0 a 100.")
        return {"volume": await sp.change_volume(to=a.volume)}
    if a.acao in ("aumentar", "diminuir"):
        step = VOLUME_STEP if a.acao == "aumentar" else -VOLUME_STEP
        return {"volume": await sp.change_volume(by=step)}
    if a.acao == "transferir":
        if not a.onde.strip():
            raise ToolError("Falta dizer para qual aparelho passar a música.")
        device = await _pick_device(sp, ctx, a.onde)
        await sp.request("PUT", "/me/player", json={"device_ids": [device["id"]], "play": True})
        sp.playing = True
        return {"feito": "transferir", "aparelho": device.get("name")}

    state = await sp.player()
    if a.acao == "continuar":
        if not sp.playing:
            active = (state.get("device") or {}).get("id")
            device_id = active or (await _pick_device(sp, ctx, ""))["id"]
            await sp.request("PUT", "/me/player/play", {"device_id": device_id})
            sp.playing = True
        return {"feito": "continuar"}
    if not state:
        raise ToolError("Não há nada tocando no Spotify agora.")
    if a.acao == "pausar":
        if sp.playing:
            await sp.request("PUT", "/me/player/pause")
            sp.playing = False
    elif a.acao in ("aleatorio", "em_ordem"):
        on = "true" if a.acao == "aleatorio" else "false"
        await sp.request("PUT", "/me/player/shuffle", {"state": on})
    else:
        await sp.request("POST", "/me/player/" + ("next" if a.acao == "proxima" else "previous"))
        sp.playing = True
    return {"feito": a.acao}


# ---------------------------------------------------------------- o que está tocando


async def _now_playing(_: NoArgs, ctx: ToolContext) -> dict[str, Any]:
    sp = _client(ctx)
    state = await sp.player()
    item = state.get("item")
    return {
        "tocando": sp.playing,
        "musica": _label(item) if item else None,
        "album": ((item or {}).get("album") or {}).get("name"),
        "aparelho": (state.get("device") or {}).get("name"),
        "aparelhos_disponiveis": [d.get("name") for d in await sp.devices()],
    }


SPOTIFY: list[ToolSpec] = [
    ToolSpec(
        "spotify_tocar",
        "Toca no Spotify. Use sempre que pedirem música. tipo: auto, musica, artista, album, "
        "playlist ou curtidas. onde: só se disserem o aparelho (ex.: echo, mac). "
        "na_fila=true põe a música na fila.",
        PlayArgs,
        Risk.LOW,
        _play,
        30,
    ),
    ToolSpec(
        "spotify_controlar",
        "Controla a música. acao: pausar, continuar, proxima, anterior, aumentar, diminuir, "
        "volume (com volume de 0 a 100), aleatorio, em_ordem ou transferir (com onde).",
        ControlArgs,
        Risk.LOW,
        _control,
        30,
    ),
    ToolSpec(
        "spotify_tocando",
        "Diz que música está tocando no Spotify e quais aparelhos estão disponíveis.",
        NoArgs,
        Risk.LOW,
        _now_playing,
        15,
        retries=1,
    ),
]
