from datetime import date, time, timedelta
from decimal import Decimal

import pytest

from src.core.datetime_utils import combine_local, ecuador_today, utc_now
from src.core.security import create_access_token, hash_password
from src.core.trips import (
    FrequencyMode,
    SeatBlockOrigin,
    ServiceCategory,
    TripSeatStatus,
    TripStatus,
    TripType,
    weekdays_to_mask,
)
from src.models.bus import Bus, BusStatus, BusType
from src.models.cooperativa import Cooperativa
from src.models.locality import Locality
from src.models.pricing import CooperativaFare
from src.models.route import Route, RouteStop
from src.models.trip import Frequency, Trip, TripSeat
from src.models.user import DocumentType, User, UserRole, UserRoleAssociation
from src.repositories.public_catalog_repository import PublicCatalogRepository


def _seed_catalog(db):
    loja = Locality(name="Loja", is_active=True)
    cuenca = Locality(name="Cuenca", is_active=True)
    saraguro = Locality(name="Saraguro", is_active=True)
    inactive_loc = Locality(name="Inactiva", is_active=False)
    db.add_all([loja, cuenca, saraguro, inactive_loc])
    db.flush()

    coop_a = Cooperativa(
        name="Cooperativa Alfa",
        ruc="1190000001001",
        address="Av. Principal 100",
        phone="072570001",
        logo_url="/static/logos/alfa.png",
        is_active=True,
    )
    coop_b = Cooperativa(
        name="Cooperativa Beta",
        ruc="1190000002001",
        address="Av. Secundaria 200",
        phone="072570002",
        logo_url=None,
        is_active=True,
    )
    coop_inactive = Cooperativa(
        name="Cooperativa Inactiva",
        ruc="1190000003001",
        address="Av. Cerrada 300",
        phone="072570003",
        is_active=False,
    )
    db.add_all([coop_a, coop_b, coop_inactive])
    db.flush()

    route_a = Route(
        cooperativa_id=coop_a.id,
        origin_id=loja.id,
        destination_id=cuenca.id,
        name="Loja - Cuenca",
        distance_km=Decimal("210.00"),
        estimated_time_minutes=210,
        current_price=Decimal("9.50"),
        is_active=True,
        is_suspended=False,
    )
    route_b_no_price = Route(
        cooperativa_id=coop_b.id,
        origin_id=loja.id,
        destination_id=cuenca.id,
        name="Loja - Cuenca Directo",
        distance_km=Decimal("210.00"),
        estimated_time_minutes=200,
        current_price=None,
        is_active=True,
        is_suspended=False,
    )
    route_suspended = Route(
        cooperativa_id=coop_a.id,
        origin_id=loja.id,
        destination_id=cuenca.id,
        name="Loja - Cuenca Suspendida",
        distance_km=Decimal("215.00"),
        estimated_time_minutes=220,
        current_price=Decimal("9.00"),
        is_active=True,
        is_suspended=True,
        suspended_reason="Derrumbe",
    )
    route_inactive_coop = Route(
        cooperativa_id=coop_inactive.id,
        origin_id=loja.id,
        destination_id=cuenca.id,
        name="Loja - Cuenca Inactiva",
        distance_km=Decimal("210.00"),
        estimated_time_minutes=210,
        current_price=Decimal("9.00"),
        is_active=True,
    )
    db.add_all([route_a, route_b_no_price, route_suspended, route_inactive_coop])
    db.flush()

    db.add(RouteStop(route_id=route_a.id, locality_id=saraguro.id, stop_order=1))
    db.flush()

    fare_vip = CooperativaFare(
        cooperativa_id=coop_a.id,
        name="VIP Nocturno",
        adjustment_type="RECARGO",
        percentage=Decimal("15.00"),
        is_active=True,
    )
    db.add(fare_vip)
    db.flush()

    bus_a = Bus(
        cooperativa_id=coop_a.id,
        bus_number=14,
        plate="LAA-1014",
        bus_type=BusType.ESTANDAR.value,
        seat_count=40,
        brand="Hino",
        status=BusStatus.EN_SERVICIO.value,
    )
    bus_b = Bus(
        cooperativa_id=coop_b.id,
        bus_number=7,
        plate="LBB-2007",
        bus_type=BusType.DOBLE_PISO.value,
        seat_count=50,
        first_floor_seat_count=14,
        brand="Mercedes",
        status=BusStatus.EN_SERVICIO.value,
    )
    bus_inactive = Bus(
        cooperativa_id=coop_inactive.id,
        bus_number=99,
        plate="LCC-3099",
        bus_type=BusType.ESTANDAR.value,
        seat_count=40,
        status=BusStatus.EN_SERVICIO.value,
    )
    db.add_all([bus_a, bus_b, bus_inactive])
    db.flush()

    tomorrow = ecuador_today() + timedelta(days=1)

    freq_active = Frequency(
        cooperativa_id=coop_a.id,
        route_id=route_a.id,
        mode=FrequencyMode.HORA_FIJA.value,
        departure_time=time(7, 0),
        weekdays_mask=weekdays_to_mask([1, 2, 3, 4, 5, 6, 7]),
        valid_from=ecuador_today(),
        service_category=ServiceCategory.NORMAL.value,
        is_active=True,
    )
    freq_inactive = Frequency(
        cooperativa_id=coop_a.id,
        route_id=route_a.id,
        mode=FrequencyMode.HORA_FIJA.value,
        departure_time=time(11, 0),
        weekdays_mask=weekdays_to_mask([1, 2, 3]),
        valid_from=ecuador_today(),
        service_category=ServiceCategory.NORMAL.value,
        is_active=False,
    )
    db.add_all([freq_active, freq_inactive])
    db.flush()

    # Eligible VIP trip at 09:00
    dep_vip = combine_local(tomorrow, time(9, 0))
    trip_vip = Trip(
        cooperativa_id=coop_a.id,
        route_id=route_a.id,
        bus_id=bus_a.id,
        departure_at=dep_vip,
        scheduled_at=dep_vip,
        estimated_arrival_at=dep_vip + timedelta(minutes=210),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PROGRAMADO.value,
        service_category=ServiceCategory.VIP.value,
        surcharge_fare_id=fare_vip.id,
    )
    # Eligible NORMAL trip at 07:00 (earlier -> must appear first), route without price, sold out
    dep_sold_out = combine_local(tomorrow, time(7, 0))
    trip_sold_out = Trip(
        cooperativa_id=coop_b.id,
        route_id=route_b_no_price.id,
        bus_id=bus_b.id,
        departure_at=dep_sold_out,
        scheduled_at=dep_sold_out,
        estimated_arrival_at=dep_sold_out + timedelta(minutes=200),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PROGRAMADO.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    # Excluded: no bus
    dep_no_bus = combine_local(tomorrow, time(10, 0))
    trip_no_bus = Trip(
        cooperativa_id=coop_a.id,
        route_id=route_a.id,
        bus_id=None,
        departure_at=dep_no_bus,
        scheduled_at=dep_no_bus,
        estimated_arrival_at=dep_no_bus + timedelta(minutes=210),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PENDIENTE_BUS.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    # Excluded: cancelled
    dep_cancelled = combine_local(tomorrow, time(12, 0))
    trip_cancelled = Trip(
        cooperativa_id=coop_a.id,
        route_id=route_a.id,
        bus_id=bus_a.id,
        departure_at=dep_cancelled,
        scheduled_at=dep_cancelled,
        estimated_arrival_at=dep_cancelled + timedelta(minutes=210),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.CANCELADO.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    # Excluded: suspended route
    dep_susp = combine_local(tomorrow, time(13, 0))
    trip_susp = Trip(
        cooperativa_id=coop_a.id,
        route_id=route_suspended.id,
        bus_id=bus_a.id,
        departure_at=dep_susp,
        scheduled_at=dep_susp,
        estimated_arrival_at=dep_susp + timedelta(minutes=220),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PROGRAMADO.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    # Excluded: inactive cooperative
    dep_inact_coop = combine_local(tomorrow, time(14, 0))
    trip_inact_coop = Trip(
        cooperativa_id=coop_inactive.id,
        route_id=route_inactive_coop.id,
        bus_id=bus_inactive.id,
        departure_at=dep_inact_coop,
        scheduled_at=dep_inact_coop,
        estimated_arrival_at=dep_inact_coop + timedelta(minutes=210),
        trip_type=TripType.REGULAR.value,
        status=TripStatus.PROGRAMADO.value,
        service_category=ServiceCategory.NORMAL.value,
    )
    # Excluded: within 30 min online sales cutoff (today, 10 min from now)
    dep_too_soon = utc_now() + timedelta(minutes=10)
    trip_too_soon = Trip(
        cooperativa_id=coop_a.id,
        route_id=route_a.id,
        bus_id=bus_a.id,
        departure_at=dep_too_soon,
        scheduled_at=dep_too_soon,
        estimated_arrival_at=dep_too_soon + timedelta(minutes=210),
        trip_type=TripType.EXTRA.value,
        status=TripStatus.PROGRAMADO.value,
        service_category=ServiceCategory.NORMAL.value,
        reason="Refuerzo cercano",
    )

    db.add_all(
        [
            trip_vip,
            trip_sold_out,
            trip_no_bus,
            trip_cancelled,
            trip_susp,
            trip_inact_coop,
            trip_too_soon,
        ]
    )
    db.flush()

    # Seats for trip_vip: 1 DISPONIBLE, 1 RESERVADO, 1 VENDIDO, 1 BLOQUEADO
    db.add_all(
        [
            TripSeat(trip_id=trip_vip.id, seat_number=1, floor=1, status=TripSeatStatus.DISPONIBLE.value),
            TripSeat(trip_id=trip_vip.id, seat_number=2, floor=1, status=TripSeatStatus.RESERVADO.value),
            TripSeat(trip_id=trip_vip.id, seat_number=3, floor=1, status=TripSeatStatus.VENDIDO.value),
            TripSeat(
                trip_id=trip_vip.id,
                seat_number=4,
                floor=1,
                status=TripSeatStatus.BLOQUEADO.value,
                block_reason="Asiento roto",
                block_origin=SeatBlockOrigin.MANUAL.value,
            ),
        ]
    )
    # Seats for trip_sold_out: all VENDIDO (0 available) across 2 floors
    db.add_all(
        [
            TripSeat(trip_id=trip_sold_out.id, seat_number=1, floor=1, status=TripSeatStatus.VENDIDO.value),
            TripSeat(trip_id=trip_sold_out.id, seat_number=15, floor=2, status=TripSeatStatus.RESERVADO.value),
        ]
    )
    db.add(TripSeat(trip_id=trip_too_soon.id, seat_number=1, floor=1, status=TripSeatStatus.DISPONIBLE.value))
    db.commit()

    return {
        "loja": loja,
        "cuenca": cuenca,
        "saraguro": saraguro,
        "coop_a": coop_a,
        "coop_b": coop_b,
        "coop_inactive": coop_inactive,
        "trip_vip": trip_vip,
        "trip_sold_out": trip_sold_out,
        "trip_no_bus": trip_no_bus,
        "trip_cancelled": trip_cancelled,
        "trip_too_soon": trip_too_soon,
        "tomorrow": tomorrow,
    }


def test_repository_queries(db_session):
    data = _seed_catalog(db_session)
    repo = PublicCatalogRepository(db_session)

    coops = repo.list_active_cooperatives()
    assert [c.name for c in coops] == ["Cooperativa Alfa", "Cooperativa Beta"]

    freqs = repo.list_active_frequencies_by_cooperative(data["coop_a"].id)
    assert len(freqs) == 1

    locs = repo.list_active_localities()
    assert [loc.name for loc in locs] == ["Cuenca", "Loja", "Saraguro"]

    candidates = repo.search_candidate_trips(
        origin_id=data["loja"].id,
        destination_id=data["cuenca"].id,
        travel_date=data["tomorrow"],
    )
    assert len(candidates) >= 2


def test_public_cooperatives_and_frequencies_without_token(client, db_session):
    data = _seed_catalog(db_session)

    resp = client.get("/api/v1/catalogo/cooperativas")
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 2
    assert [item["name"] for item in body["items"]] == ["Cooperativa Alfa", "Cooperativa Beta"]
    assert "ruc" not in body["items"][0]
    assert "administradores" not in body["items"][0]

    # Active cooperative with frequencies
    resp_f = client.get(f"/api/v1/catalogo/cooperativas/{data['coop_a'].id}/frecuencias")
    assert resp_f.status_code == 200
    assert resp_f.json()["total"] == 1
    assert resp_f.json()["items"][0]["departure_time"] == "07:00"

    # Active cooperative without frequencies -> empty list
    resp_empty = client.get(f"/api/v1/catalogo/cooperativas/{data['coop_b'].id}/frecuencias")
    assert resp_empty.status_code == 200
    assert resp_empty.json()["items"] == []

    # Inactive or missing cooperative -> 404
    assert client.get(f"/api/v1/catalogo/cooperativas/{data['coop_inactive'].id}/frecuencias").status_code == 404
    assert client.get("/api/v1/catalogo/cooperativas/99999/frecuencias").status_code == 404


def test_combined_role_admin_coop_and_passenger_sees_all_active_cooperatives(client, db_session):
    data = _seed_catalog(db_session)
    user = User(
        document_type=DocumentType.CEDULA,
        first_name="Admin",
        last_name="Combo",
        email="combo@boletoya.ec",
        document_number="1104455667",
        hashed_password=hash_password("Secret123!"),
        cooperativa_id=data["coop_a"].id,
        is_active=True,
    )
    db_session.add(user)
    db_session.flush()
    db_session.add_all(
        [
            UserRoleAssociation(user_id=user.id, role=UserRole.ADMIN_COOPERATIVA),
            UserRoleAssociation(user_id=user.id, role=UserRole.PASAJERO),
        ]
    )
    db_session.commit()

    token = create_access_token({"sub": str(user.id), "email": user.email, "roles": ["ADMIN_COOPERATIVA", "PASAJERO"]})
    resp = client.get("/api/v1/catalogo/cooperativas", headers={"Authorization": f"Bearer {token}"})
    assert resp.status_code == 200
    names = [item["name"] for item in resp.json()["items"]]
    assert names == ["Cooperativa Alfa", "Cooperativa Beta"]


def test_public_localities_catalog(client, db_session):
    _seed_catalog(db_session)
    resp = client.get("/api/v1/catalogo/localidades")
    assert resp.status_code == 200
    assert [loc["name"] for loc in resp.json()["items"]] == ["Cuenca", "Loja", "Saraguro"]


def test_public_trip_search_eligibility_ordering_pricing_and_validations(client, db_session):
    data = _seed_catalog(db_session)

    # Validation: same origin and destination -> 422
    resp_same = client.get(
        "/api/v1/catalogo/turnos",
        params={"origin_id": data["loja"].id, "destination_id": data["loja"].id, "date": data["tomorrow"].isoformat()},
    )
    assert resp_same.status_code == 422

    # Validation: past date -> 422
    yesterday = ecuador_today() - timedelta(days=1)
    resp_past = client.get(
        "/api/v1/catalogo/turnos",
        params={"origin_id": data["loja"].id, "destination_id": data["cuenca"].id, "date": yesterday.isoformat()},
    )
    assert resp_past.status_code == 422

    # Valid search: only 2 eligible trips in chronological order
    resp = client.get(
        "/api/v1/catalogo/turnos",
        params={"origin_id": data["loja"].id, "destination_id": data["cuenca"].id, "date": data["tomorrow"].isoformat()},
    )
    assert resp.status_code == 200
    items = resp.json()["items"]
    assert len(items) == 2

    # First: 07:00 sold-out, route without price
    assert items[0]["id"] == data["trip_sold_out"].id
    assert items[0]["is_sold_out"] is True
    assert items[0]["available_seats"] == 0
    assert items[0]["effective_price"] is None

    # Second: 09:00 VIP, 9.50 * 1.15 = 10.925 -> 10.95
    assert items[1]["id"] == data["trip_vip"].id
    assert items[1]["is_sold_out"] is False
    assert items[1]["service_category"] == "VIP"
    assert Decimal(str(items[1]["base_price"])) == Decimal("9.50")
    assert Decimal(str(items[1]["effective_price"])) == Decimal("10.95")

    # Intermediate stop (Saraguro) does NOT match exact origin->destination search
    resp_stop = client.get(
        "/api/v1/catalogo/turnos",
        params={"origin_id": data["loja"].id, "destination_id": data["saraguro"].id, "date": data["tomorrow"].isoformat()},
    )
    assert resp_stop.status_code == 200
    assert resp_stop.json()["items"] == []

    # Today's trip inside 30-min online cutoff is excluded
    resp_today = client.get(
        "/api/v1/catalogo/turnos",
        params={"origin_id": data["loja"].id, "destination_id": data["cuenca"].id, "date": ecuador_today().isoformat()},
    )
    assert resp_today.status_code == 200
    assert all(t["id"] != data["trip_too_soon"].id for t in resp_today.json()["items"])


def test_public_trip_detail_and_seat_map(client, db_session):
    data = _seed_catalog(db_session)

    # Detail with intermediate stops
    resp_det = client.get(f"/api/v1/catalogo/turnos/{data['trip_vip'].id}")
    assert resp_det.status_code == 200
    assert [s["locality_name"] for s in resp_det.json()["stops"]] == ["Saraguro"]

    # Detail for direct route (no stops)
    resp_direct = client.get(f"/api/v1/catalogo/turnos/{data['trip_sold_out'].id}")
    assert resp_direct.status_code == 200
    assert resp_direct.json()["stops"] == []

    # Ineligible trips -> 404
    assert client.get(f"/api/v1/catalogo/turnos/{data['trip_no_bus'].id}").status_code == 404
    assert client.get(f"/api/v1/catalogo/turnos/{data['trip_cancelled'].id}").status_code == 404
    assert client.get("/api/v1/catalogo/turnos/99999").status_code == 404

    # Seat map omits block_reason and block_origin
    resp_seats = client.get(f"/api/v1/catalogo/turnos/{data['trip_vip'].id}/asientos")
    assert resp_seats.status_code == 200
    smap = resp_seats.json()
    assert smap["available_seats"] == 1
    assert smap["reserved_seats"] == 1
    assert smap["sold_seats"] == 1
    assert smap["unavailable_seats"] == 1
    assert len(smap["seats"]) == 4
    for seat in smap["seats"]:
        assert set(seat.keys()) == {"seat_number", "floor", "status"}

    # Ineligible trip seat map -> 404
    assert client.get(f"/api/v1/catalogo/turnos/{data['trip_no_bus'].id}/asientos").status_code == 404
