"""Training Hub web server: the API under /api and the app screens at /."""
import hashlib
import hmac
import os
import secrets
from contextlib import asynccontextmanager
from datetime import date, timedelta
from pathlib import Path
from typing import List, Optional

from fastapi import Depends, FastAPI, File, Form, HTTPException, Query, Request, UploadFile
from fastapi.responses import (
    FileResponse, HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse, Response,
)
from fastapi.staticfiles import StaticFiles
from sqlalchemy import func
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from .database import Base, SessionLocal, engine, get_db
from .models import (
    Area, Block, CatalogItem, Category, Entry, ItemMuscle, ItemTag, KPIMeasurement, PainReport, Program,
    ProgramDay, ProgramItem, Setting, Tag, WorkoutSession,
)
from .schemas import (
    CatalogItemIn, CatalogItemPatch, CategoryIn, CategoryPatch, KPIIn, PainIn, ProgramIn, ProgramItemIn,
    ProgramPatch, SessionIn, SettingsIn,
)
from .seed import seed_database
from .services import ai, excel_io, programs as prog, progression, summary as summ

STATIC = Path(__file__).parent / "static"
XLSX = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"



@asynccontextmanager
async def lifespan(_app):
    Base.metadata.create_all(bind=engine)
    with SessionLocal() as db:
        seed_database(db)
    yield


app = FastAPI(title="Training Hub", version="2.0.0", lifespan=lifespan)

APP_PASSWORD = os.getenv("TRAINING_HUB_PASSWORD", "")
HOSTED = any(os.getenv(k) for k in ("RAILWAY_ENVIRONMENT", "RENDER", "FLY_APP_NAME", "TRAINING_HUB_HOSTED"))
COOKIE = "th_auth"
OPEN_PATHS = {"/login", "/manifest.webmanifest", "/static/style.css", "/static/icon.svg",
              "/static/icon-192.png", "/static/icon-512.png"}


def _token() -> str:
    """Cookie value derived from the password, so changing the password signs everyone out."""
    return hmac.new(APP_PASSWORD.encode(), b"training-hub-session", hashlib.sha256).hexdigest()


LOGIN_PAGE = """<!doctype html><html><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1"><title>Training Hub</title>
<link rel="manifest" href="/manifest.webmanifest"><link rel="stylesheet" href="/static/style.css"></head>
<body><main style="max-width:380px;padding-top:15vh"><div class="card"><h3>Training Hub</h3>
<form method="post" action="/login"><label>Password</label><input type="password" name="password" autofocus>
{error}<button class="primary block" style="margin-top:.8rem">Sign in</button></form></div></main></body></html>"""


@app.middleware("http")
async def password_gate(request: Request, call_next):
    """With TRAINING_HUB_PASSWORD set, everything except the login page needs a signed-in cookie."""
    path = request.url.path
    if HOSTED and not APP_PASSWORD:
        return PlainTextResponse("Set the TRAINING_HUB_PASSWORD variable before using the app online.", status_code=503)
    if APP_PASSWORD and path not in OPEN_PATHS:
        if not secrets.compare_digest(request.cookies.get(COOKIE, ""), _token()):
            if path.startswith("/api/"):
                return JSONResponse({"detail": "Signed out. Reload the page to sign in."}, status_code=401)
            return RedirectResponse("/login", status_code=303)
    return await call_next(request)


@app.get("/login", include_in_schema=False)
def login_page():
    return HTMLResponse(LOGIN_PAGE.format(error=""))


@app.post("/login", include_in_schema=False)
async def login(request: Request):
    form = await request.form()
    if APP_PASSWORD and secrets.compare_digest(str(form.get("password", "")), APP_PASSWORD):
        r = RedirectResponse("/", status_code=303)
        r.set_cookie(COOKIE, _token(), max_age=60 * 60 * 24 * 365, httponly=True, samesite="lax",
                     secure=request.url.scheme == "https" or HOSTED)
        return r
    return HTMLResponse(LOGIN_PAGE.format(error='<p style="color:var(--bad)">Wrong password.</p>'), status_code=401)


# ------------------------------------------------------------------ helpers

def get_or_404(db: Session, model, id_: int):
    obj = db.get(model, id_)
    if obj is None:
        raise HTTPException(404, f"{model.__name__} {id_} not found")
    return obj


