"""Claude pelo plano de assinatura (Pro) do próprio usuário, via Claude Agent SDK.

O SDK traz o programa Claude Code e o login é feito nele (``jarvis claude-login``), direto com a
Anthropic: o Jarvis nunca vê nem guarda a credencial. O uso sai dos limites do plano. Chaves de API
são ignoradas de propósito, para nunca gerar cobrança por uso.

O Claude Code entra aqui só como modelo de conversa: sem ferramentas, sem ler arquivos ou
configurações do Mac. Quem age é o orquestrador do Jarvis, com a política de permissões.

Para a voz responder rápido, um processo já aberto fica à espera da próxima pergunta. Cada processo
atende uma pergunta só, e o histórico vem sempre do banco do Jarvis.
"""

from __future__ import annotations

import asyncio
import contextlib
import json
import logging
import os
import shutil
import time
from datetime import datetime
from pathlib import Path

import claude_agent_sdk as sdk

from ..persona import BASE_PROMPT
from .base import ChatMessage, ProviderError, ProviderHealth, ProviderResult

log = logging.getLogger(__name__)

LOGIN_HINT = "Rode no Terminal: uv run jarvis claude-login"
DEFAULT_BLOCK_S = 15 * 60  # pausa quando o limite acaba e o Claude não diz a hora de volta

CLI_ENV = {
    # Vazias = ignoradas: sem isso, uma chave no ambiente teria prioridade sobre o plano.
    "ANTHROPIC_API_KEY": "",
    "ANTHROPIC_AUTH_TOKEN": "",
    "ENABLE_CLAUDEAI_MCP_SERVERS": "false",
    "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    "CLAUDE_CODE_MAX_RETRIES": "2",  # falhar logo e usar a reserva
}


def cli_path() -> str | None:
    """Programa do Claude Code: o que vem com o SDK ou, na falta dele, o instalado no Mac."""
    bundled = Path(sdk.__file__).parent / "_bundled" / "claude"
    return str(bundled) if bundled.is_file() else shutil.which("claude")


