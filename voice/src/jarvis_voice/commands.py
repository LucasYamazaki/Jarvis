"""Comandos de controle falados (mesma regra da interface web)."""

from __future__ import annotations

import re

STOP_WORDS = {"pare", "para", "parar", "espera", "cancela", "cancelar", "silêncio", "chega"}
# "parar música" é pedido para o Spotify, não ordem de silêncio para o Jarvis.
MUSIC_WORDS = {"música", "musica", "som", "spotify"}
END_PHRASES = ("obrigado", "obrigada", "valeu", "tchau", "encerrar", "encerra", "até mais")


def _words(text: str) -> list[str]:
    return [w for w in re.sub(r"[.,!?;:]", " ", text.lower()).split() if w != "jarvis"]


def is_stop(text: str) -> bool:
    w = _words(text)
    if MUSIC_WORDS & set(w):
        return False
    return 0 < len(w) <= 2 and any(x in STOP_WORDS for x in w)


def is_end(text: str) -> bool:
    t = " ".join(_words(text))
    return len(t.split()) <= 3 and any(t == p or t.startswith(p + " ") for p in END_PHRASES)


def to_speakable(md: str) -> str:
    t = re.sub(r"```.*?```", " (bloco de código omitido) ", md, flags=re.S)
    t = re.sub(r"`([^`]+)`", r"\1", t)
    t = re.sub(r"\[([^\]]+)\]\([^)]+\)", r"\1", t)
    t = re.sub(r"https?://\S+", "link", t)
    t = re.sub(r"^#{1,6}\s+", "", t, flags=re.M)
    t = re.sub(r"^\s*[-•]\s+", "", t, flags=re.M)
    t = re.sub(r"[*_~>#]", "", t)
    return re.sub(r"\s+", " ", t).strip()
