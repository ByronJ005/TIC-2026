from datetime import datetime
import json
from typing import Callable, Dict, List, Optional, Set, Tuple
from uuid import uuid4

from fastapi import HTTPException, status
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from src.core.datetime_utils import (
    as_utc,
    compute_estimated_arrival,
    ecuador_local_date,
    ecuador_today,
    utc_now,
)
from src.core.http_status import VALIDATION_ERROR_STATUS
from src.core.trips import (
    AUDIT_MODULE_TURNOS,
    ENTITY_TRIP,
    GENERACION_INSERT_BATCH_SIZE,
    GENERACION_MAX_TURNOS_POR_LOTE,
    REJECT_ERROR_INESPERADO,
    SKIP_YA_EXISTE,
    TripStatus,
    TripType,
)
from src.models.trip import Frequency, Trip
from src.models.user import User, UserRole
from src.repositories.frequency_repository import FrequencyRepository
from src.repositories.trip_repository import TripRepository
from src.schemas.trip_schemas import (
    TripGenerateRejectedItem,
    TripGenerateRequest,
    TripGenerateSkippedItem,
    TripGenerateSummaryResponse,
)
from src.services.audit_service import AuditContext, AuditService
from src.services.frequency_expander import expand_frequency_slots
from src.services.trip_eligibility import (
    ERROR_OTHER_COOPERATIVA,
    evaluate_route_for_cooperativa,
    evaluate_surcharge_fare_for_cooperativa,
)


