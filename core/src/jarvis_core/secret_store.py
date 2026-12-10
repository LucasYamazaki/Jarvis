"""Acesso a segredos.

Ordem de busca: Keychain do macOS (via ``keyring``) e, só como alternativa para
desenvolvimento e CI, variável de ambiente com o nome em maiúsculas.
Nunca registrar o valor de um segredo em log.
"""

from __future__ import annotations

import contextlib
import os

SERVICE = "jarvis"
KNOWN_SECRETS = {"gemini_api_key": "Chave do plano gratuito do Gemini (Google AI Studio)"}


def get_secret(name: str) -> str | None:
    try:
        import keyring

        value = keyring.get_password(SERVICE, name)
        if value:
            return value
    except Exception:  # keyring sem backend disponível (ex.: CI)
        pass
    return os.environ.get(name.upper()) or None


def set_secret(name: str, value: str) -> None:
    import keyring

    keyring.set_password(SERVICE, name, value)


def delete_secret(name: str) -> None:
    import keyring

    with contextlib.suppress(keyring.errors.PasswordDeleteError):
        keyring.delete_password(SERVICE, name)
