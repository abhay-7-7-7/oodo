"""Pure Hypothesis & unit tests for FieldProof algorithms (no DB / FastAPI imports)."""

from __future__ import annotations

import math
from datetime import UTC, datetime
from decimal import Decimal

import pytest
from app.algorithms.billing_rules import NO_GST_NOTE, compute_billing
from app.algorithms.evidence_flags import FlagEvalInputs, evaluate_evidence_flags
from app.algorithms.geo_math import haversine_km
from app.algorithms.hashchain import GENESIS_HASH, chain_hash, verify_chain
from app.algorithms.merkle import EMPTY_ROOT, build_tree, verify_proof
from app.algorithms.polygon import (
    ACRE_M2,
    is_simple_polygon,
    polygon_area_acres,
    project_to_local_xy,
)
from hypothesis import given, settings
from hypothesis import strategies as st
from shapely.geometry import Polygon as ShapelyPolygon


def _make_chain(payloads: list[dict]) -> list[dict]:
    entries: list[dict] = []
    prev = GENESIS_HASH
    for p in payloads:
        h = chain_hash(prev, p)
        entries.append({"prev_hash": prev, "hash": h, "payload": p})
        prev = h
    return entries


@given(
    st.lists(
        st.dictionaries(
            st.text(min_size=1, max_size=8, alphabet="abcdef0123"),
            st.one_of(st.integers(-1000, 1000), st.text(max_size=12)),
            min_size=1,
            max_size=4,
        ),
        min_size=1,
        max_size=12,
    ),
    st.data(),
)
@settings(max_examples=40)
def test_hashchain_tamper_detection_and_insertion_order(payloads, data):
    entries = _make_chain(payloads)
    ok, broken = verify_chain(entries)
    assert ok is True
    assert broken is None

    # Shuffling out-of-order entries fails unless payload+prev happen to align (impossible here)
    if len(entries) >= 2:
        swapped = list(entries)
        swapped[0], swapped[1] = swapped[1], swapped[0]
        ok_swap, broken_swap = verify_chain(swapped)
        assert ok_swap is False
        assert broken_swap == 0

    # Altering any entry's payload breaks verification right at that index
    idx = data.draw(st.integers(min_value=0, max_value=len(entries) - 1))
    tampered = [dict(e, payload=dict(e["payload"])) for e in entries]
    tampered[idx]["payload"]["__tamper__"] = "x"
    ok_t, broken_t = verify_chain(tampered)
    assert ok_t is False
    assert broken_t == idx


def test_canonical_json_handles_decimal_and_datetime():
    from dataclasses import dataclass
    from datetime import date
    from uuid import UUID

    @dataclass
    class Pt:
        x: int
        u: UUID

    uid = UUID("11111111-1111-1111-1111-111111111111")
    p1 = {
        "dt": datetime(2026, 12, 19, 10, 0, tzinfo=UTC),
        "d": date(2026, 12, 19),
        "amt": Decimal("1254.40"),
        "s": {"b", "a"},
        "pt": Pt(x=1, u=uid),
        "flt": 1.5,
    }
    p2 = {
        "amt": Decimal("1254.40"),
        "pt": Pt(x=1, u=uid),
        "flt": 1.5,
        "s": {"a", "b"},
        "d": date(2026, 12, 19),
        "dt": datetime(2026, 12, 19, 10, 0),
    }
    assert chain_hash(GENESIS_HASH, p1) == chain_hash(GENESIS_HASH, p2)
    assert verify_chain([]) == (True, None)
    entries = _make_chain([{"a": 1}])
    bad = [{"prev_hash": "1" * 64, "hash": entries[0]["hash"], "payload": {"a": 1}}]
    assert verify_chain(bad) == (False, 0)


@given(st.lists(st.text(min_size=1, max_size=64), min_size=1, max_size=30), st.data())
@settings(max_examples=50)
def test_merkle_proofs_property(leaves, data):
    tree = build_tree(leaves)
    idx = data.draw(st.integers(min_value=0, max_value=len(leaves) - 1))
    proof = tree.proof(idx)
    assert verify_proof(leaves[idx], proof, tree.root) is True
    # Changed leaf fails
    assert verify_proof(leaves[idx] + "!", proof, tree.root) is False
    # Changed root fails
    bad_root = ("f" if tree.root[0] != "f" else "0") + tree.root[1:]
    assert verify_proof(leaves[idx], proof, bad_root) is False


