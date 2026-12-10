from datetime import datetime
import json
from typing import Callable, List, Optional

from fastapi import HTTPException, status
from sqlalchemy.orm import Session

from src.core.datetime_utils import as_utc, utc_now
from src.core.http_status import VALIDATION_ERROR_STATUS
from src.core.trips import (
    AUDIT_MODULE_TURNOS,
    ENTITY_TRIP_SEAT,
    MINIMO_ASIENTOS_OPERATIVOS,
    SeatBlockOrigin,
    TripSeatStatus,
    TripStatus,
    compute_effective_status,
)
from src.models.bus import Bus, BusSeat
from src.models.trip import Trip, TripSeat
from src.models.user import User, UserRole
from src.repositories.bus_repository import BusSeatRepository
from src.repositories.trip_repository import TripRepository
from src.repositories.trip_seat_repository import TripSeatRepository
from src.schemas.trip_schemas import (
    TripSeatBlockRequest,
    TripSeatMapResponse,
    TripSeatResponse,
)
from src.services.audit_service import AuditContext, AuditService
from src.services.trip_eligibility import ERROR_OTHER_COOPERATIVA

ERROR_TRIP_HAS_NO_INVENTORY = "El turno aún no tiene bus asignado ni inventario de asientos"
ERROR_TRIP_SEAT_NOT_FOUND = "El asiento especificado no existe en este turno"
ERROR_SEAT_BLOCK_ONLY_PROGRAMADO = (
    "Solo se pueden bloquear o desbloquear asientos en turnos con estado efectivo PROGRAMADO"
)
ERROR_SEAT_NOT_BLOCKABLE = (
    "Solo se pueden bloquear manualmente asientos que estén en estado DISPONIBLE"
)
ERROR_SEAT_NOT_UNBLOCKABLE = (
    "Solo se pueden desbloquear manualmente asientos bloqueados con origen MANUAL"
)
ERROR_MIN_OPERATIONAL_TRIP_SEATS = (
    f"El turno debe conservar al menos {MINIMO_ASIENTOS_OPERATIVOS} asientos no bloqueados"
)


