"""Desde backend, ejecutar python -m data.seed_users."""
from getpass import getpass

from sqlalchemy.orm import Session

from src.core.config import settings
from src.core.database import engine
from src.core.security import hash_password
from src.models import User, UserRole
from src.repositories.cooperativa_repository import CooperativaRepository
from src.repositories.user_repository import UserRepository
from src.schemas.validators import validate_password_format

from .catalogs.users import Account, BASE_USERS, COOP_ADMINS


def initial_password() -> str:
    secret = settings.SEED_USER_PASSWORD
    value = secret.get_secret_value() if secret else ""
    if not value:
        value = getpass("Contraseña inicial para las cuentas nuevas de prueba: ")
    if not validate_password_format(value):
        raise ValueError("Use al menos 8 caracteres, mayúscula, minúscula y número")
    return value


def seed_accounts(db: Session, accounts: tuple[Account, ...]) -> tuple[int, int, int]:
    users = UserRepository(db)
    companies = CooperativaRepository(db)
    pending: list[tuple[Account, int | None]] = []
    existing = skipped = 0
    for account in accounts:
        company = companies.get_by_lower_name(account.company) if account.company else None
        if account.company and (company is None or not company.is_active):
            print(f"Pendiente por cooperativa ausente o inactiva: {account.company}")
            skipped += 1
            continue
        current = users.get_by_email(account.email)
        if current:
            if company and (current.cooperativa_id != company.id or not current.is_active
                            or current.document_number != account.document_number
                            or current.document_type != account.document_type
                            or not {account.role, UserRole.PASAJERO}.issubset(current.roles)):
                raise ValueError(f"Revisar la cuenta existente de {company.name}")
            existing += 1
            continue
        if users.get_by_document(account.document_type, account.document_number):
            raise ValueError(f"Documento ocupado para la cuenta de prueba {account.last_name}")
        pending.append((account, company.id if company else None))

    if pending:
        password = initial_password()
        for account, company_id in pending:
            user = User(first_name=account.first_name, last_name=account.last_name,
                        email=account.email, document_type=account.document_type,
                        document_number=account.document_number, cooperativa_id=company_id,
                        hashed_password=hash_password(password), is_active=True)
            user.roles = list(dict.fromkeys((account.role, UserRole.PASAJERO)))
            users.create(user)
    return len(pending), existing, skipped


def seed() -> None:
    if engine.url.host not in {"localhost", "127.0.0.1"}:
        raise ValueError("El seed de usuarios requiere PostgreSQL local")
    with engine.begin() as connection:
        with Session(bind=connection, join_transaction_mode="create_savepoint") as db:
            created, existing, skipped = seed_accounts(db, BASE_USERS + COOP_ADMINS)
    print(f"Cuentas creadas: {created}. Existentes: {existing}. Pendientes: {skipped}.")


if __name__ == "__main__":
    seed()
