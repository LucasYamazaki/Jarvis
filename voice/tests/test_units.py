import wave
from pathlib import Path

import httpx
import numpy as np
import pytest
from fakes import silence, speech

from jarvis_voice.commands import is_end, is_stop, to_speakable
from jarvis_voice.core_client import CoreClient, CoreError
from jarvis_voice.endpoint import Endpointer, Event
from jarvis_voice.stt import AppleSTT, write_wav
from jarvis_voice.tts import SayTTS


def test_endpointer_start_end():
    ep = Endpointer(silence_ms=400)
    events = [ep.feed(silence()) for _ in range(5)]
    events += [ep.feed(speech()) for _ in range(5)]
    events += [ep.feed(silence()) for _ in range(6)]
    assert Event.STARTED in events and Event.ENDED in events
    assert len(ep.audio()) > 0


def test_endpointer_timeout():
    ep = Endpointer(start_timeout_ms=400)
    assert [ep.feed(silence()) for _ in range(5)][-1] == Event.TIMEOUT


def test_endpointer_ignores_single_click():
    ep = Endpointer()
    assert ep.feed(speech()) == Event.NONE
    assert ep.feed(silence()) == Event.NONE
    assert not ep.speaking


def test_commands():
    assert is_stop("Jarvis, pare") and not is_stop("para onde eu vou amanhã")
    assert not is_stop("parar música")  # vai para o Spotify
    assert is_end("tchau") and not is_end("obrigado por lembrar da reunião de ontem")
    assert to_speakable("**oi** [x](http://a)") == "oi x"


def test_write_wav(tmp_path: Path):
    p = tmp_path / "a.wav"
    write_wav(p, np.zeros(16000, dtype=np.int16))
    with wave.open(str(p)) as w:
        assert w.getframerate() == 16000 and w.getnchannels() == 1 and w.getnframes() == 16000


def test_apple_stt_command():
    cmd = AppleSTT("pt-BR").command(Path("/tmp/x.wav"))
    assert cmd == ["yap", "transcribe", "/tmp/x.wav", "--locale", "pt-BR", "--txt"]


def test_apple_stt_missing_binary():
    stt = AppleSTT(binary="nao-existe-yap")
    assert "brew install yap" in (stt.check() or "")


def test_say_command_safe_with_dash_text():
    cmd = SayTTS("Luciana", 180).command("-o /tmp/x hack")
    assert cmd == ["say", "-r", "180", "-v", "Luciana", "--", "-o /tmp/x hack"]


def test_core_client_reuses_conversation():
    calls = []

    def handler(req: httpx.Request) -> httpx.Response:
        calls.append((req.method, req.url.path))
        assert req.headers["authorization"] == "Bearer tok"
        if req.url.path == "/api/conversations":
            return httpx.Response(201, json={"id": "c1"})
        return httpx.Response(200, json={"assistant": {"content": "resposta"}})

    c = CoreClient("http://core", "tok", transport=httpx.MockTransport(handler))
    assert c.ask("a") == "resposta" and c.ask("b") == "resposta"
    assert calls.count(("POST", "/api/conversations")) == 1


def test_core_client_error_message():
    t = httpx.MockTransport(lambda r: httpx.Response(502, json={"detail": "IA fora"}))
    with pytest.raises(CoreError, match="IA fora"):
        CoreClient("http://core", "tok", transport=t).ask("oi")
