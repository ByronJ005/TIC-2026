from datetime import datetime, timedelta
from decimal import Decimal
from typing import Dict, List, Optional, Tuple

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from src.core.datetime_utils import as_utc, ecuador_local_date, utc_now
from src.core.pricing import CENT_QUANT, compute_effective_trip_price
from src.core.reservations import (
    ERROR_DOCUMENTATION_NOTICE,
    ERROR_FARE_INVALID,
    ERROR_RESERVATION_NOT_FOUND,
    ERROR_SEATS_CONFLICT,
    ERROR_TERMINAL_FEE_NOTICE,
    ERROR_TRIP_NOT_AVAILABLE_FOR_RESERVATION,
    ERROR_TRIP_WITHOUT_PRICE,
    FareSource,
    REGULAR_FARE_NAME,
    ReservationStatus,
    calculate_ticket_price,
    generate_reservation_code,
)
from src.core.seat_events import SeatEventBroker, seat_event_broker
from src.core.trips import (
    CIERRE_PAGO_MINUTOS,
    TripSeatStatus,
    TripStatus,
    compute_effective_status,
    compute_sales_windows,
)
from src.models.notification import Notification
from src.models.reservation import Reservation, ReservationPassenger
from src.models.trip import Trip
from src.models.user import User
from src.repositories.notification_repository import NotificationRepository
from src.repositories.reservation_repository import ReservationRepository
from src.schemas.reservation_schemas import (
    PublicTripFaresResponse,
    ReservationCreate,
    ReservationListResponse,
    ReservationPassengerCreate,
    ReservationPassengerResponse,
    ReservationResponse,
    TripFareOptionResponse,
)
from src.services.public_catalog_service import _is_route_usable_by_cooperative


