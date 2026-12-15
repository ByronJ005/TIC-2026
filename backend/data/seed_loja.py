"""Desde backend: python -m data.seed_loja [--apply] [--start AAAA-MM-DD]."""
import argparse
from collections import Counter
from datetime import date, time, timedelta
from decimal import Decimal
from uuid import uuid4

from src.core.database import SessionLocal, engine
from src.core.datetime_utils import combine_local, ecuador_today, to_ecuador, utc_now
from src.core.pricing import round_up_to_step, validate_price
from src.models import (AuditLog, Bus, BusSeat, Cooperativa, CooperativaFare,
                        CooperativaGeneralRoute, Frequency, Locality, Route,
                        RoutePriceHistory, RouteStop)
from src.services.bus_seat_synchronizer import plan_seat_sync
from src.services.frequency_expander import expand_frequency_slots
from src.services.public_trip_search_service import PublicTripSearchService

from .catalogs.loja_catalog import CORRIDORS, OPERATORS, CATAMAYO, LOJA, Corridor
from .support.fleet import fleet_brand, fleet_plate
from .support.loja_repository import LojaRepository
from .support.trip_checks import verify_search
from .support.loja_schedule import Schedule, parse_schedule, rotations

DAYS = 30
VIP_NAME = "Ejecutivo de prueba"