def ser_category(c: Category) -> dict:
    return {"id": c.id, "area": c.area.slug, "name": c.name, "description": c.description,
            "goal_mode": c.goal_mode, "weekly_min": c.weekly_min, "weekly_max": c.weekly_max,
            "maintain_min": c.maintain_min, "target_unit": c.target_unit}


def ser_item(i: CatalogItem) -> dict:
    return {
        "id": i.id, "area": i.area.slug, "category_id": i.category_id, "category": i.category.name, "name": i.name,
        "item_type": i.item_type, "metric_schema": i.metric_schema, "is_bodyweight": i.is_bodyweight,
        "is_unilateral": i.is_unilateral, "metabolic_factor": i.metabolic_factor, "impact_factor": i.impact_factor,
        "fatigue_cost": i.fatigue_cost, "joint_stress": i.joint_stress, "load_increment": i.load_increment,
        "rounding_step": i.rounding_step, "progression_lever": i.progression_lever,
        "default_progression": i.default_progression, "unit": i.unit, "notes": i.notes, "is_active": i.is_active,
        "secondary_muscles": [{"category": m.category.name, "fraction": m.fraction} for m in i.muscles],
        "tags": [{"kind": t.tag.kind, "name": t.tag.name} for t in i.tags],
    }


ENTRY_FIELDS = ["set_number", "group_label", "is_warmup", "completed", "reps", "weight", "rpe", "rir", "duration_min",
                "distance_miles", "avg_hr", "max_hr", "hr_zone", "zone4_5_min", "pace_sec_per_mile", "avg_power",
                "pack_weight_lb", "rounds", "extra_reps", "completion_sec", "work_sec", "rest_sec", "hold_sec",
                "side", "notes"]


def ser_pain(p: PainReport) -> dict:
    return {"id": p.id, "session_id": p.session_id, "entry_id": p.entry_id, "catalog_item_id": p.catalog_item_id,
            "item": p.catalog_item.name if p.catalog_item else None, "report_date": str(p.report_date),
            "body_area": p.body_area, "side": p.side, "pain_level": p.pain_level, "sensation": p.sensation,
            "timing": p.timing, "notes": p.notes}


def ser_session(s: WorkoutSession, full: bool = True) -> dict:
    d = {"id": s.id, "session_date": str(s.session_date), "title": s.title, "program_id": s.program_id,
         "program_week": s.program_week, "program_day": s.program_day, "location": s.location,
         "readiness": s.readiness, "sleep_hours": s.sleep_hours, "notes": s.notes,
         "start_time": s.start_time.isoformat() if s.start_time else None,
         "end_time": s.end_time.isoformat() if s.end_time else None,
         "external_source": s.external_source, "modalities": [b.modality for b in s.blocks]}
    items = []
    for b in s.blocks:
        for e in b.entries:
            if e.catalog_item.name not in items:
                items.append(e.catalog_item.name)
    d["items"] = items
    d["set_count"] = sum(len(b.entries) for b in s.blocks)
    if full:
        d["blocks"] = [{"id": b.id, "modality": b.modality, "notes": b.notes, "entries": [
            dict({f: getattr(e, f) for f in ENTRY_FIELDS}, id=e.id, catalog_item_id=e.catalog_item_id,
                 item=e.catalog_item.name, area=e.catalog_item.area.slug, metric_schema=e.catalog_item.metric_schema)
            for e in b.entries]} for b in s.blocks]
        d["pain_reports"] = [ser_pain(p) for p in s.pain_reports]
    return d


MODALITY = {"strength_lift": "strength", "steady_cardio": "cardio", "ruck": "cardio", "hiit_interval": "hiit_circuit",
            "circuit": "hiit_circuit", "stretch": "mobility_pt", "pt_drill": "mobility_pt"}


