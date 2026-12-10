from typing import List, Optional

from sqlalchemy import delete
from sqlalchemy.orm import Session

from src.models.trip import TripSeat


class TripSeatRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_by_trip(self, trip_id: int) -> List[TripSeat]:
        return (
            self.db.query(TripSeat)
            .filter(TripSeat.trip_id == trip_id)
            .order_by(TripSeat.seat_number.asc())
            .all()
        )

    def get_by_trip_and_number(
        self,
        trip_id: int,
        seat_number: int,
    ) -> Optional[TripSeat]:
        return (
            self.db.query(TripSeat)
            .filter(
                TripSeat.trip_id == trip_id,
                TripSeat.seat_number == seat_number,
            )
            .first()
        )

    def delete_all_for_trip(self, trip_id: int) -> None:
        self.db.execute(delete(TripSeat).where(TripSeat.trip_id == trip_id))
        self.db.flush()

    def bulk_add(self, seats: List[TripSeat]) -> List[TripSeat]:
        self.db.add_all(seats)
        self.db.flush()
        return seats
