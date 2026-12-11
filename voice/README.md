# jarvis-voice: modo mãos-livres no Mac

Serviço residente que fica ouvindo a palavra-chave **"hey Jarvis"** no próprio Mac, transcreve sua
fala no aparelho e responde em voz alta. Tudo local e gratuito:

| Etapa | Tecnologia | Onde roda |
| --- | --- | --- |
| Palavra-chave | [livekit-wakeword](https://github.com/livekit/livekit-wakeword) (modelo `hey_jarvis`, Apache-2.0) | Mac |
| Fim da fala | Detector de energia com piso de ruído adaptativo | Mac |
| Fala → texto | SpeechTranscriber do macOS 26 via [`yap`](https://github.com/finnvoor/yap) (ou Whisper local) | Mac |
| Resposta | Núcleo do Jarvis (Ollama local ou Gemini grátis) | Mac / nuvem |
| Texto → fala | Comando `say` com voz pt-BR | Mac |

Nenhum áudio é gravado em disco, exceto um WAV temporário de cada fala, apagado logo após a
transcrição.

## Instalação

Pré-requisito: o núcleo rodando (`./scripts/start.sh` na raiz).

O `download-model` baixa o modelo da palavra-chave (cerca de 7 MB). O `jarvis pair mac-voz` mostra
um token: copie e cole quando `setup-token` pedir (ele fica no Keychain). O `doctor` deve mostrar
tudo OK antes do `run`.

```bash
brew install yap portaudio
cd voice
uv sync
uv run jarvis-voice download-model
(cd ../core && uv run jarvis pair mac-voz)
uv run jarvis-voice setup-token
uv run jarvis-voice doctor
uv run jarvis-voice run
```

Na primeira execução, o macOS pede permissão de **Microfone** para o Terminal. Diga
"hey Jarvis", espere o som curto e faça a pergunta.

## Como conversar

- **"hey Jarvis"** → som curto → fale. Ao terminar (0,9 s de silêncio), ele responde.
- **Continuidade:** depois de responder, ele ouve por mais 6 s sem precisar da palavra-chave.
- **Interromper:** diga "hey Jarvis" enquanto ele fala; ele para na hora e ouve você.
- **Cancelar:** "pare", "espera" ou "Jarvis, cancela". **Encerrar:** "obrigado, Jarvis" ou "tchau".
- **Desligar o microfone já:** botão "Mac: ..." no topo da interface web. O macOS também mostra o
  indicador laranja de microfone sempre que ele está aberto.

## Iniciar com o Mac

```bash
uv run jarvis-voice install-launchd
launchctl load -w ~/Library/LaunchAgents/com.jarvis.voice.plist
```

Logs em `~/Library/Application Support/Jarvis/voice/voice.log`. Para parar:
`launchctl unload -w ~/Library/LaunchAgents/com.jarvis.voice.plist`.

## Ajustes (variáveis `JARVIS_VOICE_*`)

| Variável | Padrão | Para quê |
| --- | --- | --- |
| `WAKE_THRESHOLD` | 0.5 | Mais alto = menos falsos despertares, mais difícil de acordar |
| `TTS_VOICE` | voz pt-BR padrão | Ex.: `"Luciana (Enhanced)"`; liste com `jarvis-voice voices` |
| `TTS_RATE` | 190 | Velocidade da fala (palavras/min) |
| `SILENCE_MS` | 900 | Silêncio que encerra sua fala |
| `FOLLOW_UP_S` | 6 | Janela de continuidade |
| `STT` | apple | `whisper` usa Whisper local (`uv sync --extra whisper`) |
| `INPUT_DEVICE` | padrão | Nome do microfone |

## Limitações conhecidas

- A palavra é **"hey Jarvis"**, não "Jarvis" sozinho: é o modelo pronto e gratuito disponível.
  Um modelo só com "Jarvis" pode ser treinado depois com `livekit-wakeword train`.
- O modelo foi treinado com pronúncia em inglês; teste a sensibilidade com o seu sotaque.
- Com o volume alto, a própria voz do Jarvis pode atrapalhar a interrupção. Fones ajudam.
- Quando o Mac dorme, o serviço pausa; o launchd o mantém de pé depois.

## Solução de problemas

| Sintoma | Como resolver |
| --- | --- |
| Não acorda | `jarvis-voice test-mic` para ver o nível; baixe `WAKE_THRESHOLD` para 0.35 |
| Acorda sozinho | Suba `WAKE_THRESHOLD` para 0.65 |
| Corta minha frase | Suba `SILENCE_MS` para 1300 |
| "CLI 'yap' não encontrada" | `brew install yap` |
| "Sem token" | `jarvis pair mac-voz` no núcleo e `jarvis-voice setup-token` |
| Transcrição vazia em pt-BR | Ajustes → Geral → Idioma e Região: inclua Português (Brasil); ou use `STT=whisper` |
