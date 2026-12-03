import pytest
from pydantic import ValidationError

from src.schemas.bus_schemas import (
    BusBatchCreate,
    BusBatchRowInput,
    BusCreate,
    BusSeatStatusUpdate,
    BusStatusUpdate,
    BusUpdate,
)


def test_bus_create_schema_normalizes_and_validates():
    dto = BusCreate(
        bus_number=15,
        plate="  laa-1234 ",
        bus_type="ESTANDAR",
        seat_count=42,
        brand="  Hino  ",
        manufacture_year=2024,
    )
    assert dto.plate == "LAA-1234"
    assert dto.brand == "Hino"
    assert dto.first_floor_seat_count is None

    doble = BusCreate(
        bus_number=16,
        plate="PBA-987",
        bus_type="DOBLE_PISO",
        seat_count=60,
        first_floor_seat_count=16,
    )
    assert doble.first_floor_seat_count == 16


@pytest.mark.parametrize(
    "bad_payload",
    [
        {"bus_number": 0, "plate": "LAA-1234", "bus_type": "ESTANDAR", "seat_count": 40},
        {"bus_number": 1000, "plate": "LAA-1234", "bus_type": "ESTANDAR", "seat_count": 40},
        {"bus_number": 1, "plate": "INVALID", "bus_type": "ESTANDAR", "seat_count": 40},
        {"bus_number": 1, "plate": "LAA-1234", "bus_type": "ESTANDAR", "seat_count": 39},
        {"bus_number": 1, "plate": "LAA-1234", "bus_type": "DOBLE_PISO", "seat_count": 60},
        {
            "bus_number": 1,
            "plate": "LAA-1234",
            "bus_type": "DOBLE_PISO",
            "seat_count": 60,
            "first_floor_seat_count": 17,
        },
        {
            "bus_number": 1,
            "plate": "LAA-1234",
            "bus_type": "ESTANDAR",
            "seat_count": 40,
            "extra_field": "nope",
        },
    ],
)
def test_bus_create_schema_rejects_invalid_payloads(bad_payload):
    with pytest.raises(ValidationError):
        BusCreate(**bad_payload)


def test_bus_batch_create_schema_enforces_size_and_sequence_limits():
    valid = BusBatchCreate(
        initial_bus_number=998,
        items=[
            BusBatchRowInput(bus_number=998, plate="LAA-1001", bus_type="ESTANDAR", seat_count=40),
            BusBatchRowInput(bus_number=999, plate="LAA-1002", bus_type="ESTANDAR", seat_count=40),
        ],
    )
    assert len(valid.items) == 2

    with pytest.raises(ValidationError):
        BusBatchCreate(initial_bus_number=999, items=valid.items)

    with pytest.raises(ValidationError):
        BusBatchCreate(
            items=[
                BusBatchRowInput(bus_number=i, plate=f"LAA-{1000+i}", bus_type="ESTANDAR", seat_count=40)
                for i in range(1, 32)
            ]
        )


def test_bus_update_status_and_seat_status_schemas():
    upd = BusUpdate(bus_number=10, plate="laa-5555", bus_type="ESTANDAR", seat_count=42)
    assert upd.plate == "LAA-5555"
    assert upd.first_floor_seat_count is None

    st = BusStatusUpdate(status="EN_REPOSO")
    assert st.status == "EN_REPOSO"

    empty_st = BusStatusUpdate(status=None)
    assert empty_st.status is None

    with pytest.raises(ValidationError):
        BusStatusUpdate(status="DESCONOCIDO")

    seat_st = BusSeatStatusUpdate(is_active=False)
    assert seat_st.is_active is False

    with pytest.raises(ValidationError):
        BusSeatStatusUpdate(is_active="no")  # StrictBool rejects strings
