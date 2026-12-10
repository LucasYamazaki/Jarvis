"""Autenticação por dispositivo: cada cliente recebe um token na hora do pareamento.

Só o hash SHA-256 do token fica no banco; o token aparece uma única vez.
"""

from __future__ import annotations

import hashlib
import secrets

from sqlalchemy import select
from sqlalchemy.orm import Session

from .models import Device
from .timeutil import utcnow


def hash_token(token: str) -> str:
    return hashlib.sha256(token.encode()).hexdigest()


def create_device(session: Session, name: str) -> tuple[Device, str]:
    token = "jv_" + secrets.token_urlsafe(32)
    device = Device(name=name, token_hash=hash_token(token))
    session.add(device)
    session.commit()
    return device, token


def authenticate(session: Session, token: str) -> Device | None:
    if not token:
        return None
    device = session.scalar(select(Device).where(Device.token_hash == hash_token(token)))
    if device is None or device.revoked_at is not None:
        return None
    device.last_seen_at = utcnow()
    session.commit()
    return device


def revoke_device(session: Session, device_id: str) -> bool:
    device = session.get(Device, device_id)
    if device is None:
        return False
    device.revoked_at = utcnow()
    session.commit()
    return True
