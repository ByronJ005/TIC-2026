import json
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError, SQLAlchemyError
from sqlalchemy.orm import Session

from src.core.buses import (
    BUS_STATUS_EN_SERVICIO,
    BUS_STATUS_INACTIVO,
    BUS_TYPE_ESTANDAR,
    ERROR_BUS_DEACTIVATION_ACTIVE_TRIP,
    ERROR_BUS_NUMBER_BATCH_DUPLICATED,
    ERROR_BUS_NUMBER_DUPLICATED,
    ERROR_BUS_STATUS_INVALID,
    ERROR_MIN_ACTIVE_SEATS,
    ERROR_PLATE_BATCH_DUPLICATED,
    ERROR_PLATE_DUPLICATED,
    ERROR_REACTIVATE_REQUIRES_OPERATIONAL_STATUS,
    ERROR_SEAT_HAS_ACTIVE_RESERVATIONS,
    ERROR_STRUCTURE_LOCKED,
    MIN_ACTIVE_SEATS,
    OPERATIONAL_BUS_STATUSES,
    VALID_BUS_STATUSES,
    validate_batch_limits,
    validate_bus_number,
    validate_bus_type,
    validate_optional_brand,
    validate_optional_manufacture_year,
    validate_plate,
    validate_seat_structure,
)
from src.core.http_status import VALIDATION_ERROR_STATUS
from src.models.audit_log import AuditLog
from src.models.bus import Bus, BusSeat
from src.models.user import User, UserRole
from src.repositories.bus_repository import BusRepository, BusSeatRepository
from src.repositories.cooperativa_repository import CooperativaRepository
from src.schemas.bus_schemas import (
    BusBatchCreate,
    BusBatchCreatedResponse,
    BusBatchRowInput,
    BusCreate,
    BusDeactivationImpactResponse,
    BusListResponse,
    BusResponse,
    BusSeatMapResponse,
    BusSeatResponse,
    BusSeatStatusUpdate,
    BusStatusUpdate,
    BusUpdate,
)
from src.services.audit_service import AuditContext, AuditService
from src.services.bus_seat_synchronizer import SeatSyncPlan, plan_seat_sync
from src.services.trip_guard import TripReservationGuard, get_trip_guard

AUDIT_MODULE_BUSES = "BUSES"
ENTITY_BUS = "BUS"
ENTITY_BUS_SEAT = "BUS_SEAT"

ERROR_BUS_NOT_FOUND = "El bus especificado no existe"
ERROR_SEAT_NOT_FOUND = "El asiento especificado no existe en este bus"
ERROR_OTHER_COOPERATIVA = "Recurso de otra cooperativa"
ERROR_INTERNAL_BUS_OPERATION = "No se pudo completar la operación sobre el bus"
ERROR_BATCH_VALIDATION_SUMMARY = "El lote contiene errores de validación"


@dataclass(frozen=True)
class _ValidatedBatchRow:
    row_index: int
    bus_number: int
    plate: str
    bus_type: str
    seat_count: int
    first_floor_seat_count: Optional[int]
    brand: Optional[str]
    manufacture_year: Optional[int]


