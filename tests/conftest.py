import os
from datetime import date, time
from decimal import Decimal

import app.models  # noqa: F401
import pytest
from app.core.config import get_settings
from app.core.database import Base, get_db
from app.core.security import create_access_token, hash_password
from app.main import app
from app.modules.auth.models import User, UserRole
from app.modules.fleet.models import Machine, Operator, ToolItem
from app.modules.master.models import (
    Farmer,
    FarmerGroup,
    Field,
    GroupRate,
    Service,
    ServiceRequirement,
    Village,
)
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, text
from sqlalchemy.orm import sessionmaker

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    get_settings().test_database_url,
)

test_engine = create_engine(TEST_DATABASE_URL, pool_pre_ping=True, pool_size=20, max_overflow=40)
TestingSessionLocal = sessionmaker(
    bind=test_engine, autocommit=False, autoflush=False, expire_on_commit=False
)


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    """Ensure btree_gist, sequence, and clean schema exist on real PostgreSQL."""
    with test_engine.begin() as conn:
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
        Base.metadata.drop_all(bind=conn)
        Base.metadata.create_all(bind=conn)
    yield
    with test_engine.begin() as conn:
        Base.metadata.drop_all(bind=conn)
        conn.execute(text("DROP SEQUENCE IF EXISTS invoice_number_seq"))


@pytest.fixture(autouse=True)
def clean_tables():
    """Truncate all tables before each test for isolation."""
    table_names = [t.name for t in reversed(Base.metadata.sorted_tables)]
    with test_engine.begin() as conn:
        if table_names:
            conn.execute(text(f"TRUNCATE TABLE {', '.join(table_names)} RESTART IDENTITY CASCADE"))
        conn.execute(text("ALTER SEQUENCE invoice_number_seq RESTART WITH 1"))
    yield


@pytest.fixture()
def db_session():
    session = TestingSessionLocal()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(db_session):
    def override_get_db():
        db = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as c:
        yield c
    app.dependency_overrides.clear()


