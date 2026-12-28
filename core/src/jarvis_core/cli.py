"""Linha de comando: ``jarvis serve | pair | devices | revoke | secret | claude-login | doctor``."""

from __future__ import annotations

import argparse
import asyncio
import getpass
import os
import subprocess
import sys

from sqlalchemy import select

from . import __version__
from .auth import create_device, revoke_device
from .config import get_settings
from .db import Database
from .models import Device
from .providers import build_provider
from .secret_store import KNOWN_SECRETS, delete_secret, get_secret, set_secret
from .spotify_auth import SpotifySession


def _db() -> Database:
    s = get_settings()
    s.ensure_dirs()
    db = Database(f"sqlite:///{s.db_path}")
    db.migrate()
    return db


def cmd_serve(args: argparse.Namespace) -> None:
    import uvicorn

    from .logging_setup import setup_logging

    s = get_settings()
    setup_logging(s)
    from .api import create_app

    uvicorn.run(create_app(s), host=args.host or s.host, port=args.port or s.port)


def cmd_pair(args: argparse.Namespace) -> None:
    db = _db()
    with db.sessionmaker() as session:
        device, token = create_device(session, args.name)
    print(f"Dispositivo '{device.name}' pareado (id {device.id}).")
    print("Token (aparece só agora; cole na tela de login do Jarvis):")
    print(token)


def cmd_devices(_: argparse.Namespace) -> None:
    db = _db()
    with db.sessionmaker() as session:
        for d in session.scalars(select(Device).order_by(Device.created_at)):
            state = "revogado" if d.revoked_at else "ativo"
            print(f"{d.id}  {d.name:<20} {state:<9} visto: {d.last_seen_at or '-'}")


def cmd_revoke(args: argparse.Namespace) -> None:
    db = _db()
    with db.sessionmaker() as session:
        ok = revoke_device(session, args.id)
    print("Revogado." if ok else "Dispositivo não encontrado.")
    sys.exit(0 if ok else 1)


def cmd_secret(args: argparse.Namespace) -> None:
    if args.name not in KNOWN_SECRETS:
        print(f"Segredo desconhecido. Opções: {', '.join(KNOWN_SECRETS)}")
        sys.exit(1)
    if args.action == "set":
        value = getpass.getpass(f"{KNOWN_SECRETS[args.name]}: ").strip()
        if not value:
            print("Nada cadastrado.")
            sys.exit(1)
        set_secret(args.name, value)
        print("Guardado no Keychain.")
    elif args.action == "delete":
        delete_secret(args.name)
        print("Removido.")
    else:
        print("cadastrado" if get_secret(args.name) else "não cadastrado")


def cmd_claude_login(_: argparse.Namespace) -> None:
    """Abre o login oficial da Anthropic; a credencial fica com o Claude Code, não com o Jarvis."""
    from .providers.claude import CLI_ENV, cli_path

    cli = cli_path()
    if cli is None:
        print("Não encontrei o programa do Claude. Rode: uv sync")
        sys.exit(1)
    code = subprocess.run(
        [cli, "auth", "login", "--claudeai"], env={**os.environ, **CLI_ENV}
    ).returncode
    sys.exit(code)


def cmd_memory_import(args: argparse.Namespace) -> None:
    """Importa o JSON do protótipo antigo como SUGESTÕES para revisar no painel."""
    import json
    from pathlib import Path

    from .memory import MemoryStore, flatten_legacy

    data = json.loads(Path(args.path).read_text(encoding="utf-8"))
    db = _db()
    added = skipped = 0
    with db.sessionmaker() as session:
        store = MemoryStore(session)
        for subject, content in flatten_legacy(data):
            if subject.startswith("saudacoes"):
                continue
            try:
                store.add(
                    content,
                    source="import",
                    kind="profile",
                    subject=subject[:100],
                    status="pending",
                )
                added += 1
            except ValueError:
                skipped += 1
    print(f"{added} sugestões importadas ({skipped} ignoradas por segurança).")
    print("Revise em Memória → Sugestões: aceite o que estiver certo e apague o resto.")


