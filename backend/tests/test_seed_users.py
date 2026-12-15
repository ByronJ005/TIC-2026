import secrets

import pytest

from data import seed_users
from data.catalogs.users import BASE_USERS, COOP_ADMINS
from data.checks.users import verify_users
from src.core.security import verify_password
from src.models import Cooperativa, User, UserRole
from src.repositories.user_repository import UserRepository


def test_initial_and_repeated_load(db_session, monkeypatch):
    password = secrets.token_urlsafe(20) + "aB7"
    monkeypatch.setattr(seed_users, "initial_password", lambda: password)
    accounts = BASE_USERS + COOP_ADMINS
    assert seed_users.seed_accounts(db_session, accounts) == (7, 0, 3)
    for index, account in enumerate(COOP_ADMINS, 50):
        db_session.add(Cooperativa(id=index, name=account.company, ruc=str(index).zfill(13)))
    db_session.commit()
    assert seed_users.seed_accounts(db_session, accounts) == (3, 7, 0)
    verify_users(db_session, strict=True)
    users = UserRepository(db_session)
    for index, account in enumerate(COOP_ADMINS, 50):
        user = users.get_by_email(account.email)
        assert user.cooperativa_id == index
        assert set(user.roles) == {UserRole.PASAJERO, UserRole.ADMIN_COOPERATIVA}
        assert verify_password(password, user.hashed_password)

    original = users.get_by_email(BASE_USERS[-1].email)
    original.roles = [UserRole.PASAJERO]
    db_session.commit()
    monkeypatch.setattr(seed_users, "initial_password", lambda: pytest.fail("No requiere clave"))
    assert seed_users.seed_accounts(db_session, accounts) == (0, 10, 0)
    assert db_session.query(User).count() == 10
    assert list(original.roles) == [UserRole.PASAJERO]
    with pytest.raises(ValueError, match="SECRETARIA_COOPERATIVA"):
        verify_users(db_session, strict=True)


def test_wrong_cooperative_does_not_reassign(db_session, monkeypatch):
    account = COOP_ADMINS[0]
    db_session.add(Cooperativa(name=account.company, ruc="0000000000001"))
    db_session.commit()
    monkeypatch.setattr(seed_users, "initial_password", lambda: secrets.token_urlsafe(20))
    seed_users.seed_accounts(db_session, (account,))
    user = UserRepository(db_session).get_by_email(account.email)
    user.cooperativa_id = None
    db_session.commit()
    with pytest.raises(ValueError, match="Revisar la cuenta"):
        seed_users.seed_accounts(db_session, (account,))
    assert user.cooperativa_id is None