class ReservationService:
    def __init__(
        self,
        db: Session,
        broker: Optional[SeatEventBroker] = None,
    ):
        self.db = db
        self.repo = ReservationRepository(db)
        self.notification_repo = NotificationRepository(db)
        self.broker = broker or seat_event_broker

    def _is_trip_reservable(self, trip: Trip, ref_now: datetime) -> bool:
        if trip.bus_id is None or trip.bus is None:
            return False
        if trip.cooperativa is None or not trip.cooperativa.is_active:
            return False
        if not _is_route_usable_by_cooperative(trip.route, trip.cooperativa_id, ref_now):
            return False

        eff_status = compute_effective_status(trip, ref_now)
        if eff_status != TripStatus.PROGRAMADO.value:
            return False

        seats = list(trip.seats or [])
        available_seats = sum(
            1 for s in seats if s.status == TripSeatStatus.DISPONIBLE.value
        )
        windows = compute_sales_windows(
            effective_status=eff_status,
            has_bus=True,
            departure_at=trip.departure_at,
            available_seats=available_seats,
            now=ref_now,
        )
        return windows.can_sell_online

    def _compute_trip_effective_price(self, trip: Trip) -> Optional[Decimal]:
        base_price = trip.route.current_price if trip.route else None
        surcharge_pct = trip.surcharge_fare.percentage if trip.surcharge_fare else None
        return compute_effective_trip_price(base_price, surcharge_pct)

    def _generate_unique_code(self) -> str:
        for _ in range(20):
            candidate = generate_reservation_code()
            if not self.repo.code_exists(candidate):
                return candidate
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="No se pudo generar un código único de reserva",
        )

    def _resolve_passenger_fare(
        self,
        trip: Trip,
        effective_price: Decimal,
        passenger: ReservationPassengerCreate,
    ) -> Tuple[str, Optional[int], Optional[int], str, Decimal, bool, Optional[str], Decimal]:
        if passenger.fare_source == FareSource.REGULAR:
            final_price = calculate_ticket_price(effective_price, Decimal("0.00"))
            return (
                FareSource.REGULAR.value,
                None,
                None,
                REGULAR_FARE_NAME,
                Decimal("0.00"),
                False,
                None,
                final_price,
            )

        if passenger.fare_source == FareSource.NATIONAL:
            national_fare = (
                self.repo.get_national_fare_by_id(passenger.fare_id)
                if passenger.fare_id is not None
                else None
            )
            if national_fare is None:
                raise HTTPException(
                    status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                    detail=ERROR_FARE_INVALID,
                )
            discount = Decimal(str(national_fare.discount_percentage))
            final_price = calculate_ticket_price(effective_price, discount)
            return (
                FareSource.NATIONAL.value,
                national_fare.id,
                None,
                national_fare.name,
                discount.quantize(CENT_QUANT),
                True,
                national_fare.legal_basis[:200] if national_fare.legal_basis else None,
                final_price,
            )

        coop_fare = (
            self.repo.get_active_discount_fare(trip.cooperativa_id, passenger.fare_id)
            if passenger.fare_id is not None
            else None
        )
        if coop_fare is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=ERROR_FARE_INVALID,
            )
        discount = Decimal(str(coop_fare.percentage))
        final_price = calculate_ticket_price(effective_price, discount)
        return (
            FareSource.COOPERATIVA.value,
            None,
            coop_fare.id,
            coop_fare.name,
            discount.quantize(CENT_QUANT),
            bool(coop_fare.requires_verification),
            coop_fare.conditions,
            final_price,
        )

    def _to_response(self, reservation: Reservation) -> ReservationResponse:
        trip = reservation.trip
        route = trip.route if trip else None
        bus = trip.bus if trip else None
        coop = reservation.cooperativa

        ordered_passengers = sorted(
            reservation.passengers or [],
            key=lambda p: (not p.is_holder, p.seat_number),
        )
        passenger_items = [
            ReservationPassengerResponse(
                id=p.id,
                seat_number=p.seat_number,
                is_holder=p.is_holder,
                first_name=p.first_name,
                last_name=p.last_name,
                document_type=(
                    p.document_type.value
                    if hasattr(p.document_type, "value")
                    else str(p.document_type)
                ),
                document_number=p.document_number,
                fare_source=p.fare_source,
                fare_name=p.fare_name,
                discount_percentage=Decimal(str(p.discount_percentage)).quantize(CENT_QUANT),
                requires_verification=bool(p.requires_verification),
                fare_conditions=p.fare_conditions,
                base_price=Decimal(str(p.base_price)).quantize(CENT_QUANT),
                final_price=Decimal(str(p.final_price)).quantize(CENT_QUANT),
            )
            for p in ordered_passengers
        ]
        requires_doc = any(p.requires_verification for p in passenger_items)

        return ReservationResponse(
            id=reservation.id,
            code=reservation.code,
            trip_id=reservation.trip_id,
            cooperativa_id=reservation.cooperativa_id,
            cooperativa_name=coop.name if coop else "",
            route_name=route.name if route else "",
            origin_name=route.origin.name if route and route.origin else "",
            destination_name=route.destination.name if route and route.destination else "",
            departure_at=as_utc(trip.departure_at),  # type: ignore[arg-type]
            estimated_arrival_at=as_utc(trip.estimated_arrival_at),  # type: ignore[arg-type]
            local_date=ecuador_local_date(trip.departure_at),
            bus_number=bus.bus_number if bus else 0,
            bus_type=bus.bus_type if bus else "",
            service_category=trip.service_category if trip else "",
            status=reservation.status,
            holder_email=reservation.holder_email,
            holder_phone=reservation.holder_phone,
            seat_count=reservation.seat_count,
            total_amount=Decimal(str(reservation.total_amount)).quantize(CENT_QUANT),
            payment_closes_at=as_utc(reservation.payment_closes_at),  # type: ignore[arg-type]
            expired_at=as_utc(reservation.expired_at) if reservation.expired_at else None,
            created_at=as_utc(reservation.created_at),  # type: ignore[arg-type]
            requires_documentation_notice=requires_doc,
            terminal_fee_notice=ERROR_TERMINAL_FEE_NOTICE,
            passengers=passenger_items,
        )

    def get_trip_fares(
        self,
        trip_id: int,
        *,
        now: Optional[datetime] = None,
    ) -> PublicTripFaresResponse:
        ref_now = as_utc(now) if now is not None else utc_now()
        assert ref_now is not None

        trip = self.repo.get_trip_for_reservation(trip_id)
        if trip is None or trip.cooperativa is None or not trip.cooperativa.is_active:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Turno no encontrado o no disponible para consulta pública",
            )

        effective_price = self._compute_trip_effective_price(trip)
        options: List[TripFareOptionResponse] = [
            TripFareOptionResponse(
                fare_source=FareSource.REGULAR.value,
                fare_id=None,
                name=REGULAR_FARE_NAME,
                discount_percentage=Decimal("0.00"),
                final_price=(
                    calculate_ticket_price(effective_price, Decimal("0.00"))
                    if effective_price is not None
                    else None
                ),
                requires_verification=False,
                conditions=None,
                legal_basis=None,
            )
        ]

        for national_fare in self.repo.list_national_fares():
            discount = Decimal(str(national_fare.discount_percentage)).quantize(CENT_QUANT)
            options.append(
                TripFareOptionResponse(
                    fare_source=FareSource.NATIONAL.value,
                    fare_id=national_fare.id,
                    name=national_fare.name,
                    discount_percentage=discount,
                    final_price=(
                        calculate_ticket_price(effective_price, discount)
                        if effective_price is not None
                        else None
                    ),
                    requires_verification=True,
                    conditions=None,
                    legal_basis=national_fare.legal_basis,
                )
            )

        for coop_fare in self.repo.list_active_discount_fares_by_cooperativa(
            trip.cooperativa_id
        ):
            discount = Decimal(str(coop_fare.percentage)).quantize(CENT_QUANT)
            options.append(
                TripFareOptionResponse(
                    fare_source=FareSource.COOPERATIVA.value,
                    fare_id=coop_fare.id,
                    name=coop_fare.name,
                    discount_percentage=discount,
                    final_price=(
                        calculate_ticket_price(effective_price, discount)
                        if effective_price is not None
                        else None
                    ),
                    requires_verification=bool(coop_fare.requires_verification),
                    conditions=coop_fare.conditions,
                    legal_basis=None,
                )
            )

        return PublicTripFaresResponse(
            trip_id=trip.id,
            cooperativa_id=trip.cooperativa_id,
            effective_price=effective_price,
            terminal_fee_notice=ERROR_TERMINAL_FEE_NOTICE,
            documentation_notice=ERROR_DOCUMENTATION_NOTICE,
            options=options,
        )

    def create_reservation(
        self,
        current_user: User,
        data: ReservationCreate,
        *,
        now: Optional[datetime] = None,
    ) -> ReservationResponse:
        ref_now = as_utc(now) if now is not None else utc_now()
        assert ref_now is not None

        # On-demand expiration before locking seats so expired seats are immediately freed
        self.expire_overdue_reservations(trip_id=data.trip_id, now=ref_now)

        trip = self.repo.get_trip_for_reservation(data.trip_id)
        if trip is None or not self._is_trip_reservable(trip, ref_now):
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "message": ERROR_TRIP_NOT_AVAILABLE_FOR_RESERVATION,
                    "conflicting_seats": [],
                },
            )

        effective_price = self._compute_trip_effective_price(trip)
        if effective_price is None:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_CONTENT,
                detail=ERROR_TRIP_WITHOUT_PRICE,
            )

        requested_numbers = sorted(p.seat_number for p in data.passengers)
        locked_seats = self.repo.lock_trip_seats_for_update(trip.id, requested_numbers)
        seats_by_number = {seat.seat_number: seat for seat in locked_seats}

        conflicting_seats = [
            seat_num
            for seat_num in requested_numbers
            if seat_num not in seats_by_number
            or seats_by_number[seat_num].status != TripSeatStatus.DISPONIBLE.value
        ]
        if conflicting_seats:
            self.db.rollback()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail={
                    "message": ERROR_SEATS_CONFLICT,
                    "conflicting_seats": conflicting_seats,
                },
            )

        utc_departure = as_utc(trip.departure_at)
        assert utc_departure is not None
        payment_closes_at = utc_departure - timedelta(minutes=CIERRE_PAGO_MINUTOS)

        passenger_models: List[ReservationPassenger] = []
        total_amount = Decimal("0.00")

        for pax in data.passengers:
            (
                fare_source,
                national_fare_id,
                cooperativa_fare_id,
                fare_name,
                discount_pct,
                requires_verification,
                fare_conditions,
                final_price,
            ) = self._resolve_passenger_fare(trip, effective_price, pax)

            seat = seats_by_number[pax.seat_number]
            passenger_models.append(
                ReservationPassenger(
                    trip_seat_id=seat.id,
                    seat_number=seat.seat_number,
                    is_holder=pax.is_holder,
                    first_name=pax.first_name,
                    last_name=pax.last_name,
                    document_type=pax.document_type,
                    document_number=pax.document_number,
                    fare_source=fare_source,
                    national_fare_id=national_fare_id,
                    cooperativa_fare_id=cooperativa_fare_id,
                    fare_name=fare_name,
                    discount_percentage=discount_pct,
                    requires_verification=requires_verification,
                    fare_conditions=fare_conditions,
                    base_price=effective_price.quantize(CENT_QUANT),
                    final_price=final_price,
                )
            )
            total_amount += final_price

        code = self._generate_unique_code()
        reservation = Reservation(
            code=code,
            user_id=current_user.id,
            trip_id=trip.id,
            cooperativa_id=trip.cooperativa_id,
            status=ReservationStatus.RESERVADA.value,
            holder_email=data.holder_email,
            holder_phone=data.holder_phone,
            seat_count=len(passenger_models),
            total_amount=total_amount.quantize(CENT_QUANT),
            payment_closes_at=payment_closes_at,
            passengers=passenger_models,
        )

        self.repo.add_reservation(reservation)

        updated_seats_payload: List[Dict[str, object]] = []
        for seat_num in requested_numbers:
            seat = seats_by_number[seat_num]
            seat.status = TripSeatStatus.RESERVADO.value
            updated_seats_payload.append(
                {"seat_number": seat.seat_number, "status": TripSeatStatus.RESERVADO.value}
            )

        origin_name = trip.route.origin.name if trip.route and trip.route.origin else ""
        dest_name = (
            trip.route.destination.name if trip.route and trip.route.destination else ""
        )
        seats_str = ", ".join(str(n) for n in requested_numbers)
        notification = Notification(
            user_id=current_user.id,
            title=f"Reserva {code} registrada",
            message=(
                f"Tu reserva {code} ({origin_name} → {dest_name}) para el/los asiento(s) "
                f"{seats_str} por ${total_amount:.2f} está en estado RESERVADA. "
                f"Acércate a ventanilla hasta {CIERRE_PAGO_MINUTOS} minutos antes de la salida para confirmar el pago."
            )[:500],
            is_read=False,
        )
        self.notification_repo.create_batch([notification])
        self.db.commit()

        # Broadcast SSE event after transaction commit
        self.broker.publish_seat_update(trip.id, updated_seats_payload)

        hydrated = self.repo.get_by_id_with_details(reservation.id)
        assert hydrated is not None
        return self._to_response(hydrated)

    def list_my_reservations(
        self,
        current_user: User,
        *,
        now: Optional[datetime] = None,
    ) -> ReservationListResponse:
        ref_now = as_utc(now) if now is not None else utc_now()
        assert ref_now is not None

        self.expire_overdue_reservations(user_id=current_user.id, now=ref_now)
        reservations = self.repo.list_by_user(current_user.id)
        items = [self._to_response(r) for r in reservations]
        return ReservationListResponse(items=items, total=len(items))

    def get_my_reservation(
        self,
        current_user: User,
        reservation_id: int,
        *,
        now: Optional[datetime] = None,
    ) -> ReservationResponse:
        ref_now = as_utc(now) if now is not None else utc_now()
        assert ref_now is not None

        self.expire_overdue_reservations(user_id=current_user.id, now=ref_now)
        reservation = self.repo.get_by_id_with_details(reservation_id)
        if reservation is None or reservation.user_id != current_user.id:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=ERROR_RESERVATION_NOT_FOUND,
            )
        return self._to_response(reservation)

    def expire_overdue_reservations(
        self,
        *,
        trip_id: Optional[int] = None,
        user_id: Optional[int] = None,
        now: Optional[datetime] = None,
    ) -> int:
        """
        Idempotently transitions unpaid RESERVADA reservations whose payment_closes_at
        has elapsed to EXPIRADA, releases their RESERVADO seats back to DISPONIBLE,
        creates in-app notifications, and broadcasts SSE seat updates per trip.
        """
        ref_now = as_utc(now) if now is not None else utc_now()
        assert ref_now is not None

        overdue = self.repo.list_overdue_unpaid_reservations(
            ref_now,
            trip_id=trip_id,
            user_id=user_id,
        )
        if not overdue:
            return 0

        released_by_trip: Dict[int, List[Dict[str, object]]] = {}
        notifications: List[Notification] = []

        for reservation in overdue:
            reservation.status = ReservationStatus.EXPIRADA.value
            reservation.expired_at = ref_now

            released_numbers: List[int] = []
            for pax in reservation.passengers or []:
                seat = pax.trip_seat
                if seat is not None and seat.status == TripSeatStatus.RESERVADO.value:
                    seat.status = TripSeatStatus.DISPONIBLE.value
                    released_numbers.append(seat.seat_number)
                    released_by_trip.setdefault(reservation.trip_id, []).append(
                        {
                            "seat_number": seat.seat_number,
                            "status": TripSeatStatus.DISPONIBLE.value,
                        }
                    )

            route = reservation.trip.route if reservation.trip else None
            origin_name = route.origin.name if route and route.origin else ""
            dest_name = route.destination.name if route and route.destination else ""
            route_label = f" ({origin_name} → {dest_name})" if origin_name and dest_name else ""
            notifications.append(
                Notification(
                    user_id=reservation.user_id,
                    title=f"Reserva {reservation.code} expirada",
                    message=(
                        f"Tu reserva {reservation.code}{route_label} expiró por vencimiento "
                        f"del plazo de pago en ventanilla y sus asientos fueron liberados."
                    )[:500],
                    is_read=False,
                )
            )

        if notifications:
            self.notification_repo.create_batch(notifications)

        self.db.commit()

        for affected_trip_id, seat_updates in released_by_trip.items():
            if seat_updates:
                self.broker.publish_seat_update(
                    affected_trip_id,
                    seat_updates,
                    event_type="seats_released",
                )

        return len(overdue)
