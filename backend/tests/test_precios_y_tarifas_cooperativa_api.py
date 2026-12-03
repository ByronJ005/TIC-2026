from decimal import Decimal
import pytest

from src.core.permissions import CODE_COOPERATIVA_ASIGNADA_INACTIVA
from src.core.security import create_access_token, hash_password
from src.models.audit_log import AuditLog
from src.models.cooperativa import Cooperativa
from src.models.locality import Locality
from src.models.route import CooperativaGeneralRoute, Route
from src.models.user import DocumentType, User, UserRole
from src.repositories.user_repository import UserRepository


def make_user(db, email: str, doc: str, roles: list[UserRole], coop_id: int | None = None) -> User:
    u = User(
        document_type=DocumentType.CEDULA,
        document_number=doc,
        first_name="Admin",
        last_name="Coop",
        email=email,
        hashed_password=hash_password("Pass1234"),
        cooperativa_id=coop_id,
        is_active=True,
    )
    u.roles = roles
    return UserRepository(db).create(u)


def make_loc(db, name: str) -> Locality:
    loc = Locality(name=name, is_active=True)
    db.add(loc)
    db.commit()
    db.refresh(loc)
    return loc


@pytest.fixture
def coop_scenario(db_session):
    coop_a = Cooperativa(name="Coop Loja", ruc="1104609829001", is_active=True)
    coop_b = Cooperativa(name="Coop Cariamanga", ruc="0928923075001", is_active=True)
    db_session.add_all([coop_a, coop_b])
    db_session.commit()
    db_session.refresh(coop_a)
    db_session.refresh(coop_b)

    admin_a = make_user(
        db_session,
        "admin.a@coop.ec",
        "1104609829",
        [UserRole.ADMIN_COOPERATIVA, UserRole.PASAJERO],
        coop_id=coop_a.id,
    )
    admin_b = make_user(
        db_session,
        "admin.b@coop.ec",
        "0928923075",
        [UserRole.ADMIN_COOPERATIVA, UserRole.PASAJERO],
        coop_id=coop_b.id,
    )

    loja = make_loc(db_session, "Loja")
    catamayo = make_loc(db_session, "Catamayo")
    vilcabamba = make_loc(db_session, "Vilcabamba")
    cariamanga = make_loc(db_session, "Cariamanga")

    gen_adopted = Route(
        cooperativa_id=None,
        origin_id=loja.id,
        destination_id=catamayo.id,
        name="Loja - Catamayo",
        distance_km=Decimal("36.00"),
        estimated_time_minutes=45,
        current_price=Decimal("1.25"),
        is_active=True,
    )
    gen_unadopted = Route(
        cooperativa_id=None,
        origin_id=catamayo.id,
        destination_id=loja.id,
        name="Catamayo - Loja",
        distance_km=Decimal("36.00"),
        estimated_time_minutes=45,
        current_price=Decimal("1.25"),
        is_active=True,
    )
    spec_a1 = Route(
        cooperativa_id=coop_a.id,
        origin_id=loja.id,
        destination_id=vilcabamba.id,
        name="Loja - Vilcabamba",
        distance_km=Decimal("42.00"),
        estimated_time_minutes=55,
        current_price=None,
        is_active=True,
    )
    spec_a2 = Route(
        cooperativa_id=coop_a.id,
        origin_id=vilcabamba.id,
        destination_id=loja.id,
        name="Vilcabamba - Loja",
        distance_km=Decimal("42.00"),
        estimated_time_minutes=55,
        current_price=Decimal("2.00"),
        is_active=True,
    )
    spec_b = Route(
        cooperativa_id=coop_b.id,
        origin_id=loja.id,
        destination_id=cariamanga.id,
        name="Loja - Cariamanga",
        distance_km=Decimal("108.00"),
        estimated_time_minutes=150,
        current_price=Decimal("4.00"),
        is_active=True,
    )
    db_session.add_all([gen_adopted, gen_unadopted, spec_a1, spec_a2, spec_b])
    db_session.commit()

    adoption = CooperativaGeneralRoute(
        cooperativa_id=coop_a.id,
        route_id=gen_adopted.id,
        is_active=True,
    )
    db_session.add(adoption)
    db_session.commit()

    return {
        "coop_a": coop_a,
        "coop_b": coop_b,
        "headers_a": {"Authorization": f"Bearer {create_access_token(subject=admin_a.id)}"},
        "headers_b": {"Authorization": f"Bearer {create_access_token(subject=admin_b.id)}"},
        "gen_adopted": gen_adopted,
        "gen_unadopted": gen_unadopted,
        "spec_a1": spec_a1,
        "spec_a2": spec_a2,
        "spec_b": spec_b,
    }


