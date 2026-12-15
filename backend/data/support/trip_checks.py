from datetime import date
from src.services.public_trip_search_service import PublicTripSearchService


def verify_search(search: PublicTripSearchService, expected: dict[tuple[int, int], set[int]],
                  sample: date) -> None:
    count = 0
    for (origin, destination), companies in expected.items():
        items = search.search_trips(origin_id=origin, destination_id=destination,
                                    travel_date=sample).items
        if not companies.issubset({i.cooperativa_id for i in items if i.effective_price
                                   and i.total_seats > 0}):
            raise ValueError(f"Falta oferta para {origin} - {destination}")
        seat_map = search.get_trip_seat_map(items[0].id)
        if seat_map.total_seats != items[0].total_seats:
            raise ValueError("Inventario inconsistente")
        count += len(items)
    print(sample, "trayectos y mapas", len(expected), "salidas públicas", count)
