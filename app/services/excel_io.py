"""Excel and CSV: export everything, import programs (flat template or RP-style 'Week N' tabs),
KPI history, and Strava activity exports."""
import difflib
import io
import math
import re
from datetime import date, datetime
from typing import Dict, List, Optional

import pandas as pd
from sqlalchemy.orm import Session

from ..models import (
    Area, Block, CatalogItem, Category, Entry, KPIMeasurement, PainReport, Program, ProgramDay,
    ProgramItem, WorkoutSession,
)
from .programs import (
    describe_prescription, ensure_days, generate_weeks, parse_progression, parse_reps, set_weeks,
)
from .summary import settings_dict, weekly_history

AREA_DEFAULTS = {
    "weight_training": ("strength_lift", "weight_reps", "sets"),
    "cardiovascular": ("steady_cardio", "distance_duration_hr", "miles"),
    "therapeutics": ("pt_drill", "hold_side", "sessions"),
    "kpis": ("kpi_metric", "numeric_value", "entries"),
}
AREA_ALIASES = {
    "weight training": "weight_training", "lifting": "weight_training", "strength": "weight_training",
    "cardio": "cardiovascular", "cardiovascular training": "cardiovascular", "conditioning": "cardiovascular",
    "hiit": "cardiovascular", "therapy": "therapeutics", "pt": "therapeutics", "mobility": "therapeutics",
    "kpi": "kpis",
}


def _blank(v) -> bool:
    return v is None or (isinstance(v, float) and math.isnan(v)) or (isinstance(v, str) and not v.strip())


def _num(v) -> Optional[float]:
    if _blank(v) or isinstance(v, (datetime, date)):
        return None
    try:
        return float(str(v).strip())
    except ValueError:
        return None


def _int(v) -> Optional[int]:
    n = _num(v)
    return int(round(n)) if n is not None else None


def _s(v) -> str:
    return "" if _blank(v) else str(v).strip()


def area_by_slug(db: Session, text: str) -> Area:
    t = (text or "weight_training").strip().lower()
    slug = AREA_ALIASES.get(t, t.replace(" ", "_"))
    return db.query(Area).filter(Area.slug == slug).first() or db.query(Area).filter(Area.slug == "weight_training").one()


def find_or_create_category(db: Session, area: Area, name: str) -> Category:
    name = (name or "General").strip()
    cats = db.query(Category).filter(Category.area_id == area.id).all()
    for c in cats:
        if c.name.lower() == name.lower():
            return c
    close = difflib.get_close_matches(name.lower(), [c.name.lower() for c in cats], n=1, cutoff=0.8)
    if close:
        return next(c for c in cats if c.name.lower() == close[0])
    c = Category(area_id=area.id, name=name, goal_mode="maintain", target_unit=AREA_DEFAULTS[area.slug][2])
    db.add(c)
    db.flush()
    return c


def clean_exercise_name(name: str) -> str:
    n = re.sub(r"\s+SS$", "", name.strip(), flags=re.I)
    return re.sub(r"(?<=[A-Za-z])\d+$", "", n).strip()


def find_or_create_item(db: Session, area: Area, category: Category, name: str,
                        item_type: str = "") -> (CatalogItem, bool):
    clean = clean_exercise_name(name)
    item = (db.query(CatalogItem).filter(CatalogItem.area_id == area.id)
            .filter(CatalogItem.name.ilike(clean)).first())
    if item:
        return item, False
    itype, schema, _ = AREA_DEFAULTS[area.slug]
    itype = item_type or itype
    if itype == "hiit_interval":
        schema = "intervals_rounds"
    elif itype == "circuit":
        schema = "circuit_amrap"
    item = CatalogItem(area_id=area.id, category_id=category.id, name=clean, item_type=itype, metric_schema=schema,
                       metabolic_factor=1.0 if area.slug == "cardiovascular" else 0.0,
                       impact_factor=0.5 if area.slug == "cardiovascular" else 0.0)
    db.add(item)
    db.flush()
    return item, True


