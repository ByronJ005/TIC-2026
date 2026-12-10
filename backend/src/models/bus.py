from enum import Enum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    UniqueConstraint,
    func,
)
from sqlalchemy.orm import relationship

from src.core.database import Base


class BusType(str, Enum):
    ESTANDAR = "ESTANDAR"
    DOBLE_PISO = "DOBLE_PISO"


class BusStatus(str, Enum):
    EN_SERVICIO = "EN_SERVICIO"
    EN_REPOSO = "EN_REPOSO"
    INACTIVO = "INACTIVO"


class Bus(Base):
    __tablename__ = "buses"

    id = Column(Integer, primary_key=True, index=True)
    cooperativa_id = Column(
        Integer,
        ForeignKey("cooperatives.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    bus_number = Column(Integer, nullable=False)
    plate = Column(String(10), nullable=False, unique=True, index=True)
    bus_type = Column(String(20), nullable=False)
    seat_count = Column(Integer, nullable=False)
    first_floor_seat_count = Column(Integer, nullable=True)
    brand = Column(String(50), nullable=True)
    manufacture_year = Column(Integer, nullable=True)
    status = Column(
        String(20),
        nullable=False,
        default=BusStatus.EN_SERVICIO.value,
        index=True,
    )
    has_trip_history = Column(Boolean, nullable=False, default=False)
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
    seats = relationship(
        "BusSeat",
        back_populates="bus",
        cascade="all, delete-orphan",
        order_by="BusSeat.seat_number",
        lazy="selectin",
    )

    __table_args__ = (
        UniqueConstraint(
            "cooperativa_id",
            "bus_number",
            name="uq_buses_cooperativa_bus_number",
        ),
        Index("uq_buses_upper_plate", func.upper(plate), unique=True),
        CheckConstraint(
            "bus_number >= 1 AND bus_number <= 999",
            name="ck_buses_bus_number_range",
        ),
        CheckConstraint(
            "bus_type IN ('ESTANDAR', 'DOBLE_PISO')",
            name="ck_buses_bus_type_valid",
        ),
        CheckConstraint(
            "status IN ('EN_SERVICIO', 'EN_REPOSO', 'INACTIVO')",
            name="ck_buses_status_valid",
        ),
        CheckConstraint(
            "(bus_type = 'ESTANDAR' AND seat_count >= 40 AND seat_count <= 45 AND first_floor_seat_count IS NULL) "
            "OR (bus_type = 'DOBLE_PISO' AND seat_count >= 43 AND seat_count <= 64 "
            "AND first_floor_seat_count IS NOT NULL AND first_floor_seat_count >= 12 "
            "AND first_floor_seat_count <= 16)",
            name="ck_buses_structure_valid",
        ),
        CheckConstraint(
            "manufacture_year IS NULL OR manufacture_year >= 2000",
            name="ck_buses_manufacture_year_min",
        ),
        CheckConstraint(
            "brand IS NULL OR (length(trim(brand)) >= 1 AND length(brand) <= 50)",
            name="ck_buses_brand_length",
        ),
    )


class BusSeat(Base):
    __tablename__ = "bus_seats"

    id = Column(Integer, primary_key=True, index=True)
    bus_id = Column(
        Integer,
        ForeignKey("buses.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    seat_number = Column(Integer, nullable=False)
    floor = Column(Integer, nullable=False, default=1)
    is_active = Column(Boolean, nullable=False, default=True)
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

    bus = relationship("Bus", back_populates="seats")

    __table_args__ = (
        UniqueConstraint(
            "bus_id",
            "seat_number",
            name="uq_bus_seats_bus_seat_number",
        ),
        CheckConstraint(
            "seat_number >= 1 AND seat_number <= 64",
            name="ck_bus_seats_seat_number_range",
        ),
        CheckConstraint(
            "floor IN (1, 2)",
            name="ck_bus_seats_floor_valid",
        ),
    )