class ClaudeProvider:
    name = "claude"

    def __init__(
        self, model: str, effort: sdk.EffortLevel, timeout_s: float, workdir: Path
    ) -> None:
        self.model = model
        self.effort = effort
        self.timeout_s = timeout_s
        self.workdir = workdir
        self.blocked_until = 0.0
        self._spare: asyncio.Task[sdk.ClaudeSDKClient] | None = None
        self._closing: set[asyncio.Task[None]] = set()

    # ------------------------------------------------------------------ processo
    def _options(self) -> sdk.ClaudeAgentOptions:
        self.workdir.mkdir(parents=True, exist_ok=True)
        return sdk.ClaudeAgentOptions(
            model=self.model,
            effort=self.effort,
            system_prompt=BASE_PROMPT,
            tools=[],
            setting_sources=[],
            strict_mcp_config=True,
            permission_mode="dontAsk",
            max_turns=1,
            cwd=self.workdir,
            cli_path=cli_path(),
            env=CLI_ENV,
            extra_args={"no-session-persistence": None},
            stderr=lambda line: log.debug("claude: %s", line),
        )

    async def _auth_status(self) -> dict[str, object]:
        cli = cli_path()
        if cli is None:
            raise ProviderError("Não encontrei o programa do Claude. Rode: uv sync")
        proc = await asyncio.create_subprocess_exec(
            cli,
            "auth",
            "status",
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.DEVNULL,
            env={**os.environ, **CLI_ENV},
        )
        try:
            out, _ = await asyncio.wait_for(proc.communicate(), 10)
            data = json.loads(out)
        except (TimeoutError, ValueError) as e:
            raise ProviderError("Não consegui verificar o login do Claude.") from e
        finally:
            if proc.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    proc.kill()
        return data if isinstance(data, dict) else {}

    async def _check_login(self) -> None:
        st = await self._auth_status()
        if not st.get("loggedIn"):
            raise ProviderError(f"Falta entrar na sua conta do Claude. {LOGIN_HINT}")
        if st.get("authMethod") not in ("claude.ai", "oauth_token"):
            raise ProviderError(
                f"O login do Claude neste Mac não é o do plano de assinatura. {LOGIN_HINT}"
            )

    async def _open(self) -> sdk.ClaudeSDKClient:
        await self._check_login()
        client = sdk.ClaudeSDKClient(self._options())
        await client.connect()
        return client

    def _prepare_spare(self) -> None:
        if self._spare is None:
            self._spare = asyncio.create_task(self._open())
            # Falha aqui não é erro: ela aparece, explicada, quando houver uma pergunta.
            self._spare.add_done_callback(lambda t: t.cancelled() or t.exception())

    async def _take(self) -> sdk.ClaudeSDKClient:
        spare, self._spare = self._spare, None
        if spare is not None:
            try:
                return await spare
            except (sdk.ClaudeSDKError, ProviderError):
                pass  # preparado antes do login ou sem rede: tenta de novo agora
        return await self._open()

    def _discard(self, client: sdk.ClaudeSDKClient) -> None:
        async def close() -> None:
            with contextlib.suppress(Exception):
                await client.disconnect()

        task = asyncio.create_task(close())  # não atrasa a resposta
        self._closing.add(task)
        task.add_done_callback(self._closing.discard)

    async def _drop_spare(self) -> None:
        spare, self._spare = self._spare, None
        if spare is None:
            return
        if not spare.done():
            spare.cancel()
        with contextlib.suppress(Exception, asyncio.CancelledError):
            self._discard(await spare)

    async def warm(self) -> None:
        self._prepare_spare()

    async def close(self) -> None:
        await self._drop_spare()
        if self._closing:
            await asyncio.gather(*self._closing)

    # ------------------------------------------------------------------ conversa
    async def chat(self, messages: list[ChatMessage], system: str) -> ProviderResult:
        if time.time() < self.blocked_until:
            raise self._limit_error()
        prompt = build_prompt(messages, system)
        try:
            async with asyncio.timeout(self.timeout_s):
                try:
                    return await self._ask(prompt)
                except sdk.CLIConnectionError:
                    log.info("processo do Claude caiu; abrindo outro")
                    return await self._ask(prompt)
        except TimeoutError as e:
            raise ProviderError(
                "O Claude demorou demais para responder.", retryable=True, use_backup=True
            ) from e
        except sdk.ClaudeSDKError as e:
            log.warning("falha no Claude: %s", type(e).__name__)
            raise ProviderError(
                "O programa do Claude falhou.", retryable=True, use_backup=True
            ) from e

    async def _ask(self, prompt: str) -> ProviderResult:
        client = await self._take()
        self._prepare_spare()
        text, model = "", self.model
        error: str | None = None
        result: sdk.ResultMessage | None = None
        try:
            await client.query(prompt)
            async for msg in client.receive_response():
                if isinstance(msg, sdk.RateLimitEvent):
                    self._note_limit(msg.rate_limit_info)
                elif isinstance(msg, sdk.AssistantMessage):
                    if msg.error:
                        error = msg.error
                    else:
                        model = msg.model
                        text += "".join(b.text for b in msg.content if isinstance(b, sdk.TextBlock))
                elif isinstance(msg, sdk.ResultMessage):
                    result = msg
        finally:
            self._discard(client)
        if error or result is None or result.is_error:
            status = result.api_error_status if result else None
            log.warning("erro do Claude: %s (HTTP %s)", error, status)
            if error == "authentication_failed" or status in (401, 403):
                await self._drop_spare()  # também foi aberto com o login vencido
            raise self._error(error, status)
        if not text.strip():
            raise ProviderError(
                "O Claude devolveu uma resposta vazia.", retryable=True, use_backup=True
            )
        return ProviderResult(text=text.strip(), provider=self.name, model=model)

    def _error(self, error: str | None, status: int | None) -> ProviderError:
        if error == "authentication_failed" or status in (401, 403):
            return ProviderError(f"O login do Claude venceu ou foi recusado. {LOGIN_HINT}")
        if error in ("rate_limit", "billing_error") or status == 429:
            if self.blocked_until <= time.time():
                self.blocked_until = time.time() + DEFAULT_BLOCK_S
            return self._limit_error()
        if error == "invalid_request" or status in (400, 404):
            return ProviderError(
                f"O Claude recusou o pedido. Confira o modelo configurado ({self.model})."
            )
        return ProviderError(
            "Não consegui falar com o Claude. Verifique a internet.",
            retryable=True,
            use_backup=True,
        )

    # ------------------------------------------------------------------ limites do plano
    def _note_limit(self, info: sdk.RateLimitInfo) -> None:
        # Créditos extras são pagos à parte: se o plano acabou, pausa em vez de gastar mais.
        paid = info.rate_limit_type == "overage" or bool(info.raw.get("isUsingOverage"))
        if info.status == "rejected" or paid:
            self.blocked_until = float(info.resets_at or time.time() + DEFAULT_BLOCK_S)

    def _limit_text(self) -> str:
        back = datetime.fromtimestamp(self.blocked_until)
        fmt = "%H:%M" if back.date() == datetime.now().date() else "%d/%m às %H:%M"
        return f"Limite do plano do Claude atingido até {back:{fmt}}"

    def _limit_error(self) -> ProviderError:
        return ProviderError(f"{self._limit_text()}.", use_backup=True)

    async def health(self) -> ProviderHealth:
        try:
            await self._check_login()
        except ProviderError as e:
            return ProviderHealth(False, self.name, self.model, e.user_message)
        if time.time() < self.blocked_until:
            return ProviderHealth(False, self.name, self.model, self._limit_text())
        return ProviderHealth(True, self.name, self.model, "Pronto (seu plano do Claude)")


def build_prompt(messages: list[ChatMessage], system: str) -> str:
    """Junta contexto do turno e conversa em uma mensagem.

    A persona já está no processo aberto; o que muda a cada turno (hora, memórias, ferramentas)
    vem aqui. A conversa vai em JSON para que nenhum texto consiga se passar por outra mensagem.
    """
    context = system.removeprefix(BASE_PROMPT).strip()
    history = json.dumps(
        [{"role": m.role, "content": m.content} for m in messages], ensure_ascii=False, indent=0
    )
    return (
        f"<contexto>\n{context}\n</contexto>\n\n"
        f"<conversa>\n{history}\n</conversa>\n\n"
        "Você é o assistant desta conversa. Escreva somente a sua próxima mensagem, em texto "
        "comum, sem JSON em volta."
    )