# ---------------------------------------------------------------- export

def export_workbook(db: Session) -> bytes:
    catalog = [{
        "Area": i.area.name, "Category": i.category.name, "Item": i.name, "Type": i.item_type,
        "Logs as": i.metric_schema, "Secondary muscles": ", ".join(f"{m.category.name} ({m.fraction:g})" for m in i.muscles),
        "Tags": ", ".join(t.tag.name for t in i.tags), "Metabolic factor": i.metabolic_factor,
        "Impact factor": i.impact_factor, "Load increment": i.load_increment, "Progression": i.default_progression,
        "Active": i.is_active,
    } for i in db.query(CatalogItem).order_by(CatalogItem.area_id, CatalogItem.name).all()]
    logs = []
    q = (db.query(Entry, Block, WorkoutSession).join(Block, Entry.block_id == Block.id)
         .join(WorkoutSession, Block.session_id == WorkoutSession.id)
         .order_by(WorkoutSession.session_date.desc(), WorkoutSession.id, Block.order_index, Entry.order_index))
    for e, b, s in q.all():
        logs.append({
            "Date": s.session_date, "Session": s.title, "Session ID": s.id, "Block": b.modality,
            "Area": e.catalog_item.area.name, "Category": e.catalog_item.category.name, "Item": e.catalog_item.name,
            "Group": e.group_label, "Set": e.set_number, "Warm-up": e.is_warmup, "Reps": e.reps, "Weight (lb)": e.weight,
            "RPE": e.rpe, "RIR": e.rir, "Duration (min)": e.duration_min, "Distance (mi)": e.distance_miles,
            "Avg HR": e.avg_hr, "Max HR": e.max_hr, "HR zone": e.hr_zone, "Pace (s/mi)": e.pace_sec_per_mile,
            "Pack (lb)": e.pack_weight_lb, "Rounds": e.rounds, "Work (s)": e.work_sec, "Rest (s)": e.rest_sec,
            "Hold (s)": e.hold_sec, "Side": e.side, "Notes": e.notes,
        })
    pain = [{"Date": p.report_date, "Body area": p.body_area, "Side": p.side, "Level (0-10)": p.pain_level,
             "Sensation": p.sensation, "Timing": p.timing, "Exercise": p.catalog_item.name if p.catalog_item else "",
             "Notes": p.notes} for p in db.query(PainReport).order_by(PainReport.report_date.desc()).all()]
    kpis = [{"Date": k.measured_date, "Metric": k.catalog_item.name, "Value": k.value, "Unit": k.catalog_item.unit,
             "Source": k.source, "Notes": k.notes}
            for k in db.query(KPIMeasurement).order_by(KPIMeasurement.measured_date.desc()).all()]
    programs = []
    for p in db.query(Program).all():
        for pi in p.items:
            programs.append({"Program": p.name, "Week": pi.week_number, "Day": pi.day_number, "Group": pi.group_label,
                             "Exercise": pi.catalog_item.name, "Prescription": describe_prescription(pi),
                             "Progression": pi.progression_text, "Notes": pi.notes})
    weekly = weekly_history(db, 12)
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        for name, rows in [("Workout Log", logs), ("Weekly Totals", weekly), ("KPIs", kpis), ("Pain", pain),
                           ("Programs", programs), ("Catalog", catalog)]:
            pd.DataFrame(rows or [{}]).to_excel(w, sheet_name=name, index=False)
    return buf.getvalue()


# ---------------------------------------------------------------- templates

PROGRAM_COLUMNS = ["Week", "Day", "Day Name", "Group", "Area", "Category", "Exercise", "Sets", "Reps", "Weight",
                   "RPE", "RIR", "Rest (sec)", "Duration (min)", "Distance (mi)", "HR Zone", "Rounds", "Work (sec)",
                   "Interval Rest (sec)", "Pack (lb)", "Hold (sec)", "Progression", "Notes"]