class TripGenerationService:
    def __init__(
        self,
        db: Session,
        now_provider: Optional[Callable[[], datetime]] = None,
        before_frequency_insert_hook: Optional[Callable[[Frequency], None]] = None,
    ):
        self.db = db
        self.freq_repo = FrequencyRepository(db)
        self.trip_repo = TripRepository(db)
        self.audit_service = AuditService(db)
        self._now_provider = now_provider or utc_now
        self._before_frequency_insert_hook = before_frequency_insert_hook

    def _now(self) -> datetime:
        return self._now_provider()

    @staticmethod
    def _resolve_role(user: User) -> str:
        roles = {r.value if hasattr(r, "value") else str(r) for r in (user.roles or [])}
        if UserRole.ADMIN_COOPERATIVA.value in roles:
            return UserRole.ADMIN_COOPERATIVA.value
        return sorted(roles)[0] if roles else "UNKNOWN"

    def _reject_request(
        self,
        user: User,
        reason: str,
        status_code: int = VALIDATION_ERROR_STATUS,
    ) -> None:
        self.audit_service.record_after_rollback(
            user_id=user.id,
            action="GENERATE_TRIPS",
            module=AUDIT_MODULE_TURNOS,
            entity=ENTITY_TRIP,
            result="REJECTED",
            details=reason,
            context=AuditContext(
                user_role=self._resolve_role(user),
                cooperativa_id=user.cooperativa_id,
                reason=reason[:250],
            ),
        )
        raise HTTPException(status_code=status_code, detail=reason)

    def _resolve_selected_frequencies(
        self,
        current_user: User,
        frequency_ids: Optional[List[int]],
    ) -> List[Frequency]:
        coop_id = current_user.cooperativa_id
        if frequency_ids is None:
            freqs = self.freq_repo.list_active_by_ids_or_all(coop_id, None)
            if not freqs:
                self._reject_request(
                    current_user,
                    "No existen frecuencias activas para generar turnos",
                )
            return freqs

        loaded: List[Frequency] = []
        for fid in frequency_ids:
            freq = self.freq_repo.get_by_id(fid)
            if freq is None:
                self._reject_request(
                    current_user,
                    f"La frecuencia #{fid} no existe",
                    status_code=status.HTTP_404_NOT_FOUND,
                )
            if freq.cooperativa_id != coop_id:
                self._reject_request(
                    current_user,
                    ERROR_OTHER_COOPERATIVA,
                    status_code=status.HTTP_403_FORBIDDEN,
                )
            if not freq.is_active:
                self._reject_request(
                    current_user,
                    f"La frecuencia #{fid} se encuentra inactiva",
                )
            loaded.append(freq)
        return loaded

    def generate_trips(
        self,
        data: TripGenerateRequest,
        current_user: User,
    ) -> TripGenerateSummaryResponse:
        ref_now = self._now()
        today_ec = ecuador_today(ref_now)
        start_date = data.start_date if data.start_date is not None else today_ec

        if start_date < today_ec:
            self._reject_request(
                current_user,
                "La fecha de inicio de generación no puede ser anterior a hoy",
            )

        frequencies = self._resolve_selected_frequencies(
            current_user, data.frequency_ids
        )
        coop_id = current_user.cooperativa_id

        # Pre-expand to enforce the 2,000-trip ceiling before mutating DB
        pre_expansions = [
            (freq, expand_frequency_slots(freq, start_date, data.days_count, ref_now))
            for freq in frequencies
        ]
        total_candidate_slots = sum(
            len(exp.candidate_slots) for _, exp in pre_expansions
        )
        if total_candidate_slots > GENERACION_MAX_TURNOS_POR_LOTE:
            self._reject_request(
                current_user,
                f"La generación solicitada ({total_candidate_slots} salidas) supera el tope máximo de "
                f"{GENERACION_MAX_TURNOS_POR_LOTE} turnos por operación. Reduzca el rango de días o las frecuencias.",
            )

        batch_id = uuid4().hex
        created_trip_ids: List[int] = []
        skipped_items: List[TripGenerateSkippedItem] = []
        skipped_by_reason: Dict[str, int] = {}
        rejected_items: List[TripGenerateRejectedItem] = []

        # Track slots created in earlier frequencies of the same batch (e.g. shared 09:00 border)
        batch_seen_slots: Set[Tuple[int, datetime, str]] = set()

        def _add_skip(freq_id: int, route_id: int, slot_dt: datetime, code: str) -> None:
            skipped_items.append(
                TripGenerateSkippedItem(
                    frequency_id=freq_id,
                    route_id=route_id,
                    local_date=ecuador_local_date(slot_dt),
                    scheduled_at=slot_dt,
                    reason_code=code,
                )
            )
            skipped_by_reason[code] = skipped_by_reason.get(code, 0) + 1

        for freq, expanded in pre_expansions:
            freq_id = freq.id
            route_id = freq.route_id
            category = freq.service_category
            surcharge_id = freq.surcharge_fare_id

            route_check = evaluate_route_for_cooperativa(self.db, coop_id, route_id)
            if not route_check.eligible:
                code = route_check.code or REJECT_ERROR_INESPERADO
                msg = route_check.message or "Ruta no elegible"
                rejected_items.append(
                    TripGenerateRejectedItem(
                        frequency_id=freq_id,
                        route_id=route_id,
                        reason_code=code,
                        message=msg,
                    )
                )
                continue

            fare_check = evaluate_surcharge_fare_for_cooperativa(
                self.db,
                coop_id,
                surcharge_id,
                service_category=category,
            )
            if not fare_check.eligible:
                code = fare_check.code or REJECT_ERROR_INESPERADO
                msg = fare_check.message or "Tarifa de recargo inválida"
                rejected_items.append(
                    TripGenerateRejectedItem(
                        frequency_id=freq_id,
                        route_id=route_id,
                        reason_code=code,
                        message=msg,
                    )
                )
                continue

            assert route_check.route is not None
            est_minutes = int(route_check.route.estimated_time_minutes)

            for sk in expanded.skipped_slots:
                _add_skip(freq_id, route_id, sk.scheduled_at, sk.reason_code)

            if not expanded.candidate_slots:
                continue

            freq_created_ids: List[int] = []
            freq_skipped_local: List[Tuple[datetime, str]] = []

            try:
                with self.db.begin_nested():
                    if self._before_frequency_insert_hook is not None:
                        self._before_frequency_insert_hook(freq)

                    min_dt = min(expanded.candidate_slots)
                    max_dt = max(expanded.candidate_slots)
                    existing_scheduled = (
                        self.trip_repo.get_existing_regular_scheduled_slots(
                            cooperativa_id=coop_id,
                            route_id=route_id,
                            service_category=category,
                            min_dt=min_dt,
                            max_dt=max_dt,
                        )
                    )
                    existing_departures = (
                        self.trip_repo.get_existing_active_regular_departures(
                            cooperativa_id=coop_id,
                            route_id=route_id,
                            service_category=category,
                            min_dt=min_dt,
                            max_dt=max_dt,
                        )
                    )

                    to_insert_slots: List[datetime] = []
                    local_seen: Set[datetime] = set()
                    for slot_dt in expanded.candidate_slots:
                        utc_slot = as_utc(slot_dt)
                        assert utc_slot is not None
                        key = (route_id, utc_slot, category)
                        if (
                            utc_slot in existing_scheduled
                            or utc_slot in existing_departures
                            or key in batch_seen_slots
                            or utc_slot in local_seen
                        ):
                            freq_skipped_local.append((utc_slot, SKIP_YA_EXISTE))
                            continue
                        local_seen.add(utc_slot)
                        to_insert_slots.append(utc_slot)

                    for idx in range(0, len(to_insert_slots), GENERACION_INSERT_BATCH_SIZE):
                        chunk = to_insert_slots[idx : idx + GENERACION_INSERT_BATCH_SIZE]
                        try:
                            with self.db.begin_nested():
                                chunk_objs = [
                                    Trip(
                                        cooperativa_id=coop_id,
                                        route_id=route_id,
                                        frequency_id=freq_id,
                                        departure_at=slot_dt,
                                        scheduled_at=slot_dt,
                                        estimated_arrival_at=compute_estimated_arrival(
                                            slot_dt, est_minutes
                                        ),
                                        trip_type=TripType.REGULAR.value,
                                        status=TripStatus.PENDIENTE_BUS.value,
                                        service_category=category,
                                        surcharge_fare_id=surcharge_id,
                                        generation_batch_id=batch_id,
                                    )
                                    for slot_dt in chunk
                                ]
                                self.db.add_all(chunk_objs)
                                self.db.flush()
                                for obj, slot_dt in zip(chunk_objs, chunk):
                                    freq_created_ids.append(obj.id)
                                    batch_seen_slots.add((route_id, slot_dt, category))
                        except IntegrityError:
                            # Fallback row-by-row on concurrent collision
                            for slot_dt in chunk:
                                try:
                                    with self.db.begin_nested():
                                        single = Trip(
                                            cooperativa_id=coop_id,
                                            route_id=route_id,
                                            frequency_id=freq_id,
                                            departure_at=slot_dt,
                                            scheduled_at=slot_dt,
                                            estimated_arrival_at=compute_estimated_arrival(
                                                slot_dt, est_minutes
                                            ),
                                            trip_type=TripType.REGULAR.value,
                                            status=TripStatus.PENDIENTE_BUS.value,
                                            service_category=category,
                                            surcharge_fare_id=surcharge_id,
                                            generation_batch_id=batch_id,
                                        )
                                        self.db.add(single)
                                        self.db.flush()
                                        freq_created_ids.append(single.id)
                                        batch_seen_slots.add((route_id, slot_dt, category))
                                except IntegrityError:
                                    freq_skipped_local.append((slot_dt, SKIP_YA_EXISTE))

                self.db.commit()
                created_trip_ids.extend(freq_created_ids)
                for slot_dt, code in freq_skipped_local:
                    _add_skip(freq_id, route_id, slot_dt, code)
            except Exception as exc:
                self.db.rollback()
                err_msg = f"Error inesperado al procesar la frecuencia #{freq_id}"
                rejected_items.append(
                    TripGenerateRejectedItem(
                        frequency_id=freq_id,
                        route_id=route_id,
                        reason_code=REJECT_ERROR_INESPERADO,
                        message=err_msg,
                    )
                )
                self.audit_service.record(
                    user_id=current_user.id,
                    action="GENERATE_TRIPS_FREQUENCY_ERROR",
                    module=AUDIT_MODULE_TURNOS,
                    entity=ENTITY_TRIP,
                    entity_id=freq_id,
                    result="ERROR",
                    details=f"{err_msg}: {type(exc).__name__}",
                    context=AuditContext(
                        user_role=self._resolve_role(current_user),
                        cooperativa_id=coop_id,
                        operation_id=batch_id,
                    ),
                )
                self.db.commit()

        assigned_count = 0
        unassigned_count = len(created_trip_ids)
        if data.chain_assignment_mode and created_trip_ids:
            # Optional chained assignment via TripAssignmentService if available
            try:
                from src.services.trip_assignment_service import TripAssignmentService

                assign_svc = TripAssignmentService(
                    self.db, now_provider=self._now_provider
                )
                if data.chain_assignment_mode == "DIRECTA" and data.chain_bus_id:
                    from src.schemas.trip_schemas import TripBusBatchDirectRequest

                    res_assign = assign_svc.assign_direct_batch(
                        TripBusBatchDirectRequest(
                            trip_ids=created_trip_ids,
                            bus_id=data.chain_bus_id,
                        ),
                        current_user,
                        operation_id=batch_id,
                    )
                    assigned_count = res_assign.assigned_count
                    unassigned_count = res_assign.unassigned_count
            except ImportError:
                pass

        summary = TripGenerateSummaryResponse(
            generation_batch_id=batch_id,
            created_count=len(created_trip_ids),
            created_trip_ids=created_trip_ids,
            skipped_count=len(skipped_items),
            skipped_by_reason=skipped_by_reason,
            skipped_items=skipped_items,
            rejected_count=len(rejected_items),
            rejected_items=rejected_items,
            assigned_bus_count=assigned_count,
            unassigned_bus_count=unassigned_count,
        )

        summary_payload = json.dumps(
            {
                "start_date": start_date.isoformat(),
                "days_count": data.days_count,
                "created_count": summary.created_count,
                "skipped_count": summary.skipped_count,
                "skipped_by_reason": summary.skipped_by_reason,
                "rejected_count": summary.rejected_count,
                "assigned_bus_count": summary.assigned_bus_count,
                "unassigned_bus_count": summary.unassigned_bus_count,
            },
            ensure_ascii=False,
        )
        self.audit_service.record(
            user_id=current_user.id,
            action="GENERATE_TRIPS",
            module=AUDIT_MODULE_TURNOS,
            entity=ENTITY_TRIP,
            result="SUCCESS",
            details=f"Generación completada: {summary.created_count} creados, {summary.skipped_count} omitidos, {summary.rejected_count} rechazados",
            context=AuditContext(
                user_role=self._resolve_role(current_user),
                cooperativa_id=coop_id,
                operation_id=batch_id,
                new_value=summary_payload,
            ),
        )
        self.db.commit()
        return summary
