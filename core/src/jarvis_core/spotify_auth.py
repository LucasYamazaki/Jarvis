"""Login no Spotify pelo fluxo PKCE (sem Client Secret).

A sessão (Client ID, refresh token e data da autorização) fica só no Keychain. O Spotify faz o
refresh token vencer 6 meses depois do login; aí é preciso rodar ``jarvis spotify login`` de novo.
"""

from __future__ import annotations

import base64
import hashlib
import json
import secrets
import time
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from http.server import BaseHTTPRequestHandler, HTTPServer
from urllib.parse import parse_qs, urlencode, urlparse

import httpx

from .secret_store import delete_secret, get_secret, set_secret

SECRET_NAME = "spotify_session"
AUTHORIZE_URL = "https://accounts.spotify.com/authorize"
TOKEN_URL = "https://accounts.spotify.com/api/token"
CALLBACK_PORT = 8766
REDIRECT_URI = f"http://127.0.0.1:{CALLBACK_PORT}/callback"
SESSION_DAYS = 180
SCOPES = (
    "user-read-playback-state user-modify-playback-state "
    "playlist-read-private playlist-read-collaborative user-library-read"
)


class SpotifyAuthError(Exception):
    pass


@dataclass(frozen=True)
class SpotifySession:
    client_id: str
    refresh_token: str
    authorized_at: str

    @property
    def expires_on(self) -> datetime:
        return datetime.fromisoformat(self.authorized_at) + timedelta(days=SESSION_DAYS)


def load_session() -> SpotifySession | None:
    raw = get_secret(SECRET_NAME)
    if not raw:
        return None
    try:
        return SpotifySession(**json.loads(raw))
    except (ValueError, TypeError):
        return None


def save_session(session: SpotifySession) -> None:
    set_secret(SECRET_NAME, json.dumps(asdict(session)))


def clear_session() -> None:
    delete_secret(SECRET_NAME)


def new_verifier() -> str:
    return secrets.token_urlsafe(64)


def authorize_url(client_id: str, verifier: str, state: str) -> str:
    digest = hashlib.sha256(verifier.encode()).digest()
    return (
        AUTHORIZE_URL
        + "?"
        + urlencode(
            {
                "client_id": client_id,
                "response_type": "code",
                "redirect_uri": REDIRECT_URI,
                "state": state,
                "scope": SCOPES,
                "code_challenge_method": "S256",
                "code_challenge": base64.urlsafe_b64encode(digest).rstrip(b"=").decode(),
            }
        )
    )


def make_callback_server(port: int = CALLBACK_PORT) -> HTTPServer:
    """Servidor local de uso único: só recebe a volta do navegador depois do login."""

    class Handler(BaseHTTPRequestHandler):
        def do_GET(self) -> None:  # noqa: N802 (nome exigido pela biblioteca)
            url = urlparse(self.path)
            if url.path != "/callback":
                self.send_error(404)
                return
            self.server.answer = {  # type: ignore[attr-defined]
                k: v[0] for k, v in parse_qs(url.query).items()
            }
            body = b"Pronto. Pode fechar esta aba e voltar ao Terminal."
            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=utf-8")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, format: str, *args: object) -> None:
            pass  # a URL traz o código de login: nunca registrar

    return HTTPServer(("127.0.0.1", port), Handler)


def wait_for_code(server: HTTPServer, state: str, timeout_s: float = 300) -> str:
    server.timeout = 1
    deadline = time.monotonic() + timeout_s
    while time.monotonic() < deadline:
        server.handle_request()
        answer: dict[str, str] | None = getattr(server, "answer", None)
        if answer is None:
            continue
        if not secrets.compare_digest(answer.get("state", "").encode(), state.encode()):
            del server.answer  # type: ignore[attr-defined]  # não veio do nosso pedido
            continue
        if "code" not in answer:
            raise SpotifyAuthError("O acesso não foi autorizado no Spotify.")
        return answer["code"]
    raise SpotifyAuthError("O login não foi concluído a tempo. Tente de novo.")


def exchange_code(
    client_id: str, code: str, verifier: str, transport: httpx.BaseTransport | None = None
) -> SpotifySession:
    try:
        with httpx.Client(timeout=15, transport=transport) as c:
            r = c.post(
                TOKEN_URL,
                data={
                    "grant_type": "authorization_code",
                    "code": code,
                    "redirect_uri": REDIRECT_URI,
                    "client_id": client_id,
                    "code_verifier": verifier,
                },
            )
    except httpx.HTTPError as e:
        raise SpotifyAuthError("Não consegui falar com o Spotify.") from e
    if r.status_code != 200 or not r.json().get("refresh_token"):
        raise SpotifyAuthError(f"O Spotify recusou o login (HTTP {r.status_code}).")
    return SpotifySession(client_id, r.json()["refresh_token"], datetime.now(UTC).isoformat())
