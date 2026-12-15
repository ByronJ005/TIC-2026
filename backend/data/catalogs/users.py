"""Identidades locales. Nunca incluir contraseñas en el catálogo."""
from dataclasses import dataclass
from src.models.user import DocumentType, UserRole
from .loja_catalog import NAMBIJA, OPERATORS, SANTA, YANTZAZA


@dataclass(frozen=True)
class Account:
    first_name: str
    last_name: str
    email: str
    document_number: str
    role: UserRole
    company: str | None = None
    document_type: DocumentType = DocumentType.CEDULA


def generate_cedula(prefix_province: str, sequence: int) -> str:
    """Generates a valid Ecuadorian cedula using modulo-10 algorithm."""
    base = f"{prefix_province}{sequence:07d}"
    coefficients = [2, 1, 2, 1, 2, 1, 2, 1, 2]
    total = 0
    for digit_char, coef in zip(base, coefficients):
        val = int(digit_char) * coef
        if val >= 10:
            val -= 9
        total += val
    check_digit = (10 - (total % 10)) % 10
    return f"{base}{check_digit}"


BASE_USERS = (
    Account("Byron", "AJC", "byronajc50201@hotmail.com", generate_cedula("11", 46098), UserRole.ADMIN_GENERAL),
    Account("Admin", "Cooperativa", "admin.coop@terminal.com",
            generate_cedula("17", 10001), UserRole.ADMIN_COOPERATIVA),
    Account("Secretaria", "Cooperativa", "secretaria.coop@terminal.com",
            generate_cedula("17", 10002), UserRole.SECRETARIA_COOPERATIVA),
    Account("Pasajero", "Prueba", "pasajero.test@terminal.com",
            generate_cedula("17", 10003), UserRole.PASAJERO),
    Account("Admin", "Pasajero", "admin.pasajero@terminal.com",
            generate_cedula("17", 10004), UserRole.ADMIN_COOPERATIVA),
    Account("Carlos", "Suing", "carlos.suing@terminal.com",
            generate_cedula("17", 10005), UserRole.PASAJERO),
    Account("Maria", "Secretaria", "maria.secretaria@terminal.com",
            generate_cedula("17", 10006), UserRole.SECRETARIA_COOPERATIVA),
)

COOP_ADMINS = (
    Account("Administrador", "Nambija", "admin.nambija@example.com", "BYDEMO20265",
            UserRole.ADMIN_COOPERATIVA, OPERATORS[NAMBIJA], DocumentType.PASAPORTE),
    Account("Administrador", "Santa", "admin.santa@example.com", "BYDEMO20266",
            UserRole.ADMIN_COOPERATIVA, OPERATORS[SANTA], DocumentType.PASAPORTE),
    Account("Administrador", "Yantzaza", "admin.yantzaza@example.com", "BYDEMO20267",
            UserRole.ADMIN_COOPERATIVA, OPERATORS[YANTZAZA], DocumentType.PASAPORTE),
)
