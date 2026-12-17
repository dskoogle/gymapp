"""Next-step recommendations for lifting, conditioning and therapy, based on your history."""
from datetime import date, timedelta
from typing import Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from ..models import Block, CatalogItem, Entry, PainReport, ProgramItem, WorkoutSession

DAMPEN = 0.95
RED_FLAG_SENSATIONS = {"sharp", "numbness", "tingling", "swelling", "instability"}


def round_to(value: float, step: float = 5.0) -> float:
    step = step or 5.0
    return round(round(value / step) * step, 2)


def estimate_1rm(weight: float, reps: int) -> float:
    """Epley formula, same as the RP template's calculator."""
    if not weight or not reps:
        return 0.0
    return weight if reps <= 1 else weight * (1 + reps / 30.0)


def weight_for_reps(e1rm: float, reps: int, step: float = 5.0) -> float:
    return round_to((e1rm * DAMPEN) / (1 + reps / 30.0), step)


def recent_sessions(db: Session, item_id: int, limit: int = 6,
                    before: Optional[date] = None) -> List[Tuple[WorkoutSession, List[Entry]]]:
    """Most recent sessions that include this item, newest first, with their entries for it."""
    q = (db.query(Entry, WorkoutSession)
         .join(Block, Entry.block_id == Block.id)
         .join(WorkoutSession, Block.session_id == WorkoutSession.id)
         .filter(Entry.catalog_item_id == item_id))
    if before:
        q = q.filter(WorkoutSession.session_date < before)
    rows = q.order_by(WorkoutSession.session_date.desc(), WorkoutSession.id.desc(),
                      Entry.order_index, Entry.set_number).all()
    out: List[Tuple[WorkoutSession, List[Entry]]] = []
    index: Dict[int, int] = {}
    for e, s in rows:
        if s.id not in index:
            if len(out) >= limit:
                break
            index[s.id] = len(out)
            out.append((s, []))
        out[index[s.id]][1].append(e)
    return out


def _working(entries: List[Entry]) -> List[Entry]:
    return [e for e in entries if not e.is_warmup and e.completed]


def _target_rpe(pi: Optional[ProgramItem]) -> float:
    if pi is not None:
        if pi.target_rpe:
            return pi.target_rpe
        if pi.target_rir is not None:
            return 10 - pi.target_rir
    return 8.5


def _session_rpe(e: Entry) -> Optional[float]:
    if e.rpe is not None:
        return e.rpe
    if e.rir is not None:
        return 10 - e.rir
    return None