@pytest.fixture()
def seed_base(db_session):
    """Minimal base fixture with staff, village, services, machines, operator, tools, farmer."""
    pw = hash_password("Passw0rd!")
    owner = User(
        role=UserRole.OWNER.value,
        name="Owner",
        phone="+919900000001",
        email="owner@dharti.test",
        password_hash=pw,
        language="en",
    )
    manager = User(
        role=UserRole.MANAGER.value,
        name="Manager",
        phone="+919900000002",
        email="manager@dharti.test",
        password_hash=pw,
        language="en",
    )
    mechanic = User(
        role=UserRole.MECHANIC.value,
        name="Mechanic",
        phone="+919900000003",
        email="mechanic@dharti.test",
        password_hash=pw,
        language="hi",
    )
    op_user = User(
        role=UserRole.OPERATOR.value,
        name="Ravi Operator",
        phone="+919900000010",
        language="hi",
    )
    farmer_user = User(
        role=UserRole.FARMER.value,
        name="Ramesh Farmer",
        phone="+919900000100",
        language="hi",
    )
    db_session.add_all([owner, manager, mechanic, op_user, farmer_user])
    db_session.flush()

    village = Village(
        name="Sanwer",
        district="Indore",
        lat=Decimal("22.977600"),
        lng=Decimal("75.829200"),
        bigha_to_acre=Decimal("0.6250"),
    )
    db_session.add(village)
    db_session.flush()

    farmer = Farmer(
        user_id=farmer_user.id,
        village_id=village.id,
        created_via="phone",
    )
    db_session.add(farmer)
    db_session.flush()

    group = FarmerGroup(name="Sanwer Group", village_id=village.id, sarpanch_farmer_id=farmer.id)
    db_session.add(group)
    db_session.flush()

    svc_rot = Service(
        code="tractor_rotavator",
        name="Tractor + Rotavator",
        billing_basis="hour",
        rate=Decimal("1000.00"),
        throughput_acres_per_hour=Decimal("1.00"),
        needs_operator=True,
    )
    svc_rot.requirements = [
        ServiceRequirement(machine_type="tractor", qty=1),
        ServiceRequirement(machine_type="rotavator", qty=1),
    ]
    svc_seed = Service(
        code="seed_drill",
        name="Seed Drill",
        billing_basis="acre",
        rate=Decimal("900.00"),
        throughput_acres_per_hour=Decimal("2.00"),
        needs_operator=True,
    )
    svc_seed.requirements = [
        ServiceRequirement(machine_type="tractor", qty=1),
        ServiceRequirement(machine_type="seed_drill", qty=1),
    ]
    svc_combine = Service(
        code="combine_harvester",
        name="Combine Harvester",
        billing_basis="acre",
        rate=Decimal("2000.00"),
        throughput_acres_per_hour=Decimal("2.50"),
        needs_operator=True,
    )
    svc_combine.requirements = [ServiceRequirement(machine_type="combine_harvester", qty=1)]
    svc_straw = Service(
        code="straw_reaper",
        name="Straw Reaper",
        billing_basis="acre",
        rate=Decimal("800.00"),
        throughput_acres_per_hour=Decimal("2.00"),
        needs_operator=True,
    )
    svc_straw.requirements = [
        ServiceRequirement(machine_type="tractor", qty=1),
        ServiceRequirement(machine_type="straw_reaper", qty=1),
    ]
    db_session.add_all([svc_rot, svc_seed, svc_combine, svc_straw])
    db_session.flush()

    db_session.add(GroupRate(group_id=group.id, service_id=svc_rot.id, rate=Decimal("850.00")))

    tr1 = Machine(code="TR-01", type="tractor", status="available", engine_hours=Decimal("100.00"))
    rt1 = Machine(code="RT-01", type="rotavator", status="available", engine_hours=Decimal("50.00"))
    sd1 = Machine(
        code="SD-01", type="seed_drill", status="available", engine_hours=Decimal("20.00")
    )
    ch1 = Machine(
        code="CH-01", type="combine_harvester", status="available", engine_hours=Decimal("200.00")
    )
    sr1 = Machine(
        code="SR-01", type="straw_reaper", status="available", engine_hours=Decimal("40.00")
    )
    db_session.add_all([tr1, rt1, sd1, ch1, sr1])

    operator = Operator(
        user_id=op_user.id,
        skills=["tractor", "rotavator", "seed_drill", "combine_harvester", "straw_reaper"],
        hourly_rate=Decimal("150.00"),
        shift_start=time(6, 0),
        shift_end=time(20, 0),
        works_days=[0, 1, 2, 3, 4, 5, 6],
        is_active=True,
    )
    db_session.add(operator)

    tool = ToolItem(code="SP-01", type="sprayer", condition="good", status="in_store")
    db_session.add(tool)

    field = Field(
        farmer_id=farmer.id,
        village_id=village.id,
        name="North Plot",
        area_acres=Decimal("4.0000"),
        entered_value=Decimal("4.0000"),
        entered_unit="acre",
        crop="soybean",
    )
    db_session.add(field)
    db_session.commit()

    return {
        "owner": owner,
        "manager": manager,
        "mechanic": mechanic,
        "op_user": op_user,
        "operator": operator,
        "farmer_user": farmer_user,
        "farmer": farmer,
        "group": group,
        "village": village,
        "field": field,
        "services": {
            "rotavator": svc_rot,
            "seed_drill": svc_seed,
            "combine": svc_combine,
            "straw_reaper": svc_straw,
        },
        "machines": {
            "tractor": tr1,
            "rotavator": rt1,
            "seed_drill": sd1,
            "combine": ch1,
            "straw": sr1,
        },
        "tool": tool,
        "tokens": {
            "owner": create_access_token(owner.id, owner.role),
            "manager": create_access_token(manager.id, manager.role),
            "mechanic": create_access_token(mechanic.id, mechanic.role),
            "operator": create_access_token(op_user.id, op_user.role),
            "farmer": create_access_token(farmer_user.id, farmer_user.role),
        },
        "req_date": date(2026, 12, 22),
    }


def auth_header(token: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {token}"}