def write_session_entries(db: Session, s: WorkoutSession, payload: SessionIn) -> None:
    blocks = {}
    for idx, e in enumerate(payload.entries):
        item = get_or_404(db, CatalogItem, e.catalog_item_id)
        modality = MODALITY.get(item.item_type, "strength")
        if modality not in blocks:
            b = Block(session_id=s.id, modality=modality, order_index=len(blocks))
            db.add(b)
            db.flush()
            blocks[modality] = b
        data = e.model_dump(exclude={"pain", "catalog_item_id"})
        entry = Entry(block_id=blocks[modality].id, catalog_item_id=item.id, order_index=idx, **data)
        db.add(entry)
        db.flush()
        if e.pain is not None:
            p = e.pain
            db.add(PainReport(session_id=s.id, entry_id=entry.id, catalog_item_id=item.id,
                              report_date=p.report_date or s.session_date, body_area=p.body_area.strip(),
                              side=p.side, pain_level=p.pain_level, sensation=p.sensation, timing=p.timing,
                              notes=p.notes))
    for p in payload.pain_reports:
        db.add(PainReport(session_id=s.id, catalog_item_id=p.catalog_item_id, report_date=p.report_date or s.session_date,
                          body_area=p.body_area.strip(), side=p.side, pain_level=p.pain_level, sensation=p.sensation,
                          timing=p.timing, notes=p.notes))


def _set_item_links(db: Session, item: CatalogItem, muscles, tags) -> None:
    if muscles is not None:
        item.muscles.clear()
        db.flush()
        for m in muscles:
            cat = excel_io.find_or_create_category(db, db.query(Area).filter_by(slug="weight_training").one(), m.category)
            if cat.id != item.category_id:
                item.muscles.append(ItemMuscle(category_id=cat.id, fraction=m.fraction))
    if tags is not None:
        item.tags.clear()
        db.flush()
        seen = set()
        for t in tags:
            name = t.name.strip().lower()
            if not name or (t.kind, name) in seen:
                continue
            seen.add((t.kind, name))
            tag = db.query(Tag).filter(Tag.kind == t.kind, func.lower(Tag.name) == name).first()
            if tag is None:
                tag = Tag(kind=t.kind, name=name)
                db.add(tag)
                db.flush()
            item.tags.append(ItemTag(tag_id=tag.id))


def _ramp(db: Session) -> float:
    return summ._f(summ.settings_dict(db).get("ramp_max_pct"), 10.0)


# ------------------------------------------------------------------ catalog

@app.get("/api/areas")
def list_areas(db: Session = Depends(get_db)):
    return [{"id": a.id, "slug": a.slug, "name": a.name, "description": a.description}
            for a in db.query(Area).order_by(Area.sort).all()]


@app.get("/api/categories")
def list_categories(area: Optional[str] = None, db: Session = Depends(get_db)):
    q = db.query(Category).join(Area)
    if area:
        q = q.filter(Area.slug == area)
    return [ser_category(c) for c in q.order_by(Area.sort, Category.name).all()]


@app.post("/api/categories")
def create_category(payload: CategoryIn, db: Session = Depends(get_db)):
    area = db.query(Area).filter(Area.slug == payload.area_slug).first()
    if not area:
        raise HTTPException(404, "Area not found")
    existing = db.query(Category).filter(Category.area_id == area.id,
                                         func.lower(Category.name) == payload.name.strip().lower()).first()
    if existing:
        return ser_category(existing)
    c = Category(area_id=area.id, **payload.model_dump(exclude={"area_slug"}))
    c.name = c.name.strip()
    db.add(c)
    db.commit()
    return ser_category(c)


@app.patch("/api/categories/{cid}")
def update_category(cid: int, payload: CategoryPatch, db: Session = Depends(get_db)):
    c = get_or_404(db, Category, cid)
    for k, v in payload.model_dump(exclude_unset=True, exclude={"clear"}).items():
        if v is not None:
            setattr(c, k, v)
    for k in payload.clear:
        if k in ("weekly_min", "weekly_max", "maintain_min"):
            setattr(c, k, None)
    db.commit()
    return ser_category(c)


@app.delete("/api/categories/{cid}")
def delete_category(cid: int, db: Session = Depends(get_db)):
    c = get_or_404(db, Category, cid)
    if db.query(CatalogItem).filter(CatalogItem.category_id == cid).count():
        raise HTTPException(409, "Move or delete this category's exercises first.")
    db.query(ItemMuscle).filter(ItemMuscle.category_id == cid).delete()
    db.delete(c)
    db.commit()
    return {"ok": True}


@app.get("/api/tags")
def list_tags(db: Session = Depends(get_db)):
    return [{"kind": t.kind, "name": t.name} for t in db.query(Tag).order_by(Tag.kind, Tag.name).all()]


