import io
import os
import tempfile
from datetime import date, timedelta
from pathlib import Path

import pandas as pd
import pytest

os.environ["TRAINING_HUB_DATA"] = tempfile.mkdtemp()

from fastapi.testclient import TestClient  # noqa: E402

from app.database import Base, engine  # noqa: E402
from app.main import app  # noqa: E402
from app.services.programs import parse_progression, parse_reps  # noqa: E402

RP_TEMPLATE = os.getenv("RP_TEMPLATE", "")


@pytest.fixture()
def c():
    Base.metadata.drop_all(bind=engine)
    with TestClient(app) as client:
        yield client


def item_id(c, name):
    return next(i["id"] for i in c.get("/api/catalog", params={"q": name}).json() if i["name"] == name)


def this_monday():
    d = date.today()
    return d - timedelta(days=d.weekday())


def test_parse_progression_rules():
    assert parse_progression("Add 5 lbs weekly, add sets weekly") == {
        "load_step": 5.0, "load_every_weeks": 1, "sets_every_weeks": 1, "sets_after_week": 1, "reps_step": None}
    r = parse_progression("Add 10 lbs every 2 weeks, add sets after week 2")
    assert (r["load_step"], r["load_every_weeks"], r["sets_every_weeks"], r["sets_after_week"]) == (10, 2, 1, 2)
    assert parse_progression("Add 10 total reps weekly")["reps_step"] == 10
    assert parse_progression("Add 10 lbs weekly, add sets every 2 weeks")["sets_every_weeks"] == 2
    assert parse_reps("8-12") == {"rep_scheme": "range", "reps_low": 8, "reps_high": 12}
    assert parse_reps("AMAP")["rep_scheme"] == "amap"


def test_type_ahead_and_custom_add(c):
    names = [i["name"] for i in c.get("/api/catalog", params={"q": "calf"}).json()]
    assert "Standing Calf Raise" in names
    r = c.post("/api/catalog", json={"area_slug": "therapeutics", "category_name": "Hip Mobility",
                                     "name": "Side Shuffle", "item_type": "pt_drill",
                                     "tags": [{"kind": "joint", "name": "hip"}]})
    assert r.status_code == 200 and r.json()["metric_schema"] == "hold_side"
    assert c.post("/api/catalog", json={"area_slug": "therapeutics", "category_name": "Hip Mobility",
                                        "name": "side shuffle"}).status_code == 409
    r = c.post("/api/catalog", json={"area_slug": "weight_training", "category_name": "Forearms",
                                     "name": "Wrist Curls"})
    assert r.json()["category"] == "Forearms"


def test_program_generation_with_deload_and_supersets(c):
    bench, ext, fly, lat = (item_id(c, n) for n in
                            ["Barbell Bench Press", "Overhead EZ Extension", "Cable Flies", "Dumbbell Side Laterals"])
    p = c.post("/api/programs", json={
        "name": "Test block", "weeks": 5, "deload_weeks": [5],
        "days": [{"day_number": 1, "name": "Push"}],
        "items": [
            {"catalog_item_id": bench, "target_sets": 4, "reps_low": 8, "reps_high": 8, "target_weight": 135,
             "progression_text": "Add 5 lbs weekly, add sets weekly", "load_step": 5, "load_every_weeks": 1,
             "sets_every_weeks": 1, "sets_after_week": 1, "order_index": 0},
            {"catalog_item_id": ext, "group_label": "A", "target_sets": 3, "reps_low": 10, "reps_high": 12,
             "rep_scheme": "range", "target_weight": 65, "order_index": 1},
            {"catalog_item_id": fly, "group_label": "A", "target_sets": 3, "reps_low": 12, "target_weight": 35, "order_index": 2},
            {"catalog_item_id": lat, "group_label": "A", "target_sets": 3, "rep_scheme": "amap", "target_weight": 20, "order_index": 3},
        ]}).json()
    r = c.post(f"/api/programs/{p['id']}/generate").json()
    assert r["created"] == 16
    items = r["program"]["items"]
    b = {i["week_number"]: i for i in items if i["catalog_item_id"] == bench}
    assert [b[w]["target_weight"] for w in range(1, 6)] == [135, 140, 145, 150, 135]
    assert [b[w]["target_sets"] for w in range(1, 6)] == [4, 5, 6, 7, 2]
    assert b[5]["reps_low"] == 5
    day = c.get(f"/api/programs/{p['id']}/day", params={"week": 2, "day": 1}).json()
    assert [g["kind"] for g in day["groups"]] == ["straight", "giant set"]
    assert day["groups"][0]["items"][0]["prefill"][0]["weight"] == 140
    assert c.get(f"/api/programs/{p['id']}/day", params={"week": 5, "day": 1}).json()["is_deload"]


