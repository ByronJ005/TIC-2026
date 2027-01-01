from decimal import Decimal
import pytest

from src.core.reservations import (
    ERROR_DUPLICATE_DOCUMENT_IN_RESERVATION,
    ERROR_SEATS_DUPLICATED,
    ERROR_SEATS_EMPTY,
    ERROR_SEATS_LIMIT_EXCEEDED,
    MAX_SEATS_PER_RESERVATION,
    RESERVATION_CODE_PREFIX,
    calculate_ticket_price,
    ensure_unique_documents_in_reservation,
    generate_reservation_code,
    validate_seat_selection_count,
)


def test_generate_reservation_code_format_and_uniqueness():
    codes = {generate_reservation_code() for _ in range(100)}
    assert len(codes) == 100
    for code in codes:
        assert code.startswith(RESERVATION_CODE_PREFIX)
        assert len(code) == len(RESERVATION_CODE_PREFIX) + 6


@pytest.mark.parametrize(
    "base_price,discount_pct,expected",
    [
        (Decimal("9.50"), Decimal("0.00"), Decimal("9.50")),
        (Decimal("9.50"), Decimal("50.00"), Decimal("4.75")),
        (Decimal("9.55"), Decimal("50.00"), Decimal("4.80")),  # 4.775 -> 4.80
        (Decimal("9.50"), Decimal("15.00"), Decimal("8.10")),  # 8.075 -> 8.10
        (Decimal("10.00"), Decimal("100.00"), Decimal("0.00")),
        (Decimal("1.90"), Decimal("10.00"), Decimal("1.75")),  # 1.71 -> 1.75
    ],
)
def test_calculate_ticket_price_rounds_up_to_five_cents(base_price, discount_pct, expected):
    assert calculate_ticket_price(base_price, discount_pct) == expected


def test_calculate_ticket_price_rejects_invalid_discount():
    with pytest.raises(ValueError):
        calculate_ticket_price(Decimal("9.50"), Decimal("-1"))
    with pytest.raises(ValueError):
        calculate_ticket_price(Decimal("9.50"), Decimal("101"))


def test_validate_seat_selection_count_boundaries():
    assert validate_seat_selection_count([1]) == [1]
    assert validate_seat_selection_count([1, 2, 3, 4, 5, 6]) == [1, 2, 3, 4, 5, 6]

    with pytest.raises(ValueError, match=ERROR_SEATS_EMPTY):
        validate_seat_selection_count([])

    with pytest.raises(ValueError, match="hasta 6 asientos"):
        validate_seat_selection_count(list(range(1, MAX_SEATS_PER_RESERVATION + 2)))

    with pytest.raises(ValueError, match=ERROR_SEATS_DUPLICATED):
        validate_seat_selection_count([1, 2, 2])


def test_ensure_unique_documents_in_reservation():
    ensure_unique_documents_in_reservation(
        [("CEDULA", "1104680135"), ("PASAPORTE", "AB123456")]
    )

    with pytest.raises(ValueError, match=ERROR_DUPLICATE_DOCUMENT_IN_RESERVATION):
        ensure_unique_documents_in_reservation(
            [("CEDULA", "1104680135"), ("cedula", " 1104680135 ")]
        )
