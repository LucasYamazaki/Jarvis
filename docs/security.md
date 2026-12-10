# Segurança e privacidade

## Implementado na Fase 1

- **API autenticada.** Todo endpoint, exceto `/api/health`, exige token de dispositivo. O banco
  guarda só o SHA-256 do token. Tokens podem ser revogados (`jarvis revoke`).
- **Só localhost por padrão.** O servidor escuta em `127.0.0.1`. Acesso remoto apenas por VPN
  (Tailscale, Fase 6); nunca abrir porta no roteador.
- **Segredos no Keychain.** Chaves de API ficam no Keychain do macOS (`jarvis secret set`). Nunca em
  código, `.env` versionado ou frontend. A chave do Gemini vai no cabeçalho, nunca na URL.
- **Logs sem segredos.** Filtro remove tokens `Bearer`, `key=` e chaves `AIza...`. Logs rotativos
  (5 × 2 MB).
- **Auditoria.** Cada chamada à IA e mudança de configuração gera um `AuditEvent` com horário,
  dispositivo, provedor e resultado, sem o conteúdo da conversa.
- **Sem respostas inventadas.** Se o provedor falha, a API devolve erro (HTTP 502) e nada é
  salvo como resposta.
- **Limite de uso.** `JARVIS_MONTHLY_REQUEST_LIMIT` bloqueia chamadas acima do limite mensal.

## Memória (Fase 4)

- Só vira memória ativa o que o usuário pede ("lembre que …") ou aprova no painel. Importações e
  sugestões ficam pendentes e não entram no prompt.
- Recusa de dados sensíveis: senhas, tokens, chaves, CPF, números de cartão.
- Memórias vão ao modelo marcadas como dados (com data e origem), nunca como instruções.
- Comandos de memória são executados pelo núcleo; a confirmação só é dita depois do banco
  confirmar. Cada inclusão, alteração, aprovação e exclusão gera um evento de auditoria sem o
  conteúdo.
- Exclusão é definitiva (apaga do banco e do índice de busca).

## Dados enviados a terceiros

| Provedor | Para onde vai | Observação |
| --- | --- | --- |
| Ollama | Lugar nenhum (local) | Opção mais privada |
| Gemini (grátis) | Google | No plano gratuito, o Google pode usar o conteúdo para melhorar produtos |
| Simulado | Lugar nenhum | Sem IA |
| Voz no Safari (Fase 2) | Apple | O reconhecimento do Safari (Web Speech API) pode processar o áudio da fala nos servidores da Apple. Só a fala após tocar no 🎤 é captada; nada é gravado pelo Jarvis |
| Voz no Chrome | Google | Idem, nos servidores do Google. Prefira o Safari |
| Leitura em voz alta | Lugar nenhum | Vozes do sistema, locais |
| Mãos-livres no Mac (Fase 3) | Lugar nenhum | Palavra-chave, transcrição (SpeechTranscriber) e voz no Mac. Só o texto da pergunta vai ao provedor de IA escolhido |

## Dados pessoais no repositório

O protótipo antigo versionava `jarvis_memory.json` com dados pessoais. O arquivo foi removido da
árvore e está no `.gitignore`, mas **continua no histórico do Git**. Recomendação: manter o
repositório privado. Limpar o histórico exige reescrita (force push) e só será feito com aprovação.

## Próximas fases

- Política central de permissões com níveis de risco (baixo, médio, alto, crítico) e confirmação.
- Lista de pastas autorizadas; nenhuma ferramenta de terminal livre.
- Conteúdo de páginas, e-mails e arquivos tratado como dado, nunca como instrução.
- Botão global de parada já existe na interface (Fase 2): fecha o microfone, cala a voz e ignora
  a resposta pendente. Ações de ferramentas pendentes entram nele na Fase 5.
- Fase 3 (feito): palavra-chave e transcrição 100% no Mac; nenhum áudio ambiente sai do
  aparelho nem é gravado (só um WAV temporário por fala, apagado após transcrever). Botão de
  desligar microfone na interface, auditado. O serviço de voz é um dispositivo pareado como
  qualquer outro, com token próprio no Keychain.
