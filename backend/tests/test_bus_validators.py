import pytest

from src.core.buses import (
    BRAND_MAX_LENGTH,
    BUS_STATUS_EN_REPOSO,
    BUS_STATUS_EN_SERVICIO,
    BUS_STATUS_INACTIVO,
    BUS_TYPE_DOBLE_PISO,
    BUS_TYPE_ESTANDAR,
    DOBLE_PISO_FIRST_FLOOR_MAX,
    DOBLE_PISO_FIRST_FLOOR_MIN,
    DOBLE_PISO_MAX_SEATS,
    DOBLE_PISO_MIN_SEATS,
    ESTANDAR_MAX_SEATS,
    ESTANDAR_MIN_SEATS,
    FIRST_FLOOR,
    MAX_BATCH_SIZE,
    MAX_BUS_NUMBER,
    MIN_BUS_NUMBER,
    MIN_MANUFACTURE_YEAR,
    SECOND_FLOOR,
    compute_seat_floor,
    get_max_manufacture_year,
    normalize_plate,
    validate_batch_limits,
    validate_bus_number,
    validate_bus_status,
    validate_bus_type,
    validate_optional_brand,
    validate_optional_manufacture_year,
    validate_plate,
    validate_seat_structure,
)


class TestBusNumberValidation:
    @pytest.mark.parametrize("valid_num", [MIN_BUS_NUMBER, 50, MAX_BUS_NUMBER, "42"])
    def test_accepts_valid_bus_numbers(self, valid_num):
        assert validate_bus_number(valid_num) == int(valid_num)

    @pytest.mark.parametrize("invalid_num", [0, -1, 1000, None, True, False, 12.5, "abc", ""])
    def test_rejects_out_of_range_or_non_integer_bus_numbers(self, invalid_num):
        with pytest.raises(ValueError):
            validate_bus_number(invalid_num)


class TestPlateValidation:
    @pytest.mark.parametrize(
        ("raw_plate", "expected"),
        [
            ("LAA-1234", "LAA-1234"),
            ("  laa-1234  ", "LAA-1234"),
            ("pba-123", "PBA-123"),
            ("\tGBA-9876\n", "GBA-9876"),
        ],
    )
    def test_normalizes_and_validates_ecuadorian_plates(self, raw_plate, expected):
        assert normalize_plate(raw_plate) == expected
        assert validate_plate(raw_plate) == expected

    @pytest.mark.parametrize(
        "invalid_plate",
        [
            None,
            "",
            "   ",
            "LA-1234",
            "LAAA-1234",
            "LAA1234",
            "LAA-12",
            "LAA-12345",
            "123-ABCD",
            "LA1-1234",
            "LAA_1234",
        ],
    )
    def test_rejects_invalid_plate_formats(self, invalid_plate):
        with pytest.raises(ValueError):
            validate_plate(invalid_plate)


