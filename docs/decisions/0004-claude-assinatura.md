# 0004: Claude pelo plano de assinatura

- Data: 27/12/2026
- Estado: aceita (pedido do Lucas). Substitui a parte "somente gratuitos" da decisão 0002.

## Decisão

O Claude passa a ser a IA padrão, usando o plano Pro que o Lucas já paga, pelo Claude Agent SDK com
login da assinatura. O Ollama fica de reserva; Gemini e simulado continuam disponíveis.

## Por que o Agent SDK

- O plano Pro não inclui créditos de API. Com login da assinatura, o Agent SDK usa os
  [limites do plano](https://support.claude.com/en/articles/15036540-use-the-claude-agent-sdk-with-your-claude-plan).
- O login acontece no próprio Claude Code, sem modificação, e a credencial fica com ele.
- Chaves de API no ambiente são ignoradas, para nunca haver cobrança por uso.

## Como ficou

- Modelo `sonnet` com esforço `low`: prioridade para a voz responder rápido. Configurável.
- Um processo fica aberto à espera da próxima pergunta (cerca de 110 MB medidos no Linux).
- Cada processo atende uma pergunta. O histórico continua no banco do Jarvis.
- Sem ferramentas do Claude Code: ele não lê arquivos nem executa comandos. O protocolo
  `<tool>` e a política de permissões do Jarvis não mudaram.

## Limites e riscos

- O limite do plano é dividido com o uso do Claude no site, no app e no Claude Code.
- As [regras da Anthropic](https://code.claude.com/docs/en/legal-and-compliance) cobrem o uso
  individual do próprio plano. Oferecer o Jarvis a outras pessoas com o login delas ou com este
  exigiria revisar isso e, provavelmente, usar chave de API.
- A Anthropic já anunciou e pausou mudanças nesse uso em 2026; as condições podem mudar.
