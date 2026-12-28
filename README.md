# Jarvis

Assistente pessoal por voz e texto, em português, que roda no seu Mac e conversa também pelo
iPhone. Esta é a reconstrução descrita na especificação v1.0 (dezembro de 2026).

**Estado atual: MVP completo (Fases 1 a 5):** chat, voz no navegador, mãos-livres no Mac,
memória e ferramentas seguras. Próximos passos em [docs/roadmap.md](docs/roadmap.md).

A IA é o Claude, usando o seu plano de assinatura (sem chave de API e sem cobrança por uso), com o
Ollama local de reserva. Voz, memória e ferramentas são gratuitas.

> Roteiro passo a passo com validação de cada fase: [docs/instalacao-mac.md](docs/instalacao-mac.md).

## Pré-requisitos (Mac)

- macOS 26 em Apple Silicon (testado para M2 com 8 GB)
- [Homebrew](https://brew.sh)
- `brew install uv node ollama yap portaudio`
- Para a reserva local: `brew install ollama` (ou o app em ollama.com)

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

## Escolher a IA

**Opção A: Claude, pelo seu plano (padrão).** Entre uma vez na sua conta:

```bash
cd core
uv run jarvis claude-login
```

O navegador abre o login da Anthropic; o Jarvis não vê a sua senha nem guarda a credencial. O uso
sai dos limites do plano, os mesmos do site e do Claude Code. Quando o limite acaba ou falta
internet, o Ollama responde no lugar e o nome do modelo aparece embaixo da resposta.

Para trocar o modelo, use `JARVIS_CLAUDE_MODEL` (`sonnet`, `opus` ou `haiku`) em `core/.env`.

**Opção B: Ollama, local e privado (e reserva do Claude).** Nada sai do Mac.

```bash
ollama serve                 # se o app não estiver aberto
ollama pull gemma3:4b        # ~3,3 GB; cabe nos 8 GB
```

Modelos menores se ficar lento: `gemma3:1b` ou `qwen3:1.7b`
(mude com `JARVIS_OLLAMA_MODEL`, veja `.env.example`).

**Opção C: Gemini, plano gratuito.** Respostas melhores e mais rápidas, mas na nuvem e, no plano
gratuito, o Google pode usar o conteúdo para melhorar produtos.

1. Crie uma chave em [aistudio.google.com](https://aistudio.google.com/apikey).
2. `uv run jarvis secret set gemini_api_key` (fica no Keychain, nunca em arquivo).
3. Escolha "gemini" no seletor do topo da tela.

Sem nenhuma delas, use "simulado": as respostas aparecem marcadas como simuladas.

## Voz (Fase 2)

No Safari do Mac ou do iPhone, toque no 🎤 e fale. O Jarvis responde em voz alta e, no **modo
conversa**, volta a ouvir sozinho por uma fala, sem precisar tocar de novo.

- **Parar:** botão ■ Parar, tecla Esc, ou diga "pare", "espera" ou "Jarvis, cancela".
- **Encerrar a conversa por voz:** "obrigado, Jarvis", "tchau" ou "valeu".
- **⚙ ao lado de Enviar:** escolher a voz pt-BR, velocidade, modo conversa e se respostas
  digitadas também devem ser lidas.
- O indicador vermelho "microfone ativo" aparece sempre que o microfone está aberto.

Requisitos no Mac: Ajustes do Sistema → Teclado → Ditado ativado (o Safari usa o reconhecimento da
Apple). Para vozes melhores: Ajustes → Acessibilidade → Conteúdo Falado → Voz do Sistema →
Gerenciar Vozes → Português (Brasil) e baixe uma voz "Aprimorada" ou "Premium" (grátis).

## Modo mãos-livres no Mac (Fase 3)

Diga **"hey Jarvis"** sem abrir nada. Palavra-chave, transcrição e voz rodam no próprio Mac.
Instalação e uso em [voice/README.md](voice/README.md).

## Memória (Fase 4)

O Jarvis só guarda o que você pede, e você vê tudo no painel **🧠 Memória**.

- **Guardar:** "lembre que …", "anote que …", "guarde que …" (por texto ou voz).
- **Desfazer:** "não guarde isso" apaga o que foi guardado nesta conversa.
- **Esquecer:** "esqueça que …"; se houver mais de uma parecida, ele pergunta.
- **Consultar:** "o que você lembra sobre o projeto X?". Antes de cada resposta, ele busca as
  memórias relevantes (sem acento, por palavra) e sempre inclui as de Perfil.
- **Painel:** guardar, corrigir, apagar, buscar e aceitar/descartar sugestões.
- Senhas, tokens, CPF e números de cartão são recusados.

**Trazer a memória do protótipo antigo** (entra como sugestão, para você revisar):

```bash
git show 736b66e:jarvis_memory.json > /tmp/memoria-antiga.json
cd core && uv run jarvis memory-import /tmp/memoria-antiga.json
rm /tmp/memoria-antiga.json
```

## Ferramentas (Fase 5)

O Jarvis pode agir, sempre passando pela política de permissões (painel **🛠 Ferramentas**):

| Ferramenta | Risco | Exemplo de pedido |
| --- | --- | --- |
| `data_hora` | baixo | "que dia é hoje?" |
| `clima` | baixo | "vai chover amanhã em Campinas?" (Open-Meteo, grátis) |
| `wikipedia` | baixo | "quem foi Santos Dumont?" (com link da fonte) |
| `ler_pagina` | baixo | "resuma https://…" |
| `listar_arquivos` / `buscar_arquivos` | baixo | "que arquivos tenho na pasta do Jarvis?" |
| `criar_nota` | médio | "crie uma nota com a lista de compras" (nunca sobrescreve) |
| `abrir_app` | médio | "abra o Spotify" (só apps da lista permitida) |
| `abrir_site` | médio | "abra o site do clima tempo" |

- **Risco médio pede "sim"** (por voz, texto ou botão Confirmar). Dá para desligar por ferramenta.
- Depois de ler uma página ou arquivo, qualquer ação acima de baixo **sempre** pede "sim".
- **Parar (Esc ou ■)** também cancela ações que ainda não começaram.
- Arquivos só em `~/Documents/Jarvis` (mude com `JARVIS_ALLOWED_DIRS='["~/Documents/Jarvis"]'`).
- Apps permitidos: `JARVIS_ALLOWED_APPS='["Safari","Notes","Spotify"]'`.
- Não existe ferramenta de terminal, exclusão de arquivos, envio de mensagens ou compras.

## Spotify

Exige conta Premium (regra do Spotify). O Jarvis comanda o app do Spotify; o som sai no Mac, no
celular ou em outro aparelho que o Spotify enxergue.

**Conectar (uma vez):**

1. Em [developer.spotify.com/dashboard](https://developer.spotify.com/dashboard), crie um app.
   Nome e descrição são livres. Em *Redirect URIs*, ponha `http://127.0.0.1:8766/callback`.
   Em APIs, marque *Web API*.
2. Copie o **Client ID**. O Client Secret não é usado: não copie nem cole em lugar nenhum.
3. Em `core/`, rode `uv run jarvis spotify login`, cole o Client ID e autorize no navegador.

**Pedidos:** "toca Djavan", "toca a música Oceano", "toca minha playlist treino", "toca minhas
curtidas", "põe Sina na fila", "pausa a música", "próxima", "aumenta o som", "volume 30", "que
música é essa?", "toca Djavan no echo", "passa a música para o Mac".

- Sem dizer o aparelho, toca no que já estiver em uso. Se não houver nenhum, abre o app no Mac.
  Para fixar um: `JARVIS_SPOTIFY_DEVICE=echo` em `core/.env`.
- No mãos-livres, a música abaixa enquanto o Jarvis ouve e volta ao normal depois. Com música
  tocando, diga "hey Jarvis" a cada pedido: ele não continua ouvindo sozinho.
- **Echo:** pode só aparecer depois de tocar Spotify nele uma vez, e às vezes aparece com um código
  no lugar do nome. Confira com `uv run jarvis spotify status`.
- O Spotify faz o login vencer a cada 6 meses. Aí é só rodar `uv run jarvis spotify login` de novo.

## Comandos

| Comando (em `core/`) | O que faz |
| --- | --- |
| `uv run jarvis serve` | Inicia API e interface |
| `uv run jarvis pair <nome>` | Gera token para um dispositivo |
| `uv run jarvis devices` / `revoke <id>` | Lista ou revoga dispositivos |
| `uv run jarvis claude-login` | Entra na sua conta do Claude |
| `uv run jarvis secret set\|status\|delete gemini_api_key` | Gerencia a chave no Keychain |
| `uv run jarvis memory-import <arquivo.json>` | Importa memória antiga como sugestões |
| `uv run jarvis spotify login\|status\|logout` | Conecta, confere ou desconecta o Spotify |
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
| "Falta entrar na sua conta do Claude" ou "login venceu" | Sem login, ou ele expirou | `uv run jarvis claude-login` |
| "Limite do plano do Claude atingido" | Uso do plano acabou | Espere o horário indicado; o Ollama responde até lá |
| "Não consegui falar com o Ollama" | Ollama fechado | `ollama serve` ou abra o app |
| "O modelo ... não está instalado" | Modelo não baixado | `ollama pull gemma3:4b` |
| Respostas muito lentas | Pouca RAM livre | Feche apps ou use `gemma3:1b` |
| "Limite do plano gratuito do Gemini" | Cota diária/minuto | Aguarde ou troque para Ollama |
| Volta para a tela de token | Token revogado ou banco novo | `jarvis pair` de novo |
| 🎤 desabilitado | Navegador sem reconhecimento de voz | Use o Safari (Firefox não tem) |
| "Permissão de microfone negada" | Safari bloqueou o microfone | Safari → Ajustes para Este Site → Microfone: Permitir |
| Voz robótica | Voz compacta instalada | Baixe uma voz pt-BR "Aprimorada" (ver Voz) |
| No iPhone o microfone não abre por HTTP | iOS exige conexão segura para microfone | Use o acesso por Tailscale com HTTPS (Fase 6) |

Logs: `~/Library/Application Support/Jarvis/logs/jarvis.log` (sem segredos).

## Estrutura

```
core/     núcleo Python (API, orquestrador, provedores, banco)
voice/    serviço de voz do Mac (palavra-chave, fala→texto, texto→fala)
web/      interface React (PWA)
docs/     arquitetura, segurança, roadmap e decisões
legacy/   protótipo de 2025, só para referência
scripts/  atalhos de execução
```