@app.get("/api/catalog")
def search_catalog(area: Optional[str] = None, category_id: Optional[int] = None, q: Optional[str] = None,
                   include_inactive: bool = False, db: Session = Depends(get_db)):
    query = db.query(CatalogItem).join(Area, CatalogItem.area_id == Area.id)
    if area:
        query = query.filter(Area.slug == area)
    if category_id:
        query = query.filter(CatalogItem.category_id == category_id)
    if not include_inactive:
        query = query.filter(CatalogItem.is_active.is_(True))
    items = query.order_by(CatalogItem.name).all()
    if q:
        ql = q.strip().lower()
        words = ql.split()
        scored = []
        for i in items:
            name = i.name.lower()
            hay = f"{name} {i.category.name.lower()} {' '.join(t.tag.name for t in i.tags)}"
            if all(w in hay for w in words):
                scored.append((0 if name.startswith(ql) else 1 if ql in name else 2, i))
        items = [i for _, i in sorted(scored, key=lambda x: (x[0], x[1].name))]
    return [ser_item(i) for i in items]


@app.get("/api/catalog/{iid}")
def get_item(iid: int, db: Session = Depends(get_db)):
    return ser_item(get_or_404(db, CatalogItem, iid))


@app.post("/api/catalog")
def create_item(payload: CatalogItemIn, db: Session = Depends(get_db)):
    area = db.query(Area).filter(Area.slug == payload.area_slug).first()
    if not area:
        raise HTTPException(404, "Area not found")
    name = payload.name.strip()
    if not name:
        raise HTTPException(422, "Name is required")
    dupe = db.query(CatalogItem).filter(CatalogItem.area_id == area.id, func.lower(CatalogItem.name) == name.lower()).first()
    if dupe:
        raise HTTPException(409, f"'{dupe.name}' already exists in {area.name}.")
    cat = excel_io.find_or_create_category(db, area, payload.category_name)
    itype, schema, _ = excel_io.AREA_DEFAULTS[area.slug]
    item_type = payload.item_type or itype
    default_schema = {"hiit_interval": "intervals_rounds", "circuit": "circuit_amrap", "stretch": "hold_side",
                      "pt_drill": "hold_side", "ruck": "distance_duration_hr", "steady_cardio": "distance_duration_hr",
                      "strength_lift": "weight_reps", "kpi_metric": "numeric_value"}.get(item_type, schema)
    is_cardio = area.slug == "cardiovascular"
    item = CatalogItem(
        area_id=area.id, category_id=cat.id, name=name, item_type=item_type,
        metric_schema=payload.metric_schema or default_schema, is_bodyweight=payload.is_bodyweight,
        is_unilateral=payload.is_unilateral,
        metabolic_factor=payload.metabolic_factor if payload.metabolic_factor is not None else (1.0 if is_cardio else 0.0),
        impact_factor=payload.impact_factor if payload.impact_factor is not None else (0.5 if is_cardio else 0.0),
        fatigue_cost=payload.fatigue_cost, joint_stress=payload.joint_stress, load_increment=payload.load_increment,
        rounding_step=payload.rounding_step, progression_lever=payload.progression_lever,
        default_progression=payload.default_progression, unit=payload.unit, notes=payload.notes)
    db.add(item)
    db.flush()
    _set_item_links(db, item, payload.secondary_muscles, payload.tags)
    db.commit()
    db.refresh(item)
    return ser_item(item)


@app.patch("/api/catalog/{iid}")
def update_item(iid: int, payload: CatalogItemPatch, db: Session = Depends(get_db)):
    item = get_or_404(db, CatalogItem, iid)
    data = payload.model_dump(exclude_unset=True, exclude={"secondary_muscles", "tags", "category_name"})
    for k, v in data.items():
        if v is not None:
            setattr(item, k, v.strip() if isinstance(v, str) and k == "name" else v)
    if payload.category_name:
        item.category_id = excel_io.find_or_create_category(db, item.area, payload.category_name).id
    _set_item_links(db, item, payload.secondary_muscles, payload.tags)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "Another item already has that name.")
    db.refresh(item)
    return ser_item(item)