def program_template(db: Session) -> bytes:
    ex = [
        [1, 1, "Push", "", "Weight Training", "Chest", "Barbell Bench Press", 4, "8", 135, 8, "", 120, "", "", "", "", "", "", "", "", "Add 5 lbs weekly, add sets weekly", ""],
        [1, 1, "Push", "A", "Weight Training", "Triceps", "Overhead EZ Extension", 3, "10-12", 65, "", 2, 60, "", "", "", "", "", "", "", "", "Add 5 lbs every 2 weeks", "Superset A with flies"],
        [1, 1, "Push", "A", "Weight Training", "Chest", "Cable Flies", 3, "12-15", 35, "", 2, 60, "", "", "", "", "", "", "", "", "Add 5 lbs every 2 weeks", ""],
        [1, 1, "Push", "B", "Weight Training", "Rear/Side Delts", "Dumbbell Side Laterals", 3, "AMAP", 20, "", "", 90, "", "", "", "", "", "", "", "", "Add 5 lbs every 2 weeks", "Giant set B"],
        [1, 1, "Push", "B", "Weight Training", "Rear/Side Delts", "Dumbbell Rear Lateral Raise", 3, "15", 15, "", "", 90, "", "", "", "", "", "", "", "", "", ""],
        [1, 1, "Push", "B", "Weight Training", "Triceps", "Weighted Dips", 3, "10", "Body", "", "", 90, "", "", "", "", "", "", "", "", "", ""],
        [1, 2, "Pull", "", "Weight Training", "Back", "Pullups", "AFAP", 35, "Body", "", "", "", "", "", "", "", "", "", "", "", "Add 5 total reps weekly", "Fewest sets possible"],
        [1, 3, "Conditioning", "", "Cardio", "HIIT & VO2", "4x4 Min VO2 Intervals", "", "", "", "", "", "", "", "", "Z4", 4, 240, 180, "", "", "", ""],
        [1, 3, "Conditioning", "", "Cardio", "Rucking", "Weighted Ruck", "", "", "", "", "", "", "", 4, "Z2", "", "", "", 30, "", "", ""],
        [1, 3, "Conditioning", "", "Therapeutics", "Side Stability", "Side Plank", 3, "", "", "", "", "", "", "", "", "", "", "", "", 30, "", "Each side"],
    ]
    instructions = [
        ["How this template works"],
        ["One row per exercise per day. Fill in Week 1 only and tick 'Build weeks 2+ from week 1' when importing to auto-generate the rest from each Progression rule, or fill every week yourself."],
        ["Group: give 2 exercises the same letter for a superset, 3-4 for a giant set. Leave blank for straight sets."],
        ["Sets: a number, or AFAP (then Reps = total reps to finish in as few sets as possible)."],
        ["Reps: 8, a range like 8-12, or AMAP (as many as possible)."],
        ["Weight: pounds, or 'Body' for bodyweight."],
        ["Progression examples: 'Add 5 lbs weekly, add sets weekly', 'Add 10 lbs every 2 weeks, add sets after week 2', 'Add 10 total reps weekly'."],
        ["Area: Weight Training, Cardio, Therapeutics. New categories and exercises are created automatically."],
        ["You can also import an RP-style workbook with tabs named 'Week 1', 'Week 2' ... (Day, Muscle Group, Exercise, Sets, Reps, Weight, RPE/RIR, Notes)."],
    ]
    buf = io.BytesIO()
    with pd.ExcelWriter(buf, engine="openpyxl") as w:
        pd.DataFrame(ex, columns=PROGRAM_COLUMNS).to_excel(w, sheet_name="Program", index=False)
        pd.DataFrame(instructions).to_excel(w, sheet_name="Instructions", index=False, header=False)
    return buf.getvalue()


