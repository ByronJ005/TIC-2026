from typing import Dict, List, Optional, Tuple
from sqlalchemy.orm import Session, joinedload, selectinload
from src.models.cooperativa import Cooperativa
from src.models.pricing import PriceAdjustmentOperation, RoutePriceHistory
from src.models.route import CooperativaGeneralRoute, Route


class RoutePriceRepository:
    def __init__(self, db: Session):
        self.db = db

    def get_route_by_id(self, route_id: int) -> Optional[Route]:
        return (
            self.db.query(Route)
            .options(
                joinedload(Route.origin),
                joinedload(Route.destination),
                joinedload(Route.cooperativa),
            )
            .filter(Route.id == route_id)
            .first()
        )

    def get_route_for_update(self, route_id: int) -> Optional[Route]:
        return (
            self.db.query(Route)
            .options(
                selectinload(Route.origin),
                selectinload(Route.destination),
            )
            .filter(Route.id == route_id)
            .with_for_update()
            .first()
        )

    def list_routes_by_scope(
        self,
        cooperativa_id: Optional[int] = None,
        origin_id: Optional[int] = None,
        destination_id: Optional[int] = None,
        is_active: Optional[bool] = None,
        has_price: Optional[bool] = None,
    ) -> List[Route]:
        q = self.db.query(Route).options(
            joinedload(Route.origin),
            joinedload(Route.destination),
        )
        if cooperativa_id is None:
            q = q.filter(Route.cooperativa_id.is_(None))
        else:
            q = q.filter(Route.cooperativa_id == cooperativa_id)

        if origin_id is not None:
            q = q.filter(Route.origin_id == origin_id)
        if destination_id is not None:
            q = q.filter(Route.destination_id == destination_id)
        if is_active is not None:
            q = q.filter(Route.is_active == is_active)
        if has_price is True:
            q = q.filter(Route.current_price.isnot(None))
        elif has_price is False:
            q = q.filter(Route.current_price.is_(None))

        return q.order_by(Route.name.asc(), Route.id.asc()).all()

    def list_all_scope_routes(self, cooperativa_id: Optional[int] = None) -> List[Route]:
        q = self.db.query(Route).options(
            joinedload(Route.origin),
            joinedload(Route.destination),
            joinedload(Route.cooperativa),
        )
        # When cooperativa_id is None (ADMIN_GENERAL bulk adjustment), include all terminal routes
        # (both general and cooperative specific); when set, restrict to that cooperative.
        if cooperativa_id is not None:
            q = q.filter(Route.cooperativa_id == cooperativa_id)
        return q.order_by(Route.id.asc()).all()

    def list_all_scope_routes_for_update(self, cooperativa_id: Optional[int] = None) -> List[Route]:
        q = self.db.query(Route).options(
            selectinload(Route.origin),
            selectinload(Route.destination),
            selectinload(Route.cooperativa),
        )
        if cooperativa_id is not None:
            q = q.filter(Route.cooperativa_id == cooperativa_id)
        return q.order_by(Route.id.asc()).with_for_update().all()

    def list_adopted_general_routes(self, cooperativa_id: int) -> List[CooperativaGeneralRoute]:
        return (
            self.db.query(CooperativaGeneralRoute)
            .options(
                joinedload(CooperativaGeneralRoute.route).joinedload(Route.origin),
                joinedload(CooperativaGeneralRoute.route).joinedload(Route.destination),
            )
            .filter(CooperativaGeneralRoute.cooperativa_id == cooperativa_id)
            .order_by(CooperativaGeneralRoute.created_at.desc(), CooperativaGeneralRoute.id.desc())
            .all()
        )

    def is_general_route_adopted_by(self, cooperativa_id: int, route_id: int) -> bool:
        return (
            self.db.query(CooperativaGeneralRoute.id)
            .filter(
                CooperativaGeneralRoute.cooperativa_id == cooperativa_id,
                CooperativaGeneralRoute.route_id == route_id,
            )
            .first()
            is not None
        )

    def list_specific_routes_grouped_by_cooperativa(self) -> List[Tuple[Cooperativa, List[Route]]]:
        routes = (
            self.db.query(Route)
            .options(
                joinedload(Route.origin),
                joinedload(Route.destination),
                joinedload(Route.cooperativa),
            )
            .filter(Route.cooperativa_id.isnot(None))
            .order_by(Route.cooperativa_id.asc(), Route.name.asc(), Route.id.asc())
            .all()
        )
        grouped: Dict[int, Tuple[Cooperativa, List[Route]]] = {}
        for route in routes:
            if route.cooperativa_id not in grouped:
                grouped[route.cooperativa_id] = (route.cooperativa, [])
            grouped[route.cooperativa_id][1].append(route)
        return sorted(grouped.values(), key=lambda pair: pair[0].name.lower())

    def list_history_by_route(self, route_id: int) -> List[RoutePriceHistory]:
        return (
            self.db.query(RoutePriceHistory)
            .options(joinedload(RoutePriceHistory.changed_by_user))
            .filter(RoutePriceHistory.route_id == route_id)
            .order_by(RoutePriceHistory.created_at.desc(), RoutePriceHistory.id.desc())
            .all()
        )

    def operation_exists(self, operation_id: str) -> bool:
        return (
            self.db.query(PriceAdjustmentOperation.id)
            .filter(PriceAdjustmentOperation.operation_id == operation_id)
            .first()
            is not None
        )

    def revert_operation_exists(self, revert_operation_id: str) -> bool:
        return (
            self.db.query(PriceAdjustmentOperation.id)
            .filter(PriceAdjustmentOperation.revert_operation_id == revert_operation_id)
            .first()
            is not None
        )

    def get_latest_operation_for_scope(
        self,
        scope: str,
        cooperativa_id: Optional[int] = None,
        for_update: bool = False,
    ) -> Optional[PriceAdjustmentOperation]:
        q = self.db.query(PriceAdjustmentOperation).filter(
            PriceAdjustmentOperation.scope == scope
        )
        if cooperativa_id is None:
            q = q.filter(PriceAdjustmentOperation.cooperativa_id.is_(None))
        else:
            q = q.filter(PriceAdjustmentOperation.cooperativa_id == cooperativa_id)

        q = q.order_by(
            PriceAdjustmentOperation.created_at.desc(),
            PriceAdjustmentOperation.id.desc(),
        )
        if for_update:
            q = q.with_for_update()
        return q.first()

    def list_operation_history_entries(self, operation_id: str) -> List[RoutePriceHistory]:
        return (
            self.db.query(RoutePriceHistory)
            .filter(RoutePriceHistory.operation_id == operation_id)
            .order_by(RoutePriceHistory.route_id.asc(), RoutePriceHistory.id.asc())
            .all()
        )

    def get_routes_by_ids(
        self,
        route_ids: List[int],
        for_update: bool = False,
    ) -> List[Route]:
        if not route_ids:
            return []
        q = (
            self.db.query(Route)
            .options(
                selectinload(Route.origin),
                selectinload(Route.destination),
                selectinload(Route.cooperativa),
            )
            .filter(Route.id.in_(route_ids))
            .order_by(Route.id.asc())
        )
        if for_update:
            q = q.with_for_update()
        return q.all()

    def get_latest_history_by_route_ids(
        self,
        route_ids: List[int],
    ) -> Dict[int, RoutePriceHistory]:
        if not route_ids:
            return {}
        entries = (
            self.db.query(RoutePriceHistory)
            .filter(RoutePriceHistory.route_id.in_(route_ids))
            .order_by(
                RoutePriceHistory.route_id.asc(),
                RoutePriceHistory.created_at.desc(),
                RoutePriceHistory.id.desc(),
            )
            .all()
        )
        latest_by_route: Dict[int, RoutePriceHistory] = {}
        for entry in entries:
            if entry.route_id not in latest_by_route:
                latest_by_route[entry.route_id] = entry
        return latest_by_route

    def add_history(self, entry: RoutePriceHistory) -> None:
        self.db.add(entry)

    def add_operation(self, operation: PriceAdjustmentOperation) -> None:
        self.db.add(operation)
        self.db.flush()
