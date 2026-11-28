from decimal import Decimal
from sqlalchemy.orm import Session
from src.core.pricing import CENT_QUANT
from src.repositories.terminal_parameters_repository import TerminalParametersRepository
from src.schemas.pricing_schemas import (
    NationalFareResponse,
    TerminalFeeResponse,
    TerminalParametersResponse,
)


class TerminalParametersService:
    """Read-only service exposing normative national fares and terminal fees."""

    def __init__(self, db: Session):
        self.repository = TerminalParametersRepository(db)

    def get_parameters(self) -> TerminalParametersResponse:
        self.repository.ensure_seeded_if_empty()
        national = self.repository.list_national_fares()
        fees = self.repository.list_terminal_fees()
        return TerminalParametersResponse(
            national_fares=[
                NationalFareResponse(
                    id=n.id,
                    code=n.code,
                    name=n.name,
                    discount_percentage=Decimal(str(n.discount_percentage)).quantize(CENT_QUANT),
                    legal_basis=n.legal_basis,
                    legal_url=n.legal_url,
                    secondary_legal_url=n.secondary_legal_url,
                )
                for n in national
            ],
            terminal_fees=[
                TerminalFeeResponse(
                    id=f.id,
                    code=f.code,
                    name=f.name,
                    passenger_group=f.passenger_group,
                    amount=Decimal(str(f.amount)).quantize(CENT_QUANT),
                    legal_basis=f.legal_basis,
                    legal_url=f.legal_url,
                    notes=f.notes,
                )
                for f in fees
            ],
        )
