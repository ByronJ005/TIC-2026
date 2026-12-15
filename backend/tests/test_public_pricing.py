from decimal import Decimal

import pytest

from src.core.pricing import compute_effective_trip_price
from src.schemas.public_catalog_schemas import (
    PublicCooperativeItem,
    PublicTripDetailResponse,
    PublicTripItem,
    PublicTripSeatItem,
)


class TestComputeEffectiveTripPrice:
    def test_returns_none_when_base_price_is_none(self):
        assert compute_effective_trip_price(None, Decimal("15.00")) is None
        assert compute_effective_trip_price(None, None) is None

    def test_returns_base_price_when_surcharge_is_none_or_zero(self):
        assert compute_effective_trip_price(Decimal("9.50"), None) == Decimal("9.50")
        assert compute_effective_trip_price(Decimal("9.50"), Decimal("0")) == Decimal("9.50")

    def test_rounds_upward_to_0_05_multiple(self):
        # 9.50 * 1.15 = 10.925 -> 10.95
        assert compute_effective_trip_price(Decimal("9.50"), Decimal("15.00")) == Decimal("10.95")
        # 1.80 * 1.01 = 1.818 -> 1.85
        assert compute_effective_trip_price(Decimal("1.80"), Decimal("1.00")) == Decimal("1.85")

    def test_keeps_exact_0_05_multiple_without_extra_bump(self):
        # 10.00 * 1.15 = 11.50 -> 11.50
        assert compute_effective_trip_price(Decimal("10.00"), Decimal("15.00")) == Decimal("11.50")
        # 1.00 * 1.05 = 1.05 -> 1.05
        assert compute_effective_trip_price(Decimal("1.00"), Decimal("5.00")) == Decimal("1.05")

    def test_boundary_min_and_high_surcharge(self):
        # 0.35 * 3.00 (200% surcharge) = 1.05
        assert compute_effective_trip_price(Decimal("0.35"), Decimal("200.00")) == Decimal("1.05")


class TestPublicCatalogSchemasPrivacy:
    def test_public_cooperative_omits_admin_fields(self):
        fields = set(PublicCooperativeItem.model_fields.keys())
        assert {"id", "name", "address", "phone", "logo_url"} == fields
        assert "ruc" not in fields
        assert "administradores" not in fields
        assert "email" not in fields

    def test_public_trip_seat_omits_internal_block_metadata(self):
        fields = set(PublicTripSeatItem.model_fields.keys())
        assert {"seat_number", "floor", "status"} == fields
        for forbidden in ("block_reason", "block_origin", "blocked_by_user_id", "blocked_at"):
            assert forbidden not in fields

    def test_public_trip_omits_internal_and_plate_fields(self):
        for schema in (PublicTripItem, PublicTripDetailResponse):
            fields = set(schema.model_fields.keys())
            assert "bus_plate" not in fields
            assert "plate" not in fields
            assert "cancel_reason" not in fields
            assert "reason" not in fields
