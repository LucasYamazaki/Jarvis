# 0003: Voz no Mac (palavra-chave, STT e TTS)

- Data: 10/12/2026
- Estado: proposta (PR 3)

## Decisão

- Palavra-chave: livekit-wakeword com o modelo pronto `hey_jarvis` (Apache-2.0, ONNX, ~1 ms por
  bloco). O openWakeWord tem modelos CC BY-NC-SA e mais dependências; o Porcupine perdeu o plano
  gratuito em 30/06/2026.
- STT: SpeechTranscriber do macOS 26 (no aparelho, grátis) através da CLI `yap` (CC0), sem precisar
  manter código Swift. Alternativa: faster-whisper local.
- TTS: `say` do macOS, interrompível matando o processo.
- O serviço de voz é um processo separado do núcleo, pareado como dispositivo.

## Riscos

- "hey Jarvis" em vez de "Jarvis": modelo pronto disponível. Treino de "Jarvis" fica para depois.
- `yap` é um projeto de terceiro; o contrato fica isolado em `stt.py` (`AppleSTT`).