class TripSeatService:
    def __init__(
        self,
        db: Session,
        now_provider: Optional[Callable[[], datetime]] = None,
    ):
        self.db = db
        self.trip_repo = TripRepository(db)
        self.seat_repo = TripSeatRepository(db)
        self.bus_seat_repo = BusSeatRepository(db)
        self.audit_service = AuditService(db)
        self._now_provider = now_provider or utc_now

    def _now(self) -> datetime:
        return self._now_provider()

    @staticmethod
    def _resolve_role(user: Optional[User]) -> Optional[str]:
        if user is None:
            return "SISTEMA"
        roles = {r.value if hasattr(r, "value") else str(r) for r in (user.roles or [])}
        if UserRole.ADMIN_COOPERATIVA.value in roles:
            return UserRole.ADMIN_COOPERATIVA.value
        return sorted(roles)[0] if roles else "UNKNOWN"

    @staticmethod
    def _serialize_seat(seat: TripSeat) -> str:
        return json.dumps(
            {
                "trip_id": seat.trip_id,
                "seat_number": seat.seat_number,
                "floor": seat.floor,
                "status": seat.status,
                "block_origin": seat.block_origin,
                "block_reason": seat.block_reason,
            },
            ensure_ascii=False,
        )

    @staticmethod
    def _to_seat_response(seat: TripSeat) -> TripSeatResponse:
        return TripSeatResponse(
            id=seat.id,
            trip_id=seat.trip_id,
            seat_number=seat.seat_number,
            floor=seat.floor,
            status=seat.status,
            block_reason=seat.block_reason,
            block_origin=seat.block_origin,
            blocked_by_user_id=seat.blocked_by_user_id,
            blocked_at=as_utc(seat.blocked_at),
        )

    def _reject(
        self,
        user: User,
        action: str,
        reason: str,
        *,
        entity_id: Optional[int] = None,
        status_code: int = VALIDATION_ERROR_STATUS,
    ) -> None:
        self.audit_service.record_after_rollback(
            user_id=user.id,
            action=action,
            module=AUDIT_MODULE_TURNOS,
            entity=ENTITY_TRIP_SEAT,
            entity_id=entity_id,
            result="REJECTED",
            details=reason,
            context=AuditContext(
                user_role=self._resolve_role(user),
                cooperativa_id=user.cooperativa_id,
                reason=reason[:250],
            ),
        )
        raise HTTPException(status_code=status_code, detail=reason)

    def _ensure_own_trip(
        self,
        trip_id: int,
        current_user: User,
        action: str,
    ) -> Trip:
        trip = self.trip_repo.get_by_id(trip_id)
        if trip is None:
            self._reject(
                current_user,
                action,
                "El turno especificado no existe",
                entity_id=trip_id,
                status_code=status.HTTP_404_NOT_FOUND,
            )
        if trip.cooperativa_id != current_user.cooperativa_id:
            self._reject(
                current_user,
                action,
                ERROR_OTHER_COOPERATIVA,
                entity_id=trip_id,
                status_code=status.HTTP_403_FORBIDDEN,
            )
        return trip

    def create_or_regenerate_inventory(
        self,
        trip: Trip,
        bus: Bus,
        *,
        actor_user_id: Optional[int] = None,
    ) -> List[TripSeat]:
        """
        Copies bus seats into trip_seats within the active transaction:
        - Active bus seats -> DISPONIBLE
        - Inactive bus seats -> BLOQUEADO (ASIENTO_INACTIVO_BUS)
        Preserves any existing RESERVADO/VENDIDO seat states by seat_number (for future Reservations integration).
        """
        ref_now = self._now()
        existing = {
            s.seat_number: s
            for s in self.seat_repo.list_by_trip(trip.id)
            if s.status
            in (TripSeatStatus.RESERVADO.value, TripSeatStatus.VENDIDO.value)
        }
        self.seat_repo.delete_all_for_trip(trip.id)

        bus_seats: List[BusSeat] = list(bus.seats or [])
        if not bus_seats:
            bus_seats = self.bus_seat_repo.list_by_bus(bus.id)

        new_seats: List[TripSeat] = []
        for bs in sorted(bus_seats, key=lambda x: x.seat_number):
            preserved = existing.get(bs.seat_number)
            if preserved is not None and bs.is_active:
                new_seats.append(
                    TripSeat(
                        trip_id=trip.id,
                        seat_number=bs.seat_number,
                        floor=bs.floor,
                        status=preserved.status,
                    )
                )
            elif bs.is_active:
                new_seats.append(
                    TripSeat(
                        trip_id=trip.id,
                        seat_number=bs.seat_number,
                        floor=bs.floor,
                        status=TripSeatStatus.DISPONIBLE.value,
                    )
                )
            else:
                new_seats.append(
                    TripSeat(
                        trip_id=trip.id,
                        seat_number=bs.seat_number,
                        floor=bs.floor,
                        status=TripSeatStatus.BLOQUEADO.value,
                        block_origin=SeatBlockOrigin.ASIENTO_INACTIVO_BUS.value,
                        block_reason="Asiento inactivo en el bus",
                        blocked_by_user_id=actor_user_id,
                        blocked_at=ref_now,
                    )
                )

        created = self.seat_repo.bulk_add(new_seats)
        self.db.expire(trip, ["seats"])
        return created

    def clear_inventory(self, trip: Trip) -> None:
        self.seat_repo.delete_all_for_trip(trip.id)
        self.db.expire(trip, ["seats"])

    def get_seat_map(self, trip_id: int, current_user: User) -> TripSeatMapResponse:
        trip = self._ensure_own_trip(trip_id, current_user, "GET_TRIP_SEATS")
        if trip.bus_id is None:
            raise HTTPException(
                status_code=VALIDATION_ERROR_STATUS,
                detail=ERROR_TRIP_HAS_NO_INVENTORY,
            )
        seats = self.seat_repo.list_by_trip(trip.id)
        bus = trip.bus
        return TripSeatMapResponse(
            trip_id=trip.id,
            bus_id=trip.bus_id,
            bus_type=bus.bus_type if bus else None,
            first_floor_seat_count=bus.first_floor_seat_count if bus else None,
            total_seats=len(seats),
            available_seats=sum(
                1 for s in seats if s.status == TripSeatStatus.DISPONIBLE.value
            ),
            blocked_seats=sum(
                1 for s in seats if s.status == TripSeatStatus.BLOQUEADO.value
            ),
            reserved_seats=sum(
                1 for s in seats if s.status == TripSeatStatus.RESERVADO.value
            ),
            sold_seats=sum(
                1 for s in seats if s.status == TripSeatStatus.VENDIDO.value
            ),
            seats=[self._to_seat_response(s) for s in seats],
        )

    def block_seat_manual(
        self,
        trip_id: int,
        seat_number: int,
        data: TripSeatBlockRequest,
        current_user: User,
    ) -> TripSeatResponse:
        ref_now = self._now()
        trip = self._ensure_own_trip(trip_id, current_user, "BLOCK_TRIP_SEAT")
        eff = compute_effective_status(trip, ref_now)
        if eff != TripStatus.PROGRAMADO.value:
            self._reject(
                current_user,
                "BLOCK_TRIP_SEAT",
                ERROR_SEAT_BLOCK_ONLY_PROGRAMADO,
                entity_id=trip.id,
            )

        all_seats = self.seat_repo.list_by_trip(trip.id)
        target = next((s for s in all_seats if s.seat_number == seat_number), None)
        if target is None:
            self._reject(
                current_user,
                "BLOCK_TRIP_SEAT",
                ERROR_TRIP_SEAT_NOT_FOUND,
                entity_id=trip.id,
                status_code=status.HTTP_404_NOT_FOUND,
            )

        if target.status != TripSeatStatus.DISPONIBLE.value:
            self._reject(
                current_user,
                "BLOCK_TRIP_SEAT",
                ERROR_SEAT_NOT_BLOCKABLE,
                entity_id=target.id,
            )

        non_blocked_count = sum(
            1 for s in all_seats if s.status != TripSeatStatus.BLOQUEADO.value
        )
        if non_blocked_count - 1 < MINIMO_ASIENTOS_OPERATIVOS:
            self._reject(
                current_user,
                "BLOCK_TRIP_SEAT",
                ERROR_MIN_OPERATIONAL_TRIP_SEATS,
                entity_id=target.id,
            )

        old_snap = self._serialize_seat(target)
        target.status = TripSeatStatus.BLOQUEADO.value
        target.block_origin = SeatBlockOrigin.MANUAL.value
        target.block_reason = data.reason
        target.blocked_by_user_id = current_user.id
        target.blocked_at = ref_now
        self.db.flush()
        new_snap = self._serialize_seat(target)

        self.audit_service.record(
            user_id=current_user.id,
            action="BLOCK_TRIP_SEAT",
            module=AUDIT_MODULE_TURNOS,
            entity=ENTITY_TRIP_SEAT,
            entity_id=target.id,
            result="SUCCESS",
            details=f"Asiento #{seat_number} del turno #{trip.id} bloqueado manualmente",
            context=AuditContext(
                user_role=self._resolve_role(current_user),
                cooperativa_id=current_user.cooperativa_id,
                reason=data.reason,
                old_value=old_snap,
                new_value=new_snap,
            ),
        )
        self.db.commit()
        self.db.refresh(target)
        return self._to_seat_response(target)

    def unblock_seat_manual(
        self,
        trip_id: int,
        seat_number: int,
        current_user: User,
    ) -> TripSeatResponse:
        ref_now = self._now()
        trip = self._ensure_own_trip(trip_id, current_user, "UNBLOCK_TRIP_SEAT")
        eff = compute_effective_status(trip, ref_now)
        if eff != TripStatus.PROGRAMADO.value:
            self._reject(
                current_user,
                "UNBLOCK_TRIP_SEAT",
                ERROR_SEAT_BLOCK_ONLY_PROGRAMADO,
                entity_id=trip.id,
            )

        target = self.seat_repo.get_by_trip_and_number(trip.id, seat_number)
        if target is None:
            self._reject(
                current_user,
                "UNBLOCK_TRIP_SEAT",
                ERROR_TRIP_SEAT_NOT_FOUND,
                entity_id=trip.id,
                status_code=status.HTTP_404_NOT_FOUND,
            )

        if (
            target.status != TripSeatStatus.BLOQUEADO.value
            or target.block_origin != SeatBlockOrigin.MANUAL.value
        ):
            self._reject(
                current_user,
                "UNBLOCK_TRIP_SEAT",
                ERROR_SEAT_NOT_UNBLOCKABLE,
                entity_id=target.id,
            )

        if trip.bus_id is not None:
            bus_seats = self.bus_seat_repo.list_by_bus(trip.bus_id)
            bus_seat = next(
                (bs for bs in bus_seats if bs.seat_number == seat_number), None
            )
            if bus_seat is not None and not bus_seat.is_active:
                self._reject(
                    current_user,
                    "UNBLOCK_TRIP_SEAT",
                    "El asiento se encuentra inactivo en el bus y no puede desbloquearse desde el turno",
                    entity_id=target.id,
                )

        old_snap = self._serialize_seat(target)
        target.status = TripSeatStatus.DISPONIBLE.value
        target.block_origin = None
        target.block_reason = None
        target.blocked_by_user_id = None
        target.blocked_at = None
        self.db.flush()
        new_snap = self._serialize_seat(target)

        self.audit_service.record(
            user_id=current_user.id,
            action="UNBLOCK_TRIP_SEAT",
            module=AUDIT_MODULE_TURNOS,
            entity=ENTITY_TRIP_SEAT,
            entity_id=target.id,
            result="SUCCESS",
            details=f"Asiento #{seat_number} del turno #{trip.id} desbloqueado manualmente",
            context=AuditContext(
                user_role=self._resolve_role(current_user),
                cooperativa_id=current_user.cooperativa_id,
                old_value=old_snap,
                new_value=new_snap,
            ),
        )
        self.db.commit()
        self.db.refresh(target)
        return self._to_seat_response(target)

    def sync_bus_seat_to_future_trips(
        self,
        *,
        bus_id: int,
        seat_number: int,
        is_active: bool,
        actor_user: Optional[User] = None,
    ) -> int:
        """
        Synchronizes a bus seat toggle (RF-18) onto future trips of that bus (RN-20.6):
        - Deactivating bus seat: DISPONIBLE -> BLOQUEADO (ASIENTO_INACTIVO_BUS).
        - Reactivating bus seat: BLOQUEADO (ASIENTO_INACTIVO_BUS) -> DISPONIBLE, leaving MANUAL blocks intact!
        Runs inside the caller's transaction (does NOT commit).
        """
        ref_now = self._now()
        candidate_trips = (
            self.db.query(Trip)
            .filter(
                Trip.bus_id == bus_id,
                Trip.departure_at > as_utc(ref_now),
                Trip.status.in_(
                    [
                        TripStatus.PROGRAMADO.value,
                        TripStatus.PENDIENTE_REPROGRAMACION.value,
                    ]
                ),
            )
            .all()
        )

        updated_count = 0
        for trip in candidate_trips:
            eff = compute_effective_status(trip, ref_now)
            if eff not in (
                TripStatus.PROGRAMADO.value,
                TripStatus.PENDIENTE_REPROGRAMACION.value,
            ):
                continue

            all_seats = self.seat_repo.list_by_trip(trip.id)
            target = next((s for s in all_seats if s.seat_number == seat_number), None)
            if target is None:
                continue

            if not is_active:
                is_disponible = target.status == TripSeatStatus.DISPONIBLE.value
                is_manual_block = (
                    target.status == TripSeatStatus.BLOQUEADO.value
                    and target.block_origin == SeatBlockOrigin.MANUAL.value
                )
                if not is_disponible and not is_manual_block:
                    continue
                if is_disponible:
                    non_blocked = sum(
                        1 for s in all_seats if s.status != TripSeatStatus.BLOQUEADO.value
                    )
                    if non_blocked - 1 < MINIMO_ASIENTOS_OPERATIVOS:
                        raise HTTPException(
                            status_code=VALIDATION_ERROR_STATUS,
                            detail=ERROR_MIN_OPERATIONAL_TRIP_SEATS,
                        )
                old_snap = self._serialize_seat(target)
                target.status = TripSeatStatus.BLOQUEADO.value
                target.block_origin = SeatBlockOrigin.ASIENTO_INACTIVO_BUS.value
                target.block_reason = "Sincronizado por desactivación de asiento en el bus"
                target.blocked_by_user_id = actor_user.id if actor_user else None
                target.blocked_at = ref_now
                self.db.flush()
                new_snap = self._serialize_seat(target)
                self.audit_service.record(
                    user_id=actor_user.id if actor_user else None,
                    action="SYNC_TRIP_SEAT_FROM_BUS",
                    module=AUDIT_MODULE_TURNOS,
                    entity=ENTITY_TRIP_SEAT,
                    entity_id=target.id,
                    result="SUCCESS",
                    details=f"Asiento #{seat_number} bloqueado en turno #{trip.id} por inactivación en bus",
                    context=AuditContext(
                        user_role=self._resolve_role(actor_user),
                        cooperativa_id=trip.cooperativa_id,
                        old_value=old_snap,
                        new_value=new_snap,
                    ),
                )
                updated_count += 1
            else:
                if (
                    target.status != TripSeatStatus.BLOQUEADO.value
                    or target.block_origin != SeatBlockOrigin.ASIENTO_INACTIVO_BUS.value
                ):
                    continue
                old_snap = self._serialize_seat(target)
                target.status = TripSeatStatus.DISPONIBLE.value
                target.block_origin = None
                target.block_reason = None
                target.blocked_by_user_id = None
                target.blocked_at = None
                self.db.flush()
                new_snap = self._serialize_seat(target)
                self.audit_service.record(
                    user_id=actor_user.id if actor_user else None,
                    action="SYNC_TRIP_SEAT_FROM_BUS",
                    module=AUDIT_MODULE_TURNOS,
                    entity=ENTITY_TRIP_SEAT,
                    entity_id=target.id,
                    result="SUCCESS",
                    details=f"Asiento #{seat_number} rehabilitado en turno #{trip.id} por reactivación en bus",
                    context=AuditContext(
                        user_role=self._resolve_role(actor_user),
                        cooperativa_id=trip.cooperativa_id,
                        old_value=old_snap,
                        new_value=new_snap,
                    ),
                )
                updated_count += 1

        return updated_count