class BusService:
    def __init__(
        self,
        db: Session,
        trip_guard: Optional[TripReservationGuard] = None,
    ):
        self.db = db
        self.bus_repo = BusRepository(db)
        self.seat_repo = BusSeatRepository(db)
        self.coop_repo = CooperativaRepository(db)
        self.audit_service = AuditService(db)
        self.trip_guard = trip_guard or get_trip_guard(db)

    # ------------------------------------------------------------------
    # Serialization helpers
    # ------------------------------------------------------------------
    @staticmethod
    def _serialize_bus_snapshot(bus: Bus, active_seats_count: Optional[int] = None) -> str:
        payload: Dict[str, object] = {
            "bus_number": bus.bus_number,
            "plate": bus.plate,
            "bus_type": bus.bus_type,
            "seat_count": bus.seat_count,
            "first_floor_seat_count": bus.first_floor_seat_count,
            "brand": bus.brand,
            "manufacture_year": bus.manufacture_year,
            "status": bus.status,
        }
        if active_seats_count is not None:
            payload["active_seats_count"] = active_seats_count
        return json.dumps(payload, ensure_ascii=False)

    @staticmethod
    def _serialize_seat_snapshot(seat: BusSeat) -> str:
        return json.dumps(
            {
                "bus_id": seat.bus_id,
                "seat_number": seat.seat_number,
                "floor": seat.floor,
                "is_active": bool(seat.is_active),
            },
            ensure_ascii=False,
        )

    def _to_bus_response(
        self,
        bus: Bus,
        seats: Optional[Sequence[BusSeat]] = None,
    ) -> BusResponse:
        seat_list = list(seats) if seats is not None else list(bus.seats or [])
        active_seats_count = sum(1 for seat in seat_list if seat.is_active)
        structure_locked = self.trip_guard.bus_has_trip_history(bus.id)
        return BusResponse(
            id=bus.id,
            cooperativa_id=bus.cooperativa_id,
            bus_number=bus.bus_number,
            plate=bus.plate,
            bus_type=bus.bus_type,
            seat_count=bus.seat_count,
            first_floor_seat_count=bus.first_floor_seat_count,
            active_seats_count=active_seats_count,
            brand=bus.brand,
            manufacture_year=bus.manufacture_year,
            status=bus.status,
            structure_locked=structure_locked,
            created_at=bus.created_at,
            updated_at=bus.updated_at,
        )

    @staticmethod
    def _to_seat_response(seat: BusSeat) -> BusSeatResponse:
        return BusSeatResponse(
            id=seat.id,
            bus_id=seat.bus_id,
            seat_number=seat.seat_number,
            floor=seat.floor,
            is_active=bool(seat.is_active),
        )

    # ------------------------------------------------------------------
    # Audit & ownership helpers
    # ------------------------------------------------------------------
    def _record_rejected(
        self,
        current_user: User,
        cooperativa_id: int,
        action: str,
        entity: str,
        reason: str,
        entity_id: Optional[int] = None,
        operation_id: Optional[str] = None,
        old_value: Optional[str] = None,
        new_value: Optional[str] = None,
        result: str = "REJECTED",
    ) -> None:
        self.audit_service.record_after_rollback(
            user_id=current_user.id,
            action=action,
            module=AUDIT_MODULE_BUSES,
            entity=entity,
            entity_id=entity_id,
            result=result,
            details=reason[:250],
            context=AuditContext(
                user_role=UserRole.ADMIN_COOPERATIVA.value,
                cooperativa_id=cooperativa_id,
                operation_id=operation_id,
                old_value=old_value,
                new_value=new_value,
                reason=reason[:250],
            ),
        )

    def _load_owned_bus(
        self,
        bus_id: int,
        cooperativa_id: int,
        current_user: User,
        action: str,
        for_update: bool = True,
    ) -> Bus:
        bus = (
            self.bus_repo.get_by_id_for_update(bus_id)
            if for_update
            else self.bus_repo.get_by_id(bus_id)
        )
        if not bus:
            self._record_rejected(
                current_user=current_user,
                cooperativa_id=cooperativa_id,
                action=action,
                entity=ENTITY_BUS,
                entity_id=bus_id,
                reason=ERROR_BUS_NOT_FOUND,
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=ERROR_BUS_NOT_FOUND,
            )

        if bus.cooperativa_id != cooperativa_id:
            self._record_rejected(
                current_user=current_user,
                cooperativa_id=cooperativa_id,
                action=action,
                entity=ENTITY_BUS,
                entity_id=bus_id,
                reason=ERROR_OTHER_COOPERATIVA,
            )
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail=ERROR_OTHER_COOPERATIVA,
            )

        return bus

    # ------------------------------------------------------------------
    # Read queries
    # ------------------------------------------------------------------
    def list_buses(
        self,
        cooperativa_id: int,
        search: Optional[str] = None,
        status_filter: Optional[str] = None,
        bus_type: Optional[str] = None,
        offset: int = 0,
        limit: Optional[int] = None,
    ) -> BusListResponse:
        coop = self.coop_repo.get_by_id(cooperativa_id)
        coop_is_active = bool(coop.is_active) if coop else False
        buses, total = self.bus_repo.list_by_cooperativa(
            cooperativa_id=cooperativa_id,
            search=search,
            status=status_filter,
            bus_type=bus_type,
            offset=offset,
            limit=limit,
        )
        return BusListResponse(
            items=[self._to_bus_response(bus) for bus in buses],
            total=total,
            cooperativa_is_active=coop_is_active,
        )

    def get_bus(
        self,
        cooperativa_id: int,
        bus_id: int,
        current_user: User,
    ) -> BusResponse:
        bus = self._load_owned_bus(
            bus_id=bus_id,
            cooperativa_id=cooperativa_id,
            current_user=current_user,
            action="GET_BUS",
            for_update=False,
        )
        return self._to_bus_response(bus)

    def get_deactivation_impact(
        self,
        cooperativa_id: int,
        bus_id: int,
        current_user: User,
    ) -> BusDeactivationImpactResponse:
        bus = self._load_owned_bus(
            bus_id=bus_id,
            cooperativa_id=cooperativa_id,
            current_user=current_user,
            action="GET_BUS_DEACTIVATION_IMPACT",
            for_update=False,
        )
        impact = self.trip_guard.get_bus_deactivation_impact(bus.id)
        return BusDeactivationImpactResponse(
            bus_id=bus.id,
            can_deactivate=not impact.has_in_progress_trip,
            has_in_progress_trip=impact.has_in_progress_trip,
            future_trips_count=impact.future_trips_count,
            affected_reservations_count=impact.affected_reservations_count,
        )

    # ------------------------------------------------------------------
    # Individual create
    # ------------------------------------------------------------------
    def _check_unique_number_and_plate(
        self,
        cooperativa_id: int,
        bus_number: int,
        plate: str,
        current_user: User,
        action: str,
        exclude_bus_id: Optional[int] = None,
    ) -> None:
        if self.bus_repo.exists_bus_number_in_cooperativa(
            cooperativa_id=cooperativa_id,
            bus_number=bus_number,
            exclude_id=exclude_bus_id,
        ):
            self._record_rejected(
                current_user=current_user,
                cooperativa_id=cooperativa_id,
                action=action,
                entity=ENTITY_BUS,
                entity_id=exclude_bus_id,
                reason=ERROR_BUS_NUMBER_DUPLICATED,
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=ERROR_BUS_NUMBER_DUPLICATED,
            )

        if self.bus_repo.exists_plate(
            normalized_plate=plate,
            exclude_id=exclude_bus_id,
        ):
            self._record_rejected(
                current_user=current_user,
                cooperativa_id=cooperativa_id,
                action=action,
                entity=ENTITY_BUS,
                entity_id=exclude_bus_id,
                reason=ERROR_PLATE_DUPLICATED,
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=ERROR_PLATE_DUPLICATED,
            )

    def create_bus(
        self,
        cooperativa_id: int,
        data: BusCreate,
        current_user: User,
    ) -> BusResponse:
        self._check_unique_number_and_plate(
            cooperativa_id=cooperativa_id,
            bus_number=data.bus_number,
            plate=data.plate,
            current_user=current_user,
            action="CREATE_BUS",
        )

        sync_plan = plan_seat_sync(
            existing_seats=[],
            bus_type=data.bus_type,
            target_seat_count=data.seat_count,
            first_floor_seat_count=data.first_floor_seat_count,
        )

        bus = Bus(
            cooperativa_id=cooperativa_id,
            bus_number=data.bus_number,
            plate=data.plate,
            bus_type=data.bus_type,
            seat_count=data.seat_count,
            first_floor_seat_count=data.first_floor_seat_count,
            brand=data.brand,
            manufacture_year=data.manufacture_year,
            status=BUS_STATUS_EN_SERVICIO,
        )

        try:
            self.bus_repo.add(bus)
            created_seats = [
                BusSeat(
                    bus_id=bus.id,
                    seat_number=spec.seat_number,
                    floor=spec.floor,
                    is_active=spec.is_active,
                )
                for spec in sync_plan.to_create
            ]
            self.seat_repo.add_all(created_seats)

            new_snapshot = self._serialize_bus_snapshot(
                bus,
                active_seats_count=sync_plan.projected_active_seats,
            )
            self.db.add(
                AuditLog(
                    user_id=current_user.id,
                    action="CREATE_BUS",
                    module=AUDIT_MODULE_BUSES,
                    entity=ENTITY_BUS,
                    entity_id=bus.id,
                    result="SUCCESS",
                    details=f"Bus #{bus.bus_number} ({bus.plate}) registrado exitosamente",
                    user_role=UserRole.ADMIN_COOPERATIVA.value,
                    cooperativa_id=cooperativa_id,
                    old_value=None,
                    new_value=new_snapshot,
                )
            )
            self.db.commit()
            self.db.refresh(bus)
            return self._to_bus_response(bus, created_seats)
        except IntegrityError as exc:
            reason = self._resolve_integrity_conflict_message(
                cooperativa_id=cooperativa_id,
                bus_number=data.bus_number,
                plate=data.plate,
            )
            self._record_rejected(
                current_user=current_user,
                cooperativa_id=cooperativa_id,
                action="CREATE_BUS",
                entity=ENTITY_BUS,
                reason=reason,
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=reason,
            ) from exc
        except SQLAlchemyError as exc:
            self._record_rejected(
                current_user=current_user,
                cooperativa_id=cooperativa_id,
                action="CREATE_BUS",
                entity=ENTITY_BUS,
                reason=ERROR_INTERNAL_BUS_OPERATION,
                result="ERROR",
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=ERROR_INTERNAL_BUS_OPERATION,
            ) from exc

    def _resolve_integrity_conflict_message(
        self,
        cooperativa_id: int,
        bus_number: int,
        plate: str,
        exclude_id: Optional[int] = None,
    ) -> str:
        self.db.rollback()
        if self.bus_repo.exists_bus_number_in_cooperativa(
            cooperativa_id=cooperativa_id,
            bus_number=bus_number,
            exclude_id=exclude_id,
        ):
            return ERROR_BUS_NUMBER_DUPLICATED
        return ERROR_PLATE_DUPLICATED

    # ------------------------------------------------------------------
    # Atomic batch registration (Task 2.4)
    # ------------------------------------------------------------------
    @staticmethod
    def _validate_single_batch_row(
        row_index: int,
        row: BusBatchRowInput,
    ) -> tuple[Optional[_ValidatedBatchRow], Dict[str, str]]:
        errors: Dict[str, str] = {}
        bus_number: Optional[int] = None
        plate: Optional[str] = None
        bus_type: Optional[str] = None
        seat_count: Optional[int] = None
        first_floor: Optional[int] = None
        brand: Optional[str] = None
        year: Optional[int] = None

        try:
            bus_number = validate_bus_number(row.bus_number)
        except ValueError as exc:
            errors["bus_number"] = str(exc)

        try:
            plate = validate_plate(row.plate)
        except ValueError as exc:
            errors["plate"] = str(exc)

        try:
            bus_type = validate_bus_type(row.bus_type)
        except ValueError as exc:
            errors["bus_type"] = str(exc)

        if bus_type is not None:
            raw_first_floor = None if bus_type == BUS_TYPE_ESTANDAR and row.first_floor_seat_count in (None, "") else row.first_floor_seat_count
            try:
                seat_count, first_floor = validate_seat_structure(
                    bus_type,
                    row.seat_count,
                    raw_first_floor,
                )
            except ValueError as exc:
                msg = str(exc)
                if "primer piso" in msg or "Cada piso" in msg:
                    errors["first_floor_seat_count"] = msg
                else:
                    errors["seat_count"] = msg

        try:
            brand = validate_optional_brand(row.brand)
        except ValueError as exc:
            errors["brand"] = str(exc)

        try:
            year = validate_optional_manufacture_year(row.manufacture_year)
        except ValueError as exc:
            errors["manufacture_year"] = str(exc)

        if errors:
            return None, errors

        assert bus_number is not None
        assert plate is not None
        assert bus_type is not None
        assert seat_count is not None

        return (
            _ValidatedBatchRow(
                row_index=row_index,
                bus_number=bus_number,
                plate=plate,
                bus_type=bus_type,
                seat_count=seat_count,
                first_floor_seat_count=first_floor,
                brand=brand,
                manufacture_year=year,
            ),
            {},
        )

    def _collect_batch_row_errors(
        self,
        cooperativa_id: int,
        items: Sequence[BusBatchRowInput],
    ) -> tuple[List[_ValidatedBatchRow], List[Dict[str, object]]]:
        per_row_errors: Dict[int, Dict[str, str]] = {}
        parsed_rows: List[Optional[_ValidatedBatchRow]] = []
        number_positions: Dict[int, List[int]] = {}
        plate_positions: Dict[str, List[int]] = {}

        for idx, raw_row in enumerate(items):
            parsed, errs = self._validate_single_batch_row(idx, raw_row)
            parsed_rows.append(parsed)
            if errs:
                per_row_errors[idx] = dict(errs)

            # Track numbers and plates even on partially valid rows to report all conflicts
            try:
                num = validate_bus_number(raw_row.bus_number)
                number_positions.setdefault(num, []).append(idx)
            except ValueError:
                pass

            try:
                norm_plate = validate_plate(raw_row.plate)
                plate_positions.setdefault(norm_plate, []).append(idx)
            except ValueError:
                pass

        for num, indices in number_positions.items():
            if len(indices) > 1:
                for row_idx in indices:
                    per_row_errors.setdefault(row_idx, {})[
                        "bus_number"
                    ] = ERROR_BUS_NUMBER_BATCH_DUPLICATED

        for norm_plate, indices in plate_positions.items():
            if len(indices) > 1:
                for row_idx in indices:
                    per_row_errors.setdefault(row_idx, {})[
                        "plate"
                    ] = ERROR_PLATE_BATCH_DUPLICATED

        existing_numbers = self.bus_repo.find_existing_bus_numbers(
            cooperativa_id=cooperativa_id,
            bus_numbers=number_positions.keys(),
        )
        for num in existing_numbers:
            for row_idx in number_positions.get(num, []):
                per_row_errors.setdefault(row_idx, {}).setdefault(
                    "bus_number",
                    ERROR_BUS_NUMBER_DUPLICATED,
                )

        existing_plates = self.bus_repo.find_existing_plates(plate_positions.keys())
        for norm_plate in existing_plates:
            for row_idx in plate_positions.get(norm_plate, []):
                per_row_errors.setdefault(row_idx, {}).setdefault(
                    "plate",
                    ERROR_PLATE_DUPLICATED,
                )

        formatted_errors = [
            {"row_index": row_idx, "errors": per_row_errors[row_idx]}
            for row_idx in sorted(per_row_errors.keys())
        ]
        if formatted_errors:
            return [], formatted_errors

        valid_rows = [row for row in parsed_rows if row is not None]
        return valid_rows, []

    def create_buses_batch(
        self,
        cooperativa_id: int,
        data: BusBatchCreate,
        current_user: User,
    ) -> BusBatchCreatedResponse:
        operation_id = uuid4().hex

        try:
            validate_batch_limits(len(data.items), data.initial_bus_number)
        except ValueError as exc:
            reason = str(exc)
            self._record_rejected(
                current_user=current_user,
                cooperativa_id=cooperativa_id,
                action="CREATE_BUS_BATCH",
                entity=ENTITY_BUS,
                operation_id=operation_id,
                reason=reason,
            )
            raise HTTPException(
                status_code=VALIDATION_ERROR_STATUS,
                detail={"message": reason, "row_errors": []},
            ) from exc

        valid_rows, row_errors = self._collect_batch_row_errors(
            cooperativa_id=cooperativa_id,
            items=data.items,
        )
        if row_errors:
            self._record_rejected(
                current_user=current_user,
                cooperativa_id=cooperativa_id,
                action="CREATE_BUS_BATCH",
                entity=ENTITY_BUS,
                operation_id=operation_id,
                reason=f"{ERROR_BATCH_VALIDATION_SUMMARY} ({len(row_errors)} filas con error)",
            )
            raise HTTPException(
                status_code=VALIDATION_ERROR_STATUS,
                detail={
                    "message": ERROR_BATCH_VALIDATION_SUMMARY,
                    "row_errors": row_errors,
                },
            )

        try:
            created_pairs: List[tuple[Bus, List[BusSeat]]] = []
            for row in valid_rows:
                sync_plan = plan_seat_sync(
                    existing_seats=[],
                    bus_type=row.bus_type,
                    target_seat_count=row.seat_count,
                    first_floor_seat_count=row.first_floor_seat_count,
                )
                bus = Bus(
                    cooperativa_id=cooperativa_id,
                    bus_number=row.bus_number,
                    plate=row.plate,
                    bus_type=row.bus_type,
                    seat_count=row.seat_count,
                    first_floor_seat_count=row.first_floor_seat_count,
                    brand=row.brand,
                    manufacture_year=row.manufacture_year,
                    status=BUS_STATUS_EN_SERVICIO,
                )
                self.bus_repo.add(bus)
                seats = [
                    BusSeat(
                        bus_id=bus.id,
                        seat_number=spec.seat_number,
                        floor=spec.floor,
                        is_active=spec.is_active,
                    )
                    for spec in sync_plan.to_create
                ]
                self.seat_repo.add_all(seats)
                created_pairs.append((bus, seats))

                self.db.add(
                    AuditLog(
                        user_id=current_user.id,
                        action="CREATE_BUS_BATCH",
                        module=AUDIT_MODULE_BUSES,
                        entity=ENTITY_BUS,
                        entity_id=bus.id,
                        result="SUCCESS",
                        details=f"Bus #{bus.bus_number} ({bus.plate}) creado en lote",
                        user_role=UserRole.ADMIN_COOPERATIVA.value,
                        cooperativa_id=cooperativa_id,
                        operation_id=operation_id,
                        old_value=None,
                        new_value=self._serialize_bus_snapshot(
                            bus,
                            active_seats_count=len(seats),
                        ),
                    )
                )

            self.db.commit()
            for bus, _ in created_pairs:
                self.db.refresh(bus)

            return BusBatchCreatedResponse(
                operation_id=operation_id,
                created_count=len(created_pairs),
                items=[self._to_bus_response(bus, seats) for bus, seats in created_pairs],
            )
        except IntegrityError as exc:
            self.db.rollback()
            _, race_errors = self._collect_batch_row_errors(
                cooperativa_id=cooperativa_id,
                items=data.items,
            )
            self._record_rejected(
                current_user=current_user,
                cooperativa_id=cooperativa_id,
                action="CREATE_BUS_BATCH",
                entity=ENTITY_BUS,
                operation_id=operation_id,
                reason=ERROR_BATCH_VALIDATION_SUMMARY,
            )
            raise HTTPException(
                status_code=VALIDATION_ERROR_STATUS,
                detail={
                    "message": ERROR_BATCH_VALIDATION_SUMMARY,
                    "row_errors": race_errors,
                },
            ) from exc
        except SQLAlchemyError as exc:
            self._record_rejected(
                current_user=current_user,
                cooperativa_id=cooperativa_id,
                action="CREATE_BUS_BATCH",
                entity=ENTITY_BUS,
                operation_id=operation_id,
                reason=ERROR_INTERNAL_BUS_OPERATION,
                result="ERROR",
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=ERROR_INTERNAL_BUS_OPERATION,
            ) from exc

    # ------------------------------------------------------------------
    # Update bus & synchronize structure (Tasks 2.3 & 2.7)
    # ------------------------------------------------------------------
    def _apply_seat_sync_plan(
        self,
        bus: Bus,
        existing_seats: Sequence[BusSeat],
        plan: SeatSyncPlan,
    ) -> None:
        by_num = {s.seat_number: s for s in existing_seats}
        for floor_change in plan.floor_updates:
            by_num[floor_change.seat_number].floor = floor_change.new_floor

        if plan.to_remove:
            removed_numbers = {r.seat_number for r in plan.to_remove}
            seats_to_delete = [s for s in existing_seats if s.seat_number in removed_numbers]
            self.seat_repo.delete_seats(seats_to_delete)

        if plan.to_create:
            new_seats = [
                BusSeat(
                    bus_id=bus.id,
                    seat_number=spec.seat_number,
                    floor=spec.floor,
                    is_active=spec.is_active,
                )
                for spec in plan.to_create
            ]
            self.seat_repo.add_all(new_seats)

    def update_bus(
        self,
        cooperativa_id: int,
        bus_id: int,
        data: BusUpdate,
        current_user: User,
    ) -> BusResponse:
        bus = self._load_owned_bus(
            bus_id=bus_id,
            cooperativa_id=cooperativa_id,
            current_user=current_user,
            action="UPDATE_BUS",
            for_update=True,
        )

        existing_seats = self.seat_repo.list_by_bus(bus.id)
        old_active_count = sum(1 for s in existing_seats if s.is_active)
        old_snapshot = self._serialize_bus_snapshot(bus, active_seats_count=old_active_count)

        target_type = data.bus_type if "bus_type" in data.model_fields_set and data.bus_type is not None else bus.bus_type
        target_seat_count = (
            data.seat_count
            if "seat_count" in data.model_fields_set and data.seat_count is not None
            else bus.seat_count
        )
        if "first_floor_seat_count" in data.model_fields_set:
            target_first_floor = data.first_floor_seat_count
        elif target_type == BUS_TYPE_ESTANDAR:
            target_first_floor = None
        else:
            target_first_floor = bus.first_floor_seat_count

        structure_changed = (
            target_type != bus.bus_type
            or target_seat_count != bus.seat_count
            or target_first_floor != bus.first_floor_seat_count
        )

        if structure_changed:
            self.db.query(Bus).filter(Bus.id == bus.id).with_for_update().first()
            if self.trip_guard.bus_has_trip_history(bus.id):
                self._record_rejected(
                    current_user=current_user,
                    cooperativa_id=cooperativa_id,
                    action="UPDATE_BUS",
                    entity=ENTITY_BUS,
                    entity_id=bus.id,
                    old_value=old_snapshot,
                    reason=ERROR_STRUCTURE_LOCKED,
                )
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=ERROR_STRUCTURE_LOCKED,
                )

        self._check_unique_number_and_plate(
            cooperativa_id=cooperativa_id,
            bus_number=data.bus_number,
            plate=data.plate,
            current_user=current_user,
            action="UPDATE_BUS",
            exclude_bus_id=bus.id,
        )

        sync_plan: Optional[SeatSyncPlan] = None
        if structure_changed:
            try:
                validated_total, validated_first_floor = validate_seat_structure(
                    target_type,
                    target_seat_count,
                    target_first_floor,
                )
                sync_plan = plan_seat_sync(
                    existing_seats=existing_seats,
                    bus_type=target_type,
                    target_seat_count=validated_total,
                    first_floor_seat_count=validated_first_floor,
                )
                target_seat_count = validated_total
                target_first_floor = validated_first_floor
            except ValueError as exc:
                reason = str(exc)
                self._record_rejected(
                    current_user=current_user,
                    cooperativa_id=cooperativa_id,
                    action="UPDATE_BUS",
                    entity=ENTITY_BUS,
                    entity_id=bus.id,
                    old_value=old_snapshot,
                    reason=reason,
                )
                raise HTTPException(
                    status_code=VALIDATION_ERROR_STATUS,
                    detail=reason,
                ) from exc

        try:
            bus.bus_number = data.bus_number
            bus.plate = data.plate
            bus.brand = data.brand
            bus.manufacture_year = data.manufacture_year

            if structure_changed and sync_plan is not None:
                bus.bus_type = target_type
                bus.seat_count = target_seat_count
                bus.first_floor_seat_count = target_first_floor
                self._apply_seat_sync_plan(bus, existing_seats, sync_plan)

                seat_audit_old = json.dumps(
                    {
                        "previous_total": len(existing_seats),
                        "removed_seats": [
                            {
                                "seat_number": r.seat_number,
                                "floor": r.floor,
                                "is_active": r.is_active,
                            }
                            for r in sync_plan.to_remove
                        ],
                    },
                    ensure_ascii=False,
                )
                seat_audit_new = json.dumps(
                    {
                        "new_total": sync_plan.projected_total_seats,
                        "active_seats": sync_plan.projected_active_seats,
                        "added_seat_numbers": [c.seat_number for c in sync_plan.to_create],
                        "floor_reassigned_seats": [
                            {
                                "seat_number": u.seat_number,
                                "old_floor": u.old_floor,
                                "new_floor": u.new_floor,
                            }
                            for u in sync_plan.floor_updates
                        ],
                    },
                    ensure_ascii=False,
                )
                self.db.add(
                    AuditLog(
                        user_id=current_user.id,
                        action="SYNC_BUS_SEATS_STRUCTURE",
                        module=AUDIT_MODULE_BUSES,
                        entity=ENTITY_BUS_SEAT,
                        entity_id=bus.id,
                        result="SUCCESS",
                        details=f"Estructura de asientos sincronizada en bus #{bus.bus_number}",
                        user_role=UserRole.ADMIN_COOPERATIVA.value,
                        cooperativa_id=cooperativa_id,
                        old_value=seat_audit_old,
                        new_value=seat_audit_new,
                    )
                )

            updated_seats = self.seat_repo.list_by_bus(bus.id)
            new_active_count = sum(1 for s in updated_seats if s.is_active)
            new_snapshot = self._serialize_bus_snapshot(bus, active_seats_count=new_active_count)

            self.db.add(
                AuditLog(
                    user_id=current_user.id,
                    action="UPDATE_BUS",
                    module=AUDIT_MODULE_BUSES,
                    entity=ENTITY_BUS,
                    entity_id=bus.id,
                    result="SUCCESS",
                    details=f"Bus #{bus.bus_number} ({bus.plate}) actualizado exitosamente",
                    user_role=UserRole.ADMIN_COOPERATIVA.value,
                    cooperativa_id=cooperativa_id,
                    old_value=old_snapshot,
                    new_value=new_snapshot,
                )
            )
            self.db.commit()
            self.db.refresh(bus)
            return self._to_bus_response(bus, updated_seats)
        except IntegrityError as exc:
            reason = self._resolve_integrity_conflict_message(
                cooperativa_id=cooperativa_id,
                bus_number=data.bus_number,
                plate=data.plate,
                exclude_id=bus.id,
            )
            self._record_rejected(
                current_user=current_user,
                cooperativa_id=cooperativa_id,
                action="UPDATE_BUS",
                entity=ENTITY_BUS,
                entity_id=bus.id,
                old_value=old_snapshot,
                reason=reason,
            )
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail=reason,
            ) from exc
        except SQLAlchemyError as exc:
            self._record_rejected(
                current_user=current_user,
                cooperativa_id=cooperativa_id,
                action="UPDATE_BUS",
                entity=ENTITY_BUS,
                entity_id=bus.id,
                old_value=old_snapshot,
                reason=ERROR_INTERNAL_BUS_OPERATION,
                result="ERROR",
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=ERROR_INTERNAL_BUS_OPERATION,
            ) from exc

    # ------------------------------------------------------------------
    # Status transitions (Task 2.5)
    # ------------------------------------------------------------------
    def change_status(
        self,
        cooperativa_id: int,
        bus_id: int,
        data: BusStatusUpdate,
        current_user: User,
    ) -> BusResponse:
        bus = self._load_owned_bus(
            bus_id=bus_id,
            cooperativa_id=cooperativa_id,
            current_user=current_user,
            action="CHANGE_BUS_STATUS",
            for_update=True,
        )

        old_snapshot = self._serialize_bus_snapshot(bus)
        target_status = data.status

        if bus.status == BUS_STATUS_INACTIVO:
            if target_status not in OPERATIONAL_BUS_STATUSES:
                self._record_rejected(
                    current_user=current_user,
                    cooperativa_id=cooperativa_id,
                    action="REACTIVATE_BUS",
                    entity=ENTITY_BUS,
                    entity_id=bus.id,
                    old_value=old_snapshot,
                    reason=ERROR_REACTIVATE_REQUIRES_OPERATIONAL_STATUS,
                )
                raise HTTPException(
                    status_code=VALIDATION_ERROR_STATUS,
                    detail=ERROR_REACTIVATE_REQUIRES_OPERATIONAL_STATUS,
                )
            action_name = "REACTIVATE_BUS"
        else:
            if target_status not in VALID_BUS_STATUSES:
                self._record_rejected(
                    current_user=current_user,
                    cooperativa_id=cooperativa_id,
                    action="CHANGE_BUS_STATUS",
                    entity=ENTITY_BUS,
                    entity_id=bus.id,
                    old_value=old_snapshot,
                    reason=ERROR_BUS_STATUS_INVALID,
                )
                raise HTTPException(
                    status_code=VALIDATION_ERROR_STATUS,
                    detail=ERROR_BUS_STATUS_INVALID,
                )

            if target_status == BUS_STATUS_INACTIVO:
                action_name = "DEACTIVATE_BUS"
                impact = self.trip_guard.get_bus_deactivation_impact(bus.id)
                if impact.has_in_progress_trip:
                    self._record_rejected(
                        current_user=current_user,
                        cooperativa_id=cooperativa_id,
                        action=action_name,
                        entity=ENTITY_BUS,
                        entity_id=bus.id,
                        old_value=old_snapshot,
                        reason=ERROR_BUS_DEACTIVATION_ACTIVE_TRIP,
                    )
                    raise HTTPException(
                        status_code=status.HTTP_409_CONFLICT,
                        detail=ERROR_BUS_DEACTIVATION_ACTIVE_TRIP,
                    )
            else:
                action_name = "CHANGE_BUS_STATUS"

        try:
            bus.status = target_status
            if target_status == BUS_STATUS_INACTIVO:
                from src.services.trip_contingency_service import TripContingencyService

                TripContingencyService(
                    self.db, trip_guard=self.trip_guard
                ).handle_normal_bus_deactivation(bus, current_user)
            seats = self.seat_repo.list_by_bus(bus.id)
            active_count = sum(1 for s in seats if s.is_active)
            new_snapshot = self._serialize_bus_snapshot(bus, active_seats_count=active_count)

            self.db.add(
                AuditLog(
                    user_id=current_user.id,
                    action=action_name,
                    module=AUDIT_MODULE_BUSES,
                    entity=ENTITY_BUS,
                    entity_id=bus.id,
                    result="SUCCESS",
                    details=f"Estado de bus #{bus.bus_number} cambiado a {target_status}",
                    user_role=UserRole.ADMIN_COOPERATIVA.value,
                    cooperativa_id=cooperativa_id,
                    old_value=old_snapshot,
                    new_value=new_snapshot,
                )
            )
            self.db.commit()
            self.db.refresh(bus)
            return self._to_bus_response(bus, seats)
        except SQLAlchemyError as exc:
            self._record_rejected(
                current_user=current_user,
                cooperativa_id=cooperativa_id,
                action=action_name,
                entity=ENTITY_BUS,
                entity_id=bus.id,
                old_value=old_snapshot,
                reason=ERROR_INTERNAL_BUS_OPERATION,
                result="ERROR",
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=ERROR_INTERNAL_BUS_OPERATION,
            ) from exc

    # ------------------------------------------------------------------
    # Seat management (Task 2.6)
    # ------------------------------------------------------------------
    def list_seats(
        self,
        cooperativa_id: int,
        bus_id: int,
        current_user: User,
    ) -> BusSeatMapResponse:
        bus = self._load_owned_bus(
            bus_id=bus_id,
            cooperativa_id=cooperativa_id,
            current_user=current_user,
            action="LIST_BUS_SEATS",
            for_update=False,
        )
        seats = self.seat_repo.list_by_bus(bus.id)
        active_count = sum(1 for s in seats if s.is_active)
        return BusSeatMapResponse(
            bus_id=bus.id,
            bus_number=bus.bus_number,
            plate=bus.plate,
            bus_type=bus.bus_type,
            seat_count=bus.seat_count,
            first_floor_seat_count=bus.first_floor_seat_count,
            active_seats_count=active_count,
            min_active_seats=MIN_ACTIVE_SEATS,
            seats=[self._to_seat_response(s) for s in seats],
        )

    def update_seat_status(
        self,
        cooperativa_id: int,
        bus_id: int,
        seat_number: int,
        data: BusSeatStatusUpdate,
        current_user: User,
    ) -> BusSeatResponse:
        action_name = "ACTIVATE_BUS_SEAT" if data.is_active else "DEACTIVATE_BUS_SEAT"
        bus = self._load_owned_bus(
            bus_id=bus_id,
            cooperativa_id=cooperativa_id,
            current_user=current_user,
            action=action_name,
            for_update=True,
        )

        seat = self.seat_repo.get_by_bus_and_number_for_update(bus.id, seat_number)
        if not seat:
            self._record_rejected(
                current_user=current_user,
                cooperativa_id=cooperativa_id,
                action=action_name,
                entity=ENTITY_BUS_SEAT,
                reason=ERROR_SEAT_NOT_FOUND,
            )
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=ERROR_SEAT_NOT_FOUND,
            )

        old_snapshot = self._serialize_seat_snapshot(seat)

        if not data.is_active and seat.is_active:
            if self.trip_guard.seat_has_active_reservations(bus.id, seat_number):
                self._record_rejected(
                    current_user=current_user,
                    cooperativa_id=cooperativa_id,
                    action=action_name,
                    entity=ENTITY_BUS_SEAT,
                    entity_id=seat.id,
                    old_value=old_snapshot,
                    reason=ERROR_SEAT_HAS_ACTIVE_RESERVATIONS,
                )
                raise HTTPException(
                    status_code=status.HTTP_409_CONFLICT,
                    detail=ERROR_SEAT_HAS_ACTIVE_RESERVATIONS,
                )

            all_seats = self.seat_repo.list_by_bus(bus.id)
            current_active = sum(1 for s in all_seats if s.is_active)
            if current_active - 1 < MIN_ACTIVE_SEATS:
                self._record_rejected(
                    current_user=current_user,
                    cooperativa_id=cooperativa_id,
                    action=action_name,
                    entity=ENTITY_BUS_SEAT,
                    entity_id=seat.id,
                    old_value=old_snapshot,
                    reason=ERROR_MIN_ACTIVE_SEATS,
                )
                raise HTTPException(
                    status_code=VALIDATION_ERROR_STATUS,
                    detail=ERROR_MIN_ACTIVE_SEATS,
                )

        try:
            seat.is_active = data.is_active
            new_snapshot = self._serialize_seat_snapshot(seat)
            from src.services.trip_seat_service import TripSeatService

            TripSeatService(self.db).sync_bus_seat_to_future_trips(
                bus_id=bus.id,
                seat_number=seat.seat_number,
                is_active=data.is_active,
                actor_user=current_user,
            )
            self.db.add(
                AuditLog(
                    user_id=current_user.id,
                    action=action_name,
                    module=AUDIT_MODULE_BUSES,
                    entity=ENTITY_BUS_SEAT,
                    entity_id=seat.id,
                    result="SUCCESS",
                    details=(
                        f"Asiento #{seat.seat_number} del bus #{bus.bus_number} "
                        f"actualizado a {'Activo' if seat.is_active else 'Inactivo'}"
                    ),
                    user_role=UserRole.ADMIN_COOPERATIVA.value,
                    cooperativa_id=cooperativa_id,
                    old_value=old_snapshot,
                    new_value=new_snapshot,
                )
            )
            self.db.commit()
            self.db.refresh(seat)
            return self._to_seat_response(seat)
        except SQLAlchemyError as exc:
            self._record_rejected(
                current_user=current_user,
                cooperativa_id=cooperativa_id,
                action=action_name,
                entity=ENTITY_BUS_SEAT,
                entity_id=seat.id,
                old_value=old_snapshot,
                reason=ERROR_INTERNAL_BUS_OPERATION,
                result="ERROR",
            )
            raise HTTPException(
                status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
                detail=ERROR_INTERNAL_BUS_OPERATION,
            ) from exc
