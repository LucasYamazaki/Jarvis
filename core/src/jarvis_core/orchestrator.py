"""Orquestrador: recebe a fala/texto, monta contexto, chama o provedor e registra tudo.

Na Fase 1 ele só conversa. Memória (Fase 4) e ferramentas (Fase 5) entram aqui,
sempre passando pela política de autorização antes de qualquer execução.
"""

from __future__ import annotations

import asyncio
import logging
import time
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import audit
from .config import Settings
from .memory import Command, MemoryStore, format_for_prompt, parse_command
from .models import AuditEvent, Conversation, Memory, Message
from .persona import system_prompt
from .providers import ChatMessage, LLMProvider, ProviderError
from .timeutil import utcnow

log = logging.getLogger(__name__)


class BudgetExceeded(ProviderError):
    pass


class Orchestrator:
    def __init__(self, settings: Settings, provider: LLMProvider) -> None:
        self.settings = settings
        self.provider = provider

    def requests_this_month(self, session: Session) -> int:
        now = datetime.now(UTC)
        start = datetime(now.year, now.month, 1, tzinfo=UTC)
        return (
            session.scalar(
                select(func.count())
                .select_from(AuditEvent)
                .where(AuditEvent.kind == "provider.chat", AuditEvent.ts >= start)
            )
            or 0
        )

    async def reply(
        self, session: Session, conversation: Conversation, text: str, device_id: str | None
    ) -> tuple[Message, Message]:
        text = text.strip()
        if not text:
            raise ValueError("Mensagem vazia")
        if len(text) > self.settings.max_user_chars:
            raise ValueError(f"Mensagem longa demais (máx. {self.settings.max_user_chars})")

        command = parse_command(text)
        limit = self.settings.monthly_request_limit
        if command is None and limit and self.requests_this_month(session) >= limit:
            raise BudgetExceeded(f"Limite mensal de {limit} chamadas à IA atingido.")

        user_msg = Message(conversation_id=conversation.id, role="user", content=text)
        session.add(user_msg)
        if conversation.title == "Nova conversa":
            conversation.title = text[:60]
        session.commit()

        if command is not None:
            # Comandos de memória são executados pelo núcleo, não pela IA: a confirmação
            # só é dita depois que o banco confirmou.
            reply = self._memory_command(session, command, conversation, user_msg, device_id)
            msg = Message(
                conversation_id=conversation.id,
                role="assistant",
                content=reply,
                provider="jarvis",
                model="memória",
                latency_ms=0,
            )
            session.add(msg)
            conversation.updated_at = utcnow()
            session.commit()
            return user_msg, msg

        history = session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at.desc())
            .limit(self.settings.history_turns * 2)
        ).all()
        msgs = [ChatMessage(m.role, m.content) for m in reversed(history)]  # type: ignore[arg-type]
        memories = MemoryStore(session).context_for(text)
        system = system_prompt() + format_for_prompt(memories)

        t0 = time.monotonic()
        try:
            result = await asyncio.wait_for(
                self.provider.chat(msgs, system),
                timeout=self.settings.provider_timeout_s + 5,
            )
        except TimeoutError as e:
            audit.record(
                session,
                "provider.chat",
                "error",
                device_id,
                provider=self.provider.name,
                error="timeout",
            )
            raise ProviderError("A IA não respondeu a tempo.", retryable=True) from e
        except ProviderError as e:
            audit.record(
                session,
                "provider.chat",
                "error",
                device_id,
                provider=self.provider.name,
                error=e.user_message,
            )
            raise
        latency = int((time.monotonic() - t0) * 1000)

        assistant = Message(
            conversation_id=conversation.id,
            role="assistant",
            content=result.text,
            provider=result.provider,
            model=result.model,
            simulated=result.simulated,
            latency_ms=latency,
        )
        session.add(assistant)
        conversation.updated_at = utcnow()
        session.commit()
        audit.record(
            session,
            "provider.chat",
            "ok",
            device_id,
            provider=result.provider,
            model=result.model,
            latency_ms=latency,
            simulated=result.simulated,
        )
        return user_msg, assistant

    def _memory_command(
        self,
        session: Session,
        cmd: Command,
        conversation: Conversation,
        user_msg: Message,
        device_id: str | None,
    ) -> str:
        store = MemoryStore(session)
        if cmd.action == "remember":
            try:
                mem = store.add(
                    cmd.text,
                    source="chat",
                    conversation_id=conversation.id,
                    message_id=user_msg.id,
                )
            except ValueError as e:
                audit.record(session, "memory.add", "denied", device_id, reason=str(e))
                return str(e)
            audit.record(session, "memory.add", "ok", device_id, memory_id=mem.id)
            return f"Anotado: “{mem.content}”. Você pode ver ou corrigir no painel Memória."
        if cmd.action == "forget_last":
            last = session.scalars(
                select(Memory)
                .where(Memory.conversation_id == conversation.id)
                .order_by(Memory.created_at.desc())
                .limit(1)
            ).first()
            if last is None:
                return "Não guardei nada desta conversa."
            content = last.content
            store.delete(last)
            audit.record(session, "memory.delete", "ok", device_id, memory_id=last.id)
            return f"Feito, esqueci: “{content}”."
        # forget <assunto>
        matches = store.search(cmd.text, limit=4)
        if not matches:
            return "Não encontrei nenhuma memória sobre isso."
        if len(matches) > 1:
            opts = "; ".join(f"“{m.content}”" for m in matches[:3])
            return (
                f"Encontrei mais de uma memória: {opts}. Seja mais específico "
                "ou apague pelo painel Memória."
            )
        mem = matches[0]
        content = mem.content
        store.delete(mem)
        audit.record(session, "memory.delete", "ok", device_id, memory_id=mem.id)
        return f"Feito, esqueci: “{content}”."
