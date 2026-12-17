"""AI check-ins: the app does the math, then hands Claude a compact summary to review."""
import json
import os
from datetime import date
from typing import Dict

from sqlalchemy.orm import Session

from ..models import CatalogItem, KPIMeasurement, Program
from .programs import deload_weeks, next_program_day
from .summary import kpi_series, pain_analysis, settings_dict, summary, weekly_history

SYSTEM_PROMPT = """You are a strength, conditioning and rehab coach reviewing one athlete's training data.
The numbers were computed by their app and are accurate; do not recalculate them.
Write a short check-in with these sections:
1. What's going well (1-3 points).
2. Gaps and imbalances: categories below their weekly minimum, muscles or modalities that lag, too much high-intensity work, mileage ramping too fast, recovery concerns.
3. Pain and recovery: recurring hotspots, what training may be driving them, and simple adjustments. If any hotspot is flagged see_clinician, say plainly to get it assessed by a physio or doctor and do not give a rehab plan for it.
4. Next week: 3-5 concrete, specific adjustments.
5. Questions to confirm before changing the program.
Be specific and brief. Use the athlete's units (lb, miles)."""


def build_payload(db: Session) -> Dict:
    st = settings_dict(db)
    this_week = summary(db, weeks=1)
    last_4 = summary(db, weeks=4)
    kpis = []
    for item in db.query(CatalogItem).filter(CatalogItem.item_type == "kpi_metric").all():
        if db.query(KPIMeasurement).filter(KPIMeasurement.catalog_item_id == item.id).count():
            s = kpi_series(db, item.id)
            kpis.append({"metric": s["name"], "unit": s["unit"], "latest": s["latest"]["value"],
                         "latest_date": s["latest"]["date"], "avg_7d": s["latest"]["avg7"],
                         "change_28d": s["change_28d"], "readings": len(s["points"])})
    program = db.query(Program).filter(Program.is_active.is_(True)).first()
    prog = None
    if program:
        nxt = next_program_day(db, program)
        prog = {"name": program.name, "weeks": program.weeks, "deload_weeks": deload_weeks(program),
                "next_day": nxt}
    return {
        "generated": str(date.today()),
        "athlete_goal": st.get("training_goal") or "Not stated",
        "active_program": prog,
        "this_week": this_week,
        "last_4_weeks_weekly_average": last_4,
        "weekly_trend_8_weeks": weekly_history(db, 8),
        "pain_last_28_days": pain_analysis(db, days=28),
        "kpis": kpis,
    }


def payload_as_prompt(payload: Dict) -> str:
    return (SYSTEM_PROMPT + "\n\nHere is my training data as JSON:\n\n"
            + json.dumps(payload, indent=1, default=str))


def ask_claude(db: Session, payload: Dict, question: str = "") -> Dict:
    """Calls the Claude API if a key is set (in Settings or as ANTHROPIC_API_KEY)."""
    st = settings_dict(db)
    key = (st.get("anthropic_api_key") or "").strip() or os.getenv("ANTHROPIC_API_KEY", "")
    if not key:
        return {"ok": False, "error": "No Claude API key set. Add one in Settings, or use 'Copy for chat' "
                                      "and paste the summary into Claude yourself."}
    try:
        import anthropic
    except ImportError:
        return {"ok": False, "error": "The 'anthropic' package isn't installed. Run: pip install anthropic"}
    client = anthropic.Anthropic(api_key=key)
    user = "Here is my training data:\n\n" + json.dumps(payload, default=str)
    if question.strip():
        user += "\n\nI also want to ask: " + question.strip()
    try:
        resp = client.beta.messages.create(
            model=st.get("ai_model") or "claude-opus-5-5",
            max_tokens=16000,
            system=SYSTEM_PROMPT,
            output_config={"effort": "medium"},
            betas=["server-side-fallback-2026-07-01"],
            fallbacks="default",
            messages=[{"role": "user", "content": user}],
        )
    except anthropic.AuthenticationError:
        return {"ok": False, "error": "Claude rejected the API key. Check it in Settings."}
    except anthropic.RateLimitError:
        return {"ok": False, "error": "Claude is rate-limiting requests. Try again in a minute."}
    except anthropic.APIStatusError as e:
        return {"ok": False, "error": f"Claude API error {e.status_code}: {e.message}"}
    except anthropic.APIConnectionError:
        return {"ok": False, "error": "Couldn't reach the Claude API. Check your internet connection."}
    if resp.stop_reason == "refusal":
        return {"ok": False, "error": "Claude declined this request."}
    text = "".join(b.text for b in resp.content if b.type == "text")
    return {"ok": True, "model": resp.model, "text": text}
