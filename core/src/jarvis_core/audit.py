from __future__ import annotations

from typing import Any

from sqlalchemy.orm import Session

from .models import AuditEvent


def record(
    session: Session,
    kind: str,
    outcome: str,
    device_id: str | None = None,
    **detail: Any,
) -> AuditEvent:
    """Registra um evento. Não passe conteúdo sensível em ``detail``."""
    ev = AuditEvent(kind=kind, outcome=outcome, device_id=device_id, detail=detail)
    session.add(ev)
    session.commit()
    return ev
