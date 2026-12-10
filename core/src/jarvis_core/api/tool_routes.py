from __future__ import annotations

from fastapi import APIRouter, HTTPException, Query, Request, status
from sqlalchemy import select, update

from .. import audit
from ..models import ToolExecution
from ..orchestrator import Orchestrator
from ..providers import ProviderError
from ..timeutil import utcnow
from ..tools import Risk
from ..tools.policy import effective, load_policy, save_policy
from .deps import DeviceDep, SessionDep
from .schemas import ActionOut, MessageOut, ToolOut, ToolPolicyIn

router = APIRouter(prefix="/api")


def _orch(request: Request) -> Orchestrator:
    return request.app.state.orchestrator  # type: ignore[no-any-return]


@router.get("/tools", response_model=list[ToolOut])
def list_tools(request: Request, session: SessionDep, device: DeviceDep) -> list[ToolOut]:
    policy = load_policy(session)
    out = []
    for t in _orch(request).registry.all():
        eff = effective(t, policy)
        d = t.describe()
        out.append(
            ToolOut(
                name=t.name,
                description=t.description,
                risk=t.risk.value,
                enabled=eff["enabled"],
                confirm=eff["confirm"],
                confirm_configurable=t.risk == Risk.MEDIUM,
                mac_only=t.mac_only,
                timeout_s=t.timeout_s,
                parameters=d["parameters"],
            )
        )
    return out


@router.put("/tools/{name}/policy", response_model=list[ToolOut])
def set_tool_policy(
    name: str, body: ToolPolicyIn, request: Request, session: SessionDep, device: DeviceDep
) -> list[ToolOut]:
    spec = _orch(request).registry.get(name)
    if spec is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ferramenta não encontrada")
    if spec.risk == Risk.CRITICAL and body.enabled:
        raise HTTPException(status.HTTP_403_FORBIDDEN, "Ações críticas ficam bloqueadas no MVP")
    if body.confirm is not None and spec.risk != Risk.MEDIUM:
        raise HTTPException(
            status.HTTP_422_UNPROCESSABLE_CONTENT,
            "Só ferramentas de risco médio têm confirmação configurável",
        )
    policy = load_policy(session)
    entry = dict(policy.get(name, {}))
    entry.update(body.model_dump(exclude_none=True))
    policy[name] = entry
    save_policy(session, policy)
    audit.record(session, "tool.policy", "ok", device.id, tool=name, **entry)
    return list_tools(request, session, device)


@router.get("/actions", response_model=list[ActionOut])
def list_actions(
    session: SessionDep,
    device: DeviceDep,
    status_: str | None = Query(default=None, alias="status"),
    conversation_id: str | None = None,
) -> list[ToolExecution]:
    stmt = select(ToolExecution).order_by(ToolExecution.created_at.desc()).limit(100)
    if status_:
        stmt = stmt.where(ToolExecution.status == status_)
    if conversation_id:
        stmt = stmt.where(ToolExecution.conversation_id == conversation_id)
    return list(session.scalars(stmt))


def _get(session: SessionDep, action_id: str) -> ToolExecution:
    ex = session.get(ToolExecution, action_id)
    if ex is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Ação não encontrada")
    return ex


@router.post("/actions/{action_id}/confirm", response_model=MessageOut)
async def confirm_action(
    action_id: str, request: Request, session: SessionDep, device: DeviceDep
) -> MessageOut:
    ex = _get(session, action_id)
    try:
        msg = await _orch(request).confirm(session, ex, device.id)
    except ValueError as e:
        raise HTTPException(status.HTTP_409_CONFLICT, str(e)) from e
    except ProviderError as e:
        raise HTTPException(status.HTTP_502_BAD_GATEWAY, e.user_message) from e
    return MessageOut.model_validate(msg)


@router.post("/actions/{action_id}/cancel", response_model=ActionOut)
def cancel_action(
    action_id: str, request: Request, session: SessionDep, device: DeviceDep
) -> ToolExecution:
    ex = _get(session, action_id)
    _orch(request).cancel(session, ex, device.id)
    return ex


@router.post("/actions/cancel-pending")
def cancel_all_pending(session: SessionDep, device: DeviceDep) -> dict[str, int]:
    """Botão global de parada: cancela tudo que ainda não começou."""
    res = session.execute(
        update(ToolExecution)
        .where(ToolExecution.status == "pending")
        .values(status="cancelled", finished_at=utcnow(), error="Parada global")
    )
    session.commit()
    n = res.rowcount or 0  # type: ignore[attr-defined]
    audit.record(session, "tool.cancel_all", "ok", device.id, count=n)
    return {"cancelled": n}