def test_ca112_ca113_coop_route_pricing_and_isolation(client, db_session, coop_scenario):
    headers_a = coop_scenario["headers_a"]

    # CA-112: Adopted general routes visible in read-only with history
    adopted_res = client.get("/api/v1/precios-cooperativa/generales", headers=headers_a)
    assert adopted_res.status_code == 200
    assert len(adopted_res.json()) == 1
    assert Decimal(adopted_res.json()[0]["current_price"]) == Decimal("1.25")

    adopted_hist = client.get(
        f"/api/v1/precios-cooperativa/generales/{coop_scenario['gen_adopted'].id}/historial",
        headers=headers_a,
    )
    assert adopted_hist.status_code == 200

    # Unadopted general route history -> 403
    unadopted_hist = client.get(
        f"/api/v1/precios-cooperativa/generales/{coop_scenario['gen_unadopted'].id}/historial",
        headers=headers_a,
    )
    assert unadopted_hist.status_code == 403

    # Attempting to edit adopted general route price -> 403
    edit_gen = client.put(
        f"/api/v1/precios-cooperativa/rutas/{coop_scenario['gen_adopted'].id}/precio",
        json={"price": "2.00"},
        headers=headers_a,
    )
    assert edit_gen.status_code == 403

    # Attempting to edit or view history of another cooperative's route -> 403
    edit_other = client.put(
        f"/api/v1/precios-cooperativa/rutas/{coop_scenario['spec_b'].id}/precio",
        json={"price": "5.00"},
        headers=headers_a,
    )
    assert edit_other.status_code == 403

    hist_other = client.get(
        f"/api/v1/precios-cooperativa/rutas/{coop_scenario['spec_b'].id}/historial",
        headers=headers_a,
    )
    assert hist_other.status_code == 403

    # CA-113: Set fixed price $2.50 on spec_a1, then bulk +10% on Coop A
    fix_res = client.put(
        f"/api/v1/precios-cooperativa/rutas/{coop_scenario['spec_a1'].id}/precio",
        json={"price": "2.50"},
        headers=headers_a,
    )
    assert fix_res.status_code == 200
    assert Decimal(fix_res.json()["current_price"]) == Decimal("2.50")

    prev = client.post(
        "/api/v1/precios-cooperativa/ajuste/vista-previa",
        json={"percentage": "10"},
        headers=headers_a,
    )
    assert prev.status_code == 200
    p_body = prev.json()
    assert len(p_body["rows"]) == 2

    conf = client.post(
        "/api/v1/precios-cooperativa/ajuste/confirmar",
        json={
            "percentage": "10",
            "operation_id": p_body["operation_id"],
            "version": p_body["version"],
        },
        headers=headers_a,
    )
    assert conf.status_code == 200
    assert conf.json()["applied_count"] == 2

    # Verify Coop B and General Routes were NOT modified
    db_session.refresh(coop_scenario["spec_b"])
    db_session.refresh(coop_scenario["gen_adopted"])
    assert Decimal(str(coop_scenario["spec_b"].current_price)) == Decimal("4.00")
    assert Decimal(str(coop_scenario["gen_adopted"].current_price)) == Decimal("1.25")

    # Coop B has no reversible adjustment, while Coop A has its +10% adjustment reversible
    rev_b = client.get("/api/v1/precios-cooperativa/ajuste/ultimo-reversible", headers=coop_scenario["headers_b"])
    assert rev_b.status_code == 200
    assert rev_b.json()["has_reversible"] is False

    rev_a = client.get("/api/v1/precios-cooperativa/ajuste/ultimo-reversible", headers=headers_a)
    assert rev_a.status_code == 200
    assert rev_a.json()["has_reversible"] is True

    # Manually edit spec_a1 to $3.00 -> partial rollback restores spec_a2 ($2.20 -> $2.00) and omits spec_a1
    client.put(
        f"/api/v1/precios-cooperativa/rutas/{coop_scenario['spec_a1'].id}/precio",
        json={"price": "3.00"},
        headers=headers_a,
    )
    rb_prev = client.post("/api/v1/precios-cooperativa/ajuste/reversion/vista-previa", headers=headers_a)
    assert rb_prev.status_code == 200
    rb_data = rb_prev.json()
    assert rb_data["restorable_count"] == 1
    assert rb_data["omitted_modified_count"] == 1

    rb_conf = client.post(
        "/api/v1/precios-cooperativa/ajuste/reversion/confirmar",
        json={
            "target_operation_id": rb_data["target_operation_id"],
            "revert_operation_id": rb_data["revert_operation_id"],
            "version": rb_data["version"],
        },
        headers=headers_a,
    )
    assert rb_conf.status_code == 200
    assert rb_conf.json()["restored_count"] == 1
    db_session.refresh(coop_scenario["spec_a1"])
    db_session.refresh(coop_scenario["spec_a2"])
    assert Decimal(str(coop_scenario["spec_a1"].current_price)) == Decimal("3.00")
    assert Decimal(str(coop_scenario["spec_a2"].current_price)) == Decimal("2.00")