@app.delete("/api/catalog/{iid}")
def delete_item(iid: int, db: Session = Depends(get_db)):
    item = get_or_404(db, CatalogItem, iid)
    used = (db.query(Entry).filter(Entry.catalog_item_id == iid).count()
            + db.query(ProgramItem).filter(ProgramItem.catalog_item_id == iid).count()
            + db.query(KPIMeasurement).filter(KPIMeasurement.catalog_item_id == iid).count())
    if used:
        item.is_active = False
        db.commit()
        return {"ok": True, "archived": True, "message": "It has history, so it was hidden instead of deleted."}
    db.delete(item)
    db.commit()
    return {"ok": True, "archived": False}


@app.get("/api/recommendations/{iid}")
def recommendation(iid: int, program_item_id: Optional[int] = None, db: Session = Depends(get_db)):
    item = get_or_404(db, CatalogItem, iid)
    pi = db.get(ProgramItem, program_item_id) if program_item_id else None
    rec = progression.recommend(db, item, _ramp(db), pi)
    rec["prefill"] = progression.prefill_sets(rec, pi, item)
    return rec


# ------------------------------------------------------------------ sessions & pain

@app.get("/api/sessions")
def list_sessions(limit: int = 30, offset: int = 0, area: Optional[str] = None, db: Session = Depends(get_db)):
    q = db.query(WorkoutSession)
    if area:
        q = (q.join(Block).join(Entry).join(CatalogItem).join(Area, CatalogItem.area_id == Area.id)
             .filter(Area.slug == area).distinct())
    total = q.count()
    rows = q.order_by(WorkoutSession.session_date.desc(), WorkoutSession.id.desc()).offset(offset).limit(limit).all()
    return {"total": total, "sessions": [ser_session(s, full=False) for s in rows]}


@app.get("/api/sessions/{sid}")
def get_session(sid: int, db: Session = Depends(get_db)):
    return ser_session(get_or_404(db, WorkoutSession, sid))


@app.post("/api/sessions")
def create_session(payload: SessionIn, db: Session = Depends(get_db)):
    s = WorkoutSession(**payload.model_dump(exclude={"entries", "pain_reports"}))
    db.add(s)
    db.flush()
    write_session_entries(db, s, payload)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409, "That activity was already imported.")
    db.refresh(s)
    return ser_session(s)


@app.put("/api/sessions/{sid}")
def replace_session(sid: int, payload: SessionIn, db: Session = Depends(get_db)):
    s = get_or_404(db, WorkoutSession, sid)
    for k, v in payload.model_dump(exclude={"entries", "pain_reports"}).items():
        setattr(s, k, v)
    for p in list(s.pain_reports):
        db.delete(p)
    for b in list(s.blocks):
        db.delete(b)
    db.flush()
    write_session_entries(db, s, payload)
    db.commit()
    db.refresh(s)
    return ser_session(s)


@app.delete("/api/sessions/{sid}")
def delete_session(sid: int, db: Session = Depends(get_db)):
    db.delete(get_or_404(db, WorkoutSession, sid))
    db.commit()
    return {"ok": True}


@app.post("/api/pain")
def log_pain(payload: PainIn, db: Session = Depends(get_db)):
    p = PainReport(report_date=payload.report_date or date.today(), body_area=payload.body_area.strip(),
                   side=payload.side, pain_level=payload.pain_level, sensation=payload.sensation,
                   timing=payload.timing, notes=payload.notes, catalog_item_id=payload.catalog_item_id)
    db.add(p)
    db.commit()
    return ser_pain(p)


@app.get("/api/pain")
def list_pain(days: int = 60, db: Session = Depends(get_db)):
    since = date.today() - timedelta(days=days)
    rows = db.query(PainReport).filter(PainReport.report_date >= since).order_by(PainReport.report_date.desc()).all()
    return [ser_pain(p) for p in rows]


@app.delete("/api/pain/{pid}")
def delete_pain(pid: int, db: Session = Depends(get_db)):
    db.delete(get_or_404(db, PainReport, pid))
    db.commit()
    return {"ok": True}


@app.get("/api/pain/analysis")
def pain_analysis(days: int = 28, db: Session = Depends(get_db)):
    return summ.pain_analysis(db, days=days)


# ------------------------------------------------------------------ KPIs

@app.get("/api/kpis")
def kpi_overview(db: Session = Depends(get_db)):
    out = []
    for item in (db.query(CatalogItem).filter(CatalogItem.item_type == "kpi_metric", CatalogItem.is_active.is_(True))
                 .order_by(CatalogItem.category_id, CatalogItem.name).all()):
        s = summ.kpi_series(db, item.id)
        out.append({"item_id": item.id, "name": item.name, "category": item.category.name, "unit": item.unit,
                    "latest": s["latest"], "change_28d": s["change_28d"], "count": len(s["points"])})
    return out


