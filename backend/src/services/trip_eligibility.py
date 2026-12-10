from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from sqlalchemy.orm import Session

from src.core.trips import (
    REJECT_RUTA_INACTIVA,
    REJECT_RUTA_NO_ADOPTADA,
    REJECT_RUTA_SIN_PRECIO,
    REJECT_RUTA_SUSPENDIDA,
    REJECT_SIN_TIEMPO_ESTIMADO,
    REJECT_TARIFA_RECARGO_INVALIDA,
    ServiceCategory,
    is_route_effectively_suspended,
)
from src.models.pricing import CooperativaFare
from src.models.route import CooperativaGeneralRoute, Route

ERROR_OTHER_COOPERATIVA = "Recurso de otra cooperativa"


@dataclass(frozen=True)
class EligibilityCheckResult:
    eligible: bool
    route: Optional[Route] = None
    surcharge_fare: Optional[CooperativaFare] = None
    code: Optional[str] = None
    message: Optional[str] = None
    is_forbidden: bool = False


def evaluate_route_for_cooperativa(
    db: Session,
    cooperativa_id: int,
    route_id: int,
    *,
    allow_suspended_or_inactive: bool = False,
    now: Optional[datetime] = None,
) -> EligibilityCheckResult:
    route = db.query(Route).filter(Route.id == route_id).first()
    if route is None:
        return EligibilityCheckResult(
            eligible=False,
            code=REJECT_RUTA_INACTIVA,
            message="La ruta especificada no existe",
        )

    if route.cooperativa_id is not None:
        if route.cooperativa_id != cooperativa_id:
            return EligibilityCheckResult(
                eligible=False,
                route=route,
                code="OTRA_COOPERATIVA",
                message=ERROR_OTHER_COOPERATIVA,
                is_forbidden=True,
            )
    else:
        adoption = (
            db.query(CooperativaGeneralRoute)
            .filter(
                CooperativaGeneralRoute.cooperativa_id == cooperativa_id,
                CooperativaGeneralRoute.route_id == route.id,
            )
            .first()
        )
        if adoption is None or (not allow_suspended_or_inactive and not adoption.is_active):
            return EligibilityCheckResult(
                eligible=False,
                route=route,
                code=REJECT_RUTA_NO_ADOPTADA,
                message="La ruta general no se encuentra adoptada y activa por su cooperativa",
            )

    if not allow_suspended_or_inactive:
        if not route.is_active:
            return EligibilityCheckResult(
                eligible=False,
                route=route,
                code=REJECT_RUTA_INACTIVA,
                message="La ruta seleccionada se encuentra inactiva",
            )
        if is_route_effectively_suspended(route, now):
            return EligibilityCheckResult(
                eligible=False,
                route=route,
                code=REJECT_RUTA_SUSPENDIDA,
                message="La ruta seleccionada se encuentra suspendida temporalmente",
            )

    if route.current_price is None:
        return EligibilityCheckResult(
            eligible=False,
            route=route,
            code=REJECT_RUTA_SIN_PRECIO,
            message="La ruta seleccionada no tiene precio vigente asignado",
        )

    if not route.estimated_time_minutes or route.estimated_time_minutes <= 0:
        return EligibilityCheckResult(
            eligible=False,
            route=route,
            code=REJECT_SIN_TIEMPO_ESTIMADO,
            message="La ruta seleccionada no tiene tiempo estimado definido",
        )

    return EligibilityCheckResult(eligible=True, route=route)


def evaluate_surcharge_fare_for_cooperativa(
    db: Session,
    cooperativa_id: int,
    fare_id: Optional[int],
    *,
    service_category: Optional[str] = None,
) -> EligibilityCheckResult:
    if service_category == ServiceCategory.NORMAL.value:
        if fare_id is not None:
            return EligibilityCheckResult(
                eligible=False,
                code=REJECT_TARIFA_RECARGO_INVALIDA,
                message="La categoría NORMAL no admite tarifas de recargo",
            )
        return EligibilityCheckResult(eligible=True)

    if service_category == ServiceCategory.VIP.value and fare_id is None:
        return EligibilityCheckResult(
            eligible=False,
            code=REJECT_TARIFA_RECARGO_INVALIDA,
            message="La categoría VIP requiere seleccionar una tarifa de recargo activa",
        )

    if fare_id is None:
        return EligibilityCheckResult(eligible=True)

    fare = db.query(CooperativaFare).filter(CooperativaFare.id == fare_id).first()
    if fare is None:
        return EligibilityCheckResult(
            eligible=False,
            code=REJECT_TARIFA_RECARGO_INVALIDA,
            message="La tarifa de recargo seleccionada no existe",
        )
    if fare.cooperativa_id != cooperativa_id:
        return EligibilityCheckResult(
            eligible=False,
            surcharge_fare=fare,
            code="OTRA_COOPERATIVA",
            message=ERROR_OTHER_COOPERATIVA,
            is_forbidden=True,
        )
    if not fare.is_active or fare.adjustment_type != "RECARGO":
        return EligibilityCheckResult(
            eligible=False,
            surcharge_fare=fare,
            code=REJECT_TARIFA_RECARGO_INVALIDA,
            message="La tarifa seleccionada debe ser una tarifa activa de tipo RECARGO de su cooperativa",
        )
    return EligibilityCheckResult(eligible=True, surcharge_fare=fare)
