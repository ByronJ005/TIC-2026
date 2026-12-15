from decimal import Decimal, InvalidOperation, ROUND_CEILING, ROUND_HALF_EVEN
from typing import Any, Optional, Tuple

PRICE_EXCLUSIVE_LOWER = Decimal("0.30")
PRICE_MIN = Decimal("0.35")
PRICE_MAX = Decimal("99.95")
PRICE_STEP = Decimal("0.05")
CENT_QUANT = Decimal("0.01")
CALC_QUANT = Decimal("0.0001")

ADJUSTMENT_PCT_MIN = Decimal("1.00")
ADJUSTMENT_PCT_MAX = Decimal("200.00")

FARE_DISCOUNT_MIN = Decimal("1.00")
FARE_DISCOUNT_MAX = Decimal("100.00")
FARE_SURCHARGE_MIN = Decimal("1.00")
FARE_SURCHARGE_MAX = Decimal("200.00")

PRICE_REASON_MAX_LENGTH = 150
FARE_NAME_MAX_LENGTH = 80
FARE_CONDITIONS_MAX_LENGTH = 200

VALID_FARE_ADJUSTMENT_TYPES = ("DESCUENTO", "RECARGO")

# Domain error messages matching specification
ERROR_PRICE_OUT_OF_RANGE = "El precio debe estar entre $0.35 y $99.95"
ERROR_PRICE_NOT_MULTIPLE_OF_STEP = "El precio debe ser un múltiplo de $0.05 (ej. 0.75, 1.90)"
ERROR_PRICE_INVALID_NUMBER = "Ingrese un precio numérico válido"
ERROR_PRICE_REASON_TOO_LONG = "El motivo no puede exceder los 150 caracteres"

ERROR_ADJUSTMENT_PERCENTAGE_INVALID = (
    "El porcentaje debe estar entre 1% y +200%"
)
ERROR_NO_ELIGIBLE_ROUTES_FOR_ADJUSTMENT = (
    "No existen rutas con precio vigente para aplicar un ajuste porcentual"
)
ERROR_ADJUSTMENT_OUT_OF_RANGE = (
    "Una o más rutas quedan fuera del rango permitido ($0.35 – $99.95)"
)
ERROR_ADJUSTMENT_PREVIEW_STALE = (
    "Los precios o el conjunto de rutas cambiaron después de generar la vista previa. "
    "Por favor genere una nueva vista previa"
)
ERROR_ADJUSTMENT_OPERATION_DUPLICATED = (
    "Este identificador de operación ya fue procesado anteriormente"
)
ERROR_NO_REVERSIBLE_ADJUSTMENT = (
    "No existe un ajuste porcentual masivo pendiente de reversión"
)
ERROR_ROLLBACK_ALREADY_PROCESSED = (
    "Este ajuste porcentual masivo ya fue revertido anteriormente"
)
ERROR_ROLLBACK_PREVIEW_STALE = (
    "Los precios o el estado de las rutas cambiaron después de generar la vista previa de reversión. "
    "Por favor genere una nueva vista previa"
)
ERROR_NO_ELIGIBLE_ROUTES_FOR_ROLLBACK = (
    "Ninguna ruta del último ajuste masivo es elegible para revertir porque fueron modificadas o desactivadas posteriormente"
)

ERROR_FARE_NAME_EMPTY = "El nombre de la tarifa no puede quedar vacío"
ERROR_FARE_NAME_TOO_LONG = "El nombre de la tarifa no puede exceder los 80 caracteres"
ERROR_FARE_NAME_DUPLICATED = "Ya existe una tarifa con este nombre en su cooperativa"
ERROR_FARE_TYPE_INVALID = "El tipo de ajuste debe ser DESCUENTO o RECARGO"
ERROR_FARE_DISCOUNT_OUT_OF_RANGE = "El porcentaje de descuento debe estar entre 1% y 100%"
ERROR_FARE_SURCHARGE_OUT_OF_RANGE = "El porcentaje de recargo debe estar entre 1% y 200%"
ERROR_FARE_CONDITIONS_TOO_LONG = "Las condiciones no pueden exceder los 200 caracteres"