def kpi_template() -> bytes:
    buf = io.BytesIO()
    pd.DataFrame([[date.today(), 185.0, 16.5, 34.0]], columns=["Date", "Body Weight", "Body Fat %", "Waist"]).to_excel(
        buf, index=False, engine="openpyxl")
    return buf.getvalue()


# ---------------------------------------------------------------- program import

def _apply_row(db: Session, program: Program, week: int, day: int, order: int, area: Area, category: Category,
               exercise: str, row: Dict, stats: Dict, group: Optional[str] = None) -> ProgramItem:
    item, created = find_or_create_item(db, area, category, exercise)
    stats["created_items"] += int(created)
    sets_raw = _s(row.get("Sets")).upper()
    reps_raw = row.get("Reps")
    vals = {"rep_scheme": "fixed", "reps_low": None, "reps_high": None, "afap_total_reps": None}
    if sets_raw == "AFAP":
        vals.update(rep_scheme="afap", afap_total_reps=_int(reps_raw))
        target_sets = None
    else:
        target_sets = _int(row.get("Sets"))
        vals.update(parse_reps(reps_raw))
    weight_raw = row.get("Weight")
    bodyweight = _s(weight_raw).lower() in ("body", "bw", "bodyweight") or (item.is_bodyweight and _num(weight_raw) in (None, 0))
    rpe_raw = row.get("RPE", row.get("RPE/RIR"))
    rpe = _num(rpe_raw)
    rir = _num(row.get("RIR"))
    if rpe is not None and rpe <= 4 and "RIR" not in row and "RPE/RIR" in row:
        rir, rpe = rpe, None  # RP sheets often log RIR (0-4) in the combined column
    if rpe is not None and not (5 <= rpe <= 10):
        rpe = None
    prog_text = _s(row.get("Progression"))
    rules = parse_progression(prog_text)
    pi = ProgramItem(
        program_id=program.id, catalog_item_id=item.id, week_number=week, day_number=day, order_index=order,
        group_label=group or (_s(row.get("Group")).upper() or None), target_sets=target_sets,
        target_weight=None if _s(weight_raw).lower() in ("body", "bw", "bodyweight") else _num(weight_raw),
        bodyweight=bodyweight, target_rpe=rpe, target_rir=rir, rest_sec=_int(row.get("Rest (sec)")),
        target_duration_min=_num(row.get("Duration (min)")), target_distance=_num(row.get("Distance (mi)")),
        target_hr_zone=_s(row.get("HR Zone")).upper() or None, target_rounds=_int(row.get("Rounds")),
        work_sec=_int(row.get("Work (sec)")), interval_rest_sec=_int(row.get("Interval Rest (sec)")),
        pack_weight_lb=_num(row.get("Pack (lb)")), hold_sec=_int(row.get("Hold (sec)")),
        progression_text=prog_text, notes=_s(row.get("Notes")), **vals,
        **{k: (int(v) if k != "load_step" and v is not None else v) for k, v in rules.items()},
    )
    db.add(pi)
    stats["prescriptions"] += 1
    return pi


def _import_flat(db: Session, df: pd.DataFrame, program: Program, stats: Dict) -> None:
    df.columns = [str(c).strip() for c in df.columns]
    if "Exercise" not in df.columns:
        raise ValueError("The sheet needs an 'Exercise' column. Download the template to see the layout.")
    last_day = 1
    for idx, r in df.iterrows():
        row = r.to_dict()
        ex = _s(row.get("Exercise"))
        if not ex:
            continue
        week = _int(row.get("Week")) or 1
        day = _int(row.get("Day")) or last_day
        last_day = day
        area = area_by_slug(db, _s(row.get("Area")))
        cat = find_or_create_category(db, area, _s(row.get("Category")) or "General")
        _apply_row(db, program, week, day, int(idx), area, cat, ex, row, stats)
        name = _s(row.get("Day Name"))
        if name:
            stats["day_names"][day] = name


