"""Máquina de estados do modo mãos-livres.

Aguardando palavra-chave → Ouvindo → Processando → Falando → (continuidade) → ...

Regras da spec: palavra-chave local; nenhum áudio gravado; dizer "Jarvis" enquanto ele fala
interrompe na hora; falhas viram aviso claro, nunca resposta inventada.
"""

from __future__ import annotations

import logging
import time
from collections.abc import Callable
from enum import StrEnum

import numpy as np

from .commands import is_end, is_stop, to_speakable
from .core_client import CoreClient, CoreError
from .endpoint import Endpointer, Event
from .mic import Mic
from .stt import STT, STTError
from .tts import TTS
from .wake import WakeDetector

log = logging.getLogger(__name__)


class State(StrEnum):
    MUTED = "mic_off"
    WAITING = "waiting_wake"
    LISTENING = "listening"
    PROCESSING = "processing"
    SPEAKING = "speaking"
    ERROR = "error"


class VoiceAgent:
    def __init__(
        self,
        mic: Mic,
        wake: WakeDetector,
        stt: STT,
        tts: TTS,
        core: CoreClient,
        *,
        start_timeout_s: float = 6,
        follow_up_s: float = 6,
        silence_ms: int = 900,
        max_utterance_s: float = 20,
        on_wake: Callable[[], None] | None = None,
        control_every_s: float = 1.0,
    ) -> None:
        self.mic, self.wake, self.stt, self.tts, self.core = mic, wake, stt, tts, core
        self.start_timeout_s = start_timeout_s
        self.follow_up_s = follow_up_s
        self.silence_ms = silence_ms
        self.max_utterance_s = max_utterance_s
        self.on_wake = on_wake or (lambda: None)
        self.control_every_s = control_every_s
        self.state = State.WAITING
        self.running = True
        self._last_control = 0.0
        self._last_report = 0.0

    # ---- estado -------------------------------------------------------------
    def set_state(self, st: State, detail: str = "") -> None:
        if st != self.state or detail:
            log.info("estado: %s %s", st.value, detail)
        self.state = st
        self._last_report = time.monotonic()
        self.core.report(st.value, detail)

    def _check_muted(self) -> bool:
        now = time.monotonic()
        if now - self._last_control < self.control_every_s:
            return self.state == State.MUTED
        self._last_control = now
        return self.core.muted()

    # ---- laço principal -----------------------------------------------------
    def run(self, max_iterations: int | None = None) -> None:
        n = 0
        self.set_state(State.WAITING)
        while self.running and (max_iterations is None or n < max_iterations):
            n += 1
            self.step()
        self.tts.stop()
        self.mic.close()

    def step(self) -> None:
        if self._check_muted():
            if self.state != State.MUTED:
                self.tts.stop()
                self.mic.close()
                self.set_state(State.MUTED)
            time.sleep(0.05)
            return
        if not self.mic.is_open:
            self.mic.open()
            self.wake.reset()
            self.set_state(State.WAITING)
        if time.monotonic() - self._last_report > 10:  # sinal de vida para a interface
            self.set_state(self.state)
        frame = self.mic.read()
        if self.wake.detect(frame):
            self.on_wake()
            self.conversation(self.start_timeout_s)

    def conversation(self, first_timeout_s: float) -> None:
        """Um ou mais turnos seguidos; volta a aguardar a palavra-chave ao fim."""
        timeout = first_timeout_s
        while self.running:
            audio = self.listen(timeout)
            if audio is None:
                break
            keep_going = self.turn(audio)
            if not keep_going:
                break
            timeout = self.follow_up_s
        self.wake.reset()
        self.set_state(State.WAITING)

    def listen(self, timeout_s: float) -> np.ndarray | None:
        self.set_state(State.LISTENING)
        ep = Endpointer(
            start_timeout_ms=int(timeout_s * 1000),
            silence_ms=self.silence_ms,
            max_ms=int(self.max_utterance_s * 1000),
        )
        while self.running:
            ev = ep.feed(self.mic.read())
            if ev == Event.TIMEOUT:
                return None
            if ev in (Event.ENDED, Event.TOO_LONG):
                return ep.audio()
        return None

    def turn(self, audio: np.ndarray) -> bool:
        """Processa uma fala. Retorna True se a conversa continua."""
        self.set_state(State.PROCESSING)
        try:
            text = self.stt.transcribe(audio)
        except STTError as e:
            self.say_blocking(f"Não consegui entender o áudio. {e}")
            return False
        log.info("ouvi: %r", text)
        if not text:
            return False
        if is_stop(text):
            return False
        if is_end(text):
            self.say_blocking("Até logo, Lucas.")
            return False
        try:
            reply = self.core.ask(text)
        except CoreError as e:
            self.set_state(State.ERROR, e.message)
            self.say_blocking(e.message)
            return False
        return self.speak_interruptible(reply)

    def speak_interruptible(self, reply: str) -> bool:
        """Fala ouvindo a palavra-chave: "Jarvis" interrompe e abre uma nova escuta."""
        self.set_state(State.SPEAKING)
        self.tts.speak(to_speakable(reply))
        self.wake.reset()
        while self.running and self.tts.is_speaking():
            if self.wake.detect(self.mic.read()):
                self.tts.stop()
                self.on_wake()
                return True  # usuário interrompeu e vai falar
        return self.core.follow_up()

    def say_blocking(self, text: str) -> None:
        self.set_state(State.SPEAKING)
        self.tts.speak(text)
        while self.running and self.tts.is_speaking():
            self.mic.read()  # descarta o áudio enquanto fala

    def stop(self) -> None:
        self.running = False
        self.tts.stop()