def to_decimal(value: Any, error_msg: str = ERROR_PRICE_INVALID_NUMBER) -> Decimal:
    """Safely converts input to Decimal without binary float artifacts."""
    if value is None or isinstance(value, bool):
        raise ValueError(error_msg)
    try:
        dec = value if isinstance(value, Decimal) else Decimal(str(value).strip())
    except (InvalidOperation, ValueError, TypeError) as exc:
        raise ValueError(error_msg) from exc

    if not dec.is_finite():
        raise ValueError(error_msg)
    return dec


def has_at_most_two_decimals(value: Decimal) -> bool:
    """True when the Decimal value has at most 2 fractional digits."""
    quantized = value.quantize(CENT_QUANT, rounding=ROUND_HALF_EVEN)
    return value == quantized


def is_multiple_of_step(value: Decimal) -> bool:
    """Checks that value has at most 2 decimals and is an exact multiple of $0.05."""
    if not has_at_most_two_decimals(value):
        return False
    cents = int((value * Decimal("100")).to_integral_value(rounding=ROUND_HALF_EVEN))
    return cents % 5 == 0


def validate_price(value: Any) -> Decimal:
    """
    Validates a fixed route price:
    1. Strictly > $0.30 (min $0.35) and <= $99.95
    2. Exact multiple of $0.05
    Returns quantized Decimal(2).
    """
    dec = to_decimal(value, ERROR_PRICE_INVALID_NUMBER)
    if dec <= PRICE_EXCLUSIVE_LOWER or dec < PRICE_MIN or dec > PRICE_MAX:
        raise ValueError(ERROR_PRICE_OUT_OF_RANGE)
    if not is_multiple_of_step(dec):
        raise ValueError(ERROR_PRICE_NOT_MULTIPLE_OF_STEP)
    return dec.quantize(CENT_QUANT)


def round_up_to_step(value: Decimal) -> Decimal:
    """
    Commercial upward rounding to the immediate superior multiple of $0.05.
    Examples:
    - 1.848 -> 1.85
    - 1.904 -> 1.95
    - 1.40  -> 1.40
    """
    dec = to_decimal(value, ERROR_PRICE_INVALID_NUMBER)
    steps = (dec / PRICE_STEP).to_integral_value(rounding=ROUND_CEILING)
    return (steps * PRICE_STEP).quantize(CENT_QUANT)


def calculate_adjusted_price(current_price: Decimal, percentage: Decimal) -> Tuple[Decimal, Decimal]:
    """
    Computes (calculated_raw, rounded_new_price) using exact Decimal arithmetic.
    """
    raw = (current_price * (Decimal("100") + percentage)) / Decimal("100")
    calculated = raw.quantize(CALC_QUANT, rounding=ROUND_HALF_EVEN)
    # Trim trailing zeros beyond 2 decimal places for cleaner presentation while keeping >=2 decimals
    as_two = raw.quantize(CENT_QUANT, rounding=ROUND_HALF_EVEN)
    display_calc = as_two if raw == as_two else calculated.normalize()
    if display_calc.as_tuple().exponent > -2:
        display_calc = display_calc.quantize(CENT_QUANT)
    new_price = round_up_to_step(raw)
    return display_calc, new_price


def compute_effective_trip_price(
    base_price: Optional[Any],
    surcharge_percentage: Optional[Any] = None,
) -> Optional[Decimal]:
    """
    Computes the public effective trip price from route base price and optional
    trip surcharge percentage, rounding upward to the nearest $0.05 multiple.
    Returns None when the route has no configured base price.
    """
    if base_price is None:
        return None
    base = to_decimal(base_price, ERROR_PRICE_INVALID_NUMBER)
    if surcharge_percentage is None:
        return base.quantize(CENT_QUANT)
    pct = to_decimal(surcharge_percentage, ERROR_FARE_SURCHARGE_OUT_OF_RANGE)
    if pct == Decimal("0"):
        return base.quantize(CENT_QUANT)
    raw = (base * (Decimal("100") + pct)) / Decimal("100")
    return round_up_to_step(raw)