def test_ca114_to_ca120_cooperativa_fares_crud_uniqueness_and_isolation(
    client, db_session, coop_scenario
):
    headers_a = coop_scenario["headers_a"]
    headers_b = coop_scenario["headers_b"]

    # CA-114: Terminal parameters accessible in read-only for ADMIN_COOPERATIVA
    params = client.get("/api/v1/parametros-tarifarios", headers=headers_a)
    assert params.status_code == 200
    assert len(params.json()["national_fares"]) == 4

    # CA-115: Create DESCUENTO fare
    create_desc = client.post(
        "/api/v1/tarifas-cooperativa",
        json={
            "name": "Convenio Universitario",
            "adjustment_type": "DESCUENTO",
            "percentage": "15",
            "requires_verification": True,
            "conditions": "Presentar carné estudiantil vigente",
        },
        headers=headers_a,
    )
    assert create_desc.status_code == 201
    d_body = create_desc.json()
    assert d_body["formatted_percentage"] == "-15%"
    assert Decimal(d_body["signed_percentage"]) == Decimal("-15.00")
    assert d_body["requires_verification"] is True
    assert d_body["is_active"] is True

    # CA-116: Create RECARGO fare (Servicio VIP)
    create_vip = client.post(
        "/api/v1/tarifas-cooperativa",
        json={
            "name": "Servicio VIP",
            "adjustment_type": "RECARGO",
            "percentage": "25",
            "requires_verification": False,
        },
        headers=headers_a,
    )
    assert create_vip.status_code == 201
    vip_body = create_vip.json()
    assert vip_body["formatted_percentage"] == "+25%"
    assert Decimal(vip_body["signed_percentage"]) == Decimal("25.00")

    # CA-117: Invalid percentage ranges
    bad_desc = client.post(
        "/api/v1/tarifas-cooperativa",
        json={"name": "Invalida", "adjustment_type": "DESCUENTO", "percentage": "101"},
        headers=headers_a,
    )
    assert bad_desc.status_code == 422
    assert "El porcentaje de descuento debe estar entre 1% y 100%" in str(bad_desc.json())

    bad_rec = client.post(
        "/api/v1/tarifas-cooperativa",
        json={"name": "Invalida 2", "adjustment_type": "RECARGO", "percentage": "201"},
        headers=headers_a,
    )
    assert bad_rec.status_code == 422
    assert "El porcentaje de recargo debe estar entre 1% y 200%" in str(bad_rec.json())

    # CA-118: Duplicate name in same cooperative (case-insensitive & whitespace) -> 409
    dup_res = client.post(
        "/api/v1/tarifas-cooperativa",
        json={"name": "  servicio   vip ", "adjustment_type": "RECARGO", "percentage": "20"},
        headers=headers_a,
    )
    assert dup_res.status_code == 409
    assert "Ya existe una tarifa con este nombre en su cooperativa" in dup_res.json()["detail"]

    # CA-119: Same name in a DIFFERENT cooperative succeeds -> 201
    other_coop_vip = client.post(
        "/api/v1/tarifas-cooperativa",
        json={"name": "Servicio VIP", "adjustment_type": "RECARGO", "percentage": "30"},
        headers=headers_b,
    )
    assert other_coop_vip.status_code == 201

    # Cross-cooperative modification -> 403
    cross_edit = client.put(
        f"/api/v1/tarifas-cooperativa/{vip_body['id']}",
        json={"name": "Hack VIP", "adjustment_type": "RECARGO", "percentage": "10"},
        headers=headers_b,
    )
    assert cross_edit.status_code == 403

    # No DELETE endpoint exists
    del_res = client.delete(f"/api/v1/tarifas-cooperativa/{vip_body['id']}", headers=headers_a)
    assert del_res.status_code == 405

    # CA-120: Edit, deactivate (name remains reserved!), and reactivate
    upd_res = client.put(
        f"/api/v1/tarifas-cooperativa/{vip_body['id']}",
        json={
            "name": "Servicio VIP",
            "adjustment_type": "RECARGO",
            "percentage": "30",
            "requires_verification": False,
            "conditions": "Bus piso y medio",
        },
        headers=headers_a,
    )
    assert upd_res.status_code == 200
    assert upd_res.json()["formatted_percentage"] == "+30%"

    deact_res = client.patch(
        f"/api/v1/tarifas-cooperativa/{vip_body['id']}/estado",
        json={"is_active": False},
        headers=headers_a,
    )
    assert deact_res.status_code == 200
    assert deact_res.json()["is_active"] is False

    # Name remains reserved even while inactive
    dup_inactive = client.post(
        "/api/v1/tarifas-cooperativa",
        json={"name": "servicio vip", "adjustment_type": "RECARGO", "percentage": "15"},
        headers=headers_a,
    )
    assert dup_inactive.status_code == 409

    react_res = client.patch(
        f"/api/v1/tarifas-cooperativa/{vip_body['id']}/estado",
        json={"is_active": True},
        headers=headers_a,
    )
    assert react_res.status_code == 200
    assert react_res.json()["is_active"] is True

    audits = (
        db_session.query(AuditLog)
        .filter(AuditLog.module == "PRECIOS_TARIFAS", AuditLog.entity == "COOPERATIVA_FARE")
        .all()
    )
    assert len(audits) >= 5


