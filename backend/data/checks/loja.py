"""Verifica la oferta existente de Loja sin ejecutar el seed."""
import argparse
from datetime import date, timedelta

from sqlalchemy.orm import Session

from src.core.datetime_utils import ecuador_today
from src.repositories.locality_repository import LocalityRepository
from src.services.public_trip_search_service import PublicTripSearchService
from ..catalogs.loja_catalog import CORRIDORS
from ..support.loja_repository import FleetRepository
from ..support.read_only import read_only_session
from ..support.trip_checks import verify_search


def verify_loja(db: Session, sample: date) -> None:
    places = LocalityRepository(db)
    expected = {}
    loja = places.get_by_lower_name("Loja")
    if not loja:
        raise ValueError("Falta la localidad Loja")
    for corridor in CORRIDORS:
        city = places.get_by_lower_name(corridor.city)
        if not city:
            raise ValueError(f"Falta la localidad {corridor.city}")
        expected[loja.id, city.id] = expected[city.id, loja.id] = set(corridor.departures)
    fleet = FleetRepository(db)
    ids = fleet.demo_bus_ids()
    if not ids:
        raise ValueError("No se encontró la flota de prueba")
    print("Buses", len(ids), "turnos y asientos", fleet.verify_fleet(ids))
    verify_search(PublicTripSearchService(db), expected, sample)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--date", type=date.fromisoformat, default=ecuador_today() + timedelta(days=1))
    with read_only_session() as session:
        verify_loja(session, parser.parse_args().date)