def _rp_sheet_rows(ws_df: pd.DataFrame) -> List[Dict]:
    header_idx = None
    for i, row in ws_df.iterrows():
        vals = [str(v).strip() for v in row.tolist()]
        if "Exercise" in vals and "Sets" in vals:
            header_idx = i
            break
    if header_idx is None:
        return []
    header = [str(v).strip() for v in ws_df.iloc[header_idx].tolist()]
    end = header.index("Notes") + 1 if "Notes" in header else len(header)
    rows = []
    for i in range(header_idx + 1, len(ws_df)):
        vals = ws_df.iloc[i].tolist()[:end]
        rows.append({header[j]: vals[j] for j in range(end) if header[j] and header[j] != "nan"})
    return rows


def _import_rp(db: Session, sheets: Dict[str, pd.DataFrame], program: Program, stats: Dict) -> List[int]:
    week_sheets = sorted(((int(re.search(r"\d+", n).group()), n) for n in sheets
                          if re.match(r"^\s*week\s*\d+\s*$", n, re.I)))
    lift_area = area_by_slug(db, "weight_training")
    rules_by_name = {}
    for name, df in sheets.items():
        if name.strip().lower() == "exercise table":
            for row in _rp_sheet_rows(df):
                ex, prog = _s(row.get("Exercise")), _s(row.get("Suggested Progression"))
                if ex and prog:
                    rules_by_name[clean_exercise_name(ex).lower()] = prog
    totals = {}
    for wn, sheet in week_sheets:
        day = 1
        order = 0
        prev_ss = None
        ss_count = 0
        week_sets = 0
        for row in _rp_sheet_rows(sheets[sheet]):
            d = _int(row.get("Day"))
            if d:
                day = d
                prev_ss = None
            mg = _s(row.get("Muscle Group"))
            ex = _s(row.get("Exercise"))
            if mg.lower().startswith("rest") or (ex.lower().startswith("rest") and not mg):
                stats["day_names"][day] = mg or ex
                stats["rest_days"].add(day)
                continue
            if not ex:
                continue
            group = None
            if re.search(r"\sSS$", ex, re.I):
                if prev_ss is None:
                    ss_count += 1
                    prev_ss = f"S{day}{chr(64 + ss_count)}"
                group = prev_ss
            else:
                prev_ss = None
            known = (db.query(CatalogItem).filter(CatalogItem.area_id == lift_area.id)
                     .filter(CatalogItem.name.ilike(clean_exercise_name(ex))).first())
            cat = known.category if (known and not mg) else find_or_create_category(db, lift_area, mg or "General")
            row = dict(row)
            row["Progression"] = rules_by_name.get(clean_exercise_name(ex).lower(), "")
            pi = _apply_row(db, program, wn, day, order, lift_area, cat, ex, row, stats, group=group)
            order += 1
            week_sets += pi.target_sets or 0
        totals[wn] = week_sets
    deloads = []
    weeks = [w for w, _ in week_sheets]
    for prev, cur in zip(weeks, weeks[1:]):
        if totals.get(prev) and totals.get(cur, 0) < 0.6 * totals[prev]:
            deloads.append(cur)
    return deloads


