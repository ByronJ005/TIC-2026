from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    func,
)
from sqlalchemy.orm import relationship
from src.core.database import Base


class RoutePriceHistory(Base):
    __tablename__ = "route_price_history"

    id = Column(Integer, primary_key=True, index=True)
    route_id = Column(
        Integer,
        ForeignKey("routes.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    previous_price = Column(Numeric(5, 2), nullable=True)
    new_price = Column(Numeric(5, 2), nullable=False)
    change_type = Column(String(20), nullable=False)
    percentage = Column(Numeric(6, 2), nullable=True)
    reason = Column(String(150), nullable=True)
    operation_id = Column(String(64), nullable=True, index=True)
    changed_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    route = relationship("Route", back_populates="price_history")
    changed_by_user = relationship("User", lazy="joined")

    __table_args__ = (
        CheckConstraint(
            "change_type IN ('FIJO', 'PORCENTAJE', 'REVERSION')",
            name="ck_route_price_history_change_type",
        ),
        CheckConstraint(
            "new_price >= 0.35 AND new_price <= 99.95 "
            "AND ABS(new_price * 100 - ROUND(new_price * 100)) < 0.0001 "
            "AND (CAST(ROUND(new_price * 100) AS INTEGER) % 5) = 0",
            name="ck_route_price_history_new_price_valid",
        ),
        Index(
            "ix_route_price_history_route_created",
            route_id,
            created_at.desc(),
        ),
    )


class PriceAdjustmentOperation(Base):
    __tablename__ = "price_adjustment_operations"

    id = Column(Integer, primary_key=True, index=True)
    operation_id = Column(String(64), nullable=False, unique=True, index=True)
    scope = Column(String(20), nullable=False)
    cooperativa_id = Column(
        Integer,
        ForeignKey("cooperatives.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    percentage = Column(Numeric(6, 2), nullable=False)
    affected_routes = Column(Integer, nullable=False)
    reason = Column(String(150), nullable=True)
    created_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    reverted_at = Column(DateTime(timezone=True), nullable=True)
    reverted_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    revert_reason = Column(String(150), nullable=True)
    revert_operation_id = Column(String(64), nullable=True, unique=True, index=True)

    cooperativa = relationship("Cooperativa")
    created_by_user = relationship(
        "User",
        foreign_keys=[created_by_user_id],
        lazy="selectin",
    )
    reverted_by_user = relationship(
        "User",
        foreign_keys=[reverted_by_user_id],
        lazy="selectin",
    )

    __table_args__ = (
        CheckConstraint(
            "scope IN ('GENERAL', 'COOPERATIVA')",
            name="ck_price_adj_ops_scope",
        ),
        CheckConstraint(
            "affected_routes >= 1",
            name="ck_price_adj_ops_affected_positive",
        ),
    )


class NationalFare(Base):
    __tablename__ = "national_fares"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(40), nullable=False, unique=True, index=True)
    name = Column(String(100), nullable=False)
    discount_percentage = Column(Numeric(5, 2), nullable=False)
    legal_basis = Column(String(350), nullable=False)
    legal_url = Column(String(500), nullable=True)
    secondary_legal_url = Column(String(500), nullable=True)
    display_order = Column(Integer, nullable=False, default=1)


class TerminalFee(Base):
    __tablename__ = "terminal_fees"

    id = Column(Integer, primary_key=True, index=True)
    code = Column(String(40), nullable=False, unique=True, index=True)
    name = Column(String(150), nullable=False)
    passenger_group = Column(String(120), nullable=False)
    amount = Column(Numeric(5, 2), nullable=False)
    legal_basis = Column(String(350), nullable=False)
    legal_url = Column(String(500), nullable=True)
    notes = Column(String(350), nullable=True)
    display_order = Column(Integer, nullable=False, default=1)


class CooperativaFare(Base):
    __tablename__ = "cooperativa_fares"

    id = Column(Integer, primary_key=True, index=True)
    cooperativa_id = Column(
        Integer,
        ForeignKey("cooperatives.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = Column(String(80), nullable=False)
    adjustment_type = Column(String(20), nullable=False)
    percentage = Column(Numeric(5, 2), nullable=False)
    requires_verification = Column(Boolean, nullable=False, default=False)
    conditions = Column(String(200), nullable=True)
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

    cooperativa = relationship("Cooperativa")

    __table_args__ = (
        Index(
            "uq_cooperativa_fares_coop_lower_name",
            cooperativa_id,
            func.lower(name),
            unique=True,
        ),
        CheckConstraint(
            "length(trim(name)) >= 1",
            name="ck_cooperativa_fares_name_min_length",
        ),
        CheckConstraint(
            "(adjustment_type = 'DESCUENTO' AND percentage >= 1 AND percentage <= 100) "
            "OR (adjustment_type = 'RECARGO' AND percentage >= 1 AND percentage <= 200)",
            name="ck_cooperativa_fares_type_percentage",
        ),
    )
