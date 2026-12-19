"""Integration tests covering API routes, auth, reporting, duplicates, verification, XP, and municipal workflow."""

from __future__ import annotations

import io
import json
import re
import uuid

from PIL import Image

from backend.db.database import get_db
from backend.lib.time_utils import now_iso, start_of_nepal_day, to_iso_z
from backend.services.xp import award_xp
from backend.tests.conftest import DEMO, KATHMANDU, POKHARA, create_user_with_session, login_as


def _make_png(color=(51, 102, 204), size=(96, 72)) -> bytes:
    buf = io.BytesIO()
    Image.new("RGB", size, color).save(buf, format="PNG")
    return buf.getvalue()


def _base_fields(**overrides):
    data = {
        "clientReportId": str(uuid.uuid4()),
        "description": "Deep pothole on the main road near the school gate. Two motorcycles skidded yesterday and a child was injured.",
        "language": "en",
        "category": "road_damage",
        "municipalityId": str(KATHMANDU["municipalityId"]),
        "wardId": str(KATHMANDU["wardId"]),
        "lat": "27.7205",
        "lng": "85.33",
        "locationSource": "gps",
    }
    for k, v in overrides.items():
        if v is None:
            data.pop(k, None)
        else:
            data[k] = str(v)
    return data


def _submit_report(client, fields: dict[str, str], images: list[tuple[str, bytes, str]] | None = None):
    files = [("images", (name, buf, mime)) for name, buf, mime in (images or [])]
    if files:
        return client.post("/api/reports", data=fields, files=files)
    # Multipart form without files still works with data=fields or explicit empty multipart
    return client.post("/api/reports", data=fields)


def test_health_and_locations(client):
    res = client.get("/api/health")
    assert res.status_code == 200
    assert res.json()["ok"] is True
    assert res.json()["features"] == {"llm": False, "speech": False, "translation": False, "googleAuth": False, "devAuth": True}

    provinces = client.get("/api/locations/provinces")
    assert provinces.status_code == 200
    assert len(provinces.json()["provinces"]) == 7

    districts = client.get("/api/locations/districts?provinceId=3")
    assert any(d["name"] == "Kathmandu" for d in districts.json()["districts"])

    muns = client.get(f"/api/locations/municipalities?districtId={KATHMANDU['districtId']}")
    ktm = next(m for m in muns.json()["municipalities"] if m["id"] == KATHMANDU["municipalityId"])
    assert ktm["name"] == "Kathmandu" and ktm["wardCount"] == 32

    wards = client.get(f"/api/locations/municipalities/{KATHMANDU['municipalityId']}/wards")
    assert len(wards.json()["wards"]) == 32
    assert wards.json()["wards"][15] == {"id": KATHMANDU["wardId"], "municipalityId": KATHMANDU["municipalityId"], "wardNumber": 16}

    bundle = client.get("/api/locations/bundle").json()
    assert len(bundle["provinces"]) == 7
    assert len(bundle["districts"]) == 77
    assert len(bundle["municipalities"]) == 753
    assert sum(m["wardCount"] for m in bundle["municipalities"]) == 6743

    search = client.get("/api/locations/search?q=pokhara").json()
    assert search["results"][0]["id"] == POKHARA["municipalityId"]

    resolved = client.get("/api/locations/resolve?lat=27.7172&lng=85.3240").json()
    assert resolved["match"] == "polygon"
    assert resolved["municipality"]["id"] == KATHMANDU["municipalityId"]

    outside = client.get("/api/locations/resolve?lat=0&lng=0").json()
    assert outside == {"match": None, "reason": "outside_nepal"}

    assert client.get("/api/locations/resolve?lat=abc&lng=85").status_code == 400


def test_auth_and_profile(app, client):
    assert client.get("/api/auth/me").json()["user"] is None
    assert client.get("/api/reports/mine").status_code == 401
    assert client.get("/api/reports/explore").status_code == 200
    assert client.get("/api/leaderboard").status_code == 200
    assert client.get("/api/municipal/overview?municipalityId=5").status_code == 401

    providers = client.get("/api/auth/providers").json()
    assert providers["google"] is False
    assert providers["dev"] is True
    assert len(providers["devAccounts"]) == 9

    bad = client.post("/api/auth/dev-login", json={"email": "nobody@example.com"})
    assert bad.status_code == 404
    assert bad.json()["error"]["code"] == "dev_account_not_found"

    sita, _ = login_as(app, DEMO["sita"])
    me = sita.get("/api/auth/me").json()
    assert me["user"]["email"] == DEMO["sita"]
    assert me["profile"]["publicDisplayName"] == "Sita G."
    assert sita.post("/api/auth/logout").status_code == 200
    assert sita.get("/api/auth/me").json()["user"] is None

    citizen, _ = login_as(app, DEMO["citizen"])
    prof = citizen.get("/api/auth/me").json()["profile"]

    mismatch = citizen.put("/api/me/profile", json={**prof, "wardId": POKHARA["wardId"]})
    assert mismatch.status_code == 400
    assert mismatch.json()["error"]["code"] == "invalid_location"

    phone_name = citizen.put("/api/me/profile", json={**prof, "publicDisplayName": "Aarav 9841234567"})
    assert phone_name.status_code == 400
    assert phone_name.json()["error"]["code"] == "invalid_display_name"

    ok = citizen.put("/api/me/profile", json={**prof, "phone": "9800000001"})
    assert ok.status_code == 200
    assert ok.json()["profile"]["phone"] == "9800000001"

    explore = citizen.get("/api/reports/explore?municipalityId=5")
    assert explore.status_code == 200
    assert "9800000001" not in json.dumps(explore.json())