def log(c, entries, d=None, **kw):
    r = c.post("/api/sessions", json={"session_date": str(d or date.today()), "entries": entries, **kw})
    assert r.status_code == 200, r.text
    return r.json()


def test_weekly_sets_count_secondary_muscles_and_monthly_is_averaged(c):
    bench = item_id(c, "Barbell Bench Press")
    log(c, [{"catalog_item_id": bench, "set_number": n, "reps": 8, "weight": 135, "rpe": 8} for n in range(1, 5)]
        + [{"catalog_item_id": bench, "set_number": 0, "reps": 10, "weight": 95, "is_warmup": True}], this_monday())
    s = c.get("/api/summary/weekly").json()
    lm = {x["category"]: x for x in s["landmarks"]}
    assert lm["Chest"]["actual"] == 4 and lm["Triceps"]["actual"] == 2 and lm["Front Delts"]["actual"] == 2
    assert lm["Chest"]["status"] == "below_min"  # build mode floor is 10
    m = {x["category"]: x for x in c.get("/api/summary/weekly", params={"weeks": 4}).json()["landmarks"]}
    assert m["Chest"]["actual"] == 1.0  # 4 sets over 4 weeks = 1 per week, not "above max"


def test_cardio_sessions_minutes_and_hi_share(c):
    vo2 = item_id(c, "4x4 Min VO2 Intervals")
    run = item_id(c, "Zone 2 Easy Run")
    log(c, [{"catalog_item_id": vo2, "rounds": 4, "work_sec": 240, "rest_sec": 180, "hr_zone": "Z4"}], this_monday())
    log(c, [{"catalog_item_id": run, "duration_min": 50, "distance_miles": 5, "hr_zone": "Z2"}], this_monday())
    s = c.get("/api/summary/weekly").json()
    lm = {x["category"]: x for x in s["landmarks"]}
    assert lm["HIIT & VO2"]["actual"] == 1 and lm["HIIT & VO2"]["status"] == "in_range"
    assert lm["Running"]["actual"] == 5
    assert s["cardiovascular"]["high_intensity_minutes"] == 16
    assert s["cardiovascular"]["aerobic_minutes"] == 78


def test_off_mode_has_no_floor(c):
    cat = next(x for x in c.get("/api/categories", params={"area": "weight_training"}).json() if x["name"] == "Chest")
    c.patch(f"/api/categories/{cat['id']}", json={"goal_mode": "off"})
    s = c.get("/api/summary/weekly").json()
    assert not any(x["category"] == "Chest" and x["status"] == "below_min" for x in s["landmarks"])


def test_lift_recommendations(c):
    bench = item_id(c, "Barbell Bench Press")
    d0 = date.today() - timedelta(days=4)
    log(c, [{"catalog_item_id": bench, "set_number": n, "reps": 8, "weight": 135, "rpe": 8} for n in range(1, 4)], d0)
    r = c.get(f"/api/recommendations/{bench}").json()
    assert r["action"] == "increase" and r["suggested_weight"] == 140
    assert r["prefill"][0]["previous"] == "135 x 8"
    log(c, [{"catalog_item_id": bench, "set_number": n, "reps": 6, "weight": 140, "rpe": 9.5} for n in range(1, 4)],
        d0 + timedelta(days=1))
    assert c.get(f"/api/recommendations/{bench}").json()["action"] == "hold"
    log(c, [{"catalog_item_id": bench, "set_number": n, "reps": 6, "weight": 140, "rpe": 9.5} for n in range(1, 4)],
        d0 + timedelta(days=2))
    r = c.get(f"/api/recommendations/{bench}").json()
    assert r["action"] == "reduce" and r["suggested_weight"] == 130


def test_pain_on_a_set_links_to_training_and_flags(c):
    squat = item_id(c, "High Bar Squats")
    log(c, [{"catalog_item_id": squat, "reps": 5, "weight": 225,
             "pain": {"body_area": "knee", "side": "left", "pain_level": 5, "sensation": "ache"}}])
    c.post("/api/pain", json={"body_area": "Knee", "side": "left", "pain_level": 7, "sensation": "sharp",
                              "timing": "rest_day"})
    a = c.get("/api/pain/analysis").json()
    h = a["hotspots"][0]
    assert h["body_area"] == "knee" and h["reports"] == 2 and h["see_clinician"]
    assert h["linked_training"][0]["item"] == "High Bar Squats"