def validate_adjustment_percentage(value: Any) -> Decimal:
    """Validates positive bulk adjustment percentage in [1, +200], up to 2 decimals."""
    dec = to_decimal(value, ERROR_ADJUSTMENT_PERCENTAGE_INVALID)
    if not has_at_most_two_decimals(dec):
        raise ValueError(ERROR_ADJUSTMENT_PERCENTAGE_INVALID)
    if dec < ADJUSTMENT_PCT_MIN or dec > ADJUSTMENT_PCT_MAX:
        raise ValueError(ERROR_ADJUSTMENT_PERCENTAGE_INVALID)
    return dec.quantize(CENT_QUANT)


def validate_optional_reason(reason: Optional[str]) -> Optional[str]:
    """Trims optional price modification reason and enforces max 150 chars."""
    if reason is None:
        return None
    trimmed = reason.strip()
    if len(trimmed) > PRICE_REASON_MAX_LENGTH:
        raise ValueError(ERROR_PRICE_REASON_TOO_LONG)
    return trimmed if trimmed else None


def normalize_fare_name(name: Optional[str]) -> str:
    """Trims and collapses internal whitespace of a cooperative fare name."""
    if not name:
        return ""
    return " ".join(name.strip().split())


def validate_fare_name(name: Optional[str]) -> str:
    normalized = normalize_fare_name(name)
    if not normalized:
        raise ValueError(ERROR_FARE_NAME_EMPTY)
    if len(normalized) > FARE_NAME_MAX_LENGTH:
        raise ValueError(ERROR_FARE_NAME_TOO_LONG)
    return normalized


def validate_fare_percentage(adjustment_type: str, percentage: Any) -> Decimal:
    if adjustment_type not in VALID_FARE_ADJUSTMENT_TYPES:
        raise ValueError(ERROR_FARE_TYPE_INVALID)

    err_msg = (
        ERROR_FARE_DISCOUNT_OUT_OF_RANGE
        if adjustment_type == "DESCUENTO"
        else ERROR_FARE_SURCHARGE_OUT_OF_RANGE
    )
    dec = to_decimal(percentage, err_msg)
    if not has_at_most_two_decimals(dec):
        raise ValueError(err_msg)

    if adjustment_type == "DESCUENTO":
        if dec < FARE_DISCOUNT_MIN or dec > FARE_DISCOUNT_MAX:
            raise ValueError(ERROR_FARE_DISCOUNT_OUT_OF_RANGE)
    else:
        if dec < FARE_SURCHARGE_MIN or dec > FARE_SURCHARGE_MAX:
            raise ValueError(ERROR_FARE_SURCHARGE_OUT_OF_RANGE)

    return dec.quantize(CENT_QUANT)


def validate_optional_conditions(conditions: Optional[str]) -> Optional[str]:
    if conditions is None:
        return None
    trimmed = conditions.strip()
    if len(trimmed) > FARE_CONDITIONS_MAX_LENGTH:
        raise ValueError(ERROR_FARE_CONDITIONS_TOO_LONG)
    return trimmed if trimmed else None


def format_signed_percentage(adjustment_type: str, percentage: Decimal) -> Tuple[Decimal, str]:
    """Returns (signed_decimal, formatted_label) such as (-15.00, '-15%') or (25.50, '+25.50%')."""
    quant = percentage.quantize(CENT_QUANT)
    sign_prefix = "-" if adjustment_type == "DESCUENTO" else "+"
    signed_dec = -quant if adjustment_type == "DESCUENTO" else quant
    if quant == quant.to_integral_value():
        num_str = str(int(quant))
    else:
        num_str = f"{quant:.2f}"
    return signed_dec, f"{sign_prefix}{num_str}%"