def test_reporting_idempotency_uploads_and_ai_stubs(app, client):
    citizen, uid = login_as(app, DEMO["citizen"])
    fields = _base_fields()
    img_bytes = _make_png((204, 51, 51))
    created = _submit_report(citizen, fields, [("pothole.png", img_bytes, "image/png")])
    assert created.status_code == 201
    body = created.json()
    assert body["created"] is True
    report = body["report"]
    assert re.match(r"^AW-[A-HJ-NP-Z2-9]{6}$", report["id"])
    assert report["category"] == "road_damage"
    assert report["ai"]["engine"] == "rules"
    assert len(report["images"]) == 1

    img_res = client.get(report["images"][0]["url"])
    assert img_res.status_code == 200
    assert img_res.headers["content-type"] == "image/webp"

    retry = _submit_report(citizen, fields)
    assert retry.status_code == 200
    assert retry.json()["created"] is False
    assert retry.json()["report"]["id"] == report["id"]

    # Invalid uploads and fields
    before = len(citizen.get("/api/reports/mine").json()["items"])
    assert _submit_report(citizen, _base_fields(wardId=POKHARA["wardId"])).status_code == 400
    assert _submit_report(citizen, _base_fields(description="too short")).status_code == 400
    bad_img = _submit_report(citizen, _base_fields(), [("fake.png", b"not an image", "image/png")])
    assert bad_img.status_code == 400
    assert bad_img.json()["error"]["code"] == "invalid_image"
    bad_type = _submit_report(citizen, _base_fields(), [("notes.txt", b"hello", "text/plain")])
    assert bad_type.status_code == 400
    assert bad_type.json()["error"]["code"] == "unsupported_image"
    assert len(citizen.get("/api/reports/mine").json()["items"]) == before

    # Nepali report without translation provider
    ne_res = _submit_report(
        citizen,
        _base_fields(
            description="बानेश्वर बजार नजिक फोहोर एक हप्तादेखि उठेको छैन। ढल पनि बन्द छ।",
            language="ne",
            category=None,
            lat="27.7101",
            lng="85.3501",
        ),
    )
    assert ne_res.status_code == 201
    ne_rep = ne_res.json()["report"]
    assert ne_rep["translationStatus"] == "unavailable"
    assert ne_rep["category"] == "waste"

    # Speech & translate graceful degradation
    assert client.get("/api/speech/status").json()["configured"] is False
    assert citizen.post("/api/speech/transcribe", data={"x": "1"}).status_code == 400
    sp = citizen.post("/api/speech/transcribe", files={"audio": ("voice.webm", b"fake", "audio/webm")})
    assert sp.status_code == 503
    tr = citizen.post("/api/translate", json={"text": "नमस्ते, यो सडकमा खाल्डो छ।"})
    assert tr.status_code == 200
    assert tr.json()["status"] == "unavailable"