def test_merkle_empty_and_single():
    empty = build_tree([])
    assert empty.root == EMPTY_ROOT
    single = build_tree(["abc"])
    assert verify_proof("abc", single.proof(0), single.root) is True
    assert verify_proof("def", single.proof(0), single.root) is False


@given(
    w_m=st.floats(min_value=30.0, max_value=400.0),
    h_m=st.floats(min_value=30.0, max_value=400.0),
    angle_deg=st.floats(min_value=0.0, max_value=360.0),
    d_lng=st.floats(min_value=-0.1, max_value=0.1),
)
@settings(max_examples=40)
def test_polygon_area_matches_shapely_and_is_invariant(w_m, h_m, angle_deg, d_lng):
    base_lat, base_lng = 22.85, 75.55
    theta = math.radians(angle_deg)
    cos_lat = math.cos(math.radians(base_lat))
    rect_m = [(-w_m / 2, -h_m / 2), (w_m / 2, -h_m / 2), (w_m / 2, h_m / 2), (-w_m / 2, h_m / 2)]

    def _to_latlng(pts_m, shift_lng=0.0):
        out = []
        for x, y in pts_m:
            rx = x * math.cos(theta) - y * math.sin(theta)
            ry = x * math.sin(theta) + y * math.cos(theta)
            lat = base_lat + math.degrees(ry / 6371000.0)
            lng = base_lng + shift_lng + math.degrees(rx / (6371000.0 * cos_lat))
            out.append({"lat": lat, "lng": lng})
        return out

    poly_a = _to_latlng(rect_m, 0.0)
    poly_b = _to_latlng(rect_m, d_lng)

    acres_a = polygon_area_acres(poly_a)
    acres_b = polygon_area_acres(poly_b)
    expected_acres = (w_m * h_m) / ACRE_M2

    assert abs(acres_a - expected_acres) / expected_acres < 0.005
    assert abs(acres_a - acres_b) / acres_a < 1e-6

    xy = project_to_local_xy(poly_a)
    assert is_simple_polygon(xy) is True
    shapely_area = ShapelyPolygon(xy).area / ACRE_M2
    assert abs(acres_a - shapely_area) / shapely_area < 0.005


