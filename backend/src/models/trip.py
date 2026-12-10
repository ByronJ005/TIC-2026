from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Time,
    UniqueConstraint,
    and_,
    func,
)
from sqlalchemy.orm import relationship

from src.core.database import Base
from src.core.trips import (
    ServiceCategory,
    TripSeatStatus,
    TripStatus,
)


class Frequency(Base):
    __tablename__ = "frequencies"

    id = Column(Integer, primary_key=True, index=True)
    cooperativa_id = Column(
        Integer,
        ForeignKey("cooperatives.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    route_id = Column(
        Integer,
        ForeignKey("routes.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    mode = Column(String(20), nullable=False)
    departure_time = Column(Time, nullable=True)
    start_time = Column(Time, nullable=True)
    end_time = Column(Time, nullable=True)
    interval_minutes = Column(Integer, nullable=True)
    weekdays_mask = Column(Integer, nullable=False)
    valid_from = Column(Date, nullable=False)
    valid_until = Column(Date, nullable=True)
    service_category = Column(
        String(20),
        nullable=False,
        default=ServiceCategory.NORMAL.value,
    )
    surcharge_fare_id = Column(
        Integer,
        ForeignKey("cooperativa_fares.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    is_active = Column(Boolean, nullable=False, default=True, index=True)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    cooperativa = relationship("Cooperativa")
    route = relationship("Route", lazy="selectin")
    surcharge_fare = relationship("CooperativaFare", lazy="selectin")
    trips = relationship("Trip", back_populates="frequency", lazy="noload")

    __table_args__ = (
        CheckConstraint(
            "mode IN ('HORA_FIJA', 'INTERVALO')",
            name="ck_frequencies_mode_valid",
        ),
        CheckConstraint(
            "service_category IN ('NORMAL', 'VIP')",
            name="ck_frequencies_service_category_valid",
        ),
        CheckConstraint(
            "weekdays_mask >= 1 AND weekdays_mask <= 127",
            name="ck_frequencies_weekdays_mask_range",
        ),
        CheckConstraint(
            "valid_until IS NULL OR valid_until >= valid_from",
            name="ck_frequencies_validity_range",
        ),
        CheckConstraint(
            "(mode = 'HORA_FIJA' AND departure_time IS NOT NULL "
            "AND start_time IS NULL AND end_time IS NULL AND interval_minutes IS NULL) "
            "OR (mode = 'INTERVALO' AND departure_time IS NULL "
            "AND start_time IS NOT NULL AND end_time IS NOT NULL "
            "AND interval_minutes IS NOT NULL "
            "AND interval_minutes >= 10 AND interval_minutes <= 120 "
            "AND (interval_minutes % 5) = 0 AND end_time > start_time)",
            name="ck_frequencies_schedule_valid",
        ),
        Index(
            "uq_frequencies_active_fixed",
            cooperativa_id,
            route_id,
            mode,
            departure_time,
            weekdays_mask,
            service_category,
            unique=True,
            postgresql_where=and_(is_active.is_(True), mode == "HORA_FIJA"),
            sqlite_where=and_(is_active.is_(True), mode == "HORA_FIJA"),
        ),
        Index(
            "uq_frequencies_active_interval",
            cooperativa_id,
            route_id,
            mode,
            start_time,
            end_time,
            interval_minutes,
            weekdays_mask,
            service_category,
            unique=True,
            postgresql_where=and_(is_active.is_(True), mode == "INTERVALO"),
            sqlite_where=and_(is_active.is_(True), mode == "INTERVALO"),
        ),
    )


class Trip(Base):
    __tablename__ = "trips"

    id = Column(Integer, primary_key=True, index=True)
    cooperativa_id = Column(
        Integer,
        ForeignKey("cooperatives.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    route_id = Column(
        Integer,
        ForeignKey("routes.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    frequency_id = Column(
        Integer,
        ForeignKey("frequencies.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    origin_trip_id = Column(
        Integer,
        ForeignKey("trips.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    paired_trip_id = Column(
        Integer,
        ForeignKey("trips.id", ondelete="SET NULL"),
        nullable=True,
        unique=True,
        index=True,
    )
    bus_id = Column(
        Integer,
        ForeignKey("buses.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    original_bus_id = Column(
        Integer,
        ForeignKey("buses.id", ondelete="RESTRICT"),
        nullable=True,
        index=True,
    )
    departure_at = Column(DateTime(timezone=True), nullable=False, index=True)
    scheduled_at = Column(DateTime(timezone=True), nullable=False, index=True)
    estimated_arrival_at = Column(DateTime(timezone=True), nullable=False)
    trip_type = Column(String(20), nullable=False)
    status = Column(
        String(30),
        nullable=False,
        default=TripStatus.PENDIENTE_BUS.value,
        index=True,
    )
    service_category = Column(
        String(20),
        nullable=False,
        default=ServiceCategory.NORMAL.value,
    )
    surcharge_fare_id = Column(
        Integer,
        ForeignKey("cooperativa_fares.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    reason = Column(String(200), nullable=True)
    affected_cause = Column(String(30), nullable=True)
    cancel_reason = Column(String(200), nullable=True)
    generation_batch_id = Column(String(64), nullable=True, index=True)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    cooperativa = relationship("Cooperativa")
    route = relationship("Route", lazy="selectin")
    frequency = relationship("Frequency", back_populates="trips")
    bus = relationship("Bus", foreign_keys=[bus_id], lazy="selectin")
    original_bus = relationship("Bus", foreign_keys=[original_bus_id], lazy="selectin")
    surcharge_fare = relationship("CooperativaFare", lazy="selectin")
    seats = relationship(
        "TripSeat",
        back_populates="trip",
        cascade="all, delete-orphan",
        order_by="TripSeat.seat_number",
        lazy="selectin",
    )

    __table_args__ = (
        CheckConstraint(
            "trip_type IN ('REGULAR', 'EXTRA', 'REFUERZO')",
            name="ck_trips_trip_type_valid",
        ),
        CheckConstraint(
            "status IN ('PENDIENTE_BUS', 'PROGRAMADO', 'EN_CURSO', 'FINALIZADO', "
            "'PENDIENTE_REPROGRAMACION', 'INTERRUMPIDO', 'CANCELADO')",
            name="ck_trips_status_valid",
        ),
        CheckConstraint(
            "service_category IN ('NORMAL', 'VIP')",
            name="ck_trips_service_category_valid",
        ),
        CheckConstraint(
            "affected_cause IS NULL OR affected_cause IN ('BAJA_BUS', 'SUSPENSION_RUTA')",
            name="ck_trips_affected_cause_valid",
        ),
        CheckConstraint(
            "estimated_arrival_at > departure_at",
            name="ck_trips_arrival_after_departure",
        ),
        CheckConstraint(
            "paired_trip_id IS NULL OR paired_trip_id <> id",
            name="ck_trips_not_self_paired",
        ),
        CheckConstraint(
            "(trip_type = 'REFUERZO' AND origin_trip_id IS NOT NULL) "
            "OR (trip_type <> 'REFUERZO' AND origin_trip_id IS NULL)",
            name="ck_trips_refuerzo_origin_coherence",
        ),
        Index(
            "uq_trips_regular_operational",
            cooperativa_id,
            route_id,
            departure_at,
            service_category,
            unique=True,
            postgresql_where=and_(trip_type == "REGULAR", status != "CANCELADO"),
            sqlite_where=and_(trip_type == "REGULAR", status != "CANCELADO"),
        ),
        Index(
            "uq_trips_regular_scheduled_slot",
            cooperativa_id,
            route_id,
            scheduled_at,
            service_category,
            unique=True,
            postgresql_where=(trip_type == "REGULAR"),
            sqlite_where=(trip_type == "REGULAR"),
        ),
    )


class TripSeat(Base):
    __tablename__ = "trip_seats"

    id = Column(Integer, primary_key=True, index=True)
    trip_id = Column(
        Integer,
        ForeignKey("trips.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    seat_number = Column(Integer, nullable=False)
    floor = Column(Integer, nullable=False, default=1)
    status = Column(
        String(20),
        nullable=False,
        default=TripSeatStatus.DISPONIBLE.value,
    )
    block_reason = Column(String(200), nullable=True)
    block_origin = Column(String(30), nullable=True)
    blocked_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
    )
    blocked_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
        onupdate=func.now(),
    )

    trip = relationship("Trip", back_populates="seats")

    __table_args__ = (
        UniqueConstraint(
            "trip_id",
            "seat_number",
            name="uq_trip_seats_trip_seat_number",
        ),
        CheckConstraint(
            "seat_number >= 1 AND seat_number <= 64",
            name="ck_trip_seats_seat_number_range",
        ),
        CheckConstraint(
            "floor IN (1, 2)",
            name="ck_trip_seats_floor_valid",
        ),
        CheckConstraint(
            "status IN ('DISPONIBLE', 'RESERVADO', 'VENDIDO', 'BLOQUEADO')",
            name="ck_trip_seats_status_valid",
        ),
        CheckConstraint(
            "block_origin IS NULL OR block_origin IN ('MANUAL', 'ASIENTO_INACTIVO_BUS')",
            name="ck_trip_seats_block_origin_valid",
        ),
        CheckConstraint(
            "(status = 'BLOQUEADO' AND block_origin IS NOT NULL) "
            "OR (status <> 'BLOQUEADO' AND block_origin IS NULL)",
            name="ck_trip_seats_block_coherence",
        ),
    )