def test_duplicate_suggestions_and_officer_review(app):
    aarav, _ = login_as(app, DEMO["citizen"])
    sita, _ = login_as(app, DEMO["sita"])
    nisha, _ = login_as(app, DEMO["nisha"])
    officer, _ = login_as(app, DEMO["officer"])

    rep_a = _submit_report(
        aarav,
        _base_fields(
            description="Overflowing garbage bin beside the ward office gate has not been emptied for five days and smells terrible.",
            category="waste",
            lat="27.724",
            lng="85.335",
            locationSource="manual",
        ),
    ).json()["report"]

    rep_b = _submit_report(
        sita,
        _base_fields(
            description="Garbage bin next to the ward office gate has been overflowing for five days. The smell is terrible and stray dogs are spreading it.",
            category="waste",
            lat="27.7242",
            lng="85.3352",
            locationSource="gps",
        ),
    ).json()["report"]
    suggestion = next(d for d in rep_b["duplicates"] if d["reportId"] == rep_a["id"])
    assert suggestion["status"] == "suggested"

    rep_c = _submit_report(
        nisha,
        _base_fields(
            description="Street light near the ward office gate is broken and the lane stays dark at night.",
            category="street_lighting",
            lat="27.7241",
            lng="85.3351",
        ),
    ).json()["report"]
    assert rep_c["duplicates"] == []

    assert aarav.patch(f"/api/municipal/reports/{rep_b['id']}/duplicates/{suggestion['id']}", json={"action": "confirm"}).status_code == 403
    assert officer.patch(f"/api/municipal/reports/{rep_b['id']}", json={"status": "under_review", "note": "Verified"}).status_code == 200

    confirmed = officer.patch(f"/api/municipal/reports/{rep_b['id']}/duplicates/{suggestion['id']}", json={"action": "confirm"})
    assert confirmed.status_code == 200
    assert confirmed.json()["report"]["status"] == "duplicate"
    xp_rows = get_db().execute("SELECT amount, reason FROM xp_transactions WHERE ref_type = 'report' AND ref_id = ?", (rep_b["id"],)).fetchall()
    assert sorted(r["amount"] for r in xp_rows) == [-25, 25]


def test_municipal_lifecycle_verifications_and_xp(app):
    reporter, reporter_id = login_as(app, DEMO["ramesh"])
    nisha, nisha_id = login_as(app, DEMO["nisha"])
    sita, _ = login_as(app, DEMO["sita"])
    puja, _ = login_as(app, DEMO["puja"])
    officer, _ = login_as(app, DEMO["officer"])
    admin, _ = login_as(app, DEMO["admin"])

    rep = _submit_report(
        reporter,
        _base_fields(
            description="Deep pothole on the busy main road near the hospital gate. Several bikes have skidded here this week.",
            category="road_damage",
            lat="27.73",
            lng="85.34",
        ),
    ).json()["report"]
    rid = rep["id"]

    early = nisha.post(f"/api/reports/{rid}/verify", json={"action": "confirm", "note": "Dangerous road."})
    assert early.status_code == 201 and early.json()["xpAwarded"] == 0
    assert nisha.post(f"/api/reports/{rid}/verify", json={"action": "confirm"}).status_code == 409
    assert reporter.post(f"/api/reports/{rid}/verify", json={"action": "confirm"}).status_code == 403
    assert sita.post(f"/api/reports/{rid}/verify", json={"action": "resolved"}).status_code == 409

    assert officer.patch(f"/api/municipal/reports/{rid}", json={"status": "under_review"}).status_code == 200
    assert sita.post(f"/api/reports/{rid}/verify", json={"action": "confirm"}).json()["xpAwarded"] == 10

    ev = puja.post(
        f"/api/reports/{rid}/verify",
        data={"action": "confirm", "note": "Still open."},
        files={"evidence": ("evidence.png", _make_png((34, 170, 102)), "image/png")},
    )
    assert ev.status_code == 201 and ev.json()["xpAwarded"] == 10

    assert officer.patch(f"/api/municipal/reports/{rid}", json={"status": "resolved"}).status_code == 400
    assert officer.patch(f"/api/municipal/reports/{rid}", json={"status": "in_progress", "note": "Crew dispatched"}).status_code == 200
    res = officer.patch(f"/api/municipal/reports/{rid}", json={"status": "resolved", "resolutionNote": "Pothole filled and levelled."})
    assert res.status_code == 200 and res.json()["report"]["status"] == "resolved"

    nisha_xp = get_db().execute(
        "SELECT amount FROM xp_transactions WHERE user_id = ? AND reason = 'verification_validated' AND ref_id IN (SELECT CAST(id AS TEXT) FROM verifications WHERE report_id = ? AND user_id = ?)",
        (nisha_id, rid, nisha_id),
    ).fetchall()
    assert len(nisha_xp) == 1 and nisha_xp[0]["amount"] == 10

    fresh, fresh_id = create_user_with_session(app, email="fresh.py@aawaz.demo", role="citizen")
    get_db().execute(
        "INSERT INTO citizen_profiles (user_id, full_name, public_display_name, phone, province_id, district_id, municipality_id, ward_id, created_at, updated_at) VALUES (?, 'Fresh Citizen', 'Fresh C.', NULL, 3, 5, 5, 5016, ?, ?)",
        (fresh_id, now_iso(), now_iso()),
    )
    assert fresh.post(f"/api/reports/{rid}/verify", json={"action": "resolved", "note": "Road is smooth."}).json()["xpAwarded"] == 10

    overview = officer.get("/api/municipal/overview").json()
    assert overview["municipality"]["id"] == 5
    assert overview["stats"]["total"] >= 6
    assert admin.get("/api/municipal/overview").status_code == 400
    assert admin.get("/api/municipal/overview?municipalityId=5").status_code == 200

    other_officer, _ = create_user_with_session(app, email="pokhara.py@aawaz.demo", role="officer", municipality_id=POKHARA["municipalityId"])
    assert other_officer.get(f"/api/municipal/reports/{rid}").status_code == 403
    assert other_officer.get(f"/api/reports/{rid}").status_code == 403

    # Leaderboard & XP cap
    cur = get_db().execute("INSERT INTO users (email, email_verified, role, created_at) VALUES ('xp.cap.py@aawaz.demo', 1, 'citizen', ?)", (now_iso(),))
    cap_uid = int(cur.lastrowid)
    assert award_xp(cap_uid, 25, "report_validated", "report", "py-1")["awarded"] == 25
    assert award_xp(cap_uid, 25, "report_validated", "report", "py-1")["duplicate"] is True
    assert award_xp(cap_uid, 25, "report_validated", "report", "py-2")["awarded"] == 25
    assert award_xp(cap_uid, 25, "verification_validated", "verification", "py-3")["awarded"] == 25
    assert award_xp(cap_uid, 25, "resolution_confirmed", "verification", "py-4") == {"awarded": 5, "capped": True, "duplicate": False}
    assert award_xp(cap_uid, 25, "resolution_confirmed", "verification", "py-5")["awarded"] == 0

    board = reporter.get("/api/leaderboard").json()
    assert len(board["entries"]) >= 1
    assert "@" not in json.dumps(board)
    assert reporter.get("/api/me/xp").json()["xp"]["dailyCap"] == 80


