"""Database tables.

Layout in plain terms:
  Area -> Category -> CatalogItem          (what exists: exercises, cardio types, drills, KPI metrics)
  Program -> ProgramWeek / ProgramDay -> ProgramItem   (the plan, incl. deloads and superset groups)
  WorkoutSession -> Block -> Entry         (what you actually did)
  PainReport                               (pain on any set, or on its own, e.g. a rest day)
  KPIMeasurement                           (body weight, body fat %, benchmarks)
  Setting                                  (units, guardrails, AI key)
"""
from datetime import date, datetime, timezone

from sqlalchemy import (
    Boolean, Column, Date, DateTime, Float, ForeignKey, Integer, String, Text, UniqueConstraint,
)
from sqlalchemy.orm import relationship

from .database import Base


def utcnow():
    return datetime.now(timezone.utc)


class Area(Base):
    __tablename__ = "areas"
    id = Column(Integer, primary_key=True)
    slug = Column(String(50), unique=True, nullable=False)
    name = Column(String(100), nullable=False)
    description = Column(Text, default="")
    sort = Column(Integer, default=0)
    categories = relationship("Category", back_populates="area", cascade="all, delete-orphan")


class Category(Base):
    """Muscle group, cardio type group, therapy focus or KPI group, with weekly landmarks."""
    __tablename__ = "categories"
    __table_args__ = (UniqueConstraint("area_id", "name", name="uq_category_area_name"),)
    id = Column(Integer, primary_key=True)
    area_id = Column(Integer, ForeignKey("areas.id"), nullable=False)
    name = Column(String(100), nullable=False)
    description = Column(Text, default="")
    # off | maintain | build | peak
    goal_mode = Column(String(20), default="maintain")
    weekly_min = Column(Float, nullable=True)        # floor when building/peaking
    weekly_max = Column(Float, nullable=True)        # ceiling (RP's MRV idea, or a mileage cap)
    maintain_min = Column(Float, nullable=True)      # smaller floor used in maintain mode
    # sets | minutes | miles | sessions | loaded_miles | entries
    target_unit = Column(String(30), default="sets")
    area = relationship("Area", back_populates="categories")
    items = relationship("CatalogItem", back_populates="category", foreign_keys="CatalogItem.category_id")


class Tag(Base):
    """Joints, tissues, movement patterns and equipment, shared across items and pain reports."""
    __tablename__ = "tags"
    __table_args__ = (UniqueConstraint("kind", "name", name="uq_tag_kind_name"),)
    id = Column(Integer, primary_key=True)
    kind = Column(String(20), nullable=False)  # joint | tissue | pattern | equipment
    name = Column(String(80), nullable=False)


class ItemTag(Base):
    __tablename__ = "item_tags"
    item_id = Column(Integer, ForeignKey("catalog_items.id", ondelete="CASCADE"), primary_key=True)
    tag_id = Column(Integer, ForeignKey("tags.id", ondelete="CASCADE"), primary_key=True)
    tag = relationship("Tag")


class ItemMuscle(Base):
    """Secondary muscles: a bench press also gives triceps and front delts part of a set."""
    __tablename__ = "item_muscles"
    item_id = Column(Integer, ForeignKey("catalog_items.id", ondelete="CASCADE"), primary_key=True)
    category_id = Column(Integer, ForeignKey("categories.id", ondelete="CASCADE"), primary_key=True)
    fraction = Column(Float, default=0.5)
    category = relationship("Category")


class CatalogItem(Base):
    __tablename__ = "catalog_items"
    __table_args__ = (UniqueConstraint("area_id", "name", name="uq_item_area_name"),)
    id = Column(Integer, primary_key=True)
    area_id = Column(Integer, ForeignKey("areas.id"), nullable=False)
    category_id = Column(Integer, ForeignKey("categories.id"), nullable=False)
    name = Column(String(150), nullable=False)
    # strength_lift | steady_cardio | ruck | hiit_interval | circuit | stretch | pt_drill | kpi_metric
    item_type = Column(String(50), nullable=False)
    # weight_reps | distance_duration_hr | intervals_rounds | circuit_amrap | hold_side | numeric_value
    metric_schema = Column(String(50), nullable=False, default="weight_reps")
    is_bodyweight = Column(Boolean, default=False)
    is_unilateral = Column(Boolean, default=False)
    metabolic_factor = Column(Float, default=1.0)   # cardio engine cost per minute
    impact_factor = Column(Float, default=0.0)      # joint/orthopedic cost per mile
    fatigue_cost = Column(Integer, default=2)        # 1-5 systemic fatigue
    joint_stress = Column(Integer, default=2)        # 1-5
    load_increment = Column(Float, default=5.0)
    rounding_step = Column(Float, default=5.0)
    # cardio progression lever: distance | duration | rounds | rest | pace | pack_weight
    progression_lever = Column(String(30), default="")
    default_progression = Column(String(255), default="")
    unit = Column(String(20), default="")            # for KPI metrics: lb, %, in, min ...
    notes = Column(Text, default="")
    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime(timezone=True), default=utcnow)

    area = relationship("Area")
    category = relationship("Category", back_populates="items", foreign_keys=[category_id])
    tags = relationship("ItemTag", cascade="all, delete-orphan")
    muscles = relationship("ItemMuscle", cascade="all, delete-orphan")


