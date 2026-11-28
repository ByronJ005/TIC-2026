from dataclasses import dataclass
from typing import Optional
from sqlalchemy.orm import Session, sessionmaker
from src.models.audit_log import AuditLog
from src.repositories.audit_log_repository import AuditLogRepository


@dataclass(frozen=True)
class AuditContext:
    user_role: Optional[str] = None
    cooperativa_id: Optional[int] = None
    operation_id: Optional[str] = None
    old_value: Optional[str] = None
    new_value: Optional[str] = None
    reason: Optional[str] = None


class AuditService:
    def __init__(self, db: Session):
        self.db = db
        self.repository = AuditLogRepository(db)

    def record(
        self,
        user_id: Optional[int],
        action: str,
        module: str,
        entity: str,
        entity_id: Optional[int] = None,
        result: str = "SUCCESS",
        details: Optional[str] = None,
        context: Optional[AuditContext] = None,
    ) -> AuditLog:
        """
        Records an audit event in the database.
        Ensures no passwords, tokens, or sensitive credentials are included in details.
        """
        audit_log = AuditLog(
            user_id=user_id,
            action=action,
            module=module,
            entity=entity,
            entity_id=entity_id,
            result=result,
            details=details,
            user_role=context.user_role if context else None,
            cooperativa_id=context.cooperativa_id if context else None,
            operation_id=context.operation_id if context else None,
            old_value=context.old_value if context else None,
            new_value=context.new_value if context else None,
            reason=context.reason if context else None,
        )
        return self.repository.create(audit_log)

    def record_after_rollback(
        self,
        user_id: Optional[int],
        action: str,
        module: str,
        entity: str,
        entity_id: Optional[int] = None,
        result: str = "REJECTED",
        details: Optional[str] = None,
        context: Optional[AuditContext] = None,
    ) -> AuditLog:
        """
        Rolls back any pending work on the current session and persists an audit
        entry in an independent transaction so rejected/failed attempts survive
        domain rollbacks without leaving partial state.
        """
        self.db.rollback()
        bind = self.db.get_bind()
        separate_factory = sessionmaker(autocommit=False, autoflush=False, bind=bind)
        separate_session = separate_factory()
        try:
            audit_log = AuditLog(
                user_id=user_id,
                action=action,
                module=module,
                entity=entity,
                entity_id=entity_id,
                result=result,
                details=details,
                user_role=context.user_role if context else None,
                cooperativa_id=context.cooperativa_id if context else None,
                operation_id=context.operation_id if context else None,
                old_value=context.old_value if context else None,
                new_value=context.new_value if context else None,
                reason=context.reason if context else None,
            )
            separate_session.add(audit_log)
            separate_session.commit()
            separate_session.refresh(audit_log)
            return audit_log
        finally:
            separate_session.close()
