from decimal import Decimal
from enum import Enum
import secrets
import string
from typing import Iterable, Tuple

from src.core.pricing import CENT_QUANT, round_up_to_step, to_decimal


class ReservationStatus(str, Enum):
    RESERVADA = "RESERVADA"
    CONFIRMADA = "CONFIRMADA"
    CANCELADA = "CANCELADA"
    EXPIRADA = "EXPIRADA"


class FareSource(str, Enum):
    REGULAR = "REGULAR"
    NATIONAL = "NATIONAL"
    COOPERATIVA = "COOPERATIVA"


VALID_RESERVATION_STATUSES = tuple(s.value for s in ReservationStatus)
VALID_FARE_SOURCES = tuple(s.value for s in FareSource)

MIN_SEATS_PER_RESERVATION = 1
MAX_SEATS_PER_RESERVATION = 6

RESERVATION_CODE_PREFIX = "BY-"
RESERVATION_CODE_ALPHABET = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
RESERVATION_CODE_RANDOM_LENGTH = 6

REGULAR_FARE_NAME = "Tarifa Regular"

# Domain error messages
ERROR_SEATS_EMPTY = "Debe seleccionar al menos 1 asiento para registrar la reserva"
ERROR_SEATS_LIMIT_EXCEEDED = (
    f"Solo se permite reservar hasta {MAX_SEATS_PER_RESERVATION} asientos por transacción. "
    "Si desea reservar más, realice un nuevo proceso"
)
ERROR_SEATS_DUPLICATED = "No se puede repetir el mismo número de asiento en la reserva"
ERROR_DUPLICATE_DOCUMENT_IN_RESERVATION = (
    "No se puede registrar el mismo documento de identidad en más de un ocupante dentro de la misma reserva"
)
ERROR_HOLDER_COUNT_INVALID = "La reserva debe incluir exactamente un pasajero titular"
ERROR_HOLDER_PHONE_REQUIRED = "El número de celular del titular es obligatorio (10 dígitos)"
ERROR_HOLDER_EMAIL_REQUIRED = "El correo electrónico del titular es obligatorio"
ERROR_TRIP_WITHOUT_PRICE = "Este turno no tiene una tarifa configurada y no admite reservas"
ERROR_TRIP_NOT_AVAILABLE_FOR_RESERVATION = (
    "El turno ya no está disponible para reservas en línea"
)
ERROR_SEATS_CONFLICT = (
    "Uno o más asientos seleccionados ya no están disponibles. "
    "El croquis se ha actualizado para que ajustes tu selección"
)
ERROR_FARE_INVALID = "La tarifa seleccionada no es válida o no está activa para esta cooperativa"
ERROR_RATE_LIMIT_EXCEEDED = (
    "Has realizado demasiados intentos de reserva en poco tiempo. "
    "Por favor espera unos segundos antes de intentar nuevamente"
)
ERROR_RESERVATION_NOT_FOUND = "Reserva no encontrada"
ERROR_TERMINAL_FEE_NOTICE = (
    "El valor a pagar en ventanilla corresponde únicamente al pasaje y no incluye "
    "tasas de ingreso al andén de los terminales."
)
ERROR_DOCUMENTATION_NOTICE = (
    "Esta tarifa requiere presentar documentación de respaldo vigente en ventanilla "
    "al momento de confirmar y pagar el boleto."
)


def generate_reservation_code() -> str:
    """Generates a human-readable reservation code such as BY-7K4M9P."""
    suffix = "".join(
        secrets.choice(RESERVATION_CODE_ALPHABET)
        for _ in range(RESERVATION_CODE_RANDOM_LENGTH)
    )
    return f"{RESERVATION_CODE_PREFIX}{suffix}"


def calculate_ticket_price(
    effective_trip_price: Decimal,
    discount_percentage: Decimal = Decimal("0.00"),
) -> Decimal:
    """
    Computes the frozen final ticket price for a passenger applying a discount
    percentage over the trip's effective price, rounded upward to the nearest
    $0.05 multiple (matching Ecuadorian coin handling and pricing.py).
    """
    base = to_decimal(effective_trip_price)
    discount = to_decimal(discount_percentage)
    if discount < Decimal("0") or discount > Decimal("100"):
        raise ValueError("El porcentaje de descuento debe estar entre 0% y 100%")
    if discount == Decimal("0"):
        return base.quantize(CENT_QUANT)
    if discount == Decimal("100"):
        return Decimal("0.00")
    raw = (base * (Decimal("100") - discount)) / Decimal("100")
    return round_up_to_step(raw)


def validate_seat_selection_count(seat_numbers: Iterable[int]) -> list[int]:
    """Validates 1..MAX_SEATS_PER_RESERVATION unique seat numbers."""
    seats = list(seat_numbers)
    if len(seats) < MIN_SEATS_PER_RESERVATION:
        raise ValueError(ERROR_SEATS_EMPTY)
    if len(seats) > MAX_SEATS_PER_RESERVATION:
        raise ValueError(ERROR_SEATS_LIMIT_EXCEEDED)
    if len(set(seats)) != len(seats):
        raise ValueError(ERROR_SEATS_DUPLICATED)
    return seats


def ensure_unique_documents_in_reservation(
    documents: Iterable[Tuple[str, str]],
) -> None:
    """
    Ensures no (document_type, normalized_document_number) pair is duplicated
    across passengers of the same reservation.
    """
    seen: set[Tuple[str, str]] = set()
    for doc_type, doc_number in documents:
        key = (str(doc_type).strip().upper(), str(doc_number).strip().upper())
        if key in seen:
            raise ValueError(ERROR_DUPLICATE_DOCUMENT_IN_RESERVATION)
        seen.add(key)