def recommend_lift(db: Session, item: CatalogItem, pi: Optional[ProgramItem] = None) -> Dict:
    history = recent_sessions(db, item.id)
    step = item.rounding_step or 5.0
    inc = item.load_increment or 5.0
    base = {"item_id": item.id, "name": item.name, "kind": "lift"}
    sets_with_load = [e for _, es in history for e in _working(es) if e.reps]
    e1rm = max((estimate_1rm(e.weight or 0, e.reps) for e in sets_with_load if e.weight), default=0.0)
    base["estimated_1rm"] = round(e1rm, 1) if e1rm else None
    base["rep_table"] = {r: weight_for_reps(e1rm, r, step) for r in (5, 6, 8, 10, 12, 15, 20)} if e1rm else {}

    if not history or not _working(history[0][1]):
        tgt_w = pi.target_weight if pi else None
        if pi and pi.rep_scheme == "afap" and pi.afap_total_reps:
            msg = f"No history yet. Get {pi.afap_total_reps} total reps in as few sets as you can, and log each set."
        elif (pi and pi.bodyweight or item.is_bodyweight) and not tgt_w:
            msg = "No history yet. Log your reps each set (add weight in the lb column if you use a belt or vest)."
        elif tgt_w:
            msg = "No history yet. Start at the planned weight (about RPE 7-8) and log RPE so the app can progress you."
        else:
            msg = "No history yet. Pick a weight you could lift for 2-3 more reps (about RPE 7-8) and log RPE so the app can progress you."
        base.update(action="baseline", suggested_weight=tgt_w, suggested_reps=pi.reps_low if pi else None,
                    message=msg, last=None)
        return base

    last_session, last_entries = history[0]
    work = _working(last_entries)
    top = max(work, key=lambda e: ((e.weight or 0), (e.reps or 0)))
    last_weight = top.weight or 0.0
    target_rpe = _target_rpe(pi)
    if pi and pi.reps_low:
        reps_low = pi.reps_low
    else:
        # No plan: the target is the rep count you've recently shown you can hold across all sets.
        shown = [min(e.reps or 0 for e in _working(es)) for _, es in history[:3] if _working(es)]
        reps_low = max(shown) if shown and max(shown) else (top.reps or 8)
    reps_high = pi.reps_high if pi and pi.reps_high else reps_low
    rpes = [r for r in (_session_rpe(e) for e in work) if r is not None]
    max_rpe = max(rpes) if rpes else None
    all_low = all((e.reps or 0) >= reps_low for e in work)
    all_high = all((e.reps or 0) >= reps_high for e in work)
    rpe_ok = max_rpe is None or max_rpe <= target_rpe + 0.5
    grinding = max_rpe is not None and max_rpe >= 9.5
    base["last"] = {"date": str(last_session.session_date), "sets": [
        {"weight": e.weight, "reps": e.reps, "rpe": _session_rpe(e)} for e in work]}

    def missed(entries: List[Entry]) -> bool:
        w = _working(entries)
        return bool(w) and any((e.reps or 0) < reps_low for e in w)

    missed_twice = len(history) >= 2 and missed(history[0][1]) and missed(history[1][1])

    scheme = pi.rep_scheme if pi else ("range" if reps_high > reps_low else "fixed")
    bodyweight_only = item.is_bodyweight and not last_weight

    if scheme == "amap":
        total = sum(e.reps or 0 for e in work)
        base.update(action="add_reps", suggested_weight=last_weight or None, suggested_reps=None,
                    message=f"Last time: {total} total reps over {len(work)} sets. Beat that total, then add {inc:g} lb.")
    elif scheme == "afap" and pi and pi.afap_total_reps:
        base.update(action="fewer_sets", suggested_weight=last_weight or None, suggested_reps=None,
                    message=f"Last time {len(work)} sets for {sum(e.reps or 0 for e in work)} reps. "
                            f"Hit {pi.afap_total_reps} total in fewer sets.")
    elif missed_twice:
        new_w = round_to(last_weight * 0.92, step) if last_weight else None
        base.update(action="reduce", suggested_weight=new_w, suggested_reps=reps_low,
                    message="Missed target reps two sessions in a row. Drop about 8% and rebuild, "
                            "or take a deload if other lifts are stalling too.")
    elif grinding or not all_low:
        base.update(action="hold", suggested_weight=last_weight or None, suggested_reps=reps_low,
                    message=f"Stay at {last_weight:g} lb and own all sets of {reps_low} before adding load."
                    if last_weight else f"Repeat and aim for {reps_low} clean reps on every set.")
    elif bodyweight_only:
        base.update(action="add_reps", suggested_weight=None, suggested_reps=(top.reps or reps_low) + 1,
                    message="Bodyweight: add a rep per set, or add load once sets get easy.")
    elif scheme == "range" and not all_high and rpe_ok:
        nr = min(reps_high, max(e.reps or 0 for e in work) + 1)
        base.update(action="add_reps", suggested_weight=last_weight, suggested_reps=nr,
                    message=f"Double progression: keep {last_weight:g} lb and push toward {reps_high} reps on every set.")
    elif rpe_ok:
        new_w = round_to(last_weight + inc, step)
        reps = reps_low if scheme == "range" else (top.reps or reps_low)
        base.update(action="increase", suggested_weight=new_w, suggested_reps=reps,
                    message=f"All working sets hit target at RPE {max_rpe:g} or easier. Go to {new_w:g} lb x {reps}."
                    if max_rpe is not None else f"All sets hit target. Go to {new_w:g} lb x {reps} (log RPE next time).")
    else:
        base.update(action="add_reps", suggested_weight=last_weight, suggested_reps=(top.reps or reps_low) + 1,
                    message=f"Reps were there but effort was high (RPE {max_rpe:g}). Same weight, aim for one more rep or a lower RPE.")

    if pi and pi.target_weight is not None and base.get("suggested_weight") is not None:
        base["planned_weight"] = pi.target_weight
    return base


def _week_bounds(d: date) -> Tuple[date, date]:
    start = d - timedelta(days=d.weekday())
    return start, start + timedelta(days=6)


