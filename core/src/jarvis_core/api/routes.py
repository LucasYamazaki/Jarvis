from __future__ import annotations

from datetime import timedelta

from fastapi import APIRouter, BackgroundTasks, HTTPException, Request, status
from sqlalchemy import select

from .. import __version__, audit
from ..models import AuditEvent, Conversation, Message, Setting
from ..orchestrator import BudgetExceeded, Orchestrator
from ..providers import ProviderError, build_provider, close, warm
from ..timeutil import utcnow
from .deps import DeviceDep, SessionDep
from .schemas import (
    AuditOut,
    ConversationOut,
    MessageOut,
    ProviderIn,
    SendIn,
    SendOut,
    StatusOut,
    VoiceControl,
    VoiceStateIn,
    VoiceStateOut,
)

PROVIDERS = ["claude", "ollama", "gemini", "mock"]

router = APIRouter(prefix="/api")


@router.get("/health")
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}


def _orch(request: Request) -> Orchestrator:
    return request.app.state.orchestrator  # type: ignore[no-any-return]


@router.get("/status", response_model=StatusOut)
async def get_status(request: Request, session: SessionDep, device: DeviceDep) -> StatusOut:
    orch = _orch(request)
    h = await orch.provider.health()
    return StatusOut(
        version=__version__,
        provider=h.provider,
        model=h.model,
        provider_ok=h.ok,
        provider_detail=h.detail,
        simulated=h.simulated,
        available_providers=PROVIDERS,
        requests_this_month=orch.requests_this_month(session),
        monthly_request_limit=orch.settings.monthly_request_limit,
        device=device.name,
    )


@router.put("/settings/provider", response_model=StatusOut)
async def set_provider(
    body: ProviderIn, request: Request, session: SessionDep, device: DeviceDep
) -> StatusOut:
    if body.provider not in PROVIDERS:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Provedor desconhecido")
    orch = _orch(request)
    old, orch.provider = orch.provider, build_provider(orch.settings, body.provider)
    await close(old)
    await warm(orch.provider)
    row = session.get(Setting, "provider") or Setting(key="provider")
    row.value, row.updated_at = body.provider, utcnow()
    session.add(row)
    session.commit()
    audit.record(session, "settings.provider", "ok", device.id, provider=body.provider)
    return await get_status(request, session, device)


@router.get("/conversations", response_model=list[ConversationOut])
def list_conversations(session: SessionDep, device: DeviceDep) -> list[Conversation]:
    return list(
        session.scalars(select(Conversation).order_by(Conversation.updated_at.desc()).limit(100))
    )


@router.post("/conversations", response_model=ConversationOut, status_code=201)
def create_conversation(session: SessionDep, device: DeviceDep) -> Conversation:
    conv = Conversation()
    session.add(conv)
    session.commit()
    return conv


def _get_conv(session: SessionDep, conv_id: str) -> Conversation:
    conv = session.get(Conversation, conv_id)
    if conv is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Conversa não encontrada")
    return conv


@router.delete("/conversations/{conv_id}", status_code=204)
def delete_conversation(conv_id: str, session: SessionDep, device: DeviceDep) -> None:
    session.delete(_get_conv(session, conv_id))
    session.commit()
    audit.record(session, "conversation.delete", "ok", device.id, conversation_id=conv_id)


@router.get("/conversations/{conv_id}/messages", response_model=list[MessageOut])
def list_messages(conv_id: str, session: SessionDep, device: DeviceDep) -> list[Message]:
    return list(_get_conv(session, conv_id).messages)


@router.post("/conversations/{conv_id}/messages", response_model=SendOut)
async def send_message(
    conv_id: str, body: SendIn, request: Request, session: SessionDep, device: DeviceDep
) -> SendOut:
    conv = _get_conv(session, conv_id)
    try:
        user, assistant = await _orch(request).reply(session, conv, body.text, device.id)
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e
    except BudgetExceeded as e:
        raise HTTPException(status.HTTP_429_TOO_MANY_REQUESTS, e.user_message) from e
    except ProviderError as e:
        # Nunca inventar resposta: devolve o erro claro e a mensagem do usuário fica salva.
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, e.user_message) from e
    return SendOut(
        user=MessageOut.model_validate(user), assistant=MessageOut.model_validate(assistant)
    )


@router.get("/audit", response_model=list[AuditOut])
def list_audit(session: SessionDep, device: DeviceDep, limit: int = 50) -> list[AuditEvent]:
    return list(
        session.scalars(select(AuditEvent).order_by(AuditEvent.ts.desc()).limit(min(limit, 500)))
    )


# ---- Serviço de voz do Mac (Fase 3) ------------------------------------------
# Estado só em memória: informativo para a interface. O "mudo" é o botão de desligar
# microfone e palavra-chave imediatamente (spec 5.2).
VOICE_STATES = {"mic_off", "waiting_wake", "listening", "processing", "speaking", "error"}


def _voice(request: Request) -> dict:  # type: ignore[type-arg]
    v = getattr(request.app.state, "voice", None)
    if v is None:
        v = request.app.state.voice = {
            "state": "offline",
            "detail": "",
            "updated_at": None,
            "muted": False,
        }
    return v  # type: ignore[no-any-return]


def _voice_out(v: dict) -> VoiceStateOut:  # type: ignore[type-arg]
    ts = v["updated_at"]
    online = ts is not None and utcnow() - ts < timedelta(seconds=30)
    return VoiceStateOut(
        state=v["state"] if online else "offline",
        detail=v["detail"],
        updated_at=ts,
        online=online,
        muted=v["muted"],
    )


@router.get("/voice/state", response_model=VoiceStateOut)
def get_voice_state(request: Request, device: DeviceDep) -> VoiceStateOut:
    return _voice_out(_voice(request))


@router.put("/voice/state", response_model=VoiceStateOut)
async def put_voice_state(
    body: VoiceStateIn, request: Request, tasks: BackgroundTasks, device: DeviceDep
) -> VoiceStateOut:
    if body.state not in VOICE_STATES:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Estado de voz inválido")
    v = _voice(request)
    v.update(state=body.state, detail=body.detail, updated_at=utcnow())
    spotify = _orch(request).tool_ctx.spotify
    if spotify is not None:
        # Depois da resposta: a escuta não espera o Spotify.
        tasks.add_task(spotify.on_voice_state, body.state)
    return _voice_out(v)


@router.get("/voice/follow-up")
async def get_voice_follow_up(request: Request, device: DeviceDep) -> dict[str, bool]:
    """Com música tocando, não vale reabrir o microfone sozinho: a letra viraria pergunta."""
    spotify = _orch(request).tool_ctx.spotify
    return {"allowed": spotify is None or not await spotify.still_playing()}


@router.get("/voice/control", response_model=VoiceControl)
def get_voice_control(request: Request, device: DeviceDep) -> VoiceControl:
    return VoiceControl(muted=_voice(request)["muted"])


@router.put("/voice/control", response_model=VoiceControl)
def put_voice_control(
    body: VoiceControl, request: Request, session: SessionDep, device: DeviceDep
) -> VoiceControl:
    _voice(request)["muted"] = body.muted
    audit.record(session, "voice.mute", "ok", device.id, muted=body.muted)
    return VoiceControl(muted=body.muted)