def test_polygon_rejects_bowtie_too_few_and_oversized():
    # Bowtie self-intersection
    bowtie = [
        {"lat": 22.850, "lng": 75.550},
        {"lat": 22.851, "lng": 75.551},
        {"lat": 22.851, "lng": 75.550},
        {"lat": 22.850, "lng": 75.551},
    ]
    with pytest.raises(ValueError, match="self-intersect"):
        polygon_area_acres(bowtie)

    with pytest.raises(ValueError, match="at least 4 points"):
        polygon_area_acres(bowtie[:3])

    oversized = [
        {"lat": 22.80, "lng": 75.50},
        {"lat": 22.80, "lng": 75.60},
        {"lat": 22.86, "lng": 75.60},
        {"lat": 22.86, "lng": 75.50},
    ]
    with pytest.raises(ValueError, match="5.0 km"):
        polygon_area_acres(oversized)

    # Auto-closed triangle (4 points with repeated endpoint) works with tuple points
    closed_tri = [(22.850, 75.550), (22.851, 75.550), (22.851, 75.551), (22.850, 75.550)]
    assert polygon_area_acres(closed_tri) > 0.0

    # Bad coordinates, invalid point shape, duplicate points
    with pytest.raises(ValueError, match="Invalid coordinates"):
        polygon_area_acres([(95.0, 75.0), (22.85, 75.5), (22.86, 75.5), (22.86, 75.51)])
    with pytest.raises(ValueError, match="Boundary point"):
        polygon_area_acres(["bad", "bad", "bad", "bad"])
    with pytest.raises(ValueError, match="distinct vertices"):
        polygon_area_acres([(22.85, 75.55)] * 4)
    assert is_simple_polygon([(0.0, 0.0), (1.0, 0.0)]) is False
    # Collinear overlapping segment
    assert is_simple_polygon([(0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (1.0, 0.0)]) is False


def test_geo_math_haversine_known_distance():
    d = haversine_km(22.7179, 75.8333, 22.7179, 75.8333)
    assert d == 0.0
    d2 = haversine_km(22.7179, 75.8333, 22.9763, 75.8276)
    assert 25.0 < d2 < 32.0


def test_billing_rules_exact_decimal_and_half_up():
    # Rotavator: 1254.4 - 1250.0 = 4.4h - 0.5h stuck = 3.9h * 1000 = 3900.00
    c1 = compute_billing(
        service_code="tractor_rotavator",
        service_name="Tractor + Rotavator",
        billing_basis="hour",
        verified_hours=Decimal("3.90"),
        verified_acres=Decimal("4.00"),
        rate=Decimal("1000.00"),
        unbillable_downtime_hours=Decimal("0.50"),
        start_meter=Decimal("1250.00"),
        end_meter=Decimal("1254.40"),
    )
    assert c1.total == Decimal("3900.00")
    assert c1.tax == Decimal("0.00")
    assert c1.note == NO_GST_NOTE

    # Seed drill by acre with group rate override
    c2 = compute_billing(
        service_code="seed_drill",
        service_name="Seed Drill",
        billing_basis="acre",
        verified_hours=Decimal("2.00"),
        verified_acres=Decimal("3.555"),
        rate=Decimal("900.00"),
        group_rate=Decimal("820.00"),
    )
    # 3.555 rounded half-up to 3.56 * 820.00 = 2919.20
    assert c2.lines[0].qty == Decimal("3.56")
    assert c2.total == Decimal("2919.20")
    assert "(group rate)" in c2.lines[0].description

    # Hour basis fallback without meters & day basis
    c3 = compute_billing(
        service_code="tractor_rotavator",
        service_name="Tractor + Rotavator",
        billing_basis="hour",
        verified_hours=Decimal("2.50"),
        verified_acres=Decimal("2.00"),
        rate=Decimal("1000.00"),
    )
    assert c3.total == Decimal("2500.00")
    c4 = compute_billing(
        service_code="small_tools",
        service_name="Small Tools",
        billing_basis="day",
        verified_hours=Decimal("0"),
        verified_acres=Decimal("0"),
        rate=Decimal("300.00"),
    )
    assert c4.total == Decimal("300.00")


def test_evidence_flags_deterministic_and_thresholds():
    base = FlagEvalInputs(
        billing_basis="hour",
        start_meter=Decimal("100.0"),
        end_meter=Decimal("102.0"),
        reported_area_acres=Decimal("2.0"),
        field_area_acres=Decimal("2.0"),
        service_throughput_acres_per_hour=Decimal("1.0"),
        machine_last_verified_end_meter=Decimal("100.2"),  # diff 0.2 <= 0.3 OK
        elapsed_clock_hours=2.0,
        unbillable_downtime_hours=0.0,
        gps_area_acres=2.0,
        distance_to_field_km=0.5,
        gps_present=True,
        max_gps_accuracy_m=15.0,
        clock_skew_seconds=30.0,
        evidence_categories=("field_after", "meter_start"),
        duplicate_photo_count=0,
    )
    assert evaluate_evidence_flags(base) == []

    noisy = FlagEvalInputs(
        billing_basis="hour",
        start_meter=Decimal("105.0"),
        end_meter=Decimal("110.0"),
        reported_area_acres=Decimal("12.0"),
        field_area_acres=Decimal("5.0"),
        service_throughput_acres_per_hour=Decimal("1.0"),
        machine_last_verified_end_meter=Decimal("100.0"),
        elapsed_clock_hours=2.0,
        unbillable_downtime_hours=0.0,
        gps_area_acres=5.0,
        distance_to_field_km=7.5,
        gps_present=True,
        max_gps_accuracy_m=80.0,
        clock_skew_seconds=1200.0,
        evidence_categories=("other",),
        duplicate_photo_count=1,
    )
    flags = evaluate_evidence_flags(noisy)
    codes = {f.code: f.severity for f in flags}
    assert codes["MISSING_REQUIRED_PHOTO"] == "critical"
    assert codes["PHOTO_DUPLICATE"] == "critical"
    assert codes["AREA_VS_GPS"] == "critical"
    assert codes["GPS_OUTSIDE_FIELD"] == "critical"
    assert codes["METER_GAP"] == "warn"
    assert codes["METER_CLOCK_MISMATCH"] == "warn"
    assert codes["THROUGHPUT_OUTLIER"] == "warn"
    assert codes["AREA_VS_FIELD"] == "warn"
    assert codes["GPS_LOW_ACCURACY"] == "warn"
    assert codes["MISSING_METER_PHOTO"] == "info"
    assert codes["CLOCK_SKEW"] == "info"