def import_program(db: Session, data: bytes, filename: str, name: str, weeks: Optional[int] = None,
                   deloads: Optional[List[int]] = None, build_from_week1: bool = False) -> Dict:
    stats = {"created_items": 0, "prescriptions": 0, "day_names": {}, "rest_days": set()}
    if filename.lower().endswith(".csv"):
        sheets = {"Program": pd.read_csv(io.BytesIO(data))}
    else:
        sheets = pd.read_excel(io.BytesIO(data), sheet_name=None, header=None)
    program = Program(name=name or "Imported Program", weeks=weeks or 5)
    db.add(program)
    db.flush()
    is_rp = any(re.match(r"^\s*week\s*\d+\s*$", n, re.I) for n in sheets)
    detected_deloads: List[int] = []
    if is_rp:
        detected_deloads = _import_rp(db, sheets, program, stats)
        fmt = "RP-style workbook (one tab per week)"
    else:
        first = sheets.get("Program") if "Program" in sheets else next(iter(sheets.values()))
        if not filename.lower().endswith(".csv"):
            first.columns = first.iloc[0]
            first = first.iloc[1:].reset_index(drop=True)
        _import_flat(db, first, program, stats)
        fmt = "Training Hub template"
    db.flush()
    db.refresh(program)
    max_week = max((i.week_number for i in program.items), default=1)
    program.weeks = max(weeks or 0, max_week)
    use_deloads = deloads if deloads is not None else detected_deloads
    set_weeks(db, program, use_deloads)
    for dn, nm in stats["day_names"].items():
        db.add(ProgramDay(program_id=program.id, day_number=dn, name=nm, is_rest=dn in stats["rest_days"]))
    db.flush()
    db.refresh(program)
    ensure_days(db, program)
    generated = 0
    if build_from_week1 and program.weeks > 1:
        generated = generate_weeks(db, program, 1)
    db.commit()
    return {"program_id": program.id, "name": program.name, "format": fmt, "weeks": program.weeks,
            "deload_weeks": use_deloads, "prescriptions": stats["prescriptions"] + generated,
            "new_catalog_items": stats["created_items"]}


# ---------------------------------------------------------------- KPI import

def import_kpis(db: Session, data: bytes, filename: str) -> Dict:
    df = pd.read_csv(io.BytesIO(data)) if filename.lower().endswith(".csv") else pd.read_excel(io.BytesIO(data))
    df.columns = [str(c).strip() for c in df.columns]
    if "Date" not in df.columns:
        raise ValueError("Needs a 'Date' column.")
    kpi_area = area_by_slug(db, "kpis")
    if "Metric" in df.columns and "Value" in df.columns:
        long = df[["Date", "Metric", "Value"] + (["Notes"] if "Notes" in df.columns else [])]
    else:
        long = df.melt(id_vars=["Date"], var_name="Metric", value_name="Value")
    added = skipped = 0
    for _, r in long.iterrows():
        val = _num(r["Value"])
        metric = _s(r["Metric"])
        if val is None or not metric:
            continue
        d = pd.to_datetime(r["Date"]).date()
        cat = find_or_create_category(db, kpi_area, "Body Composition")
        item, _ = find_or_create_item(db, kpi_area, cat, metric)
        exists = db.query(KPIMeasurement).filter(KPIMeasurement.catalog_item_id == item.id,
                                                 KPIMeasurement.measured_date == d,
                                                 KPIMeasurement.value == val).first()
        if exists:
            skipped += 1
            continue
        db.add(KPIMeasurement(catalog_item_id=item.id, measured_date=d, value=val, source="import",
                              notes=_s(r.get("Notes")) if "Notes" in long.columns else ""))
        added += 1
    db.commit()
    return {"added": added, "skipped_duplicates": skipped}


# ---------------------------------------------------------------- Strava / activity CSV import

STRAVA_TYPES = {
    "run": ("Running", "Zone 2 Easy Run"), "trail run": ("Running", "Zone 2 Easy Run"),
    "virtual run": ("Running", "Zone 2 Easy Run"),
    "ride": ("Cycling & Rowing", "Zone 2 Bike"), "virtual ride": ("Cycling & Rowing", "Zone 2 Bike"),
    "virtualride": ("Cycling & Rowing", "Zone 2 Bike"), "rowing": ("Cycling & Rowing", "Zone 2 Row"),
    "swim": ("Swimming", "Easy Swim"), "hike": ("Walking & Hiking", "Hike"), "walk": ("Walking & Hiking", "Walk"),
    "workout": ("Circuits & Metcons", "AMRAP Circuit"), "hiit": ("HIIT & VO2", "4x4 Min VO2 Intervals"),
}


def _col(df: pd.DataFrame, *names) -> Optional[str]:
    lower = {c.lower(): c for c in df.columns}
    for n in names:
        if n.lower() in lower:
            return lower[n.lower()]
    return None