def test_static_frontend_spa_and_api_404(client):
    home = client.get("/")
    assert home.status_code == 200
    assert "text/html" in home.headers["content-type"]
    assert '<base href="/" />' in home.text
    assert "static/js/app.js" in home.text

    spa = client.get("/explore")
    assert spa.status_code == 200
    assert "text/html" in spa.headers["content-type"]

    assert client.get("/static/css/styles.css").status_code == 200
    assert client.get("/static/js/app.js").status_code == 200
    assert client.get("/static/vendor/leaflet/leaflet.js").status_code == 200
    assert client.get("/sw.js").status_code == 200
    assert client.get("/manifest.webmanifest").status_code == 200

    api_404 = client.get("/api/does-not-exist")
    assert api_404.status_code == 404
    assert api_404.json()["error"]["code"] == "not_found"


def test_municipal_admin_password_login(app):
    from fastapi.testclient import TestClient

    c = TestClient(app)
    bad = c.post("/api/auth/municipal-login", json={"username": "admin123", "password": "wrong"})
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "invalid_credentials"

    old = c.post("/api/auth/municipal-login", json={"username": "admin", "password": "admin123"})
    assert old.status_code == 401

    ok = c.post("/api/auth/municipal-login", json={"username": "admin123", "password": "admin"})
    assert ok.status_code == 200
    assert ok.json()["user"]["role"] == "admin"

    ov = c.get("/api/municipal/overview?municipalityId=5")
    assert ov.status_code == 200
    assert ov.json()["municipality"]["name"] == "Kathmandu"

    # The unified login form accepts the same municipal credentials.
    unified = TestClient(app).post("/api/auth/login", json={"email": "admin123", "password": "admin"})
    assert unified.status_code == 200
    assert unified.json()["user"]["role"] == "admin"


def test_email_password_login(app):
    from fastapi.testclient import TestClient
    from backend.db.seed import DEMO_PASSWORD

    c = TestClient(app)
    bad = c.post("/api/auth/login", json={"email": "citizen@aawaz.demo", "password": "wrong-password"})
    assert bad.status_code == 401
    assert bad.json()["error"]["code"] == "invalid_credentials"

    ok = c.post("/api/auth/login", json={"email": "Citizen@Aawaz.Demo", "password": DEMO_PASSWORD})
    assert ok.status_code == 200
    assert ok.json()["user"]["role"] == "citizen"
    assert c.get("/api/auth/me").json()["user"]["email"] == "citizen@aawaz.demo"

    admin = TestClient(app).post("/api/auth/login", json={"email": "admin@aawaz.demo", "password": DEMO_PASSWORD})
    assert admin.status_code == 200
    assert admin.json()["user"]["role"] == "admin"

    # Built-in test account signs in with its username (test / test123).
    test_client = TestClient(app)
    test_login = test_client.post("/api/auth/login", json={"email": "test", "password": "test123"})
    assert test_login.status_code == 200
    assert test_login.json()["user"]["role"] == "citizen"
    assert test_login.json()["profile"]["publicDisplayName"] == "Test User"
    assert test_client.get("/api/reports/mine").json()["items"]
