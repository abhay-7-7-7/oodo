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
from sqlalchemy import create_engine, event, text
from sqlalchemy.orm import sessionmaker

TEST_DATABASE_URL = os.environ.get(
    "TEST_DATABASE_URL",
    get_settings().test_database_url,
)

test_engine = create_engine(
    TEST_DATABASE_URL,
    pool_pre_ping=True,
    pool_size=5,
    max_overflow=5,
    connect_args={"prepare_threshold": None},
)

if "dharti_test" in TEST_DATABASE_URL and "search_path" not in TEST_DATABASE_URL:

    @event.listens_for(test_engine, "connect")
    def _set_test_search_path(dbapi_connection, _connection_record) -> None:
        with dbapi_connection.cursor() as cur:
            cur.execute("SET search_path TO dharti_test, public, extensions")


TestingSessionLocal = sessionmaker(
    bind=test_engine, autocommit=False, autoflush=False, expire_on_commit=False
)


def _assert_safe_test_schema(conn) -> None:
    db_name, schema_name = conn.execute(text("SELECT current_database(), current_schema()")).one()
    if db_name == "postgres" and schema_name == "public":
        raise RuntimeError(
            "Refusing to run destructive tests against Supabase's shared 'public' schema. "
            "Configure TEST_DATABASE_URL to use the 'dharti_test' schema."
        )


@pytest.fixture(scope="session", autouse=True)
def setup_test_db():
    """Run Alembic migrations inside the isolated test schema on real PostgreSQL."""
    from alembic import command
    from alembic.config import Config

    with test_engine.begin() as conn:
        _assert_safe_test_schema(conn)
        conn.execute(text("CREATE EXTENSION IF NOT EXISTS btree_gist"))
        alembic_cfg = Config("alembic.ini")
        alembic_cfg.attributes["connection"] = conn
        command.upgrade(alembic_cfg, "head")
    yield


@pytest.fixture(autouse=True)
def clean_tables():
    """Truncate all tables before each test for isolation."""
    table_names = [t.name for t in reversed(Base.metadata.sorted_tables)]
    with test_engine.begin() as conn:
        _assert_safe_test_schema(conn)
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

    tr1 = Machine(
        code="TR-01",
        type="tractor",
        status="available",
        engine_hours=Decimal("100.00"),
        current_village_id=village.id,
    )
    rt1 = Machine(
        code="RT-01",
        type="rotavator",
        status="available",
        engine_hours=Decimal("50.00"),
        current_village_id=village.id,
    )
    sd1 = Machine(
        code="SD-01",
        type="seed_drill",
        status="available",
        engine_hours=Decimal("20.00"),
        current_village_id=village.id,
    )
    ch1 = Machine(
        code="CH-01",
        type="combine_harvester",
        status="available",
        engine_hours=Decimal("200.00"),
        current_village_id=village.id,
    )
    sr1 = Machine(
        code="SR-01",
        type="straw_reaper",
        status="available",
        engine_hours=Decimal("40.00"),
        current_village_id=village.id,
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


@pytest.fixture()
def geo_fixture(db_session, seed_base):
    """Add Depot, Village B (35 min tractor travel from A), Village C, roads, and speed profiles.

    Math for tractor (18 km/h):
      A <-> B: 8.75 km, village_road (1.2), rain 1.0
               => (8.75 / 18) * 60 * 1.2 * 1.0 = 35.0 minutes!
      Combine (12 km/h):
               => (8.75 / 12) * 60 * 1.2 * 1.0 = 52.5 minutes!
    """
    from app.modules.geo.graph import get_matrix_cache
    from app.modules.geo.models import Depot, GeoSetting, SpeedProfile, VillageRoad

    village_a = seed_base["village"]
    village_b = Village(
        name="Depalpur",
        district="Indore",
        lat=Decimal("22.851100"),
        lng=Decimal("75.545300"),
        bigha_to_acre=Decimal("0.6250"),
    )
    village_c = Village(
        name="Hatod",
        district="Indore",
        lat=Decimal("22.796600"),
        lng=Decimal("75.736400"),
        bigha_to_acre=Decimal("0.6250"),
    )
    db_session.add_all([village_b, village_c])
    db_session.flush()

    depot = Depot(
        name="Dharti Yard",
        village_id=village_a.id,
        lat=village_a.lat,
        lng=village_a.lng,
    )
    db_session.add(depot)

    for mtype, speed in [
        ("tractor", "18.00"),
        ("rotavator", "18.00"),
        ("seed_drill", "18.00"),
        ("straw_reaper", "18.00"),
        ("combine_harvester", "12.00"),
        ("service_vehicle", "35.00"),
    ]:
        db_session.add(SpeedProfile(machine_type=mtype, speed_kmph=Decimal(speed)))

    db_session.add(GeoSetting(key="rain_multiplier", value=1.0))
    db_session.add(
        GeoSetting(
            key="road_type_factors",
            value={
                "kachha": 1.5,
                "village_road": 1.2,
                "district_road": 1.0,
                "state_highway": 0.8,
            },
        )
    )

    a_id, b_id = (
        (village_a.id, village_b.id)
        if village_a.id < village_b.id
        else (village_b.id, village_a.id)
    )
    a2_id, c_id = (
        (village_a.id, village_c.id)
        if village_a.id < village_c.id
        else (village_c.id, village_a.id)
    )
    b2_id, c2_id = (
        (village_b.id, village_c.id)
        if village_b.id < village_c.id
        else (village_c.id, village_b.id)
    )

    db_session.add_all(
        [
            VillageRoad(
                village_a_id=a_id,
                village_b_id=b_id,
                distance_km=Decimal("8.750"),
                road_type="village_road",
            ),
            VillageRoad(
                village_a_id=a2_id,
                village_b_id=c_id,
                distance_km=Decimal("6.000"),
                road_type="district_road",
            ),
            VillageRoad(
                village_a_id=b2_id,
                village_b_id=c2_id,
                distance_km=Decimal("9.000"),
                road_type="district_road",
            ),
        ]
    )

    field_b = Field(
        farmer_id=seed_base["farmer"].id,
        village_id=village_b.id,
        name="Plot B",
        area_acres=Decimal("1.0000"),
        entered_value=Decimal("1.0000"),
        entered_unit="acre",
        crop="soybean",
    )
    field_c = Field(
        farmer_id=seed_base["farmer"].id,
        village_id=village_c.id,
        name="Plot C",
        area_acres=Decimal("1.0000"),
        entered_value=Decimal("1.0000"),
        entered_unit="acre",
        crop="wheat",
    )
    seed_base["field"].area_acres = Decimal("1.0000")
    db_session.add_all([field_b, field_c])
    db_session.commit()

    get_matrix_cache().rebuild(db_session, commit=True)

    return {
        **seed_base,
        "village_a": village_a,
        "village_b": village_b,
        "village_c": village_c,
        "depot": depot,
        "field_a": seed_base["field"],
        "field_b": field_b,
        "field_c": field_c,
    }