class SeedService:
    def __init__(self, repo: LojaRepository, start: date):
        self.repo = repo
        self.start = start
        self.now = utc_now()
        self.operation = str(uuid4())
        self.stats: Counter[str] = Counter()
        self.places = {p.name.casefold(): p for p in repo.rows(Locality)}
        self.routes = repo.rows(Route)
        self.freqs = repo.rows(Frequency)
        self.fares = repo.rows(CooperativaFare)
        self.buses = {b.plate: b for b in repo.rows(Bus)}
        self.used: list[int] = []
        self.serial: Counter[int] = Counter()
        self.expected: dict[tuple[int, int], set[int]] = {}
        self.existing = repo.existing(combine_local(start, time.min),
                                      combine_local(start + timedelta(days=DAYS), time.min))
        self.trips: list[dict] = []
        self.pending: list[dict] = []

    def operators(self) -> None:
        companies = {c.id: c for c in self.repo.rows(Cooperativa)}
        for key, name in OPERATORS.items():
            company = companies[key]
            if company.name != name:
                raise ValueError(f"Revisar cooperativa {key}")
            active = key != 2
            if company.is_active == active:
                continue
            if key not in (2, CATAMAYO):
                raise ValueError(f"Cooperativa inactiva: {name}")
            company.is_active = active
            self.repo.save(AuditLog(action="ACTIVATE" if active else "DEACTIVATE",
                module="COOPERATIVAS", entity="COOPERATIVA", entity_id=key, result="SUCCESS",
                operation_id=self.operation, details=f"Carga de pruebas de Loja: {name}"))
            self.stats["estados"] += 1

    def place(self, name: str) -> int:
        key = name.casefold()
        if key not in self.places:
            self.places[key] = self.repo.save(Locality(name=name))
            self.stats["localidades"] += 1
        if not self.places[key].is_active:
            raise ValueError(f"Localidad inactiva: {name}")
        return self.places[key].id

    def route(self, spec: Corridor, outbound: Route | None = None) -> Route:
        a, b = ("Loja", spec.city) if outbound is None else (spec.city, "Loja")
        origin, destination = self.place(a), self.place(b)
        matches = [r for r in self.routes if r.origin_id == origin
                   and r.destination_id == destination and not r.name_suffix]
        if matches:
            route, = matches
            if route.cooperativa_id != spec.owner or not route.is_active or route.is_suspended:
                raise ValueError(f"Revisar ruta {route.name}")
        else:
            stops = ([s.locality_id for s in reversed(outbound.stops)] if outbound else
                     [self.place(n) for n in spec.stops.split("|") if n])
            route = self.repo.save(Route(origin_id=origin, destination_id=destination,
                name=f"{a} - {b}", cooperativa_id=spec.owner,
                distance_km=outbound.distance_km if outbound else spec.km,
                estimated_time_minutes=outbound.estimated_time_minutes if outbound else spec.minutes,
                stops=[RouteStop(locality_id=p, stop_order=i) for i, p in enumerate(stops, 1)]))
            self.routes.append(route)
            self.stats["rutas"] += 1
        if outbound and (route.estimated_time_minutes != outbound.estimated_time_minutes
                         or route.distance_km != outbound.distance_km
                         or [s.locality_id for s in route.stops] !=
                         [s.locality_id for s in reversed(outbound.stops)]):
            raise ValueError(f"Retorno diferente: {route.name}")
        self.price(route, spec)
        self.expected[origin, destination] = set(spec.departures)
        for company in spec.departures:
            if route.cooperativa_id is None:
                self.adopt(route, company)
            elif route.cooperativa_id != company:
                raise ValueError("Ruta de otra cooperativa")
        return route

    def price(self, route: Route, spec: Corridor) -> None:
        price = validate_price(round_up_to_step(Decimal(spec.fare)))
        if route.current_price == price:
            return
        if route.name == "Loja - Quito" and route.current_price is not None:
            raise ValueError("Se conserva el precio existente de Quitumbe")
        self.repo.save(RoutePriceHistory(route_id=route.id, previous_price=route.current_price,
            new_price=price, change_type="FIJO", operation_id=self.operation,
            reason=f"Prueba Loja. {spec.source}. Base {spec.fare} USD. Redondeo superior a 0,05."))
        route.current_price = price
        self.stats["precios"] += 1

    def adopt(self, route: Route, company: int) -> None:
        for adoption in route.adoptions:
            if adoption.cooperativa_id == company:
                if not adoption.is_active:
                    adoption.is_active = True
                    self.stats["readopciones"] += 1
                return
        route.adoptions.append(CooperativaGeneralRoute(cooperativa_id=company))
        self.stats["adopciones"] += 1

    def surcharge(self, company: int) -> int:
        for fare in self.fares:
            if fare.cooperativa_id == company and fare.name == VIP_NAME:
                if not fare.is_active or fare.adjustment_type != "RECARGO":
                    raise ValueError("Revisar tarifa VIP")
                return fare.id
        fare = self.repo.save(CooperativaFare(cooperativa_id=company, name=VIP_NAME,
            adjustment_type="RECARGO", percentage=25 if company == LOJA else 15,
            conditions="Recargo simulado para pruebas de búsqueda"))
        self.fares.append(fare)
        self.stats["recargos"] += 1
        return fare.id

    def frequency(self, company: int, route: Route, plan: Schedule) -> Frequency:
        fields = plan.fields
        for f in self.freqs:
            if (f.cooperativa_id == company and f.route_id == route.id
                    and f.service_category == plan.category and f.is_active
                    and all(getattr(f, k) == v for k, v in fields.items())):
                if f.weekdays_mask != 127 or f.valid_from > self.start or (
                        f.valid_until and f.valid_until < self.start + timedelta(days=DAYS-1)):
                    raise ValueError("Vigencia parcial de frecuencia existente")
                return f
        f = self.repo.save(Frequency(cooperativa_id=company, route_id=route.id,
            service_category=plan.category, weekdays_mask=127, valid_from=self.start,
            surcharge_fare_id=self.surcharge(company) if plan.category == "VIP" else None, **fields))
        self.freqs.append(f)
        self.stats["frecuencias"] += 1
        return f

    def bus(self, company: int, double: bool) -> Bus:
        self.serial[company] += 1
        number = 100 + self.serial[company]
        plate = fleet_plate(company, number)
        bus = self.buses.get(plate)
        if bus:
            if (bus.cooperativa_id != company or bus.bus_number != number
                    or bus.brand != fleet_brand(company, number, bus.bus_type)
                    or bus.status != "EN_SERVICIO" or not all(s.is_active for s in bus.seats)):
                raise ValueError("Unidad de prueba modificada o placa ocupada")
        else:
            kind = "DOBLE_PISO" if double else "ESTANDAR"
            seats = 52 + number % 7 if double else 40 + number % 6
            first = 12 + number % 5 if double else None
            layout = plan_seat_sync([], kind, seats, first)
            bus = self.repo.save(Bus(cooperativa_id=company, bus_number=number,
                plate=plate, bus_type=kind, seat_count=seats, first_floor_seat_count=first,
                brand=fleet_brand(company, number, kind), manufacture_year=2023, has_trip_history=True,
                seats=[BusSeat(seat_number=s.seat_number, floor=s.floor) for s in layout.to_create]))
            self.stats["buses"] += 1
        self.used.append(bus.id)
        return bus

    def departures(self, frequency: Frequency, route: Route, fleet: dict[time, int]) -> None:
        slots = expand_frequency_slots(frequency, self.start, DAYS, self.now)
        for slot in slots.candidate_slots:
            bus_id = fleet[to_ecuador(slot).time()]
            key = (frequency.cooperativa_id, route.id, slot, frequency.service_category)
            old = self.existing.get(key)
            if old:
                if old.status == "PENDIENTE_BUS" and old.bus_id is None and (
                        old.frequency_id == frequency.id and old.departure_at == slot):
                    self.pending.append(dict(id=old.id, bus_id=bus_id, original_bus_id=bus_id,
                                             status="PROGRAMADO"))
                elif old.status != "CANCELADO" and old.bus_id != bus_id:
                    raise ValueError(f"Asignación existente distinta en turno {old.id}")
                continue
            self.trips.append(dict(cooperativa_id=frequency.cooperativa_id, route_id=route.id,
                frequency_id=frequency.id, bus_id=bus_id, original_bus_id=bus_id,
                departure_at=slot, scheduled_at=slot,
                estimated_arrival_at=slot + timedelta(minutes=route.estimated_time_minutes),
                trip_type="REGULAR", status="PROGRAMADO", service_category=frequency.service_category,
                surcharge_fare_id=frequency.surcharge_fare_id,
                generation_batch_id=f"{self.operation}-{len(self.trips) // 2000}"))

    def corridor(self, spec: Corridor) -> None:
        outbound = self.route(spec)
        inbound = self.route(spec, outbound)
        minutes = outbound.estimated_time_minutes
        for company, tokens in spec.departures.items():
            plans = [parse_schedule(t) for t in tokens.split()]
            groups = rotations(plans, minutes)
            vip = {groups[p.start] for p in plans if p.category == "VIP"}
            fleet = {i: self.bus(company, minutes >= 450 or i in vip).id
                     for i in sorted(set(groups.values()))}
            for plan in plans:
                reverse = plan.reverse(minutes)
                buses = [fleet[groups[t]] for t in plan.times()]
                for route, schedule in [(outbound, plan), (inbound, reverse)]:
                    frequency = self.frequency(company, route, schedule)
                    self.departures(frequency, route, dict(zip(schedule.times(), buses, strict=True)))

    def run(self) -> None:
        self.operators()
        for spec in CORRIDORS:
            self.corridor(spec)
        self.repo.schedule(self.trips, self.pending)
        self.stats.update(turnos=len(self.trips), pendientes_asignados=len(self.pending))
        if any(self.stats.values()):
            self.repo.save(AuditLog(action="SEED", module="COOPERATIVAS", entity="TURNOS",
                result="SUCCESS", operation_id=self.operation, details=str(dict(self.stats))))
        print("Cambios", dict(self.stats), flush=True)
        print("Flota verificada (turnos, asientos)", self.repo.verify_fleet(self.used), flush=True)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--apply", action="store_true")
    parser.add_argument("--start", type=date.fromisoformat, default=ecuador_today()+timedelta(days=1))
    args = parser.parse_args()
    if engine.url.host not in {"localhost", "127.0.0.1"} or args.start < ecuador_today():
        parser.error("Usar PostgreSQL local y fecha actual o futura")
    with SessionLocal() as db:
        service = SeedService(LojaRepository(db), args.start)
        service.run()
        sample = max(args.start, ecuador_today() + timedelta(days=1))
        verify_search(PublicTripSearchService(db), service.expected, sample)
        if args.apply:
            db.commit()
            print("Confirmado", service.operation)
        else:
            db.rollback()
            print("Simulación revertida")


if __name__ == "__main__":
    main()
