from datetime import datetime
from typing import Any

from app.schemas.common import ORMBase


class AuditOut(ORMBase):
    log_id: int
    user_id: int | None = None
    user_name: str
    action: str
    entity: str
    entity_id: int | None = None
    details: Any = None
    ip_address: str | None = None
    created_at: datetime
