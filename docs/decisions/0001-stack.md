# 0001: Stack do núcleo e da interface

- Data: 10/12/2026
- Estado: aceita (aprovada pelo Lucas)

## Contexto

Mac M2 com 8 GB como host, iPhone como cliente, protótipo anterior em Python. A voz local
(wake word, Whisper) depende de bibliotecas Python.

## Decisão

- Núcleo: Python 3.12+, FastAPI, SQLAlchemy 2 + Alembic, SQLite.
- Interface: React + Vite + TypeScript como PWA (sem Next.js: não há necessidade de SSR).
- Gerenciadores: `uv` (Python) e `npm` (web).

## Consequências

Uma linguagem para núcleo e voz; PWA serve Mac e iPhone com o mesmo código. Migração para
PostgreSQL é uma troca de URL + migrações.
