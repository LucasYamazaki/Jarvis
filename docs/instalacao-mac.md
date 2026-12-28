# Instalação completa no Mac (roteiro de 20 minutos)

Roteiro único para colocar o MVP inteiro de pé no MacBook Pro M2 (macOS 26) e validar cada fase.
Tudo é gratuito.

## 1. Programas

```bash
brew install uv node ollama yap portaudio
```

## 2. Código

```bash
cd ~/Documents/GitHub
git clone https://github.com/LucasYamazaki/Jarvis.git
cd Jarvis
```

## 3. IA local

```bash
ollama serve &               # ou abra o app Ollama
ollama pull gemma3:4b        # ~3,3 GB
```

Opcional, Gemini grátis: `cd core && uv run jarvis secret set gemini_api_key`.

## 4. Núcleo e interface

```bash
./scripts/start.sh                    # deixe rodando
# em outro terminal:
cd core && uv run jarvis pair mac     # copie o token
```

Abra http://127.0.0.1:8765 no Safari e cole o token.

**Validar Fase 1:** escreva "Olá, Jarvis". A resposta deve vir com "gemma3:4b" embaixo.

## 5. Voz no Safari

Ajustes do Sistema → Teclado → Ditado: ativado. Opcional: baixe uma voz pt-BR "Aprimorada" em
Acessibilidade → Conteúdo Falado → Voz do Sistema → Gerenciar Vozes.

**Validar Fase 2:** toque em 🎤, pergunte algo, ouça a resposta e, quando ele voltar a ouvir,
diga "obrigado, Jarvis".

## 6. Mãos-livres

```bash
cd voice
uv sync
uv run jarvis-voice download-model
(cd ../core && uv run jarvis pair mac-voz)   # copie o token
uv run jarvis-voice setup-token
uv run jarvis-voice doctor
uv run jarvis-voice run
```

**Validar Fase 3:** diga "hey Jarvis", espere o som, pergunte "que horas são?". Diga "hey Jarvis"
enquanto ele fala: ele deve parar. O chip "Mac: aguardando “hey Jarvis”" aparece no Safari.

Para iniciar com o Mac: `uv run jarvis-voice install-launchd` e siga as instruções.

## 7. Memória

**Validar Fase 4:** diga "lembre que meu time é o Palmeiras", depois em outra conversa pergunte
"qual é o meu time?". Veja e corrija em 🧠 Memória. Para trazer a memória antiga, siga o README
(seção Memória).

## 8. Ferramentas

**Validar Fase 5:** "vai chover amanhã em São Paulo?" (roda direto); "abra o Safari" (pede "sim");
"crie uma nota chamada teste com o texto olá" → "sim" → confira `~/Documents/Jarvis/teste.md`.
O histórico aparece em 🛠 Ferramentas.

## 9. Spotify

Siga "Spotify → Conectar" no [README](../README.md#spotify) e reinicie o núcleo.

**Validar:** com o Spotify aberto no Mac, "toca Djavan", "aumenta o som", "próxima", "que música é
essa?" e "pausa a música". Depois, com música tocando, repita "hey Jarvis, pausa a música".

## Se algo falhar

`uv run jarvis doctor` (núcleo), `uv run jarvis-voice doctor` (voz) e a tabela de problemas no
README. Logs: `~/Library/Application Support/Jarvis/logs/`.