class TestSeatStructureValidation:
    @pytest.mark.parametrize("seats", [ESTANDAR_MIN_SEATS, 42, ESTANDAR_MAX_SEATS])
    def test_estandar_valid_seat_range(self, seats):
        assert validate_seat_structure(BUS_TYPE_ESTANDAR, seats, None) == (seats, None)

    @pytest.mark.parametrize("seats", [ESTANDAR_MIN_SEATS - 1, ESTANDAR_MAX_SEATS + 1, 0])
    def test_estandar_rejects_seats_outside_range(self, seats):
        with pytest.raises(ValueError):
            validate_seat_structure(BUS_TYPE_ESTANDAR, seats, None)

    def test_estandar_rejects_first_floor_count(self):
        with pytest.raises(ValueError):
            validate_seat_structure(BUS_TYPE_ESTANDAR, 40, 12)

    @pytest.mark.parametrize(
        ("seats", "first_floor"),
        [
            (DOBLE_PISO_MIN_SEATS, DOBLE_PISO_FIRST_FLOOR_MIN),
            (DOBLE_PISO_MIN_SEATS, DOBLE_PISO_FIRST_FLOOR_MAX),
            (60, 14),
            (DOBLE_PISO_MAX_SEATS, DOBLE_PISO_FIRST_FLOOR_MAX),
        ],
    )
    def test_doble_piso_valid_seat_range_and_distribution(self, seats, first_floor):
        assert validate_seat_structure(BUS_TYPE_DOBLE_PISO, seats, first_floor) == (
            seats,
            first_floor,
        )

    @pytest.mark.parametrize("seats", [DOBLE_PISO_MIN_SEATS - 1, DOBLE_PISO_MAX_SEATS + 1])
    def test_doble_piso_rejects_seats_outside_range(self, seats):
        with pytest.raises(ValueError):
            validate_seat_structure(BUS_TYPE_DOBLE_PISO, seats, 14)

    @pytest.mark.parametrize("first_floor", [None, 0, -1, 11, 17, 50, True])
    def test_doble_piso_requires_first_floor_between_12_and_16(self, first_floor):
        with pytest.raises(ValueError):
            validate_seat_structure(BUS_TYPE_DOBLE_PISO, 50, first_floor)

    def test_rejects_unknown_bus_type(self):
        with pytest.raises(ValueError):
            validate_bus_type("EJECUTIVO")

    def test_computes_seat_floor_accurately(self):
        assert compute_seat_floor(1, BUS_TYPE_ESTANDAR, None) == FIRST_FLOOR
        assert compute_seat_floor(45, BUS_TYPE_ESTANDAR, None) == FIRST_FLOOR
        assert compute_seat_floor(15, BUS_TYPE_DOBLE_PISO, 15) == FIRST_FLOOR
        assert compute_seat_floor(16, BUS_TYPE_DOBLE_PISO, 15) == SECOND_FLOOR


class TestBrandAndYearValidation:
    def test_optional_brand_trims_and_handles_blank(self):
        assert validate_optional_brand(None) is None
        assert validate_optional_brand("   ") is None
        assert validate_optional_brand("  Mercedes-Benz  ") == "Mercedes-Benz"
        assert len(validate_optional_brand("A" * BRAND_MAX_LENGTH)) == BRAND_MAX_LENGTH

    def test_optional_brand_rejects_over_50_chars(self):
        with pytest.raises(ValueError):
            validate_optional_brand("A" * (BRAND_MAX_LENGTH + 1))

    def test_optional_year_allows_2000_up_to_current_year(self):
        max_year = get_max_manufacture_year(reference_year=2026)
        assert max_year == 2026
        assert validate_optional_manufacture_year(None, reference_year=2026) is None
        assert validate_optional_manufacture_year("", reference_year=2026) is None
        assert validate_optional_manufacture_year(MIN_MANUFACTURE_YEAR, reference_year=2026) == 2000
        assert validate_optional_manufacture_year(2026, reference_year=2026) == 2026

    @pytest.mark.parametrize("invalid_year", [1999, 2027, True, "abcd"])
    def test_optional_year_rejects_out_of_range(self, invalid_year):
        with pytest.raises(ValueError):
            validate_optional_manufacture_year(invalid_year, reference_year=2026)


class TestBatchAndStatusLimits:
    def test_batch_limits_accepts_up_to_30_and_999_end(self):
        validate_batch_limits(1, initial_bus_number=999)
        validate_batch_limits(MAX_BATCH_SIZE, initial_bus_number=970)

    @pytest.mark.parametrize(
        ("batch_size", "initial_num"),
        [
            (0, 1),
            (MAX_BATCH_SIZE + 1, 1),
            (2, 999),
            (30, 971),
        ],
    )
    def test_batch_limits_rejects_size_or_sequence_overflow(self, batch_size, initial_num):
        with pytest.raises(ValueError):
            validate_batch_limits(batch_size, initial_bus_number=initial_num)

    def test_status_validation(self):
        for st in (BUS_STATUS_EN_SERVICIO, BUS_STATUS_EN_REPOSO, BUS_STATUS_INACTIVO):
            assert validate_bus_status(st) == st
        with pytest.raises(ValueError):
            validate_bus_status("MANTENIMIENTO")
