from decimal import Decimal
from typing import List
from sqlalchemy.orm import Session
from src.models.pricing import NationalFare, TerminalFee

NATIONAL_FARES_LEGAL_BASIS = (
    "Art. 48 de la Ley Orgánica de Transporte Terrestre, Tránsito y Seguridad Vial "
    "y Art. 46 de su Reglamento General"
)
LOTTTSV_URL = (
    "https://www.registrocivil.gob.ec/wp-content/uploads/2015/04/"
    "PUBLICO%20LEY%20ORGANICA%20DE%20TRANSPORTE%20TERRESTRE%20TRANSITO%20Y%20SEGURIDAD%20VIAL.pdf"
)
REGLAMENTO_URL = (
    "https://www.gob.ec/sites/default/files/regulations/2019-12/"
    "REGLAMENTO_A_LA_LEY_DE_TRANSPORTE_TERRESTRE_TRANSITO_Y_SEGURIDAD_VIAL.pdf"
)
TERMINAL_FEE_LEGAL_BASIS = "Art. 42 de la Ordenanza Municipal 0017-2020 del Cantón Loja"
ORDENANZA_URL = "https://www.loja.gob.ec/files/documentos/2020-07/ordenanza_no_0017.pdf"
TERMINAL_FEE_NOTES = (
    "Tasa informativa cobrada directamente al pasajero al ingresar al área de embarque; "
    "no se suma al precio de las reservas ni aplica a rutas que no utilizan el terminal."
)


class TerminalParametersRepository:
    """Read-only repository for normative national fares and terminal fees."""

    def __init__(self, db: Session):
        self.db = db

    def ensure_seeded_if_empty(self) -> None:
        has_national = self.db.query(NationalFare.id).first() is not None
        if not has_national:
            self.db.add_all(
                [
                    NationalFare(
                        code="TERCERA_EDAD",
                        name="Tercera Edad",
                        discount_percentage=Decimal("50.00"),
                        legal_basis=NATIONAL_FARES_LEGAL_BASIS,
                        legal_url=REGLAMENTO_URL,
                        secondary_legal_url=LOTTTSV_URL,
                        display_order=1,
                    ),
                    NationalFare(
                        code="DISCAPACIDAD",
                        name="Persona con Discapacidad",
                        discount_percentage=Decimal("50.00"),
                        legal_basis=NATIONAL_FARES_LEGAL_BASIS,
                        legal_url=REGLAMENTO_URL,
                        secondary_legal_url=LOTTTSV_URL,
                        display_order=2,
                    ),
                    NationalFare(
                        code="ESTUDIANTE",
                        name="Estudiantes",
                        discount_percentage=Decimal("50.00"),
                        legal_basis=NATIONAL_FARES_LEGAL_BASIS,
                        legal_url=REGLAMENTO_URL,
                        secondary_legal_url=LOTTTSV_URL,
                        display_order=3,
                    ),
                    NationalFare(
                        code="MENOR_EDAD",
                        name="Menores de Edad",
                        discount_percentage=Decimal("50.00"),
                        legal_basis=NATIONAL_FARES_LEGAL_BASIS,
                        legal_url=REGLAMENTO_URL,
                        secondary_legal_url=LOTTTSV_URL,
                        display_order=4,
                    ),
                ]
            )
            self.db.commit()

        has_fees = self.db.query(TerminalFee.id).first() is not None
        if not has_fees:
            self.db.add_all(
                [
                    TerminalFee(
                        code="INGRESO_GENERAL",
                        name="Tasa de ingreso al andén de salida - Terminal Terrestre Reina de El Cisne de Loja",
                        passenger_group="Pasajeros generales",
                        amount=Decimal("0.10"),
                        legal_basis=TERMINAL_FEE_LEGAL_BASIS,
                        legal_url=ORDENANZA_URL,
                        notes=TERMINAL_FEE_NOTES,
                        display_order=1,
                    ),
                    TerminalFee(
                        code="INGRESO_EXONERADO",
                        name="Tasa de ingreso al andén de salida - Terminal Terrestre Reina de El Cisne de Loja",
                        passenger_group="Pasajeros con exoneración del 50%",
                        amount=Decimal("0.05"),
                        legal_basis=TERMINAL_FEE_LEGAL_BASIS,
                        legal_url=ORDENANZA_URL,
                        notes=TERMINAL_FEE_NOTES,
                        display_order=2,
                    ),
                ]
            )
            self.db.commit()

    def list_national_fares(self) -> List[NationalFare]:
        return self.db.query(NationalFare).order_by(NationalFare.display_order.asc()).all()

    def list_terminal_fees(self) -> List[TerminalFee]:
        return self.db.query(TerminalFee).order_by(TerminalFee.display_order.asc()).all()
