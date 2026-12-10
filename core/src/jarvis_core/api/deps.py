from __future__ import annotations

from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from ..auth import authenticate
from ..models import Device


def get_session(request: Request) -> Iterator[Session]:
    yield from request.app.state.db.session()


SessionDep = Annotated[Session, Depends(get_session)]


def require_device(session: SessionDep, authorization: str | None = Header(default=None)) -> Device:
    token = ""
    if authorization and authorization.lower().startswith("bearer "):
        token = authorization[7:].strip()
    device = authenticate(session, token)
    if device is None:
        raise HTTPException(
            status.HTTP_401_UNAUTHORIZED,
            "Dispositivo não autorizado. Pareie com: jarvis pair <nome>",
            headers={"WWW-Authenticate": "Bearer"},
        )
    return device


DeviceDep = Annotated[Device, Depends(require_device)]
