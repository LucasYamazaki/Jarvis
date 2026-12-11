"""Orquestrador: recebe texto, monta contexto (persona + memória + ferramentas), chama o
provedor, aplica a política de autorização e registra tudo.

Regra inegociável (spec 8): a IA só PROPÕE ações. Quem valida, pede confirmação e executa é
este módulo. Respostas nunca são inventadas: falha vira erro claro.
"""

from __future__ import annotations

import asyncio
import logging
import re
import time
from dataclasses import dataclass, field
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from . import audit
from .config import Settings
from .memory import Command, MemoryStore, format_for_prompt, parse_command
from .models import AuditEvent, Conversation, Memory, Message, ToolExecution
from .persona import system_prompt
from .providers import ChatMessage, LLMProvider, ProviderError, ProviderResult
from .timeutil import utcnow
from .tools import ToolContext, ToolError, ToolRegistry, default_registry
from .tools.executor import (
    execute,
    parse_tool_call,
    result_for_model,
    strip_tool_tags,
    validate,
)
from .tools.policy import Decision, decide, load_policy

log = logging.getLogger(__name__)

_YES = re.compile(
    r"^(?:jarvis[, ]+)?"
    r"(sim|pode|pode sim|confirmo|confirma|ok|claro|manda ver|faz|faça|isso)[.!]*$",
    re.I,
)
_NO = re.compile(
    r"^(?:jarvis[, ]+)?(n[aã]o|cancela|cancelar|deixa|deixa pra l[aá]|para)[.!]*$", re.I
)


class BudgetExceeded(ProviderError):
    pass


@dataclass
class Turn:
    """Estado de um turno: mensagens para o modelo e metadados da resposta final."""

    msgs: list[ChatMessage]
    system: str
    provider: str = ""
    model: str = ""
    simulated: bool = False
    tools_used: list[str] = field(default_factory=list)