@app.get("/api/kpis/{iid}")
def kpi_series(iid: int, db: Session = Depends(get_db)):
    get_or_404(db, CatalogItem, iid)
    return summ.kpi_series(db, iid)


@app.post("/api/kpis")
def log_kpi(payload: KPIIn, db: Session = Depends(get_db)):
    get_or_404(db, CatalogItem, payload.catalog_item_id)
    k = KPIMeasurement(**payload.model_dump())
    db.add(k)
    db.commit()
    return {"id": k.id, "value": k.value, "measured_date": str(k.measured_date)}


@app.delete("/api/kpis/entry/{kid}")
def delete_kpi(kid: int, db: Session = Depends(get_db)):
    db.delete(get_or_404(db, KPIMeasurement, kid))
    db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ programs

@app.get("/api/programs")
def list_programs(db: Session = Depends(get_db)):
    return [prog.serialize_program(p, include_items=False) for p in db.query(Program).order_by(Program.id.desc()).all()]


@app.get("/api/programs/{pid}")
def get_program(pid: int, db: Session = Depends(get_db)):
    p = get_or_404(db, Program, pid)
    d = prog.serialize_program(p)
    d["next_day"] = prog.next_program_day(db, p)
    d["logged"] = sorted([list(x) for x in prog.logged_days(db, p.id)])
    return d


def _activate(db: Session, p: Program) -> None:
    db.query(Program).filter(Program.id != p.id).update({Program.is_active: False})
    p.is_active = True


@app.post("/api/programs")
def create_program(payload: ProgramIn, db: Session = Depends(get_db)):
    p = Program(name=payload.name.strip(), description=payload.description, weeks=payload.weeks,
                start_date=payload.start_date)
    db.add(p)
    db.flush()
    prog.set_weeks(db, p, payload.deload_weeks)
    for d in payload.days:
        db.add(ProgramDay(program_id=p.id, **d.model_dump()))
    for it in payload.items:
        get_or_404(db, CatalogItem, it.catalog_item_id)
        db.add(ProgramItem(program_id=p.id, **it.model_dump()))
    if payload.is_active:
        _activate(db, p)
    db.commit()
    db.refresh(p)
    return get_program(p.id, db)


@app.patch("/api/programs/{pid}")
def update_program(pid: int, payload: ProgramPatch, db: Session = Depends(get_db)):
    p = get_or_404(db, Program, pid)
    data = payload.model_dump(exclude_unset=True)
    for k in ("name", "description", "weeks", "start_date"):
        if k in data and data[k] is not None:
            setattr(p, k, data[k])
    if payload.weeks is not None:
        db.query(ProgramItem).filter(ProgramItem.program_id == p.id, ProgramItem.week_number > p.weeks).delete()
    if payload.deload_weeks is not None or payload.weeks is not None:
        prog.set_weeks(db, p, payload.deload_weeks if payload.deload_weeks is not None else prog.deload_weeks(p))
    if payload.days is not None:
        for d in list(p.days):
            db.delete(d)
        db.flush()
        for d in payload.days:
            db.add(ProgramDay(program_id=p.id, **d.model_dump()))
    if payload.is_active is True:
        _activate(db, p)
    elif payload.is_active is False:
        p.is_active = False
    db.commit()
    db.expire_all()
    return get_program(pid, db)


@app.delete("/api/programs/{pid}")
def delete_program(pid: int, db: Session = Depends(get_db)):
    db.delete(get_or_404(db, Program, pid))
    db.commit()
    return {"ok": True}


@app.post("/api/programs/{pid}/items")
def add_program_item(pid: int, payload: ProgramItemIn, db: Session = Depends(get_db)):
    p = get_or_404(db, Program, pid)
    get_or_404(db, CatalogItem, payload.catalog_item_id)
    data = payload.model_dump()
    if data["progression_text"] and not any(data[k] for k in ("load_step", "sets_every_weeks", "reps_step")):
        rules = prog.parse_progression(data["progression_text"])
        data.update({k: (int(v) if k != "load_step" and v is not None else v) for k, v in rules.items()})
    pi = ProgramItem(program_id=p.id, **data)
    db.add(pi)
    db.flush()
    prog.ensure_days(db, p)
    db.commit()
    return prog.serialize_program_item(pi)


