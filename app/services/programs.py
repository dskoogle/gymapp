"""Programs: progression rules, generating weeks 2..N (with deloads), and finding today's workout."""
import math
import re
from typing import Dict, List, Optional

from sqlalchemy.orm import Session

from ..models import CatalogItem, Program, ProgramDay, ProgramItem, ProgramWeek, WorkoutSession

DELOAD_SET_FACTOR = 0.5
DELOAD_REP_FACTOR = 0.6
DELOAD_CARDIO_FACTOR = 0.6

_NUM = r"(\d+(?:\.\d+)?)"


def parse_progression(text: str) -> Dict[str, Optional[float]]:
    """Turn RP-style text like 'Add 5 lbs weekly, add sets after week 2' into numbers."""
    out = {"load_step": None, "load_every_weeks": None, "sets_every_weeks": None,
           "sets_after_week": None, "reps_step": None}
    if not text:
        return out
    t = text.lower()
    m = re.search(rf"add {_NUM} ?(?:lbs?|pounds?|kg)\b(?: per week| weekly| every (\d+) weeks?| every week)?", t)
    if m:
        out["load_step"] = float(m.group(1))
        out["load_every_weeks"] = int(m.group(2)) if m.group(2) else 1
    m = re.search(rf"add {_NUM} (?:total )?reps?\b", t)
    if m:
        out["reps_step"] = int(float(m.group(1)))
    if re.search(r"add (?:a )?sets? (?:weekly|every week|each week)", t):
        out["sets_every_weeks"], out["sets_after_week"] = 1, 1
    m = re.search(r"add (?:a )?sets? after week (\d+)", t)
    if m:
        out["sets_every_weeks"], out["sets_after_week"] = 1, int(m.group(1))
    m = re.search(r"add (?:a )?sets? every (\d+) weeks?", t)
    if m:
        out["sets_every_weeks"], out["sets_after_week"] = int(m.group(1)), 1
    return out


def parse_reps(value) -> Dict:
    """'8' -> fixed, '8-12' -> range, 'AMAP' -> as many as possible, 'AFAP' -> handled by caller."""
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return {"rep_scheme": "fixed", "reps_low": None, "reps_high": None}
    s = str(value).strip().upper()
    if s in ("AMAP", "AMRAP", "MAX"):
        return {"rep_scheme": "amap", "reps_low": None, "reps_high": None}
    m = re.match(r"^(\d+)\s*[-–to]+\s*(\d+)$", s)
    if m:
        return {"rep_scheme": "range", "reps_low": int(m.group(1)), "reps_high": int(m.group(2))}
    try:
        n = int(float(s))
        return {"rep_scheme": "fixed", "reps_low": n, "reps_high": n}
    except ValueError:
        return {"rep_scheme": "fixed", "reps_low": None, "reps_high": None}


def deload_weeks(program: Program) -> List[int]:
    return [w.week_number for w in program.week_rows if w.is_deload]


def set_weeks(db: Session, program: Program, deloads: List[int]) -> None:
    existing = {w.week_number: w for w in program.week_rows}
    for n in range(1, program.weeks + 1):
        row = existing.get(n)
        if row is None:
            row = ProgramWeek(program_id=program.id, week_number=n)
            db.add(row)
            program.week_rows.append(row)
        row.is_deload = n in deloads
        row.label = "Deload" if n in deloads else ""
    for n, row in existing.items():
        if n > program.weeks:
            db.delete(row)


def _round(v: Optional[float], step: float) -> Optional[float]:
    if v is None:
        return None
    step = step or 5.0
    return round(round(v / step) * step, 2)


_COPY_FIELDS = [
    "catalog_item_id", "day_number", "order_index", "group_label", "rep_scheme", "target_sets",
    "reps_low", "reps_high", "afap_total_reps", "target_weight", "bodyweight", "target_rpe",
    "target_rir", "rest_sec", "target_duration_min", "target_distance", "target_hr_zone",
    "target_rounds", "work_sec", "interval_rest_sec", "pack_weight_lb", "hold_sec",
    "progression_text", "load_step", "load_every_weeks", "sets_every_weeks", "sets_after_week",
    "reps_step", "notes",
]


