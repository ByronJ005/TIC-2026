from datetime import datetime
from typing import List, Optional, Sequence

from sqlalchemy.orm import Session, selectinload

from src.core.reservations import ReservationStatus
from src.models.pricing import CooperativaFare, NationalFare
from src.models.reservation import Reservation, ReservationPassenger
from src.models.route import Route
from src.models.trip import Trip, TripSeat


class ReservationRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_trip_for_reservation(self, trip_id: int) -> Optional[Trip]:
        return (
            self.db.query(Trip)
            .options(
                selectinload(Trip.cooperativa),
                selectinload(Trip.bus),
                selectinload(Trip.surcharge_fare),
                selectinload(Trip.route).selectinload(Route.origin),
                selectinload(Trip.route).selectinload(Route.destination),
                selectinload(Trip.seats),
            )
            .filter(Trip.id == trip_id)
            .first()
        )

    def lock_trip_seats_for_update(
        self,
        trip_id: int,
        seat_numbers: Sequence[int],
    ) -> List[TripSeat]:
        """
        Acquires row-level locks on requested TripSeat rows ordered ascending by
        seat_number to prevent overselling and deadlocks in PostgreSQL.
        """
        ordered_numbers = sorted(set(seat_numbers))
        if not ordered_numbers:
            return []
        return (
            self.db.query(TripSeat)
            .filter(
                TripSeat.trip_id == trip_id,
                TripSeat.seat_number.in_(ordered_numbers),
            )
            .order_by(TripSeat.seat_number.asc())
            .with_for_update()
            .all()
        )

    def list_national_fares(self) -> List[NationalFare]:
        return (
            self.db.query(NationalFare)
            .order_by(NationalFare.display_order.asc(), NationalFare.id.asc())
            .all()
        )

    def get_national_fare_by_id(self, fare_id: int) -> Optional[NationalFare]:
        return self.db.query(NationalFare).filter(NationalFare.id == fare_id).first()

    def list_active_discount_fares_by_cooperativa(
        self,
        cooperativa_id: int,
    ) -> List[CooperativaFare]:
        return (
            self.db.query(CooperativaFare)
            .filter(
                CooperativaFare.cooperativa_id == cooperativa_id,
                CooperativaFare.is_active.is_(True),
                CooperativaFare.adjustment_type == "DESCUENTO",
            )
            .order_by(CooperativaFare.name.asc(), CooperativaFare.id.asc())
            .all()
        )

    def get_active_discount_fare(
        self,
        cooperativa_id: int,
        fare_id: int,
    ) -> Optional[CooperativaFare]:
        return (
            self.db.query(CooperativaFare)
            .filter(
                CooperativaFare.id == fare_id,
                CooperativaFare.cooperativa_id == cooperativa_id,
                CooperativaFare.is_active.is_(True),
                CooperativaFare.adjustment_type == "DESCUENTO",
            )
            .first()
        )

    def code_exists(self, code: str) -> bool:
        return (
            self.db.query(Reservation.id)
            .filter(Reservation.code == code)
            .first()
            is not None
        )

    def add_reservation(self, reservation: Reservation) -> Reservation:
        self.db.add(reservation)
        self.db.flush()
        return reservation

    def get_by_id_with_details(self, reservation_id: int) -> Optional[Reservation]:
        return (
            self.db.query(Reservation)
            .options(
                selectinload(Reservation.cooperativa),
                selectinload(Reservation.passengers),
                selectinload(Reservation.trip).selectinload(Trip.bus),
                selectinload(Reservation.trip)
                .selectinload(Trip.route)
                .selectinload(Route.origin),
                selectinload(Reservation.trip)
                .selectinload(Trip.route)
                .selectinload(Route.destination),
            )
            .filter(Reservation.id == reservation_id)
            .first()
        )

    def list_by_user(self, user_id: int) -> List[Reservation]:
        return (
            self.db.query(Reservation)
            .options(
                selectinload(Reservation.cooperativa),
                selectinload(Reservation.passengers),
                selectinload(Reservation.trip).selectinload(Trip.bus),
                selectinload(Reservation.trip)
                .selectinload(Trip.route)
                .selectinload(Route.origin),
                selectinload(Reservation.trip)
                .selectinload(Trip.route)
                .selectinload(Route.destination),
            )
            .filter(Reservation.user_id == user_id)
            .order_by(Reservation.created_at.desc(), Reservation.id.desc())
            .all()
        )

    def list_overdue_unpaid_reservations(
        self,
        now: datetime,
        *,
        trip_id: Optional[int] = None,
        user_id: Optional[int] = None,
    ) -> List[Reservation]:
        query = (
            self.db.query(Reservation)
            .options(
                selectinload(Reservation.passengers).selectinload(
                    ReservationPassenger.trip_seat
                ),
                selectinload(Reservation.trip)
                .selectinload(Trip.route)
                .selectinload(Route.origin),
                selectinload(Reservation.trip)
                .selectinload(Trip.route)
                .selectinload(Route.destination),
            )
            .filter(
                Reservation.status == ReservationStatus.RESERVADA.value,
                Reservation.payment_closes_at <= now,
            )
        )
        if trip_id is not None:
            query = query.filter(Reservation.trip_id == trip_id)
        if user_id is not None:
            query = query.filter(Reservation.user_id == user_id)
        return query.order_by(Reservation.id.asc()).with_for_update().all()