@app.patch("/api/program-items/{piid}")
def update_program_item(piid: int, payload: ProgramItemIn, db: Session = Depends(get_db)):
    pi = get_or_404(db, ProgramItem, piid)
    data = payload.model_dump(exclude_unset=True)
    if "progression_text" in data and not any(data.get(k) for k in ("load_step", "sets_every_weeks", "reps_step")):
        rules = prog.parse_progression(data["progression_text"])
        data.update({k: (int(v) if k != "load_step" and v is not None else v) for k, v in rules.items()})
    for k, v in data.items():
        setattr(pi, k, v)
    db.commit()
    return prog.serialize_program_item(pi)


@app.delete("/api/program-items/{piid}")
def delete_program_item(piid: int, db: Session = Depends(get_db)):
    db.delete(get_or_404(db, ProgramItem, piid))
    db.commit()
    return {"ok": True}


@app.post("/api/programs/{pid}/generate")
def generate_program_weeks(pid: int, source_week: int = 1, db: Session = Depends(get_db)):
    p = get_or_404(db, Program, pid)
    if not any(i.week_number == source_week for i in p.items):
        raise HTTPException(400, f"Week {source_week} has no exercises yet.")
    n = prog.generate_weeks(db, p, source_week)
    db.commit()
    return {"created": n, "program": get_program(pid, db)}


@app.post("/api/programs/{pid}/activate")
def activate_program(pid: int, db: Session = Depends(get_db)):
    p = get_or_404(db, Program, pid)
    _activate(db, p)
    if p.start_date is None:
        p.start_date = date.today()
    db.commit()
    return {"ok": True}


@app.get("/api/programs/{pid}/day")
def program_day(pid: int, week: int, day: int, db: Session = Depends(get_db)):
    """Everything the logging screen needs for one planned day, with suggestions and pre-filled sets."""
    p = get_or_404(db, Program, pid)
    items = prog.day_items(p, week, day)
    ramp = _ramp(db)
    groups = []
    for g in prog.day_groups(items):
        out_items = []
        for pi in g["items"]:
            rec = progression.recommend(db, pi.catalog_item, ramp, pi)
            out_items.append({"program_item": prog.serialize_program_item(pi), "item": ser_item(pi.catalog_item),
                              "recommendation": rec, "prefill": progression.prefill_sets(rec, pi, pi.catalog_item)})
        rest = max((x["program_item"]["rest_sec"] or 0) for x in out_items) or None
        groups.append({"label": g["label"], "kind": g["kind"], "rest_sec": rest, "items": out_items})
    day_row = next((d for d in p.days if d.day_number == day), None)
    is_deload = week in prog.deload_weeks(p)
    return {"program_id": p.id, "program": p.name, "week": week, "day": day,
            "day_name": day_row.name if day_row else f"Day {day}", "is_deload": is_deload, "groups": groups}


@app.get("/api/today")
def today(db: Session = Depends(get_db)):
    p = db.query(Program).filter(Program.is_active.is_(True)).first()
    nxt = prog.next_program_day(db, p) if p else None
    day_name = None
    if p and nxt:
        row = next((d for d in p.days if d.day_number == nxt["day"]), None)
        day_name = row.name if row else f"Day {nxt['day']}"
    s = summ.summary(db, weeks=1)
    pain = summ.pain_analysis(db, days=28)
    recent = db.query(WorkoutSession).order_by(WorkoutSession.session_date.desc(), WorkoutSession.id.desc()).limit(5).all()
    return {
        "date": str(date.today()),
        "program": {"id": p.id, "name": p.name, "weeks": p.weeks, "next": nxt, "day_name": day_name,
                    "is_deload": bool(nxt and nxt["week"] in prog.deload_weeks(p))} if p else None,
        "week": s, "pain_alerts": [h for h in pain["hotspots"] if h["see_clinician"] or h["avg"] >= 4],
        "recent_sessions": [ser_session(x, full=False) for x in recent],
    }


# ------------------------------------------------------------------ summaries & AI

@app.get("/api/summary/weekly")
def weekly_summary(end_date: Optional[date] = None, weeks: int = Query(1, ge=1, le=26), db: Session = Depends(get_db)):
    return summ.summary(db, end_date=end_date, weeks=weeks)


