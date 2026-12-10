"""Política central de autorização (spec 7.3 e 8). Nada executa sem passar por aqui."""

from __future__ import annotations

from enum import StrEnum
from typing import Any

from sqlalchemy.orm import Session

from ..models import Setting
from ..timeutil import utcnow
from .base import Risk, ToolSpec

POLICY_KEY = "tool_policy"


class Decision(StrEnum):
    RUN = "run"
    CONFIRM = "confirm"
    DENY = "deny"


def load_policy(session: Session) -> dict[str, dict[str, Any]]:
    row = session.get(Setting, POLICY_KEY)
    return dict(row.value) if row and isinstance(row.value, dict) else {}


def save_policy(session: Session, policy: dict[str, dict[str, Any]]) -> None:
    row = session.get(Setting, POLICY_KEY) or Setting(key=POLICY_KEY)
    row.value, row.updated_at = policy, utcnow()
    session.add(row)
    session.commit()


def effective(spec: ToolSpec, policy: dict[str, dict[str, Any]]) -> dict[str, bool]:
    p = policy.get(spec.name, {})
    enabled = bool(p.get("enabled", spec.risk != Risk.CRITICAL))
    # Médio: configurável (padrão pedir). Alto: sempre pede. Baixo: nunca pede.
    confirm = bool(p.get("confirm", True)) if spec.risk == Risk.MEDIUM else spec.risk != Risk.LOW
    return {"enabled": enabled and spec.risk != Risk.CRITICAL, "confirm": confirm}


def decide(spec: ToolSpec, policy: dict[str, dict[str, Any]], *, untrusted: bool) -> Decision:
    """``untrusted``: o pedido veio depois de o modelo ler conteúdo externo (página, arquivo).

    Nesse caso, qualquer ação acima de risco baixo exige confirmação humana: uma página
    nunca autoriza uma ação sozinha.
    """
    eff = effective(spec, policy)
    if not eff["enabled"]:
        return Decision.DENY
    if spec.risk == Risk.LOW:
        return Decision.RUN
    if spec.risk == Risk.MEDIUM and not eff["confirm"] and not untrusted:
        return Decision.RUN
    return Decision.CONFIRM
