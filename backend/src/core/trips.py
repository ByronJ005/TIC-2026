from dataclasses import dataclass
from datetime import date, datetime, time, timedelta
from enum import Enum
import re
from typing import Any, Dict, FrozenSet, List, Optional, Sequence, Tuple

from sqlalchemy import and_, case

from src.core.datetime_utils import as_utc, ecuador_today, utc_now


class FrequencyMode(str, Enum):
    HORA_FIJA = "HORA_FIJA"
    INTERVALO = "INTERVALO"


class FrequencyStatus(str, Enum):
    ACTIVA = "ACTIVA"
    INACTIVA = "INACTIVA"


class TripType(str, Enum):
    REGULAR = "REGULAR"
    EXTRA = "EXTRA"
    REFUERZO = "REFUERZO"


class TripStatus(str, Enum):
    PENDIENTE_BUS = "PENDIENTE_BUS"
    PROGRAMADO = "PROGRAMADO"
    EN_CURSO = "EN_CURSO"
    FINALIZADO = "FINALIZADO"
    PENDIENTE_REPROGRAMACION = "PENDIENTE_REPROGRAMACION"
    INTERRUMPIDO = "INTERRUMPIDO"
    CANCELADO = "CANCELADO"


class ServiceCategory(str, Enum):
    NORMAL = "NORMAL"
    VIP = "VIP"


class AffectedCause(str, Enum):
    BAJA_BUS = "BAJA_BUS"
    SUSPENSION_RUTA = "SUSPENSION_RUTA"


class ContinuityMode(str, Enum):
    ESTRICTO = "ESTRICTO"
    ADVERTENCIA = "ADVERTENCIA"
    DESACTIVADO = "DESACTIVADO"


class TripSeatStatus(str, Enum):
    DISPONIBLE = "DISPONIBLE"
    RESERVADO = "RESERVADO"
    VENDIDO = "VENDIDO"
    BLOQUEADO = "BLOQUEADO"


class SeatBlockOrigin(str, Enum):
    MANUAL = "MANUAL"
    ASIENTO_INACTIVO_BUS = "ASIENTO_INACTIVO_BUS"


class AutoCancelReason(str, Enum):
    SIN_BUS_ASIGNADO = "SIN_BUS_ASIGNADO"
    VENCIDO_SIN_REPROGRAMAR = "VENCIDO_SIN_REPROGRAMAR"
    RUTA_DESACTIVADA = "RUTA_DESACTIVADA"


# Generation skip / rejection codes
SKIP_YA_EXISTE = "YA_EXISTE"
SKIP_HORA_PASADA = "HORA_PASADA"
SKIP_EN_CIERRE_DE_VENTA = "EN_CIERRE_DE_VENTA"

REJECT_RUTA_INACTIVA = "RUTA_INACTIVA"
REJECT_RUTA_SUSPENDIDA = "RUTA_SUSPENDIDA"
REJECT_RUTA_SIN_PRECIO = "RUTA_SIN_PRECIO"
REJECT_RUTA_NO_ADOPTADA = "RUTA_NO_ADOPTADA"
REJECT_SIN_TIEMPO_ESTIMADO = "SIN_TIEMPO_ESTIMADO"
REJECT_TARIFA_RECARGO_INVALIDA = "TARIFA_RECARGO_INVALIDA"
REJECT_ERROR_INESPERADO = "ERROR_INESPERADO"

ASSIGN_SIN_BUS_ELEGIBLE = "SIN_BUS_ELEGIBLE"
LOCATION_DESCONOCIDA = "DESCONOCIDA"

# Fixed module technical constants (submodule08.md)
GENERACION_DIAS_MIN = 1
GENERACION_DIAS_MAX = 30
GENERACION_DIAS_DEFAULT = 15
GENERACION_MAX_TURNOS_POR_LOTE = 2000
GENERACION_INSERT_BATCH_SIZE = 500

INTERVALO_MIN = 10
INTERVALO_MAX = 120
INTERVALO_PASO = 5

MARGEN_MINUTOS = 0
MODO_CONTINUIDAD = ContinuityMode.ADVERTENCIA.value

CIERRE_VENTA_ONLINE_MINUTOS = 30
CIERRE_PAGO_MINUTOS = 10
TTL_MINIMO_RESERVA_MINUTOS = 5
EXPIRACION_PENDIENTES_INTERVALO_MINUTOS = 5

MINIMO_ASIENTOS_OPERATIVOS = 10