def test_session_edit_and_delete(c):
    bench = item_id(c, "Barbell Bench Press")
    s = log(c, [{"catalog_item_id": bench, "reps": 5, "weight": 100}], title="A")
    r = c.put(f"/api/sessions/{s['id']}", json={"title": "B", "session_date": str(date.today()),
                                               "entries": [{"catalog_item_id": bench, "reps": 6, "weight": 105}]}).json()
    assert r["title"] == "B" and r["blocks"][0]["entries"][0]["reps"] == 6
    assert c.get("/api/sessions").json()["total"] == 1
    c.delete(f"/api/sessions/{s['id']}")
    assert c.get("/api/sessions").json()["total"] == 0


def test_kpi_series_and_import(c):
    bw = item_id(c, "Body Weight")
    for i, v in enumerate([186, 185, 184]):
        c.post("/api/kpis", json={"catalog_item_id": bw, "value": v,
                                  "measured_date": str(date.today() - timedelta(days=2 - i))})
    s = c.get(f"/api/kpis/{bw}").json()
    assert s["latest"]["avg7"] == 185
    buf = io.BytesIO()
    pd.DataFrame({"Date": ["2026-01-01", "2026-01-08"], "Body Weight": [190, 189], "Body Fat %": [18, 17.8]}).to_excel(buf, index=False)
    r = c.post("/api/excel/import-kpis", files={"file": ("k.xlsx", buf.getvalue())}).json()
    assert r["added"] == 4


def test_strava_import_dedupes(c):
    csv = ("Activity ID,Activity Date,Activity Name,Activity Type,Elapsed Time,Distance,Average Heart Rate\n"
           "111,\"Dec 1, 2026, 7:00:00 AM\",Morning Run,Run,3000,8.0,150\n"
           "112,\"Dec 2, 2026, 7:00:00 AM\",Ride,Ride,3600,25.0,130\n")
    r = c.post("/api/import/activities", files={"file": ("activities.csv", csv)}, data={"distance_unit": "km"}).json()
    assert r == {"added": 2, "skipped_duplicates": 0}
    r = c.post("/api/import/activities", files={"file": ("activities.csv", csv)}, data={"distance_unit": "km"}).json()
    assert r["skipped_duplicates"] == 2
    run = c.get("/api/sessions").json()["sessions"][-1]
    assert run["items"] == ["Zone 2 Easy Run"]


def test_template_round_trip_and_export(c):
    tpl = c.get("/api/excel/program-template").content
    r = c.post("/api/excel/import-program", files={"file": ("t.xlsx", tpl)},
               data={"name": "From template", "weeks": "4", "deload_weeks": "4", "build_from_week1": "true"}).json()
    assert r["weeks"] == 4 and r["deload_weeks"] == [4]
    p = c.get(f"/api/programs/{r['program_id']}").json()
    groups = {i["group_label"] for i in p["items"] if i["week_number"] == 1}
    assert {"A", "B"} <= groups
    afap = [i for i in p["items"] if i["item_name"] == "Pullups"]
    assert [i["afap_total_reps"] for i in sorted(afap, key=lambda x: x["week_number"])] == [35, 40, 45, 16]
    x = c.get("/api/excel/export")
    assert x.status_code == 200
    assert set(pd.read_excel(io.BytesIO(x.content), sheet_name=None)) >= {"Workout Log", "KPIs", "Programs"}


@pytest.mark.skipif(not RP_TEMPLATE or not Path(RP_TEMPLATE).exists(), reason="RP template not available")
def test_import_davids_rp_workbook(c):
    data = Path(RP_TEMPLATE).read_bytes()
    r = c.post("/api/excel/import-program", files={"file": ("RP.xlsx", data)}, data={"name": "RP"}).json()
    assert r["format"].startswith("RP") and r["weeks"] == 5 and r["deload_weeks"] == [5]
    p = c.get(f"/api/programs/{r['program_id']}").json()
    wk1 = [i for i in p["items"] if i["week_number"] == 1]
    bench = next(i for i in wk1 if i["item_name"] == "Barbell Bench Press")
    assert (bench["target_sets"], bench["reps_low"], bench["target_weight"]) == (4, 8, 135)
    assert any(i["group_label"] for i in wk1)  # SS pairs became supersets
    pull = next(i for i in p["items"] if i["item_name"] == "Pullups" and i["week_number"] == 2)
    assert pull["rep_scheme"] == "afap" and pull["afap_total_reps"] == 35 and pull["bodyweight"]
    assert any(d["is_rest"] for d in p["days"])


def test_ai_payload_and_settings(c):
    p = c.get("/api/ai/payload").json()
    assert {"this_week", "last_4_weeks_weekly_average", "pain_last_28_days", "kpis"} <= set(p)
    c.put("/api/settings", json={"values": {"anthropic_api_key": "sk-test", "weight_unit": "kg"}})
    s = c.get("/api/settings").json()
    assert s["anthropic_api_key"] == "" and s["anthropic_api_key_set"] and s["weight_unit"] == "kg"
    assert "training data" in c.get("/api/ai/prompt").text