class Program(Base):
    __tablename__ = "programs"
    id = Column(Integer, primary_key=True)
    name = Column(String(150), nullable=False)
    description = Column(Text, default="")
    weeks = Column(Integer, default=5)
    start_date = Column(Date, nullable=True)
    is_active = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=utcnow)
    week_rows = relationship("ProgramWeek", cascade="all, delete-orphan", order_by="ProgramWeek.week_number")
    days = relationship("ProgramDay", cascade="all, delete-orphan", order_by="ProgramDay.day_number")
    items = relationship("ProgramItem", cascade="all, delete-orphan",
                         order_by="(ProgramItem.week_number, ProgramItem.day_number, ProgramItem.order_index)")


class ProgramWeek(Base):
    __tablename__ = "program_weeks"
    __table_args__ = (UniqueConstraint("program_id", "week_number", name="uq_program_week"),)
    id = Column(Integer, primary_key=True)
    program_id = Column(Integer, ForeignKey("programs.id", ondelete="CASCADE"), nullable=False)
    week_number = Column(Integer, nullable=False)
    is_deload = Column(Boolean, default=False)
    label = Column(String(80), default="")


class ProgramDay(Base):
    __tablename__ = "program_days"
    __table_args__ = (UniqueConstraint("program_id", "day_number", name="uq_program_day"),)
    id = Column(Integer, primary_key=True)
    program_id = Column(Integer, ForeignKey("programs.id", ondelete="CASCADE"), nullable=False)
    day_number = Column(Integer, nullable=False)
    name = Column(String(80), default="")
    is_rest = Column(Boolean, default=False)
    notes = Column(Text, default="")


class ProgramItem(Base):
    """One exercise prescription on one day of one week.

    group_label ties items together: 2 items with the same label = superset,
    3-4 = giant set. Items with no label are straight sets.
    """
    __tablename__ = "program_items"
    id = Column(Integer, primary_key=True)
    program_id = Column(Integer, ForeignKey("programs.id", ondelete="CASCADE"), nullable=False)
    catalog_item_id = Column(Integer, ForeignKey("catalog_items.id"), nullable=False)
    week_number = Column(Integer, nullable=False, default=1)
    day_number = Column(Integer, nullable=False, default=1)
    order_index = Column(Integer, default=0)
    group_label = Column(String(10), nullable=True)
    # fixed | range | amap | afap
    rep_scheme = Column(String(10), default="fixed")
    target_sets = Column(Integer, nullable=True)
    reps_low = Column(Integer, nullable=True)
    reps_high = Column(Integer, nullable=True)
    afap_total_reps = Column(Integer, nullable=True)
    target_weight = Column(Float, nullable=True)
    bodyweight = Column(Boolean, default=False)
    target_rpe = Column(Float, nullable=True)
    target_rir = Column(Float, nullable=True)
    rest_sec = Column(Integer, nullable=True)
    # conditioning / therapy targets
    target_duration_min = Column(Float, nullable=True)
    target_distance = Column(Float, nullable=True)
    target_hr_zone = Column(String(10), nullable=True)
    target_rounds = Column(Integer, nullable=True)
    work_sec = Column(Integer, nullable=True)
    interval_rest_sec = Column(Integer, nullable=True)
    pack_weight_lb = Column(Float, nullable=True)
    hold_sec = Column(Integer, nullable=True)
    # structured progression rule (also kept as text)
    progression_text = Column(String(255), default="")
    load_step = Column(Float, nullable=True)            # lb added
    load_every_weeks = Column(Integer, nullable=True)   # every N weeks
    sets_every_weeks = Column(Integer, nullable=True)   # add a set every N weeks
    sets_after_week = Column(Integer, nullable=True)    # start adding sets after week N
    reps_step = Column(Integer, nullable=True)          # e.g. +10 total reps weekly (AFAP)
    notes = Column(Text, default="")
    catalog_item = relationship("CatalogItem")


