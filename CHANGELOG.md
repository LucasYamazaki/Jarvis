# Changelog

## [Não lançado] - Spotify (em revisão)

### Adicionado
- Ferramentas `spotify_tocar`, `spotify_controlar` e `spotify_tocando` (conta Premium).
- `jarvis spotify login|status|logout`: login PKCE, sem Client Secret, guardado no Keychain.
- Escolha do aparelho pelo nome, "mac" ou "echo"; abre o Spotify no Mac se nada estiver aberto.
- A música abaixa enquanto o Jarvis ouve e volta ao normal no fim da conversa.

### Mudado
- Com música tocando, o Jarvis não reabre o microfone sozinho depois de responder.
- "Parar música" deixou de ser tratado como ordem de silêncio e chega ao Spotify.

## [0.5.0] - Fase 5: ferramentas seguras (em revisão)

### Adicionado
- Catálogo de 9 ferramentas gratuitas com contrato (schema, risco, timeout, repetição, auditoria).
- Política central: baixo executa, médio confirma (configurável), alto sempre confirma, crítico
  bloqueado; conteúdo externo nunca autoriza ação.
- Protocolo `<tool>{json}</tool>` independente de provedor, até 3 passos por pergunta.
- Confirmação por voz/texto ("sim"/"não") ou botão; expiração ao mudar de assunto; idempotência.
- Parada global cancela ações pendentes.
- Painel Ferramentas: ativar/desativar, confirmação e histórico de execuções.

## [0.4.0] - Fase 4: memória (em revisão)

### Adicionado
- Tabela `memories` com busca FTS5 sem acentos; tipos Perfil, Fato, Projeto e Episódio; origem
  e data em cada item.
- Comandos falados ou digitados: "lembre que", "não guarde isso", "esqueça que".
- Memórias relevantes + perfil entram no prompt como dados, com data e origem.
- Painel Memória: guardar, buscar, corrigir, apagar, aceitar sugestões.
- `jarvis memory-import` para trazer o JSON do protótipo como sugestões pendentes.
- Recusa de senhas, tokens, CPF e cartões; auditoria de todas as operações.

## [0.3.0] - Fase 3: mãos-livres no Mac (em revisão)

### Adicionado
- Serviço `jarvis-voice`: palavra-chave "hey Jarvis" local, fim de fala por silêncio,
  transcrição no aparelho (SpeechTranscriber via `yap`, ou Whisper), resposta com `say`.
- Continuidade de conversa, interrupção dizendo "hey Jarvis", comandos de cancelar e encerrar.
- Inicialização com o Mac via launchd; `doctor`, `test-mic`, `voices`, `download-model`.
- Núcleo: `/api/voice/state` e `/api/voice/control` (desligar microfone, auditado).
- Interface: indicador do estado do Mac e botão para desligar o microfone.

## [0.2.0] - Fase 2: voz no navegador (em revisão)

### Adicionado
- Botão 🎤 com reconhecimento de fala em pt-BR (Web Speech API do Safari) e transcrição ao vivo.
- Respostas lidas em voz alta com vozes pt-BR do sistema, sem markdown, links ou blocos de código.
- Modo conversa: após responder, o Jarvis volta a ouvir na mesma conversa.
- Parada imediata: botão Parar, tecla Esc e comandos "pare", "espera", "Jarvis, cancela".
- Encerramento por voz ("obrigado, Jarvis", "tchau") e indicador "microfone ativo".
- Painel de voz: escolha da voz, velocidade, modo conversa e leitura de respostas digitadas.
- Estados visuais Ouvindo e Falando.

## [0.1.0] - Fase 1: núcleo (em revisão)

### Adicionado
- Núcleo em Python (FastAPI) com API autenticada por token de dispositivo.
- Banco SQLite com migrações Alembic: dispositivos, conversas, mensagens, configurações e auditoria.
- Adapter de IA independente de fornecedor com três provedores gratuitos: Ollama (local),
  Gemini (plano gratuito) e simulado.
- Persona do Jarvis em pt-BR, com a regra de nunca afirmar ação não confirmada.
- Limite mensal de chamadas à IA, logs rotativos sem segredos, CLI `jarvis`.
- Interface web (React + Vite) instalável no iPhone como PWA, com estados visíveis.
- Documentação: arquitetura, segurança, roadmap e decisões.

### Mudado
- Protótipo de 2025 movido para `legacy/` (não roda mais: Picovoice e gemini-2.0-flash foram
  desativados em 2026).

### Removido
- `jarvis_memory.json` saiu do repositório por conter dados pessoais. Ele continua no histórico do
  Git e será importado para a nova memória na Fase 4.