MOTIVO_TURNOS_MIN_LEN = 5
MOTIVO_TURNOS_MAX_LEN = 200
MOTIVO_BAJA_EMERGENCIA_MIN_LEN = 10
MOTIVO_BAJA_EMERGENCIA_MAX_LEN = 200
MOTIVO_BLOQUEO_ASIENTO_MAX_LEN = 200
CONFIRMACION_BAJA_EMERGENCIA = "CONFIRMAR"

AUDIT_MODULE_TURNOS = "TURNOS"
ENTITY_FREQUENCY = "FREQUENCY"
ENTITY_TRIP = "TRIP"
ENTITY_TRIP_SEAT = "TRIP_SEAT"
ENTITY_ROUTE_SUSPENSION = "ROUTE_SUSPENSION"
SYSTEM_ACTOR_NAME = "SISTEMA"

VALID_FREQUENCY_MODES = (FrequencyMode.HORA_FIJA.value, FrequencyMode.INTERVALO.value)
VALID_TRIP_TYPES = (TripType.REGULAR.value, TripType.EXTRA.value, TripType.REFUERZO.value)
VALID_TRIP_STATUSES = tuple(s.value for s in TripStatus)
VALID_SERVICE_CATEGORIES = (ServiceCategory.NORMAL.value, ServiceCategory.VIP.value)
VALID_AFFECTED_CAUSES = (AffectedCause.BAJA_BUS.value, AffectedCause.SUSPENSION_RUTA.value)
VALID_TRIP_SEAT_STATUSES = tuple(s.value for s in TripSeatStatus)
VALID_SEAT_BLOCK_ORIGINS = (
    SeatBlockOrigin.MANUAL.value,
    SeatBlockOrigin.ASIENTO_INACTIVO_BUS.value,
)

FINAL_TRIP_STATUSES: FrozenSet[str] = frozenset(
    {
        TripStatus.FINALIZADO.value,
        TripStatus.INTERRUMPIDO.value,
        TripStatus.CANCELADO.value,
    }
)

BUS_OCCUPYING_STATUSES: FrozenSet[str] = frozenset(
    {
        TripStatus.PROGRAMADO.value,
        TripStatus.EN_CURSO.value,
    }
)

ALLOWED_TRIP_TRANSITIONS: Dict[str, FrozenSet[str]] = {
    TripStatus.PENDIENTE_BUS.value: frozenset(
        {
            TripStatus.PROGRAMADO.value,
            TripStatus.CANCELADO.value,
        }
    ),
    TripStatus.PROGRAMADO.value: frozenset(
        {
            TripStatus.PENDIENTE_BUS.value,
            TripStatus.EN_CURSO.value,
            TripStatus.PENDIENTE_REPROGRAMACION.value,
            TripStatus.CANCELADO.value,
        }
    ),
    TripStatus.PENDIENTE_REPROGRAMACION.value: frozenset(
        {
            TripStatus.PROGRAMADO.value,
            TripStatus.CANCELADO.value,
        }
    ),
    TripStatus.EN_CURSO.value: frozenset(
        {
            TripStatus.FINALIZADO.value,
            TripStatus.INTERRUMPIDO.value,
        }
    ),
    TripStatus.FINALIZADO.value: frozenset(),
    TripStatus.INTERRUMPIDO.value: frozenset(),
    TripStatus.CANCELADO.value: frozenset(),
}


def validate_closure_constants(
    online_minutes: int = CIERRE_VENTA_ONLINE_MINUTOS,
    payment_minutes: int = CIERRE_PAGO_MINUTOS,
) -> None:
    if online_minutes < payment_minutes or payment_minutes < 0:
        raise ValueError(
            "Invariante inválido: cierre_venta_online_minutos >= cierre_pago_minutos >= 0"
        )


validate_closure_constants()


def is_valid_trip_transition(from_status: str, to_status: str) -> bool:
    allowed = ALLOWED_TRIP_TRANSITIONS.get(from_status)
    if allowed is None:
        return False
    return to_status in allowed


def ensure_valid_trip_transition(from_status: str, to_status: str) -> None:
    if not is_valid_trip_transition(from_status, to_status):
        raise ValueError(
            f"Transición de estado de turno no permitida: {from_status} -> {to_status}"
        )


