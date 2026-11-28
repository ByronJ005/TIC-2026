from typing import List, Optional
from sqlalchemy import func
from sqlalchemy.orm import Session
from src.models.pricing import CooperativaFare


class CooperativaFareRepository:
    def __init__(self, db: Session):
        self.db = db

    def list_by_cooperativa(self, cooperativa_id: int) -> List[CooperativaFare]:
        return (
            self.db.query(CooperativaFare)
            .filter(CooperativaFare.cooperativa_id == cooperativa_id)
            .order_by(CooperativaFare.created_at.desc(), CooperativaFare.id.desc())
            .all()
        )

    def get_by_id(self, fare_id: int) -> Optional[CooperativaFare]:
        return self.db.query(CooperativaFare).filter(CooperativaFare.id == fare_id).first()

    def get_by_id_for_update(self, fare_id: int) -> Optional[CooperativaFare]:
        return (
            self.db.query(CooperativaFare)
            .filter(CooperativaFare.id == fare_id)
            .with_for_update()
            .first()
        )

    def exists_name_in_cooperativa(
        self,
        cooperativa_id: int,
        normalized_name: str,
        exclude_id: Optional[int] = None,
    ) -> bool:
        q = self.db.query(CooperativaFare.id).filter(
            CooperativaFare.cooperativa_id == cooperativa_id,
            func.lower(CooperativaFare.name) == normalized_name.lower(),
        )
        if exclude_id is not None:
            q = q.filter(CooperativaFare.id != exclude_id)
        return q.first() is not None

    def add(self, fare: CooperativaFare) -> None:
        self.db.add(fare)
        self.db.flush()