def hr_zone(avg_hr: Optional[float], max_hr: Optional[float]) -> Optional[str]:
    if not avg_hr or not max_hr:
        return None
    p = avg_hr / max_hr
    return "Z1" if p < .6 else "Z2" if p < .7 else "Z3" if p < .8 else "Z4" if p < .9 else "Z5"


def import_activities(db: Session, data: bytes, distance_unit: str = "km") -> Dict:
    df = pd.read_csv(io.BytesIO(data))
    # Strava's bulk export repeats some headers (e.g. two 'Distance' columns); keep the first.
    df = df.loc[:, ~df.columns.duplicated()]
    c_id = _col(df, "Activity ID", "id")
    c_date = _col(df, "Activity Date", "Date", "start_date_local", "Start Time")
    c_type = _col(df, "Activity Type", "Type", "sport_type")
    c_name = _col(df, "Activity Name", "Name")
    c_time = _col(df, "Moving Time", "Elapsed Time", "moving_time", "Duration (min)")
    c_dist = _col(df, "Distance", "distance", "Distance (mi)", "Distance (km)")
    c_avg = _col(df, "Average Heart Rate", "average_heartrate", "Avg HR")
    c_max = _col(df, "Max Heart Rate", "max_heartrate", "Max HR")
    if not (c_date and c_type):
        raise ValueError("Couldn't find date and activity type columns. Use Strava's activities.csv export.")
    st = settings_dict(db)
    user_max_hr = _num(st.get("max_hr"))
    cardio = area_by_slug(db, "cardiovascular")
    added = skipped = 0
    for _, r in df.iterrows():
        ext = _s(r.get(c_id)) if c_id else ""
        if ext and db.query(WorkoutSession).filter(WorkoutSession.external_source == "strava",
                                                   WorkoutSession.external_id == ext).first():
            skipped += 1
            continue
        atype = _s(r.get(c_type)).lower()
        cat_name, item_name = STRAVA_TYPES.get(atype, ("Cycling & Rowing", _s(r.get(c_type)) or "Other cardio"))
        cat = find_or_create_category(db, cardio, cat_name)
        if cat.target_unit == "miles" and cat_name == "Walking & Hiking":
            cat.target_unit = "minutes"
        item, _ = find_or_create_item(db, cardio, cat, item_name)
        raw_time = _num(r.get(c_time)) if c_time else None
        minutes = (raw_time / 60.0 if raw_time and c_time and "min" not in c_time.lower() else raw_time)
        dist = _num(r.get(c_dist)) if c_dist else None
        if dist is not None:
            if c_dist and c_dist.lower() == "distance" and dist > 1000:  # Strava API gives metres
                dist = dist / 1000.0
            if distance_unit == "km" and not (c_dist and "mi" in c_dist.lower()):
                dist = dist * 0.621371
        avg = _num(r.get(c_avg)) if c_avg else None
        mx = _num(r.get(c_max)) if c_max else None
        d = pd.to_datetime(r.get(c_date), errors="coerce")
        if pd.isna(d):
            continue
        s = WorkoutSession(session_date=d.date(), title=_s(r.get(c_name)) if c_name else item.name,
                           external_source="strava", external_id=ext or None)
        db.add(s)
        db.flush()
        b = Block(session_id=s.id, modality="hiit_circuit" if item.item_type in ("hiit_interval", "circuit") else "cardio")
        db.add(b)
        db.flush()
        db.add(Entry(block_id=b.id, catalog_item_id=item.id, duration_min=round(minutes, 1) if minutes else None,
                     distance_miles=round(dist, 2) if dist else None, avg_hr=int(avg) if avg else None,
                     max_hr=int(mx) if mx else None, hr_zone=hr_zone(avg, user_max_hr)))
        added += 1
    db.commit()
    return {"added": added, "skipped_duplicates": skipped}
