from __future__ import annotations

from fastapi import APIRouter, HTTPException, status

from .. import audit
from ..memory import MemoryStore
from ..models import Memory
from .deps import DeviceDep, SessionDep
from .schemas import MemoryIn, MemoryOut, MemoryPatch

router = APIRouter(prefix="/api/memories")


@router.get("", response_model=list[MemoryOut])
def list_memories(
    session: SessionDep, device: DeviceDep, q: str | None = None, status: str | None = None
) -> list[Memory]:
    return MemoryStore(session).list_all(status=status, q=q)


@router.post("", response_model=MemoryOut, status_code=201)
def create_memory(body: MemoryIn, session: SessionDep, device: DeviceDep) -> Memory:
    try:
        mem = MemoryStore(session).add(
            body.content, source="ui", kind=body.kind, subject=body.subject
        )
    except ValueError as e:
        audit.record(session, "memory.add", "denied", device.id, reason=str(e))
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e
    audit.record(session, "memory.add", "ok", device.id, memory_id=mem.id, source="ui")
    return mem


def _get(session: SessionDep, mem_id: str) -> Memory:
    mem = session.get(Memory, mem_id)
    if mem is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Memória não encontrada")
    return mem


@router.patch("/{mem_id}", response_model=MemoryOut)
def update_memory(mem_id: str, body: MemoryPatch, session: SessionDep, device: DeviceDep) -> Memory:
    mem = _get(session, mem_id)
    if body.status is not None and body.status not in ("active", "pending"):
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, "Status inválido")
    try:
        MemoryStore(session).update(mem, **body.model_dump(exclude_unset=True))
    except ValueError as e:
        raise HTTPException(status.HTTP_422_UNPROCESSABLE_CONTENT, str(e)) from e
    kind = "memory.approve" if body.status == "active" else "memory.update"
    audit.record(session, kind, "ok", device.id, memory_id=mem.id)
    return mem


@router.delete("/{mem_id}", status_code=204)
def delete_memory(mem_id: str, session: SessionDep, device: DeviceDep) -> None:
    mem = _get(session, mem_id)
    MemoryStore(session).delete(mem)
    audit.record(session, "memory.delete", "ok", device.id, memory_id=mem_id)
