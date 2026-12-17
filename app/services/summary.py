"""Weekly totals, landmark checks, cardio guardrails, pain hotspots and KPI trends."""
from collections import defaultdict
from datetime import date, timedelta
from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from ..models import (
    Area, Block, CatalogItem, Category, Entry, KPIMeasurement, PainReport, Setting, WorkoutSession,
)
from .progression import RED_FLAG_SENSATIONS

ZONE_WEIGHT = {"Z1": 1.0, "Z2": 2.0, "Z3": 3.0, "Z4": 4.0, "Z5": 5.0}
HI_ZONES = {"Z4", "Z5"}


def settings_dict(db: Session) -> Dict[str, str]:
    return {s.key: s.value for s in db.query(Setting).all()}


def _f(v, default=None):
    try:
        return float(v) if v not in (None, "") else default
    except ValueError:
        return default


def week_start(d: date) -> date:
    return d - timedelta(days=d.weekday())


def _entry_minutes(e: Entry) -> float:
    if e.duration_min:
        return e.duration_min
    if e.rounds and e.work_sec:
        return e.rounds * (e.work_sec + (e.rest_sec or 0)) / 60.0
    if e.completion_sec:
        return e.completion_sec / 60.0
    return 0.0


def _hi_minutes(e: Entry, item: CatalogItem) -> float:
    if e.zone4_5_min is not None:
        return e.zone4_5_min
    if item.item_type == "hiit_interval":
        if e.rounds and e.work_sec:
            return e.rounds * e.work_sec / 60.0
        return _entry_minutes(e) * 0.5
    if e.hr_zone in HI_ZONES:
        return _entry_minutes(e)
    if item.item_type == "circuit":
        return _entry_minutes(e) * 0.7
    return 0.0


def compute_totals(db: Session, start: date, end: date) -> Dict:
    rows = (db.query(Entry, WorkoutSession, CatalogItem)
            .join(Block, Entry.block_id == Block.id)
            .join(WorkoutSession, Block.session_id == WorkoutSession.id)
            .join(CatalogItem, Entry.catalog_item_id == CatalogItem.id)
            .filter(WorkoutSession.session_date >= start, WorkoutSession.session_date <= end).all())
    sets = defaultdict(float)
    minutes = defaultdict(float)
    miles = defaultdict(float)
    loaded_miles = defaultdict(float)
    sessions = defaultdict(set)
    entries_count = defaultdict(int)
    zone_min = defaultdict(float)
    lifting_volume = 0.0
    working_sets = 0
    aerobic_min = 0.0
    hi_min = 0.0
    training_load = 0.0
    impact_load = 0.0
    session_ids = set()
    days_trained = set()
    for e, s, item in rows:
        session_ids.add(s.id)
        days_trained.add(s.session_date)
        cat = item.category_id
        entries_count[cat] += 1
        sessions[cat].add(s.id)
        slug = item.area.slug
        if slug == "weight_training":
            if e.is_warmup or not e.completed:
                continue
            sets[cat] += 1.0
            working_sets += 1
            for m in item.muscles:
                sets[m.category_id] += m.fraction or 0.5
                sessions[m.category_id].add(s.id)
            if e.reps:
                lifting_volume += (e.weight or 0) * e.reps
        elif slug == "cardiovascular":
            mins = _entry_minutes(e)
            mi = e.distance_miles or 0.0
            minutes[cat] += mins
            miles[cat] += mi
            if e.pack_weight_lb:
                loaded_miles[cat] += mi * e.pack_weight_lb
            zone = e.hr_zone or ("Z4" if item.item_type in ("hiit_interval", "circuit") else "Z2")
            hi = _hi_minutes(e, item)
            hi_min += hi
            zone_min[zone] += mins
            aerobic_min += mins
            training_load += mins * (item.metabolic_factor or 1.0) * ZONE_WEIGHT.get(zone, 2.0)
            pack_mult = 1 + (e.pack_weight_lb or 0) / 100.0
            impact_load += mi * (item.impact_factor or 0.0) * pack_mult
        elif slug == "therapeutics":
            minutes[cat] += (e.hold_sec or 0) / 60.0
    return {
        "sets": sets, "minutes": minutes, "miles": miles, "loaded_miles": loaded_miles,
        "sessions": {k: len(v) for k, v in sessions.items()}, "entries": entries_count,
        "zone_min": dict(zone_min), "lifting_volume": lifting_volume, "working_sets": working_sets, "aerobic_min": aerobic_min,
        "hi_min": hi_min, "training_load": training_load, "impact_load": impact_load,
        "session_count": len(session_ids), "days_trained": len(days_trained),
    }


def _actual(cat: Category, totals: Dict, weeks: int) -> float:
    unit = cat.target_unit
    if unit == "entries":
        v = totals["entries"].get(cat.id, 0)
    elif unit in ("sets", "minutes", "miles", "loaded_miles", "sessions"):
        v = totals[unit].get(cat.id, 0)
    else:
        v = 0
    return round(v / weeks, 1)


