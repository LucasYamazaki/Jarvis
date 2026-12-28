"""Cliente da API do núcleo: o serviço de voz é só mais um dispositivo pareado."""

from __future__ import annotations

import contextlib
import time

import httpx


class CoreError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message = message


class CoreClient:
    def __init__(
        self,
        base_url: str,
        token: str,
        new_after_s: float = 600,
        transport: httpx.BaseTransport | None = None,
    ) -> None:
        self.http = httpx.Client(
            base_url=base_url.rstrip("/"),
            headers={"Authorization": f"Bearer {token}"},
            timeout=120,
            transport=transport,
        )
        self.new_after_s = new_after_s
        self._conv: str | None = None
        self._last = 0.0

    def _req(self, method: str, url: str, **kw: object) -> httpx.Response:
        try:
            r = self.http.request(method, url, **kw)  # type: ignore[arg-type]
        except httpx.HTTPError as e:
            raise CoreError("Não consegui falar com o núcleo do Jarvis.") from e
        if r.status_code >= 400:
            try:
                detail = r.json().get("detail", "")
            except ValueError:
                detail = ""
            raise CoreError(detail or f"Erro {r.status_code} no núcleo.")
        return r

    def ask(self, text: str) -> str:
        now = time.monotonic()
        if self._conv is None or now - self._last > self.new_after_s:
            self._conv = self._req("POST", "/api/conversations").json()["id"]
        self._last = now
        r = self._req("POST", f"/api/conversations/{self._conv}/messages", json={"text": text})
        return str(r.json()["assistant"]["content"])

    def report(self, state: str, detail: str = "") -> None:
        # O estado é informativo: uma falha aqui não derruba o serviço.
        with contextlib.suppress(CoreError):
            self._req("PUT", "/api/voice/state", json={"state": state, "detail": detail})

    def follow_up(self) -> bool:
        """Se vale continuar ouvindo sem a palavra-chave (não, quando há música tocando)."""
        try:
            return bool(self._req("GET", "/api/voice/follow-up").json().get("allowed", True))
        except CoreError:
            return True

    def muted(self) -> bool:
        try:
            return bool(self._req("GET", "/api/voice/control").json().get("muted", False))
        except CoreError:
            return False
