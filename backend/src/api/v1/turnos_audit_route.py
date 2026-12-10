from typing import Callable, Optional

from fastapi import HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from jose import JWTError, jwt

from src.core.config import settings
from src.core.dependencies import get_db
from src.core.trips import (
    AUDIT_MODULE_TURNOS,
    ENTITY_FREQUENCY,
    ENTITY_TRIP,
    ENTITY_TRIP_SEAT,
)
from src.models.user import UserRole
from src.repositories.user_repository import UserRepository
from src.services.audit_service import AuditContext, AuditService
from src.services.trip_eligibility import ERROR_OTHER_COOPERATIVA


class AuditedTurnosRoute(APIRoute):
    """
    APIRoute subclass for /api/v1/frecuencias and /api/v1/turnos that records
    REJECTED audit entries under module TURNOS on Pydantic validation failures
    (write endpoints) and HTTP 403 permission rejections.
    """

    def get_route_handler(self) -> Callable:
        original_route_handler = super().get_route_handler()

        async def custom_route_handler(request: Request) -> Response:
            try:
                return await original_route_handler(request)
            except RequestValidationError as exc:
                if request.method in ("POST", "PUT", "PATCH", "DELETE"):
                    errors = exc.errors()
                    first_msg = (
                        errors[0].get("msg", "Datos de entrada inválidos")
                        if errors
                        else "Datos inválidos"
                    )
                    if first_msg.startswith("Value error, "):
                        first_msg = first_msg[len("Value error, ") :]
                    self._record_rejection(request, first_msg)
                raise
            except HTTPException as exc:
                if exc.status_code == 403:
                    detail_str = (
                        exc.detail.get("message", str(exc.detail))
                        if isinstance(exc.detail, dict)
                        else str(exc.detail)
                    )
                    if detail_str != ERROR_OTHER_COOPERATIVA:
                        self._record_rejection(request, detail_str)
                raise

        return custom_route_handler

    @staticmethod
    def _resolve_action_and_entity(request: Request) -> tuple[str, str, Optional[int]]:
        path = request.url.path
        method = request.method

        if "/frecuencias" in path:
            entity = ENTITY_FREQUENCY
            raw_id = request.path_params.get("frequency_id")
            entity_id = int(raw_id) if raw_id and str(raw_id).isdigit() else None
            if "/estado" in path:
                action = "CHANGE_FREQUENCY_STATUS"
            elif method == "POST":
                action = "CREATE_FREQUENCY"
            elif method == "PUT":
                action = "UPDATE_FREQUENCY"
            else:
                action = "ACCESS_FREQUENCIES"
            return action, entity, entity_id

        entity = ENTITY_TRIP_SEAT if "/asientos" in path else ENTITY_TRIP
        raw_trip_id = request.path_params.get("trip_id")
        entity_id = int(raw_trip_id) if raw_trip_id and str(raw_trip_id).isdigit() else None

        if "/generar" in path:
            action = "GENERATE_TRIPS"
        elif "/asignacion" in path or "/asignar" in path or "/reemplazar" in path or "/desasignar" in path:
            action = "ASSIGN_TRIP_BUS"
        elif "/asientos" in path:
            action = "UPDATE_TRIP_SEAT"
        elif "/cancelar" in path:
            action = "CANCEL_TRIP"
        elif "/afectados" in path:
            action = "RESOLVE_AFFECTED_TRIP"
        elif method == "POST":
            action = "CREATE_MANUAL_TRIP"
        elif method in ("PUT", "PATCH"):
            action = "UPDATE_TRIP"
        else:
            action = "ACCESS_TRIPS"

        return action, entity, entity_id

    @classmethod
    def _record_rejection(cls, request: Request, reason: str) -> None:
        action, entity, entity_id = cls._resolve_action_and_entity(request)
        db_gen = request.app.dependency_overrides.get(get_db, get_db)()
        db = next(db_gen)
        try:
            user_id = None
            user_role = None
            coop_id = None
            auth_header = request.headers.get("Authorization", "")
            if auth_header.startswith("Bearer "):
                token = auth_header[len("Bearer ") :].strip()
                try:
                    payload = jwt.decode(
                        token,
                        settings.JWT_SECRET_KEY,
                        algorithms=[settings.JWT_ALGORITHM],
                    )
                    sub = payload.get("sub")
                    if sub is not None and str(sub).isdigit():
                        user = UserRepository(db).get_by_id(int(sub))
                        if user:
                            user_id = user.id
                            coop_id = user.cooperativa_id
                            roles_set = {
                                r.value if hasattr(r, "value") else str(r)
                                for r in (user.roles or [])
                            }
                            if UserRole.ADMIN_COOPERATIVA.value in roles_set:
                                user_role = UserRole.ADMIN_COOPERATIVA.value
                            elif roles_set:
                                user_role = sorted(roles_set)[0]
                except JWTError:
                    pass

            AuditService(db).record_after_rollback(
                user_id=user_id,
                action=action,
                module=AUDIT_MODULE_TURNOS,
                entity=entity,
                entity_id=entity_id,
                result="REJECTED",
                details=reason[:250],
                context=AuditContext(
                    user_role=user_role,
                    cooperativa_id=coop_id,
                    reason=reason[:250],
                ),
            )
        except Exception:
            pass
        finally:
            try:
                next(db_gen)
            except StopIteration:
                pass
