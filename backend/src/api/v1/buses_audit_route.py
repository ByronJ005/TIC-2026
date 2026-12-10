from typing import Callable, Optional
from fastapi import HTTPException, Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from jose import JWTError, jwt

from src.core.config import settings
from src.core.dependencies import get_db
from src.models.user import UserRole
from src.repositories.user_repository import UserRepository
from src.services.audit_service import AuditContext, AuditService
from src.services.bus_service import AUDIT_MODULE_BUSES, ENTITY_BUS, ENTITY_BUS_SEAT, ERROR_OTHER_COOPERATIVA


class AuditedBusRoute(APIRoute):
    """
    APIRoute subclass for /api/v1/buses that records REJECTED audit entries when
    Pydantic validation fails on write endpoints or when permission dependencies
    reject unauthorized roles or writes on a deactivated cooperative.
    """

    def get_route_handler(self) -> Callable:
        original_route_handler = super().get_route_handler()

        async def custom_route_handler(request: Request) -> Response:
            try:
                return await original_route_handler(request)
            except RequestValidationError as exc:
                if request.method in ("POST", "PUT", "PATCH"):
                    errors = exc.errors()
                    first_msg = (
                        errors[0].get("msg", "Datos de entrada inválidos")
                        if errors
                        else "Datos inválidos"
                    )
                    if first_msg.startswith("Value error, "):
                        first_msg = first_msg[len("Value error, "):]
                    self._record_rejection(request, first_msg)
                raise
            except HTTPException as exc:
                if exc.status_code == 403:
                    detail_str = (
                        exc.detail.get("message", str(exc.detail))
                        if isinstance(exc.detail, dict)
                        else str(exc.detail)
                    )
                    # Cross-cooperative 403 inside BusService is already audited
                    if detail_str != ERROR_OTHER_COOPERATIVA:
                        self._record_rejection(request, detail_str)
                raise

        return custom_route_handler

    @staticmethod
    def _resolve_action_and_entity(request: Request) -> tuple[str, str, Optional[int]]:
        path = request.url.path
        method = request.method

        entity = ENTITY_BUS_SEAT if "/asientos" in path else ENTITY_BUS
        entity_id: Optional[int] = None
        raw_bus_id = request.path_params.get("bus_id")
        if raw_bus_id is not None and str(raw_bus_id).isdigit():
            entity_id = int(raw_bus_id)

        if "/lote" in path:
            action = "CREATE_BUS_BATCH"
        elif "/baja-emergencia" in path:
            action = "BAJA_EMERGENCIA"
        elif "/asientos/" in path and method == "PATCH":
            action = "UPDATE_BUS_SEAT_STATUS"
        elif "/asientos" in path:
            action = "LIST_BUS_SEATS"
        elif "/estado" in path:
            action = "CHANGE_BUS_STATUS"
        elif method == "POST":
            action = "CREATE_BUS"
        elif method == "PUT":
            action = "UPDATE_BUS"
        else:
            action = "ACCESS_BUSES"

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
                token = auth_header[len("Bearer "):].strip()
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
                module=AUDIT_MODULE_BUSES,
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
