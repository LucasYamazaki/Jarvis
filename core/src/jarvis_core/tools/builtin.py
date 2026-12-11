"""Ferramentas iniciais (Fase 5). Todas gratuitas e sem chave de API.

Nada de terminal livre: cada ação é específica, validada e limitada.
"""

from __future__ import annotations

import asyncio
import html
import ipaddress
import re
import socket
import sys
from datetime import datetime
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from pydantic import BaseModel, Field

from .base import Risk, ToolContext, ToolError, ToolSpec

# ---------------------------------------------------------------- data e hora


class NoArgs(BaseModel):
    pass


async def _now(_: NoArgs, ctx: ToolContext) -> dict[str, Any]:
    now = datetime.now(ZoneInfo(ctx.timezone))
    dias = ["segunda", "terça", "quarta", "quinta", "sexta", "sábado", "domingo"]
    return {
        "data": now.strftime("%d/%m/%Y"),
        "hora": now.strftime("%H:%M"),
        "dia_da_semana": dias[now.weekday()],
        "fuso": ctx.timezone,
    }


# ---------------------------------------------------------------- clima (Open-Meteo)

WMO = {
    0: "céu limpo",
    1: "predominantemente limpo",
    2: "parcialmente nublado",
    3: "nublado",
    45: "neblina",
    48: "neblina",
    51: "garoa fraca",
    53: "garoa",
    55: "garoa forte",
    61: "chuva fraca",
    63: "chuva",
    65: "chuva forte",
    80: "pancadas de chuva",
    81: "pancadas de chuva",
    82: "pancadas fortes",
    95: "trovoadas",
    96: "trovoadas com granizo",
    99: "trovoadas com granizo",
}


class WeatherArgs(BaseModel):
    cidade: str = Field(min_length=2, max_length=80, description="Nome da cidade")
    dias: int = Field(default=1, ge=1, le=7)


async def _weather(a: WeatherArgs, ctx: ToolContext) -> dict[str, Any]:
    async with ctx.http() as c:
        g = await c.get(
            "https://geocoding-api.open-meteo.com/v1/search",
            params={"name": a.cidade, "count": 1, "language": "pt"},
        )
        g.raise_for_status()
        res = g.json().get("results") or []
        if not res:
            raise ToolError(f"Não encontrei a cidade “{a.cidade}”.")
        place = res[0]
        f = await c.get(
            "https://api.open-meteo.com/v1/forecast",
            params={
                "latitude": place["latitude"],
                "longitude": place["longitude"],
                "current": "temperature_2m,weather_code,wind_speed_10m",
                "daily": "temperature_2m_max,temperature_2m_min,"
                "precipitation_probability_max,weather_code",
                "timezone": "auto",
                "forecast_days": a.dias,
            },
        )
        f.raise_for_status()
        d = f.json()
    daily = d.get("daily", {})
    dias = [
        {
            "data": daily["time"][i],
            "min": daily["temperature_2m_min"][i],
            "max": daily["temperature_2m_max"][i],
            "chance_chuva_%": daily["precipitation_probability_max"][i],
            "condicao": WMO.get(daily["weather_code"][i], "?"),
        }
        for i in range(len(daily.get("time", [])))
    ]
    cur = d.get("current", {})
    return {
        "local": f"{place['name']}, {place.get('admin1', '')}, {place.get('country', '')}",
        "agora": {
            "temperatura_c": cur.get("temperature_2m"),
            "condicao": WMO.get(cur.get("weather_code", -1), "?"),
            "vento_kmh": cur.get("wind_speed_10m"),
        },
        "previsao": dias,
        "fonte": "https://open-meteo.com",
    }


# ---------------------------------------------------------------- Wikipédia


class SearchArgs(BaseModel):
    consulta: str = Field(min_length=2, max_length=200)


async def _wikipedia(a: SearchArgs, ctx: ToolContext) -> dict[str, Any]:
    async with ctx.http() as c:
        s = await c.get(
            "https://pt.wikipedia.org/w/api.php",
            params={
                "action": "query",
                "list": "search",
                "srsearch": a.consulta,
                "srlimit": 3,
                "format": "json",
            },
        )
        s.raise_for_status()
        hits = s.json().get("query", {}).get("search", [])
        if not hits:
            return {"resultados": [], "observacao": "Nada encontrado na Wikipédia."}
        out = []
        for h in hits[:2]:
            title = h["title"]
            r = await c.get(
                "https://pt.wikipedia.org/api/rest_v1/page/summary/" + title.replace(" ", "_")
            )
            if r.status_code == 200:
                j = r.json()
                out.append(
                    {
                        "titulo": title,
                        "resumo": j.get("extract", "")[:1200],
                        "fonte": j.get("content_urls", {}).get("desktop", {}).get("page", ""),
                    }
                )
    return {"resultados": out}


