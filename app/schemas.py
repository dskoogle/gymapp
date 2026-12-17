"""Shapes of data the API accepts."""
from datetime import date, datetime
from typing import List, Optional

from pydantic import BaseModel, Field


class CategoryIn(BaseModel):
    area_slug: str
    name: str
    description: str = ""
    goal_mode: str = "maintain"
    weekly_min: Optional[float] = None
    weekly_max: Optional[float] = None
    maintain_min: Optional[float] = None
    target_unit: str = "sets"


class CategoryPatch(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    goal_mode: Optional[str] = None
    weekly_min: Optional[float] = None
    weekly_max: Optional[float] = None
    maintain_min: Optional[float] = None
    target_unit: Optional[str] = None
    clear: List[str] = []  # names of numeric fields to set to empty


class MuscleShare(BaseModel):
    category: str
    fraction: float = 0.5


class TagIn(BaseModel):
    kind: str
    name: str


class CatalogItemIn(BaseModel):
    area_slug: str
    category_name: str
    name: str
    item_type: Optional[str] = None
    metric_schema: Optional[str] = None
    is_bodyweight: bool = False
    is_unilateral: bool = False
    metabolic_factor: Optional[float] = None
    impact_factor: Optional[float] = None
    fatigue_cost: int = 2
    joint_stress: int = 2
    load_increment: float = 5.0
    rounding_step: float = 5.0
    progression_lever: str = ""
    default_progression: str = ""
    unit: str = ""
    notes: str = ""
    secondary_muscles: List[MuscleShare] = []
    tags: List[TagIn] = []


class CatalogItemPatch(BaseModel):
    name: Optional[str] = None
    category_name: Optional[str] = None
    item_type: Optional[str] = None
    metric_schema: Optional[str] = None
    is_bodyweight: Optional[bool] = None
    is_unilateral: Optional[bool] = None
    metabolic_factor: Optional[float] = None
    impact_factor: Optional[float] = None
    fatigue_cost: Optional[int] = None
    joint_stress: Optional[int] = None
    load_increment: Optional[float] = None
    rounding_step: Optional[float] = None
    progression_lever: Optional[str] = None
    default_progression: Optional[str] = None
    unit: Optional[str] = None
    notes: Optional[str] = None
    is_active: Optional[bool] = None
    secondary_muscles: Optional[List[MuscleShare]] = None
    tags: Optional[List[TagIn]] = None


class PainIn(BaseModel):
    body_area: str
    side: str = "n/a"
    pain_level: int = Field(ge=0, le=10)
    sensation: str = "ache"
    timing: str = "during_session"
    notes: str = ""
    catalog_item_id: Optional[int] = None
    report_date: Optional[date] = None


class EntryIn(BaseModel):
    catalog_item_id: int
    set_number: int = 1
    group_label: Optional[str] = None
    is_warmup: bool = False
    completed: bool = True
    reps: Optional[int] = None
    weight: Optional[float] = None
    rpe: Optional[float] = Field(default=None, ge=1, le=10)
    rir: Optional[float] = Field(default=None, ge=0, le=10)
    duration_min: Optional[float] = None
    distance_miles: Optional[float] = None
    avg_hr: Optional[int] = None
    max_hr: Optional[int] = None
    hr_zone: Optional[str] = None
    zone4_5_min: Optional[float] = None
    pace_sec_per_mile: Optional[float] = None
    avg_power: Optional[float] = None
    pack_weight_lb: Optional[float] = None
    rounds: Optional[int] = None
    extra_reps: Optional[int] = None
    completion_sec: Optional[int] = None
    work_sec: Optional[int] = None
    rest_sec: Optional[int] = None
    hold_sec: Optional[int] = None
    side: str = "n/a"
    notes: str = ""
    pain: Optional[PainIn] = None


class SessionIn(BaseModel):
    session_date: date = Field(default_factory=date.today)
    title: str = "Workout"
    program_id: Optional[int] = None
    program_week: Optional[int] = None
    program_day: Optional[int] = None
    start_time: Optional[datetime] = None
    end_time: Optional[datetime] = None
    location: str = ""
    readiness: Optional[int] = Field(default=None, ge=1, le=10)
    sleep_hours: Optional[float] = None
    external_source: str = "manual"
    external_id: Optional[str] = None
    notes: str = ""
    entries: List[EntryIn] = []
    pain_reports: List[PainIn] = []


class KPIIn(BaseModel):
    catalog_item_id: int
    measured_date: date = Field(default_factory=date.today)
    value: float
    source: str = "manual"
    notes: str = ""


class ProgramItemIn(BaseModel):
    catalog_item_id: int
    week_number: int = 1
    day_number: int = 1
    order_index: int = 0
    group_label: Optional[str] = None
    rep_scheme: str = "fixed"
    target_sets: Optional[int] = None
    reps_low: Optional[int] = None
    reps_high: Optional[int] = None
    afap_total_reps: Optional[int] = None
    target_weight: Optional[float] = None
    bodyweight: bool = False
    target_rpe: Optional[float] = None
    target_rir: Optional[float] = None
    rest_sec: Optional[int] = None
    target_duration_min: Optional[float] = None
    target_distance: Optional[float] = None
    target_hr_zone: Optional[str] = None
    target_rounds: Optional[int] = None
    work_sec: Optional[int] = None
    interval_rest_sec: Optional[int] = None
    pack_weight_lb: Optional[float] = None
    hold_sec: Optional[int] = None
    progression_text: str = ""
    load_step: Optional[float] = None
    load_every_weeks: Optional[int] = None
    sets_every_weeks: Optional[int] = None
    sets_after_week: Optional[int] = None
    reps_step: Optional[int] = None
    notes: str = ""


class ProgramDayIn(BaseModel):
    day_number: int
    name: str = ""
    is_rest: bool = False
    notes: str = ""


class ProgramIn(BaseModel):
    name: str
    description: str = ""
    weeks: int = Field(default=5, ge=1, le=26)
    start_date: Optional[date] = None
    deload_weeks: List[int] = []
    days: List[ProgramDayIn] = []
    items: List[ProgramItemIn] = []
    is_active: bool = False


class ProgramPatch(BaseModel):
    name: Optional[str] = None
    description: Optional[str] = None
    weeks: Optional[int] = Field(default=None, ge=1, le=26)
    start_date: Optional[date] = None
    deload_weeks: Optional[List[int]] = None
    days: Optional[List[ProgramDayIn]] = None
    is_active: Optional[bool] = None


class SettingsIn(BaseModel):
    values: dict