def test_ca121_deactivated_cooperative_allows_readonly_and_blocks_writes(
    client, db_session, coop_scenario
):
    coop_a = coop_scenario["coop_a"]
    headers_a = coop_scenario["headers_a"]

    # Deactivate cooperative A
    coop_a.is_active = False
    db_session.commit()

    # Context endpoint returns cooperativa_is_active = False
    ctx = client.get("/api/v1/precios-cooperativa/contexto", headers=headers_a)
    assert ctx.status_code == 200
    assert ctx.json()["cooperativa_is_active"] is False

    # Read endpoints remain accessible (200 OK)
    assert client.get("/api/v1/precios-cooperativa/generales", headers=headers_a).status_code == 200
    assert client.get("/api/v1/precios-cooperativa/rutas", headers=headers_a).status_code == 200
    assert client.get("/api/v1/tarifas-cooperativa", headers=headers_a).status_code == 200

    # Write endpoints return 403 with COOPERATIVA_ASIGNADA_INACTIVA
    write_price = client.put(
        f"/api/v1/precios-cooperativa/rutas/{coop_scenario['spec_a2'].id}/precio",
        json={"price": "3.00"},
        headers=headers_a,
    )
    assert write_price.status_code == 403
    assert write_price.json()["detail"]["code"] == CODE_COOPERATIVA_ASIGNADA_INACTIVA

    write_fare = client.post(
        "/api/v1/tarifas-cooperativa",
        json={"name": "Nueva", "adjustment_type": "DESCUENTO", "percentage": "10"},
        headers=headers_a,
    )
    assert write_fare.status_code == 403
    assert write_fare.json()["detail"]["code"] == CODE_COOPERATIVA_ASIGNADA_INACTIVA
