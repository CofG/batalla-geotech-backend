import json
import logging
import uuid

from Reclutamiento.app.core.database import SessionLocal
from Reclutamiento.app.models import Auditoria

log = logging.getLogger("reclutamiento")


class AuditRepository:
    @staticmethod
    def record(action: str, entity_type: str, entity_id: str | None = None, actor: dict | None = None,
               details: dict | None = None, ip_address: str | None = None) -> None:
        """Guarda un registro de auditoría en su propia sesión. Nunca lanza error."""
        try:
            with SessionLocal() as db:
                db.add(Auditoria(
                    id=str(uuid.uuid4()),
                    actor_user_id=(actor or {}).get("id"),
                    actor_email=(actor or {}).get("email"),
                    action=action,
                    entity_type=entity_type,
                    entity_id=entity_id,
                    details=json.dumps(details, ensure_ascii=False) if details is not None else None,
                    ip_address=ip_address,
                ))
                db.commit()
        except Exception as exc:
            log.error("[audit] No se pudo registrar la auditoría %s: %s", action, exc)


__all__ = ["AuditRepository"]
