import logging

from Reclutamiento.app.core.database import ping_db

log = logging.getLogger("reclutamiento")


class SistemaService:
    @staticmethod
    def estado() -> dict:
        try:
            ping_db()
            return {"status": "ok", "database": "ok"}
        except Exception as exc:  # la base no responde
            log.warning("La base de datos no responde: %s", exc)
            return {"status": "error", "database": "unreachable"}


__all__ = ["SistemaService"]
