"""Audit log: who did what to which ticket. Rows are added to the caller's transaction, so the
log entry and the change are saved together or not at all."""

from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import AuditLog, Ticket


def record(
    session: AsyncSession,
    action: str,
    *,
    actor_user_id: int | None,
    branch_id: int | None,
    ticket: Ticket | None = None,
    **payload: Any,
) -> None:
    if ticket is not None:
        payload.setdefault("code", ticket.code)
    session.add(
        AuditLog(
            action=action,
            actor_user_id=actor_user_id,
            branch_id=branch_id,
            ticket_id=ticket.id if ticket is not None else None,
            payload=payload,
        )
    )