# ---------------------------------------------------------------- ler página


class PageArgs(BaseModel):
    url: str = Field(max_length=500)


def _public_http_url(url: str) -> str:
    p = urlparse(url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ToolError("Só leio endereços http(s).")
    try:
        infos = socket.getaddrinfo(p.hostname, None)
    except socket.gaierror as e:
        raise ToolError("Não encontrei esse endereço.") from e
    for info in infos:
        ip = ipaddress.ip_address(info[4][0])
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved:
            raise ToolError("Por segurança, não acesso endereços da rede local.")
    return url


def html_to_text(raw: str) -> str:
    raw = re.sub(r"(?is)<(script|style|noscript|svg|head).*?</\1>", " ", raw)
    raw = re.sub(r"(?i)<br\s*/?>|</p>|</h\d>|</li>", "\n", raw)
    raw = re.sub(r"<[^>]+>", " ", raw)
    raw = html.unescape(raw)
    return re.sub(r"[ \t]+", " ", re.sub(r"\n\s*\n+", "\n", raw)).strip()


async def _read_page(a: PageArgs, ctx: ToolContext) -> dict[str, Any]:
    url = a.url if ctx.transport else await asyncio.to_thread(_public_http_url, a.url)
    async with ctx.http() as c:
        r = await c.get(url)
    if r.status_code >= 400:
        raise ToolError(f"A página respondeu com erro {r.status_code}.")
    ctype = r.headers.get("content-type", "")
    if "html" not in ctype and "text" not in ctype:
        raise ToolError("Esse endereço não é uma página de texto.")
    text = html_to_text(r.text)
    return {"url": str(r.url), "texto": text[:6000], "truncado": len(text) > 6000}


# ---------------------------------------------------------------- arquivos


def _resolve_inside(path: str, ctx: ToolContext) -> Path:
    if not ctx.allowed_dirs:
        raise ToolError("Nenhuma pasta autorizada. Configure JARVIS_ALLOWED_DIRS.")
    base = ctx.allowed_dirs[0]
    p = Path(path).expanduser()
    p = (p if p.is_absolute() else base / p).resolve()
    for d in ctx.allowed_dirs:
        d = d.resolve()
        if p == d or d in p.parents:
            return p
    raise ToolError("Essa pasta não está autorizada para o Jarvis.")


class ListArgs(BaseModel):
    pasta: str = Field(default="", max_length=300, description="Subpasta da pasta autorizada")


async def _list_files(a: ListArgs, ctx: ToolContext) -> dict[str, Any]:
    d = _resolve_inside(a.pasta or str(ctx.allowed_dirs[0]), ctx)
    if not d.is_dir():
        raise ToolError("Pasta não encontrada.")
    items = sorted(d.iterdir(), key=lambda x: (not x.is_dir(), x.name.lower()))
    return {
        "pasta": str(d),
        "itens": [
            {
                "nome": x.name,
                "tipo": "pasta" if x.is_dir() else "arquivo",
                "tamanho_kb": None if x.is_dir() else round(x.stat().st_size / 1024, 1),
            }
            for x in items[:100]
            if not x.name.startswith(".")
        ],
    }


class FindArgs(BaseModel):
    nome: str = Field(min_length=1, max_length=100, description="Parte do nome do arquivo")


async def _find_files(a: FindArgs, ctx: ToolContext) -> dict[str, Any]:
    needle = a.nome.lower()
    found: list[str] = []
    for d in ctx.allowed_dirs:
        for p in d.rglob("*"):
            if len(found) >= 30:
                break
            if needle in p.name.lower() and not any(x.startswith(".") for x in p.parts):
                found.append(str(p))
    return {"encontrados": found}


class NoteArgs(BaseModel):
    nome: str = Field(min_length=1, max_length=80, description="Nome do arquivo, sem pasta")
    conteudo: str = Field(min_length=1, max_length=20000)


async def _create_note(a: NoteArgs, ctx: ToolContext) -> dict[str, Any]:
    name = re.sub(r"[^\w\-. ]", "", a.nome).strip().strip(".")
    if not name:
        raise ToolError("Nome de arquivo inválido.")
    if not name.lower().endswith((".md", ".txt")):
        name += ".md"
    path = _resolve_inside(name, ctx)
    if path.exists():
        raise ToolError(f"Já existe um arquivo “{name}”. Não sobrescrevo arquivos.")
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("x", encoding="utf-8") as f:  # "x" = nunca sobrescreve
        f.write(a.conteudo)
    return {"criado": str(path), "bytes": path.stat().st_size}


# ---------------------------------------------------------------- Mac: abrir app/site


async def _default_run(cmd: list[str]) -> int:
    proc = await asyncio.create_subprocess_exec(
        *cmd, stdout=asyncio.subprocess.DEVNULL, stderr=asyncio.subprocess.DEVNULL
    )
    return await proc.wait()


class AppArgs(BaseModel):
    app: str = Field(min_length=1, max_length=60)


async def _open_app(a: AppArgs, ctx: ToolContext) -> dict[str, Any]:
    allowed = {x.lower(): x for x in ctx.allowed_apps}
    name = allowed.get(a.app.strip().lower())
    if name is None:
        raise ToolError(
            f"“{a.app}” não está na lista de apps permitidos: " + ", ".join(ctx.allowed_apps)
        )
    if sys.platform != "darwin" and ctx.run_command is None:
        raise ToolError("Abrir apps só funciona no Mac.")
    code = await (ctx.run_command or _default_run)(["open", "-a", name])
    if code != 0:
        raise ToolError(f"O macOS não conseguiu abrir “{name}”.")
    return {"aberto": name}


class UrlArgs(BaseModel):
    url: str = Field(max_length=500)


async def _open_url(a: UrlArgs, ctx: ToolContext) -> dict[str, Any]:
    p = urlparse(a.url)
    if p.scheme not in ("http", "https") or not p.hostname:
        raise ToolError("Só abro endereços http(s).")
    if sys.platform != "darwin" and ctx.run_command is None:
        raise ToolError("Abrir sites só funciona no Mac.")
    code = await (ctx.run_command or _default_run)(["open", a.url])
    if code != 0:
        raise ToolError("O macOS não conseguiu abrir o endereço.")
    return {"aberto": a.url}


BUILTIN: list[ToolSpec] = [
    ToolSpec("data_hora", "Data, hora e dia da semana atuais.", NoArgs, Risk.LOW, _now, 2),
    ToolSpec(
        "clima",
        "Tempo agora e previsão (até 7 dias) de uma cidade, via Open-Meteo.",
        WeatherArgs,
        Risk.LOW,
        _weather,
        15,
        retries=1,
    ),
    ToolSpec(
        "wikipedia",
        "Busca e resume artigos da Wikipédia em português, com link.",
        SearchArgs,
        Risk.LOW,
        _wikipedia,
        15,
        retries=1,
    ),
    ToolSpec(
        "ler_pagina",
        "Lê o texto de uma página da web (endereço dado pelo usuário).",
        PageArgs,
        Risk.LOW,
        _read_page,
        20,
        retries=1,
    ),
    ToolSpec(
        "listar_arquivos",
        "Lista arquivos de uma pasta autorizada.",
        ListArgs,
        Risk.LOW,
        _list_files,
        5,
    ),
    ToolSpec(
        "buscar_arquivos",
        "Procura arquivos pelo nome nas pastas autorizadas.",
        FindArgs,
        Risk.LOW,
        _find_files,
        10,
    ),
    ToolSpec(
        "criar_nota",
        "Cria um arquivo .md/.txt NOVO na pasta autorizada (nunca sobrescreve).",
        NoteArgs,
        Risk.MEDIUM,
        _create_note,
        5,
    ),
    ToolSpec(
        "abrir_app",
        "Abre um aplicativo permitido no Mac.",
        AppArgs,
        Risk.MEDIUM,
        _open_app,
        10,
        mac_only=True,
    ),
    ToolSpec(
        "abrir_site",
        "Abre um endereço da web no navegador do Mac.",
        UrlArgs,
        Risk.MEDIUM,
        _open_url,
        10,
        mac_only=True,
    ),
]
