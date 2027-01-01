from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Enum as SQLEnum,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import relationship

from src.core.database import Base
from src.core.reservations import (
    FareSource,
    MAX_SEATS_PER_RESERVATION,
    MIN_SEATS_PER_RESERVATION,
    ReservationStatus,
)
from src.models.user import DocumentType


class Reservation(Base):
    __tablename__ = "reservations"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(20), nullable=False, unique=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    trip_id = Column(
        Integer,
        ForeignKey("trips.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    cooperativa_id = Column(
        Integer,
        ForeignKey("cooperatives.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    status = Column(
        String(20),
        nullable=False,
        default=ReservationStatus.RESERVADA.value,
        index=True,
    )
    holder_email = Column(String(255), nullable=False)
    holder_phone = Column(String(10), nullable=False)
    seat_count = Column(Integer, nullable=False)
    total_amount = Column(Numeric(8, 2), nullable=False)
    payment_closes_at = Column(DateTime(timezone=True), nullable=False, index=True)
    expired_at = Column(DateTime(timezone=True), nullable=True)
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

    user = relationship("User")
    trip = relationship("Trip", lazy="selectin")
    cooperativa = relationship("Cooperativa", lazy="selectin")
    passengers = relationship(
        "ReservationPassenger",
        back_populates="reservation",
        cascade="all, delete-orphan",
        order_by="ReservationPassenger.seat_number",
        lazy="selectin",
    )

    __table_args__ = (
        CheckConstraint(
            "status IN ('RESERVADA', 'CONFIRMADA', 'CANCELADA', 'EXPIRADA')",
            name="ck_reservations_status_valid",
        ),
        CheckConstraint(
            f"seat_count >= {MIN_SEATS_PER_RESERVATION} AND seat_count <= {MAX_SEATS_PER_RESERVATION}",
            name="ck_reservations_seat_count_range",
        ),
        CheckConstraint(
            "total_amount >= 0",
            name="ck_reservations_total_non_negative",
        ),
        Index(
            "ix_reservations_user_created",
            user_id,
            created_at.desc(),
        ),
        Index(
            "ix_reservations_status_payment_closes",
            status,
            payment_closes_at,
        ),
    )


class ReservationPassenger(Base):
    __tablename__ = "reservation_passengers"

    id = Column(Integer, primary_key=True, index=True)
    reservation_id = Column(
        Integer,
        ForeignKey("reservations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    trip_seat_id = Column(
        Integer,
        ForeignKey("trip_seats.id", ondelete="RESTRICT"),
        nullable=False,
        index=True,
    )
    seat_number = Column(Integer, nullable=False)
    is_holder = Column(Boolean, nullable=False, default=False)
    first_name = Column(String(50), nullable=False)
    last_name = Column(String(50), nullable=False)
    document_type = Column(
        SQLEnum(DocumentType, name="document_type_enum", create_type=False),
        nullable=False,
    )
    document_number = Column(String(50), nullable=False)
    fare_source = Column(
        String(20),
        nullable=False,
        default=FareSource.REGULAR.value,
    )
    national_fare_id = Column(
        Integer,
        ForeignKey("national_fares.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    cooperativa_fare_id = Column(
        Integer,
        ForeignKey("cooperativa_fares.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    fare_name = Column(String(100), nullable=False)
    discount_percentage = Column(Numeric(5, 2), nullable=False, default=0)
    requires_verification = Column(Boolean, nullable=False, default=False)
    fare_conditions = Column(String(200), nullable=True)
    base_price = Column(Numeric(6, 2), nullable=False)
    final_price = Column(Numeric(6, 2), nullable=False)
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    reservation = relationship("Reservation", back_populates="passengers")
    trip_seat = relationship("TripSeat", lazy="selectin")
    national_fare = relationship("NationalFare", lazy="selectin")
    cooperativa_fare = relationship("CooperativaFare", lazy="selectin")

    __table_args__ = (
        UniqueConstraint(
            "reservation_id",
            "trip_seat_id",
            name="uq_reservation_passengers_reservation_seat",
        ),
        UniqueConstraint(
            "reservation_id",
            "document_type",
            "document_number",
            name="uq_reservation_passengers_reservation_document",
        ),
        CheckConstraint(
            "fare_source IN ('REGULAR', 'NATIONAL', 'COOPERATIVA')",
            name="ck_reservation_passengers_fare_source_valid",
        ),
        CheckConstraint(
            "discount_percentage >= 0 AND discount_percentage <= 100",
            name="ck_reservation_passengers_discount_range",
        ),
        CheckConstraint(
            "base_price >= 0 AND final_price >= 0",
            name="ck_reservation_passengers_prices_non_negative",
        ),
    )
