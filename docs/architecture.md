# Arquitetura

```
Microfone / Texto → Cliente (web, voz, iPhone) → API autenticada → Orquestrador
                                                      ├─ Memória (SQLite)
                                                      ├─ Provedor de IA (adapter)
                                                      └─ Ferramentas → Política de permissões
                                        → Resposta → Texto / Voz
```

## Princípios

- O núcleo funciona sem interface. Web, serviço de voz e iPhone usam a mesma API.
- O modelo de IA só **propõe**. O orquestrador valida, pede confirmação conforme o risco e executa
  (a partir da Fase 5).
- Nenhuma resposta é inventada: falha do provedor vira erro claro, e a mensagem do usuário fica salva.

## Componentes (Fase 1)

| Módulo | Arquivo | Papel |
| --- | --- | --- |
| Configuração | `core/src/jarvis_core/config.py` | Variáveis `JARVIS_*` |
| Segredos | `secret_store.py` | Keychain via `keyring` |
| Banco | `db.py`, `models.py`, `migrations/` | SQLite + Alembic, UTC, IDs estáveis |
| Autenticação | `auth.py`, `api/deps.py` | Token por dispositivo (só o hash no banco) |
| Provedores | `providers/` | `LLMProvider`: Claude (com reserva), Ollama, Gemini, simulado |
| Orquestrador | `orchestrator.py` | Histórico, limite mensal, auditoria |
| Persona | `persona.py` | Prompt de sistema em pt-BR |
| API | `api/routes.py` | REST em `/api` |
| Interface | `web/src` | React + Vite, PWA |

## API

| Método | Rota | Auth |
| --- | --- | --- |
| GET | `/api/health` | não |
| GET | `/api/status` | sim |
| PUT | `/api/settings/provider` | sim |
| GET/POST | `/api/conversations` | sim |
| DELETE | `/api/conversations/{id}` | sim |
| GET/POST | `/api/conversations/{id}/messages` | sim |
| GET | `/api/audit` | sim |

Documentação interativa: `http://127.0.0.1:8765/docs`.

## Versões (dezembro de 2026)

Python 3.12+, FastAPI 0.166, SQLAlchemy 2.1, Alembic 1.20, Pydantic 2.14, httpx 0.29;
React 19.3, Vite 8.4, TypeScript 7.0, Vitest 5.1. Ver `core/uv.lock` e `web/package-lock.json`.

## Migração futura

O núcleo não depende do Mac, exceto o Keychain (há alternativa por variável de ambiente). Pode ir
para um mini-PC ou Raspberry Pi trocando SQLite por PostgreSQL via Alembic.
