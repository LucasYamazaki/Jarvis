# Jarvis

Assistente pessoal por voz e texto, em português, que roda no seu Mac e conversa também pelo
iPhone. Esta é a reconstrução descrita na especificação v1.0 (dezembro de 2026).

**Estado atual: Fase 1 (núcleo + chat web).** Voz, wake word, memória e ferramentas chegam nas
próximas fases; veja [docs/roadmap.md](docs/roadmap.md).

Tudo é gratuito: a IA roda no próprio Mac (Ollama) ou no plano gratuito do Gemini.

## Pré-requisitos (Mac)

- macOS 26 em Apple Silicon (testado para M2 com 8 GB)
- [Homebrew](https://brew.sh)
- `brew install uv node`
- Para IA local: `brew install ollama` (ou o app em ollama.com)

## Instalação

```bash
git clone https://github.com/LucasYamazaki/Jarvis.git
cd Jarvis
./scripts/start.sh            # compila a interface e inicia em http://127.0.0.1:8765
```

Em outro terminal, gere o token deste Mac e cole na tela de login:

```bash
cd Jarvis/core
uv run jarvis pair mac
```

## Escolher a IA (gratuita)

**Opção A: Ollama, local e privado (padrão).** Nada sai do Mac.

```bash
ollama serve                 # se o app não estiver aberto
ollama pull gemma3:4b        # ~3,3 GB; cabe nos 8 GB
```

Modelos menores se ficar lento: `gemma3:1b` ou `qwen3:1.7b`
(mude com `JARVIS_OLLAMA_MODEL`, veja `.env.example`).

**Opção B: Gemini, plano gratuito.** Respostas melhores e mais rápidas, mas na nuvem e, no plano
gratuito, o Google pode usar o conteúdo para melhorar produtos.

1. Crie uma chave em [aistudio.google.com](https://aistudio.google.com/apikey).
2. `uv run jarvis secret set gemini_api_key` (fica no Keychain, nunca em arquivo).
3. Escolha "gemini" no seletor do topo da tela.

Sem nenhuma das duas, use "simulado": as respostas aparecem marcadas como simuladas.

## Comandos

| Comando (em `core/`) | O que faz |
| --- | --- |
| `uv run jarvis serve` | Inicia API e interface |
| `uv run jarvis pair <nome>` | Gera token para um dispositivo |
| `uv run jarvis devices` / `revoke <id>` | Lista ou revoga dispositivos |
| `uv run jarvis secret set\|status\|delete gemini_api_key` | Gerencia a chave no Keychain |
| `uv run jarvis doctor` | Diagnóstico dos provedores |

## Usar no iPhone

Por padrão o Jarvis só aceita conexões do próprio Mac. O acesso pelo iPhone (Fase 6) será feito
por uma rede privada (Tailscale), sem abrir portas. Para testar já na rede de casa:
`uv run jarvis serve --host 0.0.0.0`, abra `http://<ip-do-mac>:8765` no Safari, pareie com
`jarvis pair iphone` e use "Compartilhar → Adicionar à Tela de Início".

## Desenvolvimento

```bash
cd core && uv sync && uv run pytest && uv run ruff check src tests && uv run mypy src
cd web && npm install && npm test && npm run build
# interface com recarga automática:
cd core && JARVIS_DEV_CORS_ORIGIN=http://localhost:5173 uv run jarvis serve
cd web && npm run dev
```

## Solução de problemas

| Sintoma | Causa provável | Como resolver |
| --- | --- | --- |
| "Não consegui falar com o Ollama" | Ollama fechado | `ollama serve` ou abra o app |
| "O modelo ... não está instalado" | Modelo não baixado | `ollama pull gemma3:4b` |
| Respostas muito lentas | Pouca RAM livre | Feche apps ou use `gemma3:1b` |
| "Limite do plano gratuito do Gemini" | Cota diária/minuto | Aguarde ou troque para Ollama |
| Volta para a tela de token | Token revogado ou banco novo | `jarvis pair` de novo |

Logs: `~/Library/Application Support/Jarvis/logs/jarvis.log` (sem segredos).

## Estrutura

```
core/     núcleo Python (API, orquestrador, provedores, banco)
web/      interface React (PWA)
docs/     arquitetura, segurança, roadmap e decisões
legacy/   protótipo de 2025, só para referência
scripts/  atalhos de execução
```
