from typing import Iterable, List, Optional, Sequence, Tuple
from sqlalchemy import String, cast, func, or_
from sqlalchemy.orm import Session

from src.models.bus import Bus, BusSeat


class BusRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_by_cooperativa(
        self,
        cooperativa_id: int,
        search: Optional[str] = None,
        status: Optional[str] = None,
        bus_type: Optional[str] = None,
        offset: int = 0,
        limit: Optional[int] = None,
    ) -> Tuple[List[Bus], int]:
        query = self.db.query(Bus).filter(Bus.cooperativa_id == cooperativa_id)

        if search and search.strip():
            term = search.strip()
            upper_term = term.upper()
            query = query.filter(
                or_(
                    cast(Bus.bus_number, String).like(f"%{term}%"),
                    func.upper(Bus.plate).like(f"%{upper_term}%"),
                )
            )

        if status and status.strip():
            query = query.filter(Bus.status == status.strip())

        if bus_type and bus_type.strip():
            query = query.filter(Bus.bus_type == bus_type.strip())

        total = query.count()
        ordered = query.order_by(Bus.bus_number.asc(), Bus.id.asc()).offset(max(0, offset))
        if limit is not None:
            ordered = ordered.limit(limit)

        return ordered.all(), total

    def get_by_id(self, bus_id: int) -> Optional[Bus]:
        return self.db.query(Bus).filter(Bus.id == bus_id).first()

    def get_by_id_for_update(self, bus_id: int) -> Optional[Bus]:
        return (
            self.db.query(Bus)
            .filter(Bus.id == bus_id)
            .with_for_update()
            .first()
        )

    def exists_bus_number_in_cooperativa(
        self,
        cooperativa_id: int,
        bus_number: int,
        exclude_id: Optional[int] = None,
    ) -> bool:
        query = self.db.query(Bus.id).filter(
            Bus.cooperativa_id == cooperativa_id,
            Bus.bus_number == bus_number,
        )
        if exclude_id is not None:
            query = query.filter(Bus.id != exclude_id)
        return query.first() is not None

    def exists_plate(
        self,
        normalized_plate: str,
        exclude_id: Optional[int] = None,
    ) -> bool:
        query = self.db.query(Bus.id).filter(
            func.upper(Bus.plate) == normalized_plate.upper()
        )
        if exclude_id is not None:
            query = query.filter(Bus.id != exclude_id)
        return query.first() is not None

    def find_existing_bus_numbers(
        self,
        cooperativa_id: int,
        bus_numbers: Iterable[int],
    ) -> set[int]:
        numbers = list(set(bus_numbers))
        if not numbers:
            return set()
        rows = (
            self.db.query(Bus.bus_number)
            .filter(
                Bus.cooperativa_id == cooperativa_id,
                Bus.bus_number.in_(numbers),
            )
            .all()
        )
        return {row[0] for row in rows}

    def find_existing_plates(self, normalized_plates: Iterable[str]) -> set[str]:
        plates = [p.upper() for p in set(normalized_plates)]
        if not plates:
            return set()
        rows = (
            self.db.query(func.upper(Bus.plate))
            .filter(func.upper(Bus.plate).in_(plates))
            .all()
        )
        return {row[0] for row in rows}

    def add(self, bus: Bus) -> Bus:
        self.db.add(bus)
        self.db.flush()
        return bus

    def add_all(self, buses: Sequence[Bus]) -> None:
        self.db.add_all(list(buses))
        self.db.flush()


class BusSeatRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_by_bus(self, bus_id: int) -> List[BusSeat]:
        return (
            self.db.query(BusSeat)
            .filter(BusSeat.bus_id == bus_id)
            .order_by(BusSeat.seat_number.asc())
            .all()
        )

    def get_by_bus_and_number_for_update(
        self,
        bus_id: int,
        seat_number: int,
    ) -> Optional[BusSeat]:
        return (
            self.db.query(BusSeat)
            .filter(
                BusSeat.bus_id == bus_id,
                BusSeat.seat_number == seat_number,
            )
            .with_for_update()
            .first()
        )

    def add_all(self, seats: Sequence[BusSeat]) -> None:
        if not seats:
            return
        self.db.add_all(list(seats))
        self.db.flush()

    def delete_seats(self, seats: Sequence[BusSeat]) -> None:
        for seat in seats:
            self.db.delete(seat)
        if seats:
            self.db.flush()
