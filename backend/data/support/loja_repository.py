"""Acceso transaccional para la carga local de pruebas."""
from datetime import datetime
from typing import TypeVar

from sqlalchemy import insert, literal, select, text
from sqlalchemy.orm import Session

from src.models import Bus, BusSeat, Trip, TripSeat

from ..catalogs.loja_catalog import OPERATORS
from .fleet import fleet_plate

T = TypeVar("T")


class FleetRepository:
    def __init__(self, db: Session):
        self.db = db

    def demo_bus_ids(self) -> list[int]:
        query = select(Bus.id, Bus.plate, Bus.cooperativa_id, Bus.bus_number).where(
            Bus.bus_number > 100, Bus.cooperativa_id.in_(OPERATORS))
        return [bus.id for bus in self.db.execute(query)
                if bus.plate == fleet_plate(bus.cooperativa_id, bus.bus_number)]

    def verify_fleet(self, bus_ids: list[int]) -> tuple[int, int]:
        self.db.flush()
        result = self.db.execute(text("""
            WITH chain AS (
                SELECT t.id, t.cooperativa_id, t.departure_at, t.bus_id, r.origin_id,
                       lag(t.estimated_arrival_at) OVER w AS previous_arrival,
                       lag(r.destination_id) OVER w AS previous_stop
                FROM trips t JOIN routes r ON r.id=t.route_id
                WHERE t.bus_id = ANY(:fleet) AND t.status <> 'CANCELADO'
                WINDOW w AS (PARTITION BY t.bus_id ORDER BY t.departure_at,t.id)
            ), inventory AS (
                SELECT s.trip_id, count(*) AS n,
                       count(*) FILTER (WHERE bs.floor IS DISTINCT FROM s.floor) AS errors
                FROM chain c JOIN trip_seats s ON s.trip_id=c.id
                LEFT JOIN bus_seats bs ON bs.bus_id=c.bus_id AND bs.seat_number=s.seat_number
                GROUP BY s.trip_id
            )
            SELECT count(*), sum(i.n), count(*) FILTER (
                WHERE c.previous_arrival > c.departure_at OR c.previous_stop <> c.origin_id
                OR b.cooperativa_id <> c.cooperativa_id OR b.status <> 'EN_SERVICIO'
                OR i.n IS DISTINCT FROM b.seat_count OR i.errors > 0)
            FROM chain c JOIN buses b ON b.id=c.bus_id LEFT JOIN inventory i ON i.trip_id=c.id
        """), {"fleet": bus_ids}).one()
        if result[2]:
            raise ValueError(f"Conflictos de flota o asientos: {result[2]}")
        self.db.expire_all()
        return result[0], result[1]


class LojaRepository(FleetRepository):
    def __init__(self, db: Session):
        super().__init__(db)
        db.execute(text("SET LOCAL lock_timeout = '5s'"))
        db.execute(text("SELECT pg_advisory_xact_lock(hashtext('boletoya.loja.demo'))"))

    def rows(self, model: type[T]) -> list[T]:
        return list(self.db.scalars(select(model).with_for_update()))

    def save(self, entity: T) -> T:
        self.db.add(entity)
        self.db.flush()
        return entity

    def existing(self, start: datetime, end: datetime) -> dict:
        query = select(Trip.id, Trip.cooperativa_id, Trip.route_id, Trip.scheduled_at,
                       Trip.departure_at, Trip.service_category, Trip.status,
                       Trip.bus_id, Trip.frequency_id).where(
            Trip.scheduled_at >= start, Trip.scheduled_at < end,
            Trip.trip_type == "REGULAR").with_for_update()
        return {(t.cooperativa_id, t.route_id, t.scheduled_at, t.service_category): t
                for t in self.db.execute(query)}

    def schedule(self, trips: list[dict], assignments: list[dict]) -> int:
        ids = [row["id"] for row in assignments]
        if assignments:
            self.db.bulk_update_mappings(Trip, assignments)
        for offset in range(0, len(trips), 2000):
            ids.extend(self.db.scalars(insert(Trip).returning(Trip.id), trips[offset:offset+2000]))
        if not ids:
            return 0
        inventory = select(Trip.id, BusSeat.seat_number, BusSeat.floor, literal("DISPONIBLE")).join(
            BusSeat, Trip.bus_id == BusSeat.bus_id).where(Trip.id.in_(ids), BusSeat.is_active)
        self.db.execute(insert(TripSeat).from_select(
            ["trip_id", "seat_number", "floor", "status"], inventory))
        return len(ids)

