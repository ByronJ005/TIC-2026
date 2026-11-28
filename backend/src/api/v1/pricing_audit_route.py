from typing import Callable
from fastapi import Request, Response
from fastapi.exceptions import RequestValidationError
from fastapi.routing import APIRoute
from jose import JWTError, jwt

from src.core.config import settings
from src.core.dependencies import get_db
from src.models.user import UserRole
from src.repositories.user_repository import UserRepository
from src.services.audit_service import AuditContext, AuditService


class AuditedPricingRoute(APIRoute):
    """
    APIRoute subclass for pricing and cooperative fare routers that records
    REJECTED audit entries when Pydantic request validation fails on write endpoints.
    """

    def get_route_handler(self) -> Callable:
        original_route_handler = super().get_route_handler()

        async def custom_route_handler(request: Request) -> Response:
            try:
                return await original_route_handler(request)
            except RequestValidationError as exc:
                self._record_validation_rejection(request, exc)
                raise

        return custom_route_handler

    @staticmethod
    def _record_validation_rejection(request: Request, exc: RequestValidationError) -> None:
        if request.method not in ("POST", "PUT", "PATCH"):
            return

        errors = exc.errors()
        first_msg = errors[0].get("msg", "Datos de entrada inválidos") if errors else "Datos inválidos"
        if first_msg.startswith("Value error, "):
            first_msg = first_msg[len("Value error, "):]

        path = request.url.path
        if "tarifas-cooperativa" in path:
            entity = "COOPERATIVA_FARE"
            action = "VALIDATE_COOP_FARE"
        elif "ajuste" in path:
            entity = "PRICE_ADJUSTMENT_OPERATION"
            action = "VALIDATE_BULK_ADJUSTMENT"
        else:
            entity = "ROUTE_PRICE"
            action = "SET_FIXED_PRICE"

        entity_id = None
        for key in ("route_id", "fare_id"):
            raw_id = request.path_params.get(key)
            if raw_id is not None and str(raw_id).isdigit():
                entity_id = int(raw_id)
                break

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
                            if UserRole.ADMIN_GENERAL.value in roles_set and "generales" in path:
                                user_role = UserRole.ADMIN_GENERAL.value
                            elif UserRole.ADMIN_COOPERATIVA.value in roles_set:
                                user_role = UserRole.ADMIN_COOPERATIVA.value
                            elif roles_set:
                                user_role = sorted(roles_set)[0]
                except JWTError:
                    pass

            AuditService(db).record_after_rollback(
                user_id=user_id,
                action=action,
                module="PRECIOS_TARIFAS",
                entity=entity,
                entity_id=entity_id,
                result="REJECTED",
                details=first_msg[:250],
                context=AuditContext(
                    user_role=user_role,
                    cooperativa_id=coop_id,
                    reason=first_msg[:250],
                ),
            )
        except Exception:
            # Never mask the original validation response if audit fallback fails
            pass
        finally:
            try:
                next(db_gen)
            except StopIteration:
                pass
