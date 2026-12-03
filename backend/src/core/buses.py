import re
from typing import Any, Optional, Tuple

from src.core.datetime_utils import utc_now

MIN_BUS_NUMBER = 1
MAX_BUS_NUMBER = 999

MIN_BATCH_SIZE = 1
MAX_BATCH_SIZE = 30

MIN_ACTIVE_SEATS = 10

ESTANDAR_MIN_SEATS = 40
ESTANDAR_MAX_SEATS = 45
DOBLE_PISO_MIN_SEATS = 43
DOBLE_PISO_MAX_SEATS = 64
DOBLE_PISO_FIRST_FLOOR_MIN = 12
DOBLE_PISO_FIRST_FLOOR_MAX = 16

BRAND_MAX_LENGTH = 50
MIN_MANUFACTURE_YEAR = 2000

PLATE_PATTERN = re.compile(r"^[A-Z]{3}-\d{3,4}$")

BUS_TYPE_ESTANDAR = "ESTANDAR"
BUS_TYPE_DOBLE_PISO = "DOBLE_PISO"
VALID_BUS_TYPES = (BUS_TYPE_ESTANDAR, BUS_TYPE_DOBLE_PISO)

BUS_STATUS_EN_SERVICIO = "EN_SERVICIO"
BUS_STATUS_EN_REPOSO = "EN_REPOSO"
BUS_STATUS_INACTIVO = "INACTIVO"
VALID_BUS_STATUSES = (
    BUS_STATUS_EN_SERVICIO,
    BUS_STATUS_EN_REPOSO,
    BUS_STATUS_INACTIVO,
)
OPERATIONAL_BUS_STATUSES = (BUS_STATUS_EN_SERVICIO, BUS_STATUS_EN_REPOSO)

FIRST_FLOOR = 1
SECOND_FLOOR = 2

ERROR_BUS_NUMBER_INVALID = "El número de bus debe ser un entero entre 1 y 999"
ERROR_BUS_NUMBER_DUPLICATED = "Ya existe un bus con este número en su cooperativa"
ERROR_BUS_NUMBER_BATCH_DUPLICATED = "El número de bus está repetido dentro del lote"

ERROR_PLATE_REQUIRED = "La placa es obligatoria"
ERROR_PLATE_INVALID_FORMAT = (
    "La placa debe tener el formato ecuatoriano de 3 letras, guión y 3 o 4 dígitos (ej. AAA-1234)"
)
ERROR_PLATE_DUPLICATED = "Ya existe un bus registrado con esta placa"
ERROR_PLATE_BATCH_DUPLICATED = "La placa está repetida dentro del lote"

ERROR_BUS_TYPE_INVALID = "El tipo de bus debe ser ESTANDAR o DOBLE_PISO"
ERROR_SEAT_COUNT_INVALID = "La cantidad de asientos debe ser un número entero válido"
ERROR_ESTANDAR_SEATS_OUT_OF_RANGE = (
    "La capacidad de un bus estándar debe estar entre 40 y 45 asientos"
)
ERROR_DOBLE_PISO_SEATS_OUT_OF_RANGE = (
    "La capacidad de un bus de dos pisos debe estar entre 43 y 64 asientos"
)
ERROR_FIRST_FLOOR_NOT_ALLOWED = (
    "Un bus estándar no admite cantidad de asientos del primer piso"
)
ERROR_FIRST_FLOOR_REQUIRED = (
    "Debe indicar la cantidad de asientos del primer piso para un bus de dos pisos"
)
ERROR_FIRST_FLOOR_OUT_OF_RANGE = (
    "El primer piso de un bus de dos pisos debe tener entre 12 y 16 asientos"
)

ERROR_BRAND_TOO_LONG = "La marca no puede exceder los 50 caracteres"
ERROR_YEAR_INVALID = "El año de fabricación debe ser un número entero válido"
ERROR_YEAR_OUT_OF_RANGE_TEMPLATE = (
    "El año de fabricación debe estar entre 2000 y {max_year}"
)

ERROR_BATCH_SIZE_OUT_OF_RANGE = "El lote debe contener entre 1 y 30 buses"
ERROR_BATCH_SEQUENCE_OVERFLOW = (
    "El último número autogenerado de la secuencia no puede superar 999"
)

ERROR_BUS_STATUS_INVALID = (
    "El estado del bus debe ser EN_SERVICIO, EN_REPOSO o INACTIVO"
)
ERROR_REACTIVATE_REQUIRES_OPERATIONAL_STATUS = (
    "Al reactivar un bus inactivo debe seleccionar EN_SERVICIO o EN_REPOSO"
)

ERROR_MIN_ACTIVE_SEATS = (
    "El bus requiere un mínimo de 10 asientos activos. "
    "Si necesita inhabilitar más asientos, se recomienda desactivar el bus por completo"
)
ERROR_STRUCTURE_LOCKED = (
    "No se puede modificar el tipo, la capacidad ni la distribución por piso "
    "porque el bus ya cuenta con historial de turnos o reservas"
)
ERROR_BUS_DEACTIVATION_ACTIVE_TRIP = (
    "No se puede desactivar el bus mientras tiene un turno en curso"
)
ERROR_SEAT_HAS_ACTIVE_RESERVATIONS = (
    "No se puede desactivar un asiento que tiene reservas activas"
)


