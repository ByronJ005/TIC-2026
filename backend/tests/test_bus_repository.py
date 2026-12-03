from src.models.bus import Bus, BusSeat, BusStatus, BusType
from src.models.cooperativa import Cooperativa
from src.repositories.bus_repository import BusRepository, BusSeatRepository


def _seed_cooperativas(db_session):
    coop1 = Cooperativa(name="Coop Uno", ruc="1190000000011", is_active=True)
    coop2 = Cooperativa(name="Coop Dos", ruc="1190000000022", is_active=True)
    db_session.add_all([coop1, coop2])
    db_session.commit()
    return coop1, coop2


def test_bus_repository_filters_pagination_and_bulk_checks(db_session):
    coop1, coop2 = _seed_cooperativas(db_session)
    repo = BusRepository(db_session)

    b1 = Bus(
        cooperativa_id=coop1.id,
        bus_number=1,
        plate="LAA-1001",
        bus_type=BusType.ESTANDAR.value,
        seat_count=40,
        status=BusStatus.EN_SERVICIO.value,
    )
    b2 = Bus(
        cooperativa_id=coop1.id,
        bus_number=12,
        plate="LAA-2002",
        bus_type=BusType.DOBLE_PISO.value,
        seat_count=60,
        first_floor_seat_count=16,
        status=BusStatus.EN_REPOSO.value,
    )
    b3 = Bus(
        cooperativa_id=coop1.id,
        bus_number=25,
        plate="PBA-3003",
        bus_type=BusType.ESTANDAR.value,
        seat_count=42,
        status=BusStatus.INACTIVO.value,
    )
    other = Bus(
        cooperativa_id=coop2.id,
        bus_number=1,
        plate="GBA-9999",
        bus_type=BusType.ESTANDAR.value,
        seat_count=40,
        status=BusStatus.EN_SERVICIO.value,
    )
    repo.add_all([b1, b2, b3, other])
    db_session.commit()

    # Isolation by cooperativa
    items, total = repo.list_by_cooperativa(coop1.id)
    assert total == 3
    assert [b.bus_number for b in items] == [1, 12, 25]

    # Search by plate fragment (case-insensitive)
    items_plate, total_plate = repo.list_by_cooperativa(coop1.id, search="pba")
    assert total_plate == 1
    assert items_plate[0].plate == "PBA-3003"

    # Search by bus_number
    items_num, total_num = repo.list_by_cooperativa(coop1.id, search="12")
    assert total_num == 1
    assert items_num[0].bus_number == 12

    # Filter by status and type
    items_filtered, total_filtered = repo.list_by_cooperativa(
        coop1.id,
        status=BusStatus.EN_REPOSO.value,
        bus_type=BusType.DOBLE_PISO.value,
    )
    assert total_filtered == 1
    assert items_filtered[0].id == b2.id

    # Pagination
    paged, paged_total = repo.list_by_cooperativa(coop1.id, offset=1, limit=1)
    assert paged_total == 3
    assert len(paged) == 1
    assert paged[0].bus_number == 12

    # Bulk existence lookups
    assert repo.find_existing_bus_numbers(coop1.id, [1, 25, 99]) == {1, 25}
    assert repo.find_existing_plates(["laa-1001", "gba-9999", "xxx-0000"]) == {
        "LAA-1001",
        "GBA-9999",
    }
    assert repo.exists_bus_number_in_cooperativa(coop1.id, 25) is True
    assert repo.exists_bus_number_in_cooperativa(coop1.id, 25, exclude_id=b3.id) is False
    assert repo.exists_plate("gba-9999") is True
    assert repo.exists_plate("gba-9999", exclude_id=other.id) is False


def test_bus_seat_repository_crud_and_for_update(db_session):
    coop1, _ = _seed_cooperativas(db_session)
    bus_repo = BusRepository(db_session)
    seat_repo = BusSeatRepository(db_session)

    bus = bus_repo.add(
        Bus(
            cooperativa_id=coop1.id,
            bus_number=5,
            plate="LAA-5555",
            bus_type=BusType.ESTANDAR.value,
            seat_count=40,
        )
    )
    seats = [
        BusSeat(bus_id=bus.id, seat_number=i, floor=1, is_active=True)
        for i in range(1, 41)
    ]
    seat_repo.add_all(seats)
    db_session.commit()

    loaded = seat_repo.list_by_bus(bus.id)
    assert len(loaded) == 40
    assert loaded[0].seat_number == 1
    assert loaded[-1].seat_number == 40

    seat_10 = seat_repo.get_by_bus_and_number_for_update(bus.id, 10)
    assert seat_10 is not None
    seat_10.is_active = False
    db_session.commit()

    seat_repo.delete_seats(loaded[35:])
    db_session.commit()
    assert len(seat_repo.list_by_bus(bus.id)) == 35
