from fakes import FakeCore, FakeMic, FakeSTT, FakeTTS, FakeWake

from jarvis_voice.agent import VoiceAgent

SIL = ["s"] * 14  # 1,1 s de silêncio (encerra o turno com silence_ms=900)


def build(script, texts, replies=None, fail=None, tts_frames=3):
    ref: list = [None]
    mic = FakeMic(script, ref)
    wake = FakeWake(mic, list(script))
    tts = FakeTTS(mic, tts_frames)
    core = FakeCore(replies, fail)
    agent = VoiceAgent(
        mic,
        wake,
        FakeSTT(texts),
        tts,
        core,  # type: ignore[arg-type]
        start_timeout_s=1,
        follow_up_s=1,
        silence_ms=900,
        control_every_s=0,
    )
    ref[0] = agent
    return agent, mic, tts, core


def test_wake_listen_answer_and_follow_up():
    script = ["s", "W"] + ["v"] * 5 + SIL + ["s"] * 3 + ["v"] * 4 + SIL + ["s"] * 20
    agent, mic, tts, core = build(script, ["que horas são", "e amanhã"], ["**São** 10h.", "Sol."])
    agent.run()
    assert core.asked == ["que horas são", "e amanhã"]  # 2ª pergunta sem palavra-chave
    assert tts.spoken == ["São 10h.", "Sol."]  # markdown removido
    for st in ("waiting_wake", "listening", "processing", "speaking"):
        assert st in core.states


def test_no_speech_after_wake_returns_to_waiting():
    script = ["s", "W"] + ["s"] * 20
    agent, mic, tts, core = build(script, [])
    agent.run()
    assert core.asked == [] and tts.spoken == []
    assert core.states[-1] == "waiting_wake"


def test_stop_command_not_sent_to_ai():
    script = ["W"] + ["v"] * 3 + SIL + ["s"] * 5
    agent, mic, tts, core = build(script, ["Jarvis, cancela"])
    agent.run()
    assert core.asked == [] and tts.spoken == []


def test_end_command_says_goodbye():
    script = ["W"] + ["v"] * 3 + SIL + ["s"] * 5
    agent, mic, tts, core = build(script, ["obrigado Jarvis"])
    agent.run()
    assert core.asked == [] and tts.spoken == ["Até logo, Lucas."]


def test_core_failure_is_spoken_never_invented():
    script = ["W"] + ["v"] * 3 + SIL + ["s"] * 10
    agent, mic, tts, core = build(script, ["oi"], fail="Não consegui falar com o Ollama.")
    agent.run()
    assert tts.spoken == ["Não consegui falar com o Ollama."]
    assert "error" in core.states


def test_wake_word_interrupts_speech():
    # Jarvis fala por 10 quadros; usuário diz "Jarvis" no 2º quadro da fala e pergunta de novo.
    script = ["W"] + ["v"] * 3 + SIL + ["s", "W"] + ["v"] * 3 + SIL + ["s"] * 30
    agent, mic, tts, core = build(script, ["conte uma história", "pare"], tts_frames=10)
    agent.run()
    assert tts.stops == 1
    assert core.asked == ["conte uma história"]  # "pare" depois da interrupção não vai à IA


def test_mute_closes_microphone():
    script = ["s"] * 5
    agent, mic, tts, core = build(script, [])
    core.mute = True
    agent.run(max_iterations=3)
    assert mic.is_open is False and mic.opened == 0
    assert core.states[-1] == "mic_off"


def test_music_playing_requires_wake_word_again():
    # A letra da música depois da resposta não pode virar uma nova pergunta.
    script = ["W"] + ["v"] * 5 + SIL + ["s"] * 3 + ["v"] * 10 + SIL
    agent, mic, tts, core = build(script, ["toca Djavan", "letra da música"], ["Tocando Djavan."])
    core.music = True
    agent.run()
    assert core.asked == ["toca Djavan"] and core.states[-1] == "waiting_wake"