class WorkoutSession(Base):
    __tablename__ = "workout_sessions"
    __table_args__ = (UniqueConstraint("external_source", "external_id", name="uq_session_external"),)
    id = Column(Integer, primary_key=True)
    program_id = Column(Integer, ForeignKey("programs.id", ondelete="SET NULL"), nullable=True)
    program_week = Column(Integer, nullable=True)
    program_day = Column(Integer, nullable=True)
    session_date = Column(Date, nullable=False, default=date.today, index=True)
    start_time = Column(DateTime(timezone=True), nullable=True)
    end_time = Column(DateTime(timezone=True), nullable=True)
    title = Column(String(150), default="Workout")
    location = Column(String(100), default="")
    readiness = Column(Integer, nullable=True)       # 1-10
    sleep_hours = Column(Float, nullable=True)
    external_source = Column(String(50), default="manual")
    external_id = Column(String(100), nullable=True)
    notes = Column(Text, default="")
    created_at = Column(DateTime(timezone=True), default=utcnow)
    blocks = relationship("Block", cascade="all, delete-orphan", order_by="Block.order_index",
                          back_populates="session")
    pain_reports = relationship("PainReport", cascade="all, delete-orphan", back_populates="session")


class Block(Base):
    """Groups a session's work by modality: strength, cardio, hiit_circuit, mobility_pt."""
    __tablename__ = "blocks"
    id = Column(Integer, primary_key=True)
    session_id = Column(Integer, ForeignKey("workout_sessions.id", ondelete="CASCADE"), nullable=False)
    modality = Column(String(20), nullable=False)
    order_index = Column(Integer, default=0)
    notes = Column(Text, default="")
    session = relationship("WorkoutSession", back_populates="blocks")
    entries = relationship("Entry", cascade="all, delete-orphan", order_by="Entry.order_index",
                           back_populates="block")


class Entry(Base):
    """One set (lifting), one bout (cardio/intervals/circuit) or one drill set (therapy)."""
    __tablename__ = "entries"
    id = Column(Integer, primary_key=True)
    block_id = Column(Integer, ForeignKey("blocks.id", ondelete="CASCADE"), nullable=False)
    catalog_item_id = Column(Integer, ForeignKey("catalog_items.id"), nullable=False)
    order_index = Column(Integer, default=0)
    set_number = Column(Integer, default=1)
    group_label = Column(String(10), nullable=True)
    is_warmup = Column(Boolean, default=False)
    completed = Column(Boolean, default=True)
    # lifting
    reps = Column(Integer, nullable=True)
    weight = Column(Float, nullable=True)
    rpe = Column(Float, nullable=True)
    rir = Column(Float, nullable=True)
    # cardio / intervals / circuits / ruck
    duration_min = Column(Float, nullable=True)
    distance_miles = Column(Float, nullable=True)
    avg_hr = Column(Integer, nullable=True)
    max_hr = Column(Integer, nullable=True)
    hr_zone = Column(String(10), nullable=True)      # Z1..Z5
    zone4_5_min = Column(Float, nullable=True)       # minutes spent in zones 4-5
    pace_sec_per_mile = Column(Float, nullable=True)
    avg_power = Column(Float, nullable=True)
    pack_weight_lb = Column(Float, nullable=True)
    rounds = Column(Integer, nullable=True)
    extra_reps = Column(Integer, nullable=True)      # AMRAP partial round reps
    completion_sec = Column(Integer, nullable=True)  # circuit "for time"
    work_sec = Column(Integer, nullable=True)
    rest_sec = Column(Integer, nullable=True)
    # therapy
    hold_sec = Column(Integer, nullable=True)
    side = Column(String(20), default="n/a")         # left | right | bilateral | n/a
    notes = Column(Text, default="")
    block = relationship("Block", back_populates="entries")
    catalog_item = relationship("CatalogItem")


class PainReport(Base):
    __tablename__ = "pain_reports"
    id = Column(Integer, primary_key=True)
    session_id = Column(Integer, ForeignKey("workout_sessions.id", ondelete="CASCADE"), nullable=True)
    entry_id = Column(Integer, ForeignKey("entries.id", ondelete="SET NULL"), nullable=True)
    catalog_item_id = Column(Integer, ForeignKey("catalog_items.id"), nullable=True)
    report_date = Column(Date, nullable=False, default=date.today, index=True)
    body_area = Column(String(80), nullable=False)   # knee, lower back, achilles...
    side = Column(String(20), default="n/a")
    pain_level = Column(Integer, nullable=False)     # 0-10
    # stiffness | ache | sharp | pull | fatigue | burning | numbness | tingling | swelling | instability
    sensation = Column(String(30), default="ache")
    # pre_session | during_session | post_session | rest_day
    timing = Column(String(20), default="during_session")
    notes = Column(Text, default="")
    session = relationship("WorkoutSession", back_populates="pain_reports")
    catalog_item = relationship("CatalogItem")


class KPIMeasurement(Base):
    __tablename__ = "kpi_measurements"
    id = Column(Integer, primary_key=True)
    catalog_item_id = Column(Integer, ForeignKey("catalog_items.id"), nullable=False)
    measured_date = Column(Date, nullable=False, default=date.today, index=True)
    value = Column(Float, nullable=False)
    source = Column(String(50), default="manual")
    notes = Column(Text, default="")
    catalog_item = relationship("CatalogItem")


class Setting(Base):
    __tablename__ = "settings"
    key = Column(String(60), primary_key=True)
    value = Column(Text, default="")
