from decimal import Decimal
import pytest
from pydantic import ValidationError

from src.core.pricing import (
    ERROR_ADJUSTMENT_PERCENTAGE_INVALID,
    ERROR_FARE_DISCOUNT_OUT_OF_RANGE,
    ERROR_FARE_NAME_EMPTY,
    ERROR_FARE_SURCHARGE_OUT_OF_RANGE,
    ERROR_PRICE_NOT_MULTIPLE_OF_STEP,
    ERROR_PRICE_OUT_OF_RANGE,
    calculate_adjusted_price,
    format_signed_percentage,
    round_up_to_step,
    validate_adjustment_percentage,
    validate_price,
)
from src.schemas.pricing_schemas import (
    AdjustmentConfirmRequest,
    AdjustmentPreviewRequest,
    CooperativaFareCreate,
    PriceFixedRequest,
)


@pytest.mark.parametrize(
    "valid_input,expected",
    [
        ("0.35", Decimal("0.35")),
        ("0.75", Decimal("0.75")),
        ("1.90", Decimal("1.90")),
        (Decimal("99.95"), Decimal("99.95")),
    ],
)
def test_validate_price_valid_cases(valid_input, expected):
    assert validate_price(valid_input) == expected
    dto = PriceFixedRequest(price=valid_input, reason="  Ajuste inicial  ")
    assert dto.price == expected
    assert dto.reason == "Ajuste inicial"


@pytest.mark.parametrize("out_of_range", ["0.30", "0.15", "0.00", "-1.00", "100.00", "120.00"])
def test_validate_price_out_of_range(out_of_range):
    with pytest.raises(ValueError) as exc:
        validate_price(out_of_range)
    assert ERROR_PRICE_OUT_OF_RANGE in str(exc.value)

    with pytest.raises(ValidationError) as p_exc:
        PriceFixedRequest(price=out_of_range)
    assert ERROR_PRICE_OUT_OF_RANGE in str(p_exc.value)


@pytest.mark.parametrize("non_multiple", ["0.67", "2.99", "1.87", "0.36", "1.904"])
def test_validate_price_not_multiple_of_five_cents(non_multiple):
    with pytest.raises(ValueError) as exc:
        validate_price(non_multiple)
    assert ERROR_PRICE_NOT_MULTIPLE_OF_STEP in str(exc.value)


@pytest.mark.parametrize(
    "raw_calc,expected_rounded",
    [
        (Decimal("1.848"), Decimal("1.85")),
        (Decimal("1.904"), Decimal("1.95")),
        (Decimal("1.40"), Decimal("1.40")),
        (Decimal("0.35"), Decimal("0.35")),
        (Decimal("1.801"), Decimal("1.85")),
    ],
)
def test_round_up_to_step(raw_calc, expected_rounded):
    assert round_up_to_step(raw_calc) == expected_rounded


def test_calculate_adjusted_price_examples():
    calc1, new1 = calculate_adjusted_price(Decimal("1.25"), Decimal("12"))
    assert calc1 == Decimal("1.40")
    assert new1 == Decimal("1.40")

    calc2, new2 = calculate_adjusted_price(Decimal("1.70"), Decimal("12"))
    assert calc2 == Decimal("1.904")
    assert new2 == Decimal("1.95")


@pytest.mark.parametrize("pct", ["1", "1.00", "1.25", "12", "200", "200.00"])
def test_adjustment_percentage_valid(pct):
    val = validate_adjustment_percentage(pct)
    req = AdjustmentPreviewRequest(percentage=pct)
    assert req.percentage == val


@pytest.mark.parametrize("bad_pct", ["0", "0.00", "0.99", "-1", "-12.5", "-50", "200.01", "250", "10.123"])
def test_adjustment_percentage_invalid(bad_pct):
    with pytest.raises(ValidationError) as exc:
        AdjustmentPreviewRequest(percentage=bad_pct)
    assert ERROR_ADJUSTMENT_PERCENTAGE_INVALID in str(exc.value)


def test_cooperativa_fare_dtos_and_signed_percentage():
    discount = CooperativaFareCreate(
        name="  Convenio   Universitario ",
        adjustment_type="DESCUENTO",
        percentage=Decimal("15"),
        requires_verification=True,
        conditions="  Presentar carné vigente ",
    )
    assert discount.name == "Convenio Universitario"
    assert discount.conditions == "Presentar carné vigente"
    signed_dec, label = format_signed_percentage(discount.adjustment_type, discount.percentage)
    assert signed_dec == Decimal("-15.00")
    assert label == "-15%"

    surcharge = CooperativaFareCreate(
        name="Servicio VIP",
        adjustment_type="RECARGO",
        percentage=Decimal("25"),
    )
    s_dec, s_label = format_signed_percentage(surcharge.adjustment_type, surcharge.percentage)
    assert s_dec == Decimal("25.00")
    assert s_label == "+25%"

    with pytest.raises(ValidationError) as d_err:
        CooperativaFareCreate(name="Desc Malo", adjustment_type="DESCUENTO", percentage=Decimal("101"))
    assert ERROR_FARE_DISCOUNT_OUT_OF_RANGE in str(d_err.value)

    with pytest.raises(ValidationError) as r_err:
        CooperativaFareCreate(name="Recargo Malo", adjustment_type="RECARGO", percentage=Decimal("0"))
    assert ERROR_FARE_SURCHARGE_OUT_OF_RANGE in str(r_err.value)

    with pytest.raises(ValidationError) as n_err:
        CooperativaFareCreate(name="   ", adjustment_type="DESCUENTO", percentage=Decimal("10"))
    assert ERROR_FARE_NAME_EMPTY in str(n_err.value)

    confirm = AdjustmentConfirmRequest(
        percentage=Decimal("10"),
        operation_id="op-123",
        version="ver-abc",
    )
    assert confirm.operation_id == "op-123"
