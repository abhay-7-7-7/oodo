from tests.conftest import auth_header


def _assert_indore_lng_lat(coords):
    lng, lat = coords
    assert 74.5 <= lng <= 77.0, f"lng out of Indore region: {lng}"
    assert 21.5 <= lat <= 24.0, f"lat out of Indore region: {lat}"


def test_geo_endpoints_geojson_and_roles(client, geo_fixture):
    owner_hdr = auth_header(geo_fixture["tokens"]["owner"])
    op_hdr = auth_header(geo_fixture["tokens"]["operator"])
    farmer_hdr = auth_header(geo_fixture["tokens"]["farmer"])

    # Farmer cannot access /geo endpoints (staff roles only)
    assert client.get("/api/v1/geo/villages", headers=farmer_hdr).status_code == 403
    assert client.get("/api/v1/geo/roads", headers=farmer_hdr).status_code == 403

    # Operator can read /geo/villages, /geo/roads, /geo/route, /geo/fleet
    v_res = client.get("/api/v1/geo/villages", headers=op_hdr)
    assert v_res.status_code == 200
    v_fc = v_res.json()
    assert v_fc["type"] == "FeatureCollection"
    assert len(v_fc["features"]) == 3
    for feat in v_fc["features"]:
        assert feat["type"] == "Feature"
        assert feat["geometry"]["type"] == "Point"
        _assert_indore_lng_lat(feat["geometry"]["coordinates"])
        for prop in (
            "id",
            "name",
            "farmers_count",
            "pending_bookings",
            "scheduled_bookings",
            "dues_total",
            "bigha_to_acre",
        ):
            assert prop in feat["properties"]

    # Operator cannot hit admin geo endpoints
    assert client.get("/api/v1/geo/roads/admin", headers=op_hdr).status_code == 403
    assert (
        client.put(
            "/api/v1/geo/settings", headers=op_hdr, json={"rain_multiplier": 1.2}
        ).status_code
        == 403
    )
    assert client.post("/api/v1/geo/rebuild-matrix", headers=op_hdr).status_code == 403

    # Roads GeoJSON
    r_res = client.get("/api/v1/geo/roads", headers=owner_hdr)
    assert r_res.status_code == 200
    r_fc = r_res.json()
    assert r_fc["type"] == "FeatureCollection"
    assert len(r_fc["features"]) == 3
    for feat in r_fc["features"]:
        assert feat["geometry"]["type"] == "LineString"
        for coord in feat["geometry"]["coordinates"]:
            _assert_indore_lng_lat(coord)
        assert "distance_km" in feat["properties"]
        assert "road_type" in feat["properties"]
        assert "base_minutes" in feat["properties"]

    # Route A -> B
    route_res = client.get(
        "/api/v1/geo/route",
        headers=owner_hdr,
        params={
            "from": str(geo_fixture["village_a"].id),
            "to": str(geo_fixture["village_b"].id),
            "machine_type": "tractor",
        },
    )
    assert route_res.status_code == 200
    route = route_res.json()
    assert route["geometry"]["type"] == "LineString"
    assert abs(route["minutes"] - 35.0) < 0.5
    assert len(route["legs"]) >= 1

    # Combine slower than tractor on same route
    comb_route = client.get(
        "/api/v1/geo/route",
        headers=owner_hdr,
        params={
            "from": str(geo_fixture["village_a"].id),
            "to": str(geo_fixture["village_b"].id),
            "machine_type": "combine_harvester",
        },
    ).json()
    assert comb_route["minutes"] > route["minutes"]
    assert abs(comb_route["minutes"] - 52.5) < 0.5

    # Travel matrix
    tm = client.get("/api/v1/geo/travel-matrix?machine_type=tractor", headers=owner_hdr)
    assert tm.status_code == 200
    assert tm.json()["version"] >= 1
    assert len(tm.json()["matrix"]) == len(tm.json()["villages"])

    # Bookings GeoJSON, Fleet, Day Plan, Availability with village_id
    rdate = geo_fixture["req_date"]
    b1 = client.post(
        "/api/v1/bookings",
        headers=owner_hdr,
        json={
            "farmer_id": str(geo_fixture["farmer"].id),
            "field_id": str(geo_fixture["field_a"].id),
            "service_id": str(geo_fixture["services"]["rotavator"].id),
            "requested_date": rdate.isoformat(),
        },
    ).json()["id"]
    assert (
        client.post(
            f"/api/v1/bookings/{b1}/schedule",
            headers=owner_hdr,
            json={"start": f"{rdate.isoformat()}T09:00:00+05:30"},
        ).status_code
        == 200
    )

    bg = client.get(f"/api/v1/geo/bookings?date={rdate.isoformat()}", headers=owner_hdr)
    assert bg.status_code == 200
    assert bg.json()["type"] == "FeatureCollection"
    assert len(bg.json()["features"]) == 1
    _assert_indore_lng_lat(bg.json()["features"][0]["geometry"]["coordinates"])

    fleet = client.get("/api/v1/geo/fleet", headers=owner_hdr)
    assert fleet.status_code == 200
    assert len(fleet.json()["items"]) >= 2
    assert fleet.json()["summary"]["total_machines"] >= 1

    dp = client.get(
        "/api/v1/geo/day-plan",
        headers=owner_hdr,
        params={
            "date": rdate.isoformat(),
            "resource_id": str(geo_fixture["machines"]["tractor"].id),
        },
    )
    assert dp.status_code == 200
    assert len(dp.json()["stops"]) == 1
    assert dp.json()["has_infeasible_leg"] is False

    # Availability includes travel_minutes_from_previous & earliest_feasible_start
    avail = client.get(
        "/api/v1/availability",
        headers=owner_hdr,
        params={
            "service_id": str(geo_fixture["services"]["rotavator"].id),
            "start": f"{rdate.isoformat()}T10:15:00+05:30",
            "end": f"{rdate.isoformat()}T11:15:00+05:30",
            "village_id": str(geo_fixture["village_b"].id),
        },
    )
    assert avail.status_code == 200

    # Dry-run check-feasibility (no writes)
    cf = client.post(
        "/api/v1/geo/check-feasibility",
        headers=owner_hdr,
        json={
            "village_id": str(geo_fixture["village_b"].id),
            "service_id": str(geo_fixture["services"]["rotavator"].id),
            "start": f"{rdate.isoformat()}T10:15:00+05:30",
            "end": f"{rdate.isoformat()}T11:15:00+05:30",
            "resource_ids": [str(geo_fixture["machines"]["tractor"].id)],
        },
    )
    assert cf.status_code == 200
    assert cf.json()["feasible"] is False
    assert cf.json()["results"][0]["earliest_feasible_start"] is not None

    # Admin updates settings -> rebuilds matrix and bumps version
    v_before = tm.json()["version"]
    upd = client.put(
        "/api/v1/geo/settings",
        headers=owner_hdr,
        json={"rain_multiplier": 1.5},
    )
    assert upd.status_code == 200
    assert upd.json()["rain_multiplier"] == 1.5

    reb = client.post("/api/v1/geo/rebuild-matrix", headers=owner_hdr)
    assert reb.status_code == 200
    assert reb.json()["version"] > v_before
    assert reb.json()["elapsed_ms"] >= 0

    # Speed profiles GET/PUT
    sp = client.get("/api/v1/geo/speed-profiles", headers=owner_hdr)
    assert sp.status_code == 200
    assert any(p["machine_type"] == "service_vehicle" for p in sp.json())

    # Admin coordinates update
    coord_res = client.put(
        f"/api/v1/geo/villages/{geo_fixture['village_c'].id}/coordinates",
        headers=owner_hdr,
        json={"lat": 22.80, "lng": 75.74},
    )
    assert coord_res.status_code == 200