class Orchestrator:
    def __init__(
        self,
        settings: Settings,
        provider: LLMProvider,
        registry: ToolRegistry | None = None,
        tool_ctx: ToolContext | None = None,
    ) -> None:
        self.settings = settings
        self.provider = provider
        self.registry = registry or default_registry()
        self.tool_ctx = tool_ctx or ToolContext(
            allowed_dirs=[d.expanduser() for d in settings.allowed_dirs],
            allowed_apps=settings.allowed_apps,
        )

    # ------------------------------------------------------------------ utilidades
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

    def tools_prompt(self) -> str:
        if not self.settings.tools_enabled:
            return ""
        lines = "\n".join(t.prompt_line() for t in self.registry.all())
        return (
            "\nFerramentas: quando precisar de informação atual ou de agir no Mac, responda "
            "SOMENTE com uma linha no formato\n"
            '<tool>{"name": "nome", "args": {"parametro": "valor"}}</tool>\n'
            "e espere o resultado. Uma ferramenta por vez. Não invente resultados. "
            "Se não houver ferramenta adequada, diga que ainda não consegue fazer isso.\n"
            f"{lines}\n"
        )

    def pending_action(self, session: Session, conversation_id: str) -> ToolExecution | None:
        return session.scalars(
            select(ToolExecution)
            .where(
                ToolExecution.conversation_id == conversation_id,
                ToolExecution.status == "pending",
            )
            .order_by(ToolExecution.created_at.desc())
            .limit(1)
        ).first()

    # ------------------------------------------------------------------ entrada
    async def reply(
        self, session: Session, conversation: Conversation, text: str, device_id: str | None
    ) -> tuple[Message, Message]:
        text = text.strip()
        if not text:
            raise ValueError("Mensagem vazia")
        if len(text) > self.settings.max_user_chars:
            raise ValueError(f"Mensagem longa demais (máx. {self.settings.max_user_chars})")

        command = parse_command(text)
        pending = self.pending_action(session, conversation.id)
        answer_to_pending = pending is not None and bool(_YES.match(text) or _NO.match(text))
        needs_ai = command is None and not (pending is not None and _NO.match(text))
        limit = self.settings.monthly_request_limit
        if needs_ai and limit and self.requests_this_month(session) >= limit:
            raise BudgetExceeded(f"Limite mensal de {limit} chamadas à IA atingido.")

        user_msg = Message(conversation_id=conversation.id, role="user", content=text)
        session.add(user_msg)
        if conversation.title == "Nova conversa":
            conversation.title = text[:60]
        session.commit()

        if command is not None:
            # Comandos de memória são executados pelo núcleo, não pela IA.
            reply = self._memory_command(session, command, conversation, user_msg, device_id)
            return user_msg, self._save_reply(session, conversation, reply, "jarvis", "memória")

        if pending is not None and not answer_to_pending:
            # Assunto mudou: a ação pendente expira, nunca é executada sem um "sim" explícito.
            self._finish(session, pending, "cancelled", error="Expirou: o assunto mudou.")
            pending = None

        turn = self._new_turn(session, conversation, text)
        if pending is not None:
            if _NO.match(text):
                self._finish(session, pending, "cancelled")
                audit.record(session, "tool.cancel", "ok", device_id, tool=pending.tool)
                return user_msg, self._save_reply(
                    session, conversation, "Certo, não fiz nada.", "jarvis", "ferramentas"
                )
            await self._run_confirmed(session, pending, turn, device_id)

        final = await self._loop(session, conversation, turn, device_id, text, step0=0)
        return user_msg, final

    # ------------------------------------------------------------------ laço do modelo
    def _new_turn(self, session: Session, conversation: Conversation, text: str) -> Turn:
        history = session.scalars(
            select(Message)
            .where(Message.conversation_id == conversation.id)
            .order_by(Message.created_at.desc())
            .limit(self.settings.history_turns * 2)
        ).all()
        msgs = [ChatMessage(m.role, m.content) for m in reversed(history)]  # type: ignore[arg-type]
        memories = MemoryStore(session).context_for(text)
        system = system_prompt() + format_for_prompt(memories) + self.tools_prompt()
        return Turn(msgs=msgs, system=system)

    async def _call_model(
        self, session: Session, turn: Turn, device_id: str | None
    ) -> ProviderResult:
        t0 = time.monotonic()
        try:
            result = await asyncio.wait_for(
                self.provider.chat(turn.msgs, turn.system),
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
        turn.provider, turn.model, turn.simulated = result.provider, result.model, result.simulated
        return result

    async def _loop(
        self,
        session: Session,
        conversation: Conversation,
        turn: Turn,
        device_id: str | None,
        request_text: str,
        step0: int,
    ) -> Message:
        t0 = time.monotonic()
        max_steps = self.settings.max_tool_steps if self.settings.tools_enabled else 0
        policy = load_policy(session)
        text = ""
        for step in range(step0, max_steps + 1):
            result = await self._call_model(session, turn, device_id)
            text = result.text
            call = parse_tool_call(text) if max_steps else None
            if call is None or step >= max_steps:
                break
            turn.msgs.append(ChatMessage("assistant", text))
            if isinstance(call, str):
                turn.msgs.append(ChatMessage("user", f"[ERRO DE FORMATO] {call}"))
                continue
            name, args = call
            spec = self.registry.get(name)
            if spec is None:
                turn.msgs.append(ChatMessage("user", f"[ERRO] Ferramenta inexistente: {name}."))
                continue
            try:
                parsed = validate(spec, args)
            except ToolError as e:
                turn.msgs.append(ChatMessage("user", f"[ERRO] {e.message}"))
                continue
            untrusted = bool(turn.tools_used)  # já leu conteúdo externo neste turno
            decision = decide(spec, policy, untrusted=untrusted)
            ex = ToolExecution(
                conversation_id=conversation.id,
                device_id=device_id,
                tool=name,
                args=parsed.model_dump(),
                risk=spec.risk.value,
                status="pending",
                request_text=request_text,
            )
            session.add(ex)
            session.commit()
            if decision == Decision.DENY:
                self._finish(session, ex, "denied", error="Bloqueada pela política.")
                audit.record(session, "tool.denied", "denied", device_id, tool=name)
                turn.msgs.append(
                    ChatMessage(
                        "user",
                        result_for_model(
                            name,
                            None,
                            "ferramenta desativada pelo Lucas; diga que não pode fazer isso",
                        ),
                    )
                )
                continue
            if decision == Decision.CONFIRM:
                audit.record(session, "tool.confirm_requested", "ok", device_id, tool=name)
                return self._save_reply(
                    session,
                    conversation,
                    self.confirmation_text(spec.name, ex.args),
                    "jarvis",
                    "ferramentas",
                )
            await self._run(session, ex, turn, device_id)
        final_text = strip_tool_tags(text) or "Não consegui concluir. Pode reformular?"
        return self._save_reply(
            session,
            conversation,
            final_text,
            turn.provider,
            turn.model,
            simulated=turn.simulated,
            latency_ms=int((time.monotonic() - t0) * 1000),
        )

    async def _run(
        self, session: Session, ex: ToolExecution, turn: Turn, device_id: str | None
    ) -> None:
        spec = self.registry.get(ex.tool)
        assert spec is not None
        try:
            result, ms = await execute(spec, spec.params.model_validate(ex.args), self.tool_ctx)
        except ToolError as e:
            self._finish(session, ex, "error", error=e.message)
            audit.record(session, "tool.run", "error", device_id, tool=ex.tool, error=e.message)
            turn.msgs.append(ChatMessage("user", result_for_model(ex.tool, None, e.message)))
        else:
            ex.duration_ms = ms
            self._finish(session, ex, "ok", result=result)
            audit.record(session, "tool.run", "ok", device_id, tool=ex.tool, duration_ms=ms)
            turn.msgs.append(ChatMessage("user", result_for_model(ex.tool, result, None)))
        turn.tools_used.append(ex.tool)

    async def _run_confirmed(
        self, session: Session, ex: ToolExecution, turn: Turn, device_id: str | None
    ) -> None:
        # Idempotência: só executa se ainda estiver pendente.
        if ex.status != "pending":
            return
        audit.record(session, "tool.confirmed", "ok", device_id, tool=ex.tool)
        turn.msgs.append(ChatMessage("user", f"(O Lucas confirmou a ação {ex.tool}.)"))
        await self._run(session, ex, turn, device_id)

    async def confirm(self, session: Session, ex: ToolExecution, device_id: str | None) -> Message:
        """Confirmação por botão na interface (equivale a dizer "sim")."""
        conversation = session.get(Conversation, ex.conversation_id)
        if conversation is None or ex.status != "pending":
            raise ValueError("Essa ação não está mais pendente.")
        turn = self._new_turn(session, conversation, ex.request_text or "")
        await self._run_confirmed(session, ex, turn, device_id)
        return await self._loop(session, conversation, turn, device_id, ex.request_text or "", 1)

    def cancel(self, session: Session, ex: ToolExecution, device_id: str | None) -> None:
        if ex.status == "pending":
            self._finish(session, ex, "cancelled")
            audit.record(session, "tool.cancel", "ok", device_id, tool=ex.tool)

    @staticmethod
    def confirmation_text(tool: str, args: dict) -> str:  # type: ignore[type-arg]
        if tool == "abrir_app":
            what = f"abrir o app “{args.get('app')}”"
        elif tool == "abrir_site":
            what = f"abrir {args.get('url')} no navegador"
        elif tool == "criar_nota":
            what = f"criar o arquivo “{args.get('nome')}” na sua pasta do Jarvis"
        else:
            what = f"usar a ferramenta {tool} com {args}"
        return f"Posso {what}? Diga “sim” para confirmar ou “não” para cancelar."

    # ------------------------------------------------------------------ persistência
    def _finish(
        self,
        session: Session,
        ex: ToolExecution,
        status: str,
        *,
        result: dict | None = None,
        error: str | None = None,
    ) -> None:  # type: ignore[type-arg]
        ex.status, ex.result, ex.error, ex.finished_at = status, result, error, utcnow()
        session.commit()

    def _save_reply(
        self,
        session: Session,
        conversation: Conversation,
        text: str,
        provider: str,
        model: str,
        *,
        simulated: bool = False,
        latency_ms: int = 0,
    ) -> Message:
        msg = Message(
            conversation_id=conversation.id,
            role="assistant",
            content=text,
            provider=provider,
            model=model,
            simulated=simulated,
            latency_ms=latency_ms,
        )
        session.add(msg)
        conversation.updated_at = utcnow()
        session.commit()
        return msg

    # ------------------------------------------------------------------ memória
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