def _progress(base: ProgramItem, step: int, item: CatalogItem) -> Dict:
    """Prescription for a normal (non-deload) week, `step` weeks of progression after the base week."""
    d = {f: getattr(base, f) for f in _COPY_FIELDS}
    if step <= 0:
        return d
    if base.load_step and base.target_weight is not None:
        every = base.load_every_weeks or 1
        d["target_weight"] = _round(base.target_weight + base.load_step * (step // every), item.rounding_step)
    if base.sets_every_weeks and base.target_sets:
        after = base.sets_after_week or 1
        d["target_sets"] = base.target_sets + max(0, (step + 1) - after) // base.sets_every_weeks
    if base.reps_step:
        if base.rep_scheme == "afap" and base.afap_total_reps:
            d["afap_total_reps"] = base.afap_total_reps + base.reps_step * step
        elif base.reps_low:
            d["reps_low"] = base.reps_low + base.reps_step * step
            d["reps_high"] = (base.reps_high or base.reps_low) + base.reps_step * step
    lever = item.progression_lever
    if item.area.slug == "cardiovascular":
        if lever == "distance" and base.target_distance:
            d["target_distance"] = round(base.target_distance * (1.10 ** step), 1)
        elif lever == "duration" and base.target_duration_min:
            d["target_duration_min"] = round(base.target_duration_min * (1.10 ** step))
        elif lever == "rounds" and base.target_rounds:
            d["target_rounds"] = base.target_rounds + step // 2
        elif lever == "rest" and base.interval_rest_sec:
            d["interval_rest_sec"] = max(15, base.interval_rest_sec - 10 * step)
    if item.area.slug == "therapeutics" and base.hold_sec:
        d["hold_sec"] = base.hold_sec + 5 * step
    return d


def _deload(base: ProgramItem, item: CatalogItem) -> Dict:
    d = {f: getattr(base, f) for f in _COPY_FIELDS}
    if base.target_sets:
        d["target_sets"] = max(1, math.ceil(base.target_sets * DELOAD_SET_FACTOR))
    if base.reps_low:
        d["reps_low"] = max(1, round(base.reps_low * DELOAD_REP_FACTOR))
        d["reps_high"] = max(d["reps_low"], round((base.reps_high or base.reps_low) * DELOAD_REP_FACTOR))
    if base.rep_scheme == "amap" and base.reps_low is None:
        d["rep_scheme"] = "fixed"
        d["reps_low"] = d["reps_high"] = 8
    if base.afap_total_reps:
        d["afap_total_reps"] = max(1, round(base.afap_total_reps * 0.45))
    for f in ("target_distance", "target_duration_min"):
        if getattr(base, f):
            d[f] = round(getattr(base, f) * DELOAD_CARDIO_FACTOR, 1)
    if base.target_rounds:
        d["target_rounds"] = max(1, math.ceil(base.target_rounds / 2))
    if base.target_rpe:
        d["target_rpe"] = min(base.target_rpe, 6.0)
    d["notes"] = ("Deload. " + (base.notes or "")).strip()
    return d


def generate_weeks(db: Session, program: Program, source_week: int = 1) -> int:
    """Rebuild every week after `source_week` from the source week's prescriptions and rules.

    Normal weeks progress per each item's rule. Deload weeks drop sets about half, reps about
    40%, and go back to the source week's weights.
    """
    deloads = set(deload_weeks(program))
    base_items = [i for i in program.items if i.week_number == source_week]
    db.query(ProgramItem).filter(ProgramItem.program_id == program.id,
                                 ProgramItem.week_number > source_week).delete()
    db.flush()
    created = 0
    step = 0
    for w in range(source_week + 1, program.weeks + 1):
        is_deload = w in deloads
        if not is_deload:
            step += 1
        for base in base_items:
            item = base.catalog_item
            vals = _deload(base, item) if is_deload else _progress(base, step, item)
            db.add(ProgramItem(program_id=program.id, week_number=w, **vals))
            created += 1
    db.flush()
    db.expire(program, ["items"])
    return created


def group_kind(count: int) -> str:
    return {1: "straight", 2: "superset"}.get(count, "giant set" if count <= 4 else "circuit")


def serialize_program_item(pi: ProgramItem) -> Dict:
    d = {f: getattr(pi, f) for f in _COPY_FIELDS}
    d.update(id=pi.id, week_number=pi.week_number, item_name=pi.catalog_item.name,
             area=pi.catalog_item.area.slug, metric_schema=pi.catalog_item.metric_schema,
             category=pi.catalog_item.category.name)
    d["prescription"] = describe_prescription(pi)
    return d


def describe_prescription(pi: ProgramItem) -> str:
    parts = []
    if pi.rep_scheme == "afap" and pi.afap_total_reps:
        parts.append(f"{pi.afap_total_reps} total reps, fewest sets possible")
    elif pi.target_sets:
        if pi.rep_scheme == "amap":
            parts.append(f"{pi.target_sets} sets x as many reps as possible")
        elif pi.reps_low and pi.reps_high and pi.reps_high != pi.reps_low:
            parts.append(f"{pi.target_sets} x {pi.reps_low}-{pi.reps_high}")
        elif pi.reps_low:
            parts.append(f"{pi.target_sets} x {pi.reps_low}")
        else:
            parts.append(f"{pi.target_sets} sets")
    if pi.bodyweight and not pi.target_weight:
        parts.append("bodyweight")
    elif pi.target_weight is not None:
        parts.append(f"@ {pi.target_weight:g} lb" + (" + bodyweight" if pi.bodyweight else ""))
    if pi.target_rpe:
        parts.append(f"RPE {pi.target_rpe:g}")
    if pi.target_rir is not None:
        parts.append(f"{pi.target_rir:g} RIR")
    if pi.target_rounds:
        work = f" x {pi.work_sec}s on" if pi.work_sec else ""
        rest = f" / {pi.interval_rest_sec}s off" if pi.interval_rest_sec else ""
        parts.append(f"{pi.target_rounds} rounds{work}{rest}")
    if pi.target_distance:
        parts.append(f"{pi.target_distance:g} mi")
    if pi.target_duration_min:
        parts.append(f"{pi.target_duration_min:g} min")
    if pi.target_hr_zone:
        parts.append(pi.target_hr_zone)
    if pi.pack_weight_lb:
        parts.append(f"{pi.pack_weight_lb:g} lb pack")
    if pi.hold_sec:
        parts.append(f"{pi.hold_sec}s holds")
    return ", ".join(parts)


def serialize_program(program: Program, include_items: bool = True) -> Dict:
    d = {
        "id": program.id, "name": program.name, "description": program.description,
        "weeks": program.weeks, "start_date": program.start_date, "is_active": program.is_active,
        "deload_weeks": deload_weeks(program),
        "days": [{"day_number": x.day_number, "name": x.name, "is_rest": x.is_rest, "notes": x.notes}
                 for x in program.days],
    }
    if include_items:
        d["items"] = [serialize_program_item(i) for i in program.items]
    return d


def logged_days(db: Session, program_id: int) -> set:
    rows = db.query(WorkoutSession.program_week, WorkoutSession.program_day).filter(
        WorkoutSession.program_id == program_id, WorkoutSession.program_week.isnot(None)).all()
    return {(w, d) for w, d in rows}


def next_program_day(db: Session, program: Program) -> Optional[Dict]:
    done = logged_days(db, program.id)
    rest_days = {d.day_number for d in program.days if d.is_rest}
    day_numbers = sorted({i.day_number for i in program.items} | {d.day_number for d in program.days})
    for w in range(1, program.weeks + 1):
        for dn in day_numbers:
            if dn in rest_days or (w, dn) in done:
                continue
            if any(i.week_number == w and i.day_number == dn for i in program.items):
                return {"week": w, "day": dn}
    return None


def day_items(program: Program, week: int, day: int) -> List[ProgramItem]:
    return [i for i in program.items if i.week_number == week and i.day_number == day]


def day_groups(items: List[ProgramItem]) -> List[Dict]:
    """Bundle items into straight sets, supersets (2) and giant sets (3-4), keeping order."""
    groups: List[Dict] = []
    by_label: Dict[str, Dict] = {}
    for pi in sorted(items, key=lambda x: x.order_index):
        if pi.group_label:
            g = by_label.get(pi.group_label)
            if g is None:
                g = {"label": pi.group_label, "items": []}
                by_label[pi.group_label] = g
                groups.append(g)
            g["items"].append(pi)
        else:
            groups.append({"label": None, "items": [pi]})
    for g in groups:
        g["kind"] = group_kind(len(g["items"]))
    return groups


def ensure_days(db: Session, program: Program) -> None:
    have = {d.day_number for d in program.days}
    for dn in sorted({i.day_number for i in program.items} - have):
        db.add(ProgramDay(program_id=program.id, day_number=dn, name=f"Day {dn}"))