def _category_miles(db: Session, category_id: int, start: date, end: date) -> float:
    rows = (db.query(Entry.distance_miles)
            .join(CatalogItem, Entry.catalog_item_id == CatalogItem.id)
            .join(Block, Entry.block_id == Block.id)
            .join(WorkoutSession, Block.session_id == WorkoutSession.id)
            .filter(CatalogItem.category_id == category_id,
                    WorkoutSession.session_date >= start, WorkoutSession.session_date <= end).all())
    return round(sum(r[0] or 0 for r in rows), 2)


def recommend_cardio(db: Session, item: CatalogItem, ramp_pct: float = 10.0,
                     pi: Optional[ProgramItem] = None) -> Dict:
    history = recent_sessions(db, item.id, limit=4)
    base = {"item_id": item.id, "name": item.name, "kind": "cardio", "lever": item.progression_lever}
    today = date.today()
    this_start, this_end = _week_bounds(today)
    last_start = this_start - timedelta(days=7)
    last_week = _category_miles(db, item.category_id, last_start, last_start + timedelta(days=6))
    this_week = _category_miles(db, item.category_id, this_start, this_end)
    cap = round(last_week * (1 + ramp_pct / 100), 1) if last_week else None
    base["weekly"] = {"last_week_miles": last_week, "this_week_miles": this_week, "this_week_cap": cap,
                      "remaining_under_cap": round(cap - this_week, 1) if cap is not None else None}
    if not history:
        base.update(action="baseline", last=None,
                    message="No history yet. Do an easy, comfortable session to set a baseline.")
        return base
    s, entries = history[0]
    e = entries[0]
    base["last"] = {"date": str(s.session_date), "distance": e.distance_miles, "duration": e.duration_min,
                    "rounds": e.rounds, "work_sec": e.work_sec, "rest_sec": e.rest_sec,
                    "pack_weight_lb": e.pack_weight_lb, "avg_hr": e.avg_hr, "extra_reps": e.extra_reps,
                    "completion_sec": e.completion_sec}
    it = item.item_type
    if it == "hiit_interval":
        rounds = e.rounds or (pi.target_rounds if pi else None) or 4
        if e.rest_sec and e.rest_sec > 60 and len(history) >= 2 and (history[1][1][0].rounds or 0) >= rounds:
            msg = f"Same {rounds} rounds, trim rest to {e.rest_sec - 15}s."
        else:
            msg = f"Add a round: {rounds + 1} x {e.work_sec or '?'}s, rest held at {e.rest_sec or '?'}s. Or hold rounds and raise pace/power."
        base.update(action="progress", message=msg, suggested_rounds=rounds + 1)
    elif it == "circuit":
        if e.completion_sec:
            target = int(e.completion_sec * 0.97)
            base.update(action="progress", suggested_completion_sec=target,
                        message=f"Beat {e.completion_sec // 60}:{e.completion_sec % 60:02d}; aim for {target // 60}:{target % 60:02d}.")
        else:
            base.update(action="progress", suggested_rounds=(e.rounds or 0) + 1,
                        message=f"Last time {e.rounds or 0} rounds + {e.extra_reps or 0} reps. Aim for one more round, same rest.")
    elif it == "ruck":
        dist = e.distance_miles or 0
        pack = e.pack_weight_lb or 0
        rucks_at_pack = sum(1 for _, es in history if (es[0].pack_weight_lb or 0) >= pack and (es[0].distance_miles or 0) >= dist)
        if rucks_at_pack >= 3 and dist >= 4:
            base.update(action="progress", suggested_pack_weight=pack + 5, suggested_distance=dist,
                        message=f"Distance is solid at {pack:g} lb. Next: same {dist:g} mi with {pack + 5:g} lb.")
        else:
            nd = round(dist * 1.1, 1) if dist else 2.0
            if cap is not None:
                nd = min(nd, max(dist, round(cap - this_week, 1)))
            base.update(action="progress", suggested_distance=nd, suggested_pack_weight=pack,
                        message=f"Build distance before pack weight: {nd:g} mi at {pack:g} lb.")
    else:
        lever = item.progression_lever or "distance"
        if lever == "duration" or not e.distance_miles:
            nd = round((e.duration_min or 30) * 1.08)
            base.update(action="progress", suggested_duration=nd,
                        message=f"Add a little time: about {nd} min at the same easy effort.")
        elif lever == "pace" and e.pace_sec_per_mile:
            np_ = e.pace_sec_per_mile - 5
            base.update(action="progress", suggested_pace=np_,
                        message=f"Hold {e.distance_miles:g} mi, nudge pace to {int(np_ // 60)}:{int(np_ % 60):02d}/mi.")
        else:
            nd = round(e.distance_miles * 1.08, 1)
            if cap is not None and this_week + nd > cap:
                room = max(0.0, round(cap - this_week, 1))
                base.update(action="cap", suggested_distance=room,
                            message=f"Weekly ramp cap is {cap:g} mi ({ramp_pct:g}% over last week). "
                                    f"Only {room:g} mi of room left this week; keep it easy or cross-train.")
            else:
                base.update(action="progress", suggested_distance=nd,
                            message=f"Next: about {nd:g} mi, keeping this week under {cap:g} mi." if cap
                            else f"Next: about {nd:g} mi at the same effort.")
    return base