def landmark_status(cat: Category, actual: float) -> Dict:
    mode = cat.goal_mode or "maintain"
    if mode == "off":
        floor = None
    elif mode == "maintain":
        floor = cat.maintain_min if cat.maintain_min is not None else (
            round(cat.weekly_min * 0.5, 1) if cat.weekly_min else None)
    else:
        floor = cat.weekly_min
    ceiling = cat.weekly_max if mode != "off" else None
    if mode == "off":
        status = "off"
    elif floor is not None and actual < floor:
        status = "below_min"
    elif ceiling is not None and actual > ceiling:
        status = "above_max"
    else:
        status = "in_range"
    return {"category_id": cat.id, "category": cat.name, "area": cat.area.slug, "goal_mode": mode,
            "unit": cat.target_unit, "actual": actual, "min": floor, "max": ceiling, "status": status}


def summary(db: Session, end_date: Optional[date] = None, weeks: int = 1) -> Dict:
    """Calendar weeks (Mon-Sun) ending with the week containing end_date.

    With weeks > 1 every number is a weekly average, so it can be compared with weekly targets.
    """
    end_date = end_date or date.today()
    end_wk = week_start(end_date)
    start = end_wk - timedelta(days=7 * (weeks - 1))
    end = end_wk + timedelta(days=6)
    totals = compute_totals(db, start, end)
    st = settings_dict(db)
    cats = db.query(Category).join(Area).order_by(Area.sort, Category.name).all()
    landmarks = []
    for c in cats:
        if c.area.slug == "kpis":
            continue
        has_target = c.weekly_min is not None or c.weekly_max is not None
        a = _actual(c, totals, weeks)
        if has_target or a:
            landmarks.append(landmark_status(c, a))

    aerobic = totals["aerobic_min"] / weeks
    hi = totals["hi_min"] / weeks
    hi_share = round(100 * hi / aerobic, 1) if aerobic else 0.0
    guardrails = []
    amin = _f(st.get("aerobic_min_weekly"))
    amax = _f(st.get("aerobic_max_weekly"))
    if amin:
        guardrails.append({"name": "Aerobic minutes", "actual": round(aerobic), "min": amin, "max": amax,
                           "status": "below_min" if aerobic < amin else ("above_max" if amax and aerobic > amax else "in_range")})
    hmax = _f(st.get("hi_share_max"), 20.0)
    guardrails.append({"name": "High-intensity share (%)", "actual": hi_share, "min": None, "max": hmax,
                       "status": "above_max" if hi_share > hmax else "in_range",
                       "note": "Zone 4-5 minutes as a share of all cardio (80/20 rule)."})
    ramp = _f(st.get("ramp_max_pct"), 10.0)
    if weeks == 1:
        prev = compute_totals(db, start - timedelta(days=7), start - timedelta(days=1))
        for c in cats:
            if c.area.slug != "cardiovascular" or c.target_unit != "miles":
                continue
            now, before = totals["miles"].get(c.id, 0), prev["miles"].get(c.id, 0)
            if before > 0 and now > 0:
                change = round(100 * (now - before) / before, 1)
                guardrails.append({"name": f"{c.name} weekly ramp (%)", "actual": change, "min": None, "max": ramp,
                                   "status": "above_max" if change > ramp else "in_range",
                                   "note": f"{before:g} mi last week, {now:g} mi this week."})

    lifting_by_cat = {c.name: round(totals["sets"].get(c.id, 0) / weeks, 1)
                      for c in cats if c.area.slug == "weight_training" and totals["sets"].get(c.id)}
    return {
        "window": {"start": str(start), "end": str(end), "weeks": weeks,
                   "note": "weekly averages" if weeks > 1 else "one calendar week"},
        "weight_training": {"sets_by_muscle": lifting_by_cat,
                            "volume_lb": round(totals["lifting_volume"] / weeks)},
        "cardiovascular": {
            "minutes_by_zone": {k: round(v / weeks, 1) for k, v in sorted(totals["zone_min"].items())},
            "aerobic_minutes": round(aerobic), "high_intensity_minutes": round(hi, 1),
            "high_intensity_share_pct": hi_share, "training_load": round(totals["training_load"] / weeks),
            "impact_load": round(totals["impact_load"] / weeks, 1),
            "miles_by_category": {c.name: round(totals["miles"][c.id] / weeks, 1)
                                  for c in cats if totals["miles"].get(c.id)},
            "loaded_miles_lb": {c.name: round(totals["loaded_miles"][c.id] / weeks)
                                for c in cats if totals["loaded_miles"].get(c.id)},
        },
        "therapeutics": {"sessions_by_category": {c.name: round(totals["sessions"].get(c.id, 0) / weeks, 1)
                                                  for c in cats if c.area.slug == "therapeutics"
                                                  and totals["sessions"].get(c.id)}},
        "sessions_per_week": round(totals["session_count"] / weeks, 1),
        "days_trained_per_week": round(totals["days_trained"] / weeks, 1),
        "landmarks": landmarks,
        "guardrails": guardrails,
    }