def cmd_spotify(args: argparse.Namespace) -> None:
    from . import spotify_auth as auth
    from .spotify_client import SpotifyClient
    from .tools import ToolError

    session = auth.load_session()
    if args.action == "logout":
        auth.clear_session()
        print("Spotify desconectado deste Mac.")
        return
    if args.action == "login":
        session = _spotify_login(session.client_id if session else "")
    if session is None:
        print("Spotify não conectado. Rode: uv run jarvis spotify login")
        sys.exit(1)
    print(f"Spotify conectado. O login vale até {session.expires_on.astimezone():%d/%m/%Y}.")
    try:
        devices = asyncio.run(SpotifyClient().devices())
    except ToolError as e:
        print(e.message)
        sys.exit(1)
    print(
        "Aparelhos disponíveis agora:" if devices else "Nenhum aparelho com Spotify aberto agora."
    )
    for d in devices:
        print(f"  {d.get('name')} ({d.get('type')})")


def _spotify_login(saved_client_id: str) -> SpotifySession:
    import secrets
    import webbrowser

    from . import spotify_auth as auth

    hint = " (Enter mantém o atual)" if saved_client_id else ""
    client_id = input(f"Client ID do app no Spotify{hint}: ").strip() or saved_client_id
    if not client_id.isalnum():
        print("Client ID inválido. Copie o código em developer.spotify.com/dashboard")
        sys.exit(1)
    verifier, state = auth.new_verifier(), secrets.token_urlsafe(24)
    url = auth.authorize_url(client_id, verifier, state)
    try:
        with auth.make_callback_server() as server:
            print("Abrindo o Spotify no navegador. Se não abrir, acesse:")
            print(url)
            webbrowser.open(url)
            code = auth.wait_for_code(server, state)
        session = auth.exchange_code(client_id, code, verifier)
    except auth.SpotifyAuthError as e:
        print(e)
        sys.exit(1)
    except OSError:
        print(f"A porta {auth.CALLBACK_PORT} está ocupada. Feche o outro login e repita.")
        sys.exit(1)
    auth.save_session(session)
    return session


def cmd_doctor(_: argparse.Namespace) -> None:
    s = get_settings()
    print(f"Jarvis {__version__}")
    print(f"Dados: {s.data_dir}")
    for name in ("claude", "ollama", "gemini"):
        h = asyncio.run(build_provider(s, name).health())
        mark = "OK " if h.ok else "-- "
        print(f"{mark} {name:<7} {h.model:<22} {h.detail}")
    print(f"Provedor padrão: {s.provider}")


def main(argv: list[str] | None = None) -> None:
    p = argparse.ArgumentParser(prog="jarvis", description="Núcleo do Jarvis")
    sub = p.add_subparsers(dest="cmd", required=True)

    sp = sub.add_parser("serve", help="inicia a API e a interface web")
    sp.add_argument("--host")
    sp.add_argument("--port", type=int)
    sp.set_defaults(fn=cmd_serve)

    sp = sub.add_parser("pair", help="cria um token para um dispositivo")
    sp.add_argument("name")
    sp.set_defaults(fn=cmd_pair)

    sub.add_parser("devices", help="lista dispositivos").set_defaults(fn=cmd_devices)

    sp = sub.add_parser("revoke", help="revoga um dispositivo")
    sp.add_argument("id")
    sp.set_defaults(fn=cmd_revoke)

    sp = sub.add_parser("secret", help="gerencia chaves no Keychain")
    sp.add_argument("action", choices=["set", "delete", "status"])
    sp.add_argument("name")
    sp.set_defaults(fn=cmd_secret)

    sp = sub.add_parser("spotify", help="conecta a conta do Spotify")
    sp.add_argument("action", choices=["login", "status", "logout"])
    sp.set_defaults(fn=cmd_spotify)

    sp = sub.add_parser("memory-import", help="importa jarvis_memory.json antigo como sugestões")
    sp.add_argument("path")
    sp.set_defaults(fn=cmd_memory_import)

    sub.add_parser("claude-login", help="entra na sua conta do Claude (plano Pro)").set_defaults(
        fn=cmd_claude_login
    )

    sub.add_parser("doctor", help="verifica provedores e configuração").set_defaults(fn=cmd_doctor)

    args = p.parse_args(argv)
    args.fn(args)


if __name__ == "__main__":
    main()