def recommend_therapy(db: Session, item: CatalogItem) -> Dict:
    history = recent_sessions(db, item.id, limit=5)
    since = date.today() - timedelta(days=14)
    tag_names = [t.tag.name for t in item.tags if t.tag.kind in ("joint", "tissue")]
    q = db.query(PainReport).filter(PainReport.report_date >= since)
    reports = [r for r in q.all() if r.catalog_item_id == item.id or r.body_area.lower() in tag_names]
    levels = [r.pain_level for r in reports]
    avg = round(sum(levels) / len(levels), 1) if levels else None
    red = [r for r in reports if r.sensation in RED_FLAG_SENSATIONS or r.pain_level >= 7]
    base = {"item_id": item.id, "name": item.name, "kind": "therapy", "avg_pain_14d": avg,
            "reports_14d": len(reports), "related_areas": tag_names}
    last = history[0][1][0] if history else None
    base["last"] = {"date": str(history[0][0].session_date), "hold_sec": last.hold_sec, "reps": last.reps,
                    "side": last.side} if last else None
    if red:
        base.update(action="see_clinician", flag=True,
                    message="Sharp, numb, tingling, swollen or unstable symptoms, or pain 7+, were logged. "
                            "Back off this area and get it checked by a physio or doctor.")
    elif avg is not None and avg >= 4:
        base.update(action="hold", message=f"Pain averaging {avg}/10. Keep the same dose, shorten range, and stay pain-free or under 3.")
    elif last and last.hold_sec:
        base.update(action="progress", suggested_hold_sec=last.hold_sec + 5,
                    message=f"Pain is low. Progress hold to {last.hold_sec + 5}s" + (" per side." if item.is_unilateral else "."))
    elif last and last.reps:
        base.update(action="progress", suggested_reps=last.reps + 2, message=f"Pain is low. Go to {last.reps + 2} reps.")
    else:
        base.update(action="baseline", message="Log a few sessions with pain scores to get guidance.")
    return base


def recommend(db: Session, item: CatalogItem, ramp_pct: float = 10.0, pi: Optional[ProgramItem] = None) -> Dict:
    slug = item.area.slug
    if slug == "weight_training":
        return recommend_lift(db, item, pi)
    if slug == "cardiovascular":
        return recommend_cardio(db, item, ramp_pct, pi)
    if slug == "therapeutics":
        return recommend_therapy(db, item)
    return {"item_id": item.id, "name": item.name, "kind": "kpi", "action": "track",
            "message": "Log regularly; the trend matters more than any single reading."}


def prefill_sets(rec: Dict, pi: Optional[ProgramItem], item: CatalogItem) -> List[Dict]:
    """Rows to pre-fill the logging screen with, Strong style."""
    if item.area.slug != "weight_training":
        return []
    n = (pi.target_sets if pi and pi.target_sets else None) or (len(rec["last"]["sets"]) if rec.get("last") else 3)
    weight = rec.get("suggested_weight")
    if weight is None and pi:
        weight = pi.target_weight
    reps = rec.get("suggested_reps") or (pi.reps_low if pi else None)
    prev = rec["last"]["sets"] if rec.get("last") else []
    rows = []
    for i in range(n):
        p = prev[i] if i < len(prev) else (prev[-1] if prev else None)
        rows.append({"set_number": i + 1, "weight": weight, "reps": reps,
                     "previous": f"{p['weight'] or 0:g} x {p['reps']}" if p and p.get("reps") else ""})
    return rows
