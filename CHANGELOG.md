# Changelog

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
