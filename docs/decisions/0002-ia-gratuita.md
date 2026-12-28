# 0002: Somente provedores de IA gratuitos

- Data: 10/12/2026
- Estado: substituída em parte pela 0004 (o Claude passou a ser o padrão)

## Decisão

Provedores suportados: Ollama (local, padrão), Gemini no plano gratuito e simulado. Nenhum
provedor pago é configurado. A interface `LLMProvider` permite adicionar outro no futuro sem
mexer em memória ou ferramentas.

## Modelo local padrão

`gemma3:4b` (~3,3 GB): bom português e cabe em 8 GB junto com o resto. Alternativas menores:
`gemma3:1b`, `qwen3:1.7b`. A escolha final será feita medindo latência no Mac do Lucas.

## Riscos

- Modelo local pequeno erra mais e é mais lento que a nuvem.
- Plano gratuito do Gemini tem cota e pode usar os dados para treino.
- A Picovoice mostrou que planos gratuitos podem acabar: por isso o padrão é local.