def _to_strict_int(value: Any, error_msg: str) -> int:
    if value is None or isinstance(value, bool):
        raise ValueError(error_msg)
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        stripped = value.strip()
        if stripped and (stripped.isdigit() or (stripped.startswith("-") and stripped[1:].isdigit())):
            return int(stripped)
    raise ValueError(error_msg)


def get_max_manufacture_year(reference_year: Optional[int] = None) -> int:
    return reference_year if reference_year is not None else utc_now().year


def validate_bus_number(value: Any) -> int:
    bus_number = _to_strict_int(value, ERROR_BUS_NUMBER_INVALID)
    if bus_number < MIN_BUS_NUMBER or bus_number > MAX_BUS_NUMBER:
        raise ValueError(ERROR_BUS_NUMBER_INVALID)
    return bus_number


def normalize_plate(plate: Optional[str]) -> str:
    if plate is None:
        return ""
    return str(plate).strip().upper()


def validate_plate(plate: Optional[str]) -> str:
    normalized = normalize_plate(plate)
    if not normalized:
        raise ValueError(ERROR_PLATE_REQUIRED)
    if not PLATE_PATTERN.match(normalized):
        raise ValueError(ERROR_PLATE_INVALID_FORMAT)
    return normalized


def validate_bus_type(bus_type: Optional[str]) -> str:
    if not bus_type or str(bus_type).strip() not in VALID_BUS_TYPES:
        raise ValueError(ERROR_BUS_TYPE_INVALID)
    return str(bus_type).strip()


def validate_seat_structure(
    bus_type: Optional[str],
    seat_count: Any,
    first_floor_seat_count: Any = None,
) -> Tuple[int, Optional[int]]:
    validated_type = validate_bus_type(bus_type)
    total_seats = _to_strict_int(seat_count, ERROR_SEAT_COUNT_INVALID)

    if validated_type == BUS_TYPE_ESTANDAR:
        if total_seats < ESTANDAR_MIN_SEATS or total_seats > ESTANDAR_MAX_SEATS:
            raise ValueError(ERROR_ESTANDAR_SEATS_OUT_OF_RANGE)
        if first_floor_seat_count is not None:
            raise ValueError(ERROR_FIRST_FLOOR_NOT_ALLOWED)
        return total_seats, None

    if total_seats < DOBLE_PISO_MIN_SEATS or total_seats > DOBLE_PISO_MAX_SEATS:
        raise ValueError(ERROR_DOBLE_PISO_SEATS_OUT_OF_RANGE)

    if first_floor_seat_count is None:
        raise ValueError(ERROR_FIRST_FLOOR_REQUIRED)

    first_floor = _to_strict_int(first_floor_seat_count, ERROR_FIRST_FLOOR_OUT_OF_RANGE)
    if (
        first_floor < DOBLE_PISO_FIRST_FLOOR_MIN
        or first_floor > DOBLE_PISO_FIRST_FLOOR_MAX
    ):
        raise ValueError(ERROR_FIRST_FLOOR_OUT_OF_RANGE)

    return total_seats, first_floor


def validate_optional_brand(brand: Optional[str]) -> Optional[str]:
    if brand is None:
        return None
    trimmed = str(brand).strip()
    if not trimmed:
        return None
    if len(trimmed) > BRAND_MAX_LENGTH:
        raise ValueError(ERROR_BRAND_TOO_LONG)
    return trimmed


def validate_optional_manufacture_year(
    year: Any,
    reference_year: Optional[int] = None,
) -> Optional[int]:
    if year is None or (isinstance(year, str) and not year.strip()):
        return None
    max_year = get_max_manufacture_year(reference_year)
    error_msg = ERROR_YEAR_OUT_OF_RANGE_TEMPLATE.format(max_year=max_year)
    parsed_year = _to_strict_int(year, ERROR_YEAR_INVALID)
    if parsed_year < MIN_MANUFACTURE_YEAR or parsed_year > max_year:
        raise ValueError(error_msg)
    return parsed_year


def validate_batch_limits(
    batch_size: int,
    initial_bus_number: Optional[int] = None,
) -> None:
    if batch_size < MIN_BATCH_SIZE or batch_size > MAX_BATCH_SIZE:
        raise ValueError(ERROR_BATCH_SIZE_OUT_OF_RANGE)
    if initial_bus_number is not None:
        validated_initial = validate_bus_number(initial_bus_number)
        last_number = validated_initial + batch_size - 1
        if last_number > MAX_BUS_NUMBER:
            raise ValueError(ERROR_BATCH_SEQUENCE_OVERFLOW)


def validate_bus_status(status_value: Optional[str]) -> str:
    if not status_value or str(status_value).strip() not in VALID_BUS_STATUSES:
        raise ValueError(ERROR_BUS_STATUS_INVALID)
    return str(status_value).strip()


def compute_seat_floor(
    seat_number: int,
    bus_type: str,
    first_floor_seat_count: Optional[int] = None,
) -> int:
    if bus_type == BUS_TYPE_ESTANDAR or first_floor_seat_count is None:
        return FIRST_FLOOR
    return FIRST_FLOOR if seat_number <= first_floor_seat_count else SECOND_FLOOR