def is_route_effectively_suspended(
    route: Any,
    now: Optional[datetime] = None,
) -> bool:
    """
    A temporary route suspension automatically ends at 00:00 (Ecuador time) of
    suspension_estimated_end (ecuador_today(now) >= suspension_estimated_end).
    Without suspension_estimated_end, it remains suspended until manually lifted.
    """
    if not getattr(route, "is_suspended", False):
        return False
    est_end = getattr(route, "suspension_estimated_end", None)
    if est_end is not None and ecuador_today(now) >= est_end:
        return False
    return True


def compute_effective_status(
    trip_or_status: Any,
    now: Optional[datetime] = None,
    *,
    departure_at: Optional[datetime] = None,
    estimated_arrival_at: Optional[datetime] = None,
) -> str:
    """
    Single source of truth for a trip's effective status based on Ecuador/UTC clock.
    - Never overwrites FINALIZADO, INTERRUMPIDO, or CANCELADO.
    - Overdue PENDIENTE_BUS / PENDIENTE_REPROGRAMACION evaluate virtually as CANCELADO
      (blocking writes until expire_overdue_pending_trips persists the cancellation).
    - PROGRAMADO / EN_CURSO evaluate to EN_CURSO when salida <= ahora < llegada_estimada
      and FINALIZADO when ahora >= llegada_estimada.
    """
    if isinstance(trip_or_status, str):
        stored_status = trip_or_status
        dep = departure_at
        arr = estimated_arrival_at
    else:
        stored_status = trip_or_status.status
        dep = departure_at if departure_at is not None else trip_or_status.departure_at
        arr = (
            estimated_arrival_at
            if estimated_arrival_at is not None
            else trip_or_status.estimated_arrival_at
        )

    if stored_status in FINAL_TRIP_STATUSES:
        return stored_status

    ref_now = as_utc(now) if now is not None else utc_now()
    utc_dep = as_utc(dep)
    utc_arr = as_utc(arr)

    if stored_status in (
        TripStatus.PENDIENTE_BUS.value,
        TripStatus.PENDIENTE_REPROGRAMACION.value,
    ):
        if utc_dep is not None and ref_now >= utc_dep:
            return TripStatus.CANCELADO.value
        return stored_status

    if stored_status in (
        TripStatus.PROGRAMADO.value,
        TripStatus.EN_CURSO.value,
    ):
        if utc_arr is not None and ref_now >= utc_arr:
            return TripStatus.FINALIZADO.value
        if utc_dep is not None and ref_now >= utc_dep:
            return TripStatus.EN_CURSO.value
        return stored_status

    return stored_status


def effective_status_expr(trip_model: Any, now: Optional[datetime] = None):
    """
    SQLAlchemy CASE expression matching compute_effective_status(trip, now)
    so database queries and filters never diverge from domain rules.
    """
    ref_now = as_utc(now) if now is not None else utc_now()
    return case(
        (
            trip_model.status.in_(list(FINAL_TRIP_STATUSES)),
            trip_model.status,
        ),
        (
            and_(
                trip_model.status.in_(
                    [
                        TripStatus.PENDIENTE_BUS.value,
                        TripStatus.PENDIENTE_REPROGRAMACION.value,
                    ]
                ),
                trip_model.departure_at <= ref_now,
            ),
            TripStatus.CANCELADO.value,
        ),
        (
            trip_model.status.in_(
                [
                    TripStatus.PENDIENTE_BUS.value,
                    TripStatus.PENDIENTE_REPROGRAMACION.value,
                ]
            ),
            trip_model.status,
        ),
        (
            and_(
                trip_model.status.in_(
                    [
                        TripStatus.PROGRAMADO.value,
                        TripStatus.EN_CURSO.value,
                    ]
                ),
                trip_model.estimated_arrival_at <= ref_now,
            ),
            TripStatus.FINALIZADO.value,
        ),
        (
            and_(
                trip_model.status.in_(
                    [
                        TripStatus.PROGRAMADO.value,
                        TripStatus.EN_CURSO.value,
                    ]
                ),
                trip_model.departure_at <= ref_now,
            ),
            TripStatus.EN_CURSO.value,
        ),
        else_=trip_model.status,
    )


@dataclass(frozen=True)
class SalesWindowsInfo:
    online_sales_closes_at: datetime
    payment_closes_at: datetime
    direct_sale_only_from_at: datetime
    can_sell_online: bool
    can_sell_at_counter: bool
    can_reserve_unpaid_at_counter: bool
    direct_sale_only_at_counter: bool


