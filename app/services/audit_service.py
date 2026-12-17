"""Audit trail: records who did what, when, and (for edits) old -> new values.

`add()` only adds a row to the current session, so the audit entry is saved in the SAME
transaction as the change it describes (both succeed or both roll back).
`record()` adds and commits (for actions that have no other database change).
"""
import json
from datetime import date, datetime, time
from decimal import Decimal

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models.audit import AuditLog
from app.models.user import User


def _norm(v):
    if isinstance(v, Decimal):
        return float(v)
    if isinstance(v, (datetime, date)):
        return v.isoformat()
    return v


def diff(obj, new: dict, skip: tuple = ()) -> dict:
    """Return {field: [old, new]} for fields whose value really changed."""
    changes = {}
    for key, value in new.items():
        if key in skip:
            continue
        old = _norm(getattr(obj, key))
        value = _norm(value)
        if isinstance(old, float) or isinstance(value, float):
            try:
                if abs(float(old or 0) - float(value or 0)) < 1e-9:
                    continue
            except (TypeError, ValueError):
                pass
        elif old == value:
            continue
        changes[key] = [old, value]
    return changes


def add(db: Session, actor: User | None, action: str, entity: str, entity_id: int | None = None,
        details: dict | None = None, ip: str | None = None, actor_name: str | None = None) -> None:
    db.add(AuditLog(
        user_id=actor.user_id if actor else None,
        user_name=(actor.full_name if actor else actor_name) or "system",
        action=action, entity=entity, entity_id=entity_id,
        details=json.dumps(details, default=str, ensure_ascii=False) if details else None,
        ip_address=ip, created_at=datetime.now()))


def record(db: Session, actor: User | None, action: str, entity: str, entity_id: int | None = None,
           details: dict | None = None, ip: str | None = None, actor_name: str | None = None) -> None:
    add(db, actor, action, entity, entity_id, details, ip, actor_name)
    db.commit()


def list_logs(db: Session, *, entity: str | None, action: str | None, user_id: int | None,
              start: date | None, end: date | None, q: str | None, page: int, page_size: int):
    conds = []
    if entity:
        conds.append(AuditLog.entity == entity)
    if action:
        conds.append(AuditLog.action == action)
    if user_id:
        conds.append(AuditLog.user_id == user_id)
    if start:
        conds.append(AuditLog.created_at >= datetime.combine(start, time.min))
    if end:
        conds.append(AuditLog.created_at <= datetime.combine(end, time.max))
    if q:
        needle = q.lower()
        conds.append(func.lower(AuditLog.user_name).contains(needle, autoescape=True)
                     | func.lower(AuditLog.details).contains(needle, autoescape=True))
    total = db.scalar(select(func.count()).select_from(AuditLog).where(*conds)) or 0
    rows = db.scalars(select(AuditLog).where(*conds).order_by(AuditLog.log_id.desc())
                      .offset((page - 1) * page_size).limit(page_size)).all()
    items = []
    for r in rows:
        try:
            details = json.loads(r.details) if r.details else None
        except ValueError:
            details = r.details
        items.append({"log_id": r.log_id, "user_id": r.user_id, "user_name": r.user_name,
                      "action": r.action, "entity": r.entity, "entity_id": r.entity_id,
                      "details": details, "ip_address": r.ip_address, "created_at": r.created_at})
    return items, total


def filter_options(db: Session) -> dict:
    return {"entities": sorted(db.scalars(select(AuditLog.entity).distinct())),
            "actions": sorted(db.scalars(select(AuditLog.action).distinct()))}