@app.get("/api/summary/history")
def weekly_history(weeks: int = Query(8, ge=1, le=52), db: Session = Depends(get_db)):
    return summ.weekly_history(db, weeks)


@app.get("/api/ai/payload")
def ai_payload(db: Session = Depends(get_db)):
    return ai.build_payload(db)


@app.get("/api/ai/prompt", response_class=PlainTextResponse)
def ai_prompt(db: Session = Depends(get_db)):
    return ai.payload_as_prompt(ai.build_payload(db))


@app.post("/api/ai/checkin")
def ai_checkin(body: dict, db: Session = Depends(get_db)):
    return ai.ask_claude(db, ai.build_payload(db), body.get("question", ""))


# ------------------------------------------------------------------ settings

SECRET_KEYS = {"anthropic_api_key"}


@app.get("/api/settings")
def get_settings(db: Session = Depends(get_db)):
    out = summ.settings_dict(db)
    for k in SECRET_KEYS:
        out[k + "_set"] = bool(out.get(k))
        out[k] = ""
    return out


@app.put("/api/settings")
def put_settings(payload: SettingsIn, db: Session = Depends(get_db)):
    for k, v in payload.values.items():
        if k.endswith("_set"):
            continue
        if k in SECRET_KEYS and not v:
            continue  # blank means "keep the saved key"
        row = db.get(Setting, k) or Setting(key=k)
        row.value = "" if v is None else str(v)
        db.add(row)
    db.commit()
    return get_settings(db)


@app.delete("/api/settings/{key}")
def clear_setting(key: str, db: Session = Depends(get_db)):
    row = db.get(Setting, key)
    if row:
        row.value = ""
        db.commit()
    return {"ok": True}


# ------------------------------------------------------------------ Excel / CSV

def _xlsx(data: bytes, name: str) -> Response:
    return Response(data, media_type=XLSX, headers={"Content-Disposition": f'attachment; filename="{name}"'})


@app.get("/api/excel/export")
def excel_export(db: Session = Depends(get_db)):
    return _xlsx(excel_io.export_workbook(db), f"training_hub_{date.today()}.xlsx")


@app.get("/api/excel/program-template")
def excel_program_template(db: Session = Depends(get_db)):
    return _xlsx(excel_io.program_template(db), "program_template.xlsx")


@app.get("/api/excel/kpi-template")
def excel_kpi_template():
    return _xlsx(excel_io.kpi_template(), "kpi_history_template.xlsx")


def _parse_weeks(text: Optional[str]) -> Optional[List[int]]:
    if text is None or text.strip() == "auto":
        return None
    return [int(x) for x in text.replace(" ", "").split(",") if x.isdigit()]


@app.post("/api/excel/import-program")
async def excel_import_program(file: UploadFile = File(...), name: str = Form("Imported Program"),
                               weeks: Optional[int] = Form(None), deload_weeks: Optional[str] = Form(None),
                               build_from_week1: bool = Form(False), db: Session = Depends(get_db)):
    data = await file.read()
    try:
        return excel_io.import_program(db, data, file.filename or "", name, weeks, _parse_weeks(deload_weeks),
                                       build_from_week1)
    except ValueError as e:
        db.rollback()
        raise HTTPException(400, str(e))


@app.post("/api/excel/import-kpis")
async def excel_import_kpis(file: UploadFile = File(...), db: Session = Depends(get_db)):
    try:
        return excel_io.import_kpis(db, await file.read(), file.filename or "")
    except ValueError as e:
        db.rollback()
        raise HTTPException(400, str(e))


@app.post("/api/import/activities")
async def import_activities(file: UploadFile = File(...), distance_unit: str = Form("km"), db: Session = Depends(get_db)):
    try:
        return excel_io.import_activities(db, await file.read(), distance_unit)
    except ValueError as e:
        db.rollback()
        raise HTTPException(400, str(e))


# ------------------------------------------------------------------ app screens

app.mount("/static", StaticFiles(directory=STATIC), name="static")


@app.get("/", include_in_schema=False)
def index():
    return FileResponse(STATIC / "index.html")


@app.get("/manifest.webmanifest", include_in_schema=False)
def manifest():
    return FileResponse(STATIC / "manifest.webmanifest", media_type="application/manifest+json")