def compute_sales_windows(
    *,
    effective_status: str,
    has_bus: bool,
    departure_at: datetime,
    available_seats: int,
    now: Optional[datetime] = None,
) -> SalesWindowsInfo:
    """
    Computes derived sales and payment windows without storing them as trip states (RN-21.2).
    """
    ref_now = as_utc(now) if now is not None else utc_now()
    utc_dep = as_utc(departure_at)
    assert utc_dep is not None

    online_closes = utc_dep - timedelta(minutes=CIERRE_VENTA_ONLINE_MINUTOS)
    payment_closes = utc_dep - timedelta(minutes=CIERRE_PAGO_MINUTOS)
    direct_only_from = payment_closes - timedelta(minutes=TTL_MINIMO_RESERVA_MINUTOS)

    base_vendible = (
        effective_status == TripStatus.PROGRAMADO.value
        and has_bus
        and available_seats > 0
    )

    can_online = base_vendible and (ref_now <= online_closes)
    can_counter = base_vendible and (ref_now < utc_dep)
    can_reserve_unpaid = can_counter and (ref_now <= direct_only_from)
    direct_only = can_counter and (ref_now > direct_only_from)

    return SalesWindowsInfo(
        online_sales_closes_at=online_closes,
        payment_closes_at=payment_closes,
        direct_sale_only_from_at=direct_only_from,
        can_sell_online=can_online,
        can_sell_at_counter=can_counter,
        can_reserve_unpaid_at_counter=can_reserve_unpaid,
        direct_sale_only_at_counter=direct_only,
    )


# ------------------------------------------------------------------
# Pure domain validators & helpers for Frequencies and Trips
# ------------------------------------------------------------------
HHMM_PATTERN = re.compile(r"^(?:[01]\d|2[0-3]):[0-5]\d(?::00)?$")

ERROR_FREQUENCY_MODE_INVALID = "El modo de frecuencia debe ser HORA_FIJA o INTERVALO"
ERROR_TIME_FORMAT_INVALID = "La hora debe tener el formato HH:MM entre 00:00 y 23:59"
ERROR_FIXED_REQUIRES_DEPARTURE_TIME = (
    "En modo HORA_FIJA debe especificar la hora de salida y omitir rango/intervalo"
)
ERROR_INTERVAL_REQUIRES_RANGE = (
    "En modo INTERVALO debe especificar hora de inicio, hora de fin e intervalo (sin hora fija)"
)
ERROR_INTERVAL_MINUTES_INVALID = (
    "El intervalo debe ser un entero múltiplo de 5 entre 10 y 120 minutos"
)
ERROR_INTERVAL_END_BEFORE_MIN_TWO = (
    "La hora de fin debe ser mayor o igual a hora_inicio + intervalo (al menos 2 salidas)"
)
ERROR_WEEKDAYS_REQUIRED = "Debe seleccionar al menos un día de la semana (1=Lunes a 7=Domingo)"
ERROR_WEEKDAYS_INVALID = "Los días de la semana deben ser enteros entre 1 (Lunes) y 7 (Domingo)"
ERROR_VALID_FROM_PAST = "La fecha de inicio de vigencia no puede ser anterior a hoy"
ERROR_VALID_UNTIL_BEFORE_FROM = (
    "La fecha de fin de vigencia debe ser mayor o igual a la fecha de inicio"
)
ERROR_SERVICE_CATEGORY_INVALID = "La categoría de servicio debe ser NORMAL o VIP"


def parse_hhmm_time(value: Any) -> time:
    if isinstance(value, time) and not isinstance(value, datetime):
        if value.second != 0 or value.microsecond != 0:
            raise ValueError(ERROR_TIME_FORMAT_INVALID)
        return time(value.hour, value.minute)
    if isinstance(value, str):
        text_val = value.strip()
        if HHMM_PATTERN.match(text_val):
            parts = text_val.split(":")
            return time(int(parts[0]), int(parts[1]))
    raise ValueError(ERROR_TIME_FORMAT_INVALID)


def format_hhmm(value: Optional[time]) -> Optional[str]:
    if value is None:
        return None
    return f"{value.hour:02d}:{value.minute:02d}"


def time_to_minutes(value: time) -> int:
    return value.hour * 60 + value.minute


