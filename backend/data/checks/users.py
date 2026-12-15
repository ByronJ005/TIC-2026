"""Comprueba el rol y la pertenencia de los administradores de la muestra local."""
import argparse

from sqlalchemy.orm import Session

from src.core.permissions import require_own_cooperativa, require_role
from src.models import UserRole
from src.repositories.cooperativa_repository import CooperativaRepository
from src.repositories.user_repository import UserRepository
from ..catalogs.users import BASE_USERS, COOP_ADMINS
from ..support.read_only import read_only_session


def verify_users(db: Session, *, strict: bool = False) -> None:
    users = UserRepository(db)
    companies = CooperativaRepository(db)
    problems = []
    for account in BASE_USERS + COOP_ADMINS:
        user = users.get_by_email(account.email)
        label = account.company or account.last_name
        if not user or not user.is_active or UserRole.PASAJERO not in user.roles:
            problems.append(f"{label} (cuenta, estado o roles)")
            continue
        if account.role not in user.roles:
            issue = f"{account.first_name} {label} sin {account.role.value}"
            if strict or account.company or account.role == UserRole.ADMIN_GENERAL:
                problems.append(issue)
            else:
                print("Diferencia con los roles iniciales:", issue)
            continue
        if account.company:
            company = companies.get_by_lower_name(account.company)
            if not company or not company.is_active or user.cooperativa_id != company.id:
                problems.append(f"{label} (asignación)")
                continue
            require_role(UserRole.ADMIN_COOPERATIVA)(user)
            require_own_cooperativa(user)(company.id)
    if problems:
        raise ValueError("Revisar " + ", ".join(problems))
    print(f"Verificadas {len(BASE_USERS)} cuentas base y {len(COOP_ADMINS)} administradores asociados.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--strict", action="store_true", help="Exigir también los roles iniciales opcionales")
    args = parser.parse_args()
    with read_only_session() as session:
        verify_users(session, strict=args.strict)