def weekly_history(db: Session, weeks: int = 8, end_date: Optional[date] = None) -> List[Dict]:
    end_date = end_date or date.today()
    out = []
    cats = {c.id: c for c in db.query(Category).all()}
    for i in range(weeks - 1, -1, -1):
        ws = week_start(end_date) - timedelta(days=7 * i)
        t = compute_totals(db, ws, ws + timedelta(days=6))
        out.append({
            "week_start": str(ws),
            "working_sets": t["working_sets"],
            "volume_lb": round(t["lifting_volume"]),
            "aerobic_min": round(t["aerobic_min"]),
            "hi_min": round(t["hi_min"], 1),
            "run_miles": round(sum(v for k, v in t["miles"].items() if cats[k].name == "Running"), 1),
            "miles": round(sum(t["miles"].values()), 1),
            "impact_load": round(t["impact_load"], 1),
            "sessions": t["session_count"],
        })
    return out


def pain_analysis(db: Session, end_date: Optional[date] = None, days: int = 28) -> Dict:
    end_date = end_date or date.today()
    start = end_date - timedelta(days=days - 1)
    reports = (db.query(PainReport).filter(PainReport.report_date >= start, PainReport.report_date <= end_date)
               .order_by(PainReport.report_date).all())
    groups: Dict[Tuple[str, str], List[PainReport]] = defaultdict(list)
    for r in reports:
        groups[(r.body_area.strip().lower(), r.side or "n/a")].append(r)

    # Recent training that loads each joint/tissue, for linking pain to load.
    rows = (db.query(Entry, WorkoutSession, CatalogItem)
            .join(Block, Entry.block_id == Block.id)
            .join(WorkoutSession, Block.session_id == WorkoutSession.id)
            .join(CatalogItem, Entry.catalog_item_id == CatalogItem.id)
            .filter(WorkoutSession.session_date >= start - timedelta(days=3),
                    WorkoutSession.session_date <= end_date).all())

    hotspots = []
    for (area, side), rs in groups.items():
        levels = [r.pain_level for r in rs]
        avg = round(sum(levels) / len(levels), 1)
        half = len(levels) // 2
        trend = "steady"
        if len(levels) >= 3:
            first, second = levels[:half] or levels[:1], levels[half:]
            d = sum(second) / len(second) - sum(first) / len(first)
            trend = "worsening" if d >= 1 else ("improving" if d <= -1 else "steady")
        red = sorted({r.sensation for r in rs if r.sensation in RED_FLAG_SENSATIONS})
        flag = bool(red) or max(levels) >= 7 or (trend == "worsening" and len(rs) >= 3 and avg >= 4)
        linked = defaultdict(lambda: {"sessions": set(), "sets": 0})
        for r in rs:
            for e, s, item in rows:
                if not (r.report_date - timedelta(days=3) <= s.session_date <= r.report_date):
                    continue
                names = {t.tag.name.lower() for t in item.tags}
                if area in names or (r.catalog_item_id and r.catalog_item_id == item.id):
                    linked[item.name]["sessions"].add(s.id)
                    linked[item.name]["sets"] += 1
        linked_list = sorted(({"item": k, "sessions": len(v["sessions"]), "entries": v["sets"]}
                              for k, v in linked.items()), key=lambda x: -x["entries"])[:5]
        if flag:
            msg = ("Red-flag signs logged (" + ", ".join(red) + "). " if red else "") + \
                  "Get this checked by a physio or doctor before loading it further."
        elif avg >= 4:
            msg = "Recurring moderate pain. Reduce load on the linked exercises and add targeted rehab."
        else:
            msg = "Low-level. Keep an eye on it."
        hotspots.append({
            "body_area": area, "side": side, "reports": len(rs), "avg": avg, "max": max(levels),
            "latest": {"date": str(rs[-1].report_date), "level": rs[-1].pain_level, "sensation": rs[-1].sensation,
                       "timing": rs[-1].timing},
            "trend": trend, "red_flags": red, "see_clinician": flag, "message": msg,
            "linked_training": linked_list,
        })
    hotspots.sort(key=lambda h: (-int(h["see_clinician"]), -h["avg"], -h["reports"]))
    return {"window": {"start": str(start), "end": str(end_date), "days": days},
            "report_count": len(reports), "hotspots": hotspots}


def kpi_series(db: Session, item_id: int) -> Dict:
    item = db.get(CatalogItem, item_id)
    rows = (db.query(KPIMeasurement).filter(KPIMeasurement.catalog_item_id == item_id)
            .order_by(KPIMeasurement.measured_date, KPIMeasurement.id).all())
    points = []
    for i, r in enumerate(rows):
        window = [x.value for x in rows[: i + 1] if (r.measured_date - x.measured_date).days < 7]
        points.append({"id": r.id, "date": str(r.measured_date), "value": r.value,
                       "avg7": round(sum(window) / len(window), 2), "source": r.source, "notes": r.notes})
    change_28 = None
    if points:
        last = rows[-1]
        older = [x for x in rows if (last.measured_date - x.measured_date).days >= 28]
        if older:
            change_28 = round(points[-1]["avg7"] - older[-1].value, 2)
    return {"item_id": item_id, "name": item.name if item else "", "unit": item.unit if item else "",
            "points": points, "latest": points[-1] if points else None, "change_28d": change_28}