def minutes_to_time(total_minutes: int) -> time:
    return time(total_minutes // 60, total_minutes % 60)


def validate_frequency_mode(value: Any) -> str:
    if not value or str(value).strip() not in VALID_FREQUENCY_MODES:
        raise ValueError(ERROR_FREQUENCY_MODE_INVALID)
    return str(value).strip()


def validate_service_category(value: Any) -> str:
    if not value or str(value).strip() not in VALID_SERVICE_CATEGORIES:
        raise ValueError(ERROR_SERVICE_CATEGORY_INVALID)
    return str(value).strip()


def validate_weekdays(days: Any) -> List[int]:
    if not isinstance(days, (list, tuple, set)) or len(days) == 0:
        raise ValueError(ERROR_WEEKDAYS_REQUIRED)
    normalized: set[int] = set()
    for item in days:
        if isinstance(item, bool) or not isinstance(item, int):
            raise ValueError(ERROR_WEEKDAYS_INVALID)
        if item < 1 or item > 7:
            raise ValueError(ERROR_WEEKDAYS_INVALID)
        normalized.add(item)
    return sorted(normalized)


def weekdays_to_mask(days: Sequence[int]) -> int:
    validated = validate_weekdays(list(days))
    mask = 0
    for iso_day in validated:
        mask |= 1 << (iso_day - 1)
    return mask


def mask_to_weekdays(mask: int) -> List[int]:
    return [iso_day for iso_day in range(1, 8) if mask & (1 << (iso_day - 1))]


def validate_interval_minutes(value: Any) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ValueError(ERROR_INTERVAL_MINUTES_INVALID)
    if (
        value < INTERVALO_MIN
        or value > INTERVALO_MAX
        or (value % INTERVALO_PASO) != 0
    ):
        raise ValueError(ERROR_INTERVAL_MINUTES_INVALID)
    return value


def validate_frequency_schedule(
    mode: str,
    departure_time: Optional[time],
    start_time: Optional[time],
    end_time: Optional[time],
    interval_minutes: Optional[int],
) -> Tuple[Optional[time], Optional[time], Optional[time], Optional[int]]:
    validated_mode = validate_frequency_mode(mode)
    if validated_mode == FrequencyMode.HORA_FIJA.value:
        if (
            departure_time is None
            or start_time is not None
            or end_time is not None
            or interval_minutes is not None
        ):
            raise ValueError(ERROR_FIXED_REQUIRES_DEPARTURE_TIME)
        return departure_time, None, None, None

    if (
        departure_time is not None
        or start_time is None
        or end_time is None
        or interval_minutes is None
    ):
        raise ValueError(ERROR_INTERVAL_REQUIRES_RANGE)

    validated_interval = validate_interval_minutes(interval_minutes)
    start_min = time_to_minutes(start_time)
    end_min = time_to_minutes(end_time)
    if end_min < start_min + validated_interval:
        raise ValueError(ERROR_INTERVAL_END_BEFORE_MIN_TWO)

    return None, start_time, end_time, validated_interval


def validate_frequency_validity(
    valid_from: date,
    valid_until: Optional[date],
    *,
    is_create: bool = False,
    today_ecuador: Optional[date] = None,
) -> None:
    if is_create and today_ecuador is not None and valid_from < today_ecuador:
        raise ValueError(ERROR_VALID_FROM_PAST)
    if valid_until is not None and valid_until < valid_from:
        raise ValueError(ERROR_VALID_UNTIL_BEFORE_FROM)


def estimate_daily_departures(
    mode: str,
    start_time: Optional[time] = None,
    end_time: Optional[time] = None,
    interval_minutes: Optional[int] = None,
) -> int:
    if mode == FrequencyMode.HORA_FIJA.value:
        return 1
    if start_time is None or end_time is None or not interval_minutes:
        return 0
    span = time_to_minutes(end_time) - time_to_minutes(start_time)
    if span < 0:
        return 0
    return (span // interval_minutes) + 1


def validate_trip_reason(
    reason: Optional[str],
    *,
    min_len: int = MOTIVO_TURNOS_MIN_LEN,
    max_len: int = MOTIVO_TURNOS_MAX_LEN,
    required: bool = True,
) -> Optional[str]:
    if reason is None:
        if required:
            raise ValueError(
                f"El motivo es obligatorio ({min_len} a {max_len} caracteres)"
            )
        return None
    trimmed = str(reason).strip()
    if not trimmed:
        if required:
            raise ValueError(
                f"El motivo es obligatorio ({min_len} a {max_len} caracteres)"
            )
        return None
    if len(trimmed) < min_len or len(trimmed) > max_len:
        raise ValueError(
            f"El motivo debe tener entre {min_len} y {max_len} caracteres"
        )
    return trimmed
