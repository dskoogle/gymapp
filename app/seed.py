"""Starter data. Runs once, on an empty database. Everything here can be edited in the app."""
from sqlalchemy.orm import Session

from .models import Area, CatalogItem, Category, ItemMuscle, ItemTag, Setting, Tag

AREAS = [
    ("weight_training", "Weight Training", "Lifting, progressive overload and weekly sets per muscle", 1),
    ("cardiovascular", "Cardio & Conditioning", "Steady cardio, running, rucking, HIIT, VO2 work and circuits", 2),
    ("therapeutics", "Therapeutics", "Stretching, mobility, physical therapy drills and pain tracking", 3),
    ("kpis", "KPIs", "Body weight, body fat and performance benchmarks", 4),
]

# (area, name, goal_mode, weekly_min, weekly_max, maintain_min, unit)
# Lifting numbers follow RP's landmarks: min = MEV, max = MRV, maintain = MV (sets per week).
CATEGORIES = [
    ("weight_training", "Chest", "build", 10, 22, 8, "sets"),
    ("weight_training", "Back", "build", 10, 25, 8, "sets"),
    ("weight_training", "Quads", "build", 8, 20, 6, "sets"),
    ("weight_training", "Hamstrings", "maintain", 6, 20, 4, "sets"),
    ("weight_training", "Glutes", "maintain", 0, 16, 0, "sets"),
    ("weight_training", "Calves", "maintain", 8, 20, 6, "sets"),
    ("weight_training", "Front Delts", "maintain", 0, 12, 0, "sets"),
    ("weight_training", "Rear/Side Delts", "build", 8, 26, 0, "sets"),
    ("weight_training", "Triceps", "maintain", 6, 18, 4, "sets"),
    ("weight_training", "Biceps", "maintain", 8, 26, 5, "sets"),
    ("weight_training", "Traps", "maintain", 0, 26, 0, "sets"),
    ("weight_training", "Abs", "maintain", 0, 25, 0, "sets"),
    ("cardiovascular", "Running", "build", 10, 30, 5, "miles"),
    ("cardiovascular", "Rucking", "maintain", 3, 12, 2, "miles"),
    ("cardiovascular", "Cycling & Rowing", "maintain", 30, 300, 0, "minutes"),
    ("cardiovascular", "Swimming", "off", None, None, None, "minutes"),
    ("cardiovascular", "HIIT & VO2", "build", 1, 2, 1, "sessions"),
    ("cardiovascular", "Circuits & Metcons", "maintain", 0, 2, 0, "sessions"),
    ("therapeutics", "Side Stability", "maintain", 2, 5, 1, "sessions"),
    ("therapeutics", "Hip Mobility", "maintain", 3, 7, 2, "sessions"),
    ("therapeutics", "Shoulder Rehab", "maintain", 2, 5, 1, "sessions"),
    ("therapeutics", "Ankle & Calf", "maintain", 2, 5, 1, "sessions"),
    ("therapeutics", "Thoracic & Spine", "maintain", 2, 5, 1, "sessions"),
    ("kpis", "Body Composition", "off", None, None, None, "entries"),
    ("kpis", "Benchmarks", "off", None, None, None, "entries"),
]

TAGS = {
    "joint": ["knee", "hip", "ankle", "shoulder", "elbow", "wrist", "lower back", "neck", "foot"],
    "tissue": ["achilles", "patellar tendon", "hamstring", "rotator cuff", "plantar fascia", "IT band",
               "calf", "hip flexor", "groin"],
    "pattern": ["horizontal push", "vertical push", "horizontal pull", "vertical pull", "squat", "hinge",
                "lunge", "carry", "isolation", "core", "locomotion", "plyometric"],
    "equipment": ["barbell", "dumbbell", "cable", "machine", "bodyweight", "smith machine", "kettlebell",
                  "band", "treadmill", "bike", "rower", "ruck"],
}

# Lifting: (category, name, secondary [(category, fraction)], tags, bodyweight, increment)
LIFTS = [
    ("Chest", "Barbell Bench Press", [("Triceps", .5), ("Front Delts", .5)], ["horizontal push", "barbell", "shoulder", "elbow"], False, 5),
    ("Chest", "Incline Close Grip Bench", [("Triceps", .5), ("Front Delts", .5)], ["horizontal push", "barbell", "shoulder", "elbow"], False, 5),
    ("Chest", "Cable Flies", [], ["isolation", "cable", "shoulder"], False, 5),
    ("Chest", "Wide Grip Pushup", [("Triceps", .5), ("Front Delts", .5)], ["horizontal push", "bodyweight", "shoulder", "wrist"], True, 0),
    ("Back", "Barbell Bent Row", [("Biceps", .5), ("Rear/Side Delts", .5)], ["horizontal pull", "barbell", "lower back"], False, 5),
    ("Back", "Pullups", [("Biceps", .5)], ["vertical pull", "bodyweight", "shoulder", "elbow"], True, 0),
    ("Back", "Weighted Pullups", [("Biceps", .5)], ["vertical pull", "bodyweight", "shoulder", "elbow"], True, 5),
    ("Back", "Cable Rows", [("Biceps", .5), ("Rear/Side Delts", .5)], ["horizontal pull", "cable"], False, 5),
    ("Quads", "High Bar Squats", [("Glutes", .5)], ["squat", "barbell", "knee", "hip", "lower back"], False, 10),
    ("Quads", "Leg Press", [("Glutes", .5)], ["squat", "machine", "knee"], False, 10),
    ("Quads", "Smith Machine Feet Forward Squats", [("Glutes", .5)], ["squat", "smith machine", "knee"], False, 10),
    ("Hamstrings", "SL Deadlift", [("Glutes", .5), ("Back", .25)], ["hinge", "barbell", "hamstring", "lower back"], False, 10),
    ("Hamstrings", "Lying Leg Curls", [], ["isolation", "machine", "hamstring", "knee"], False, 5),
    ("Glutes", "Sumo Deficit Deadlift", [("Hamstrings", .5), ("Quads", .25), ("Back", .25)], ["hinge", "barbell", "hip", "lower back"], False, 10),
    ("Glutes", "Glute Bridge", [("Hamstrings", .25)], ["hinge", "barbell", "hip"], False, 10),
    ("Calves", "Standing Calf Raise", [], ["isolation", "machine", "calf", "achilles", "ankle"], False, 5),
    ("Calves", "Calves on Leg Press", [], ["isolation", "machine", "calf", "achilles", "ankle"], False, 10),
    ("Calves", "Smith Machine Calves", [], ["isolation", "smith machine", "calf", "achilles", "ankle"], False, 5),
    ("Front Delts", "Barbell Standing Press", [("Triceps", .5)], ["vertical push", "barbell", "shoulder", "lower back"], False, 5),
    ("Front Delts", "Seated Dumbbell Overhead Press", [("Triceps", .5)], ["vertical push", "dumbbell", "shoulder"], False, 5),
    ("Rear/Side Delts", "Barbell Upright Row", [("Traps", .5)], ["vertical pull", "barbell", "shoulder"], False, 5),
    ("Rear/Side Delts", "Dumbbell Side Laterals", [], ["isolation", "dumbbell", "shoulder"], False, 5),
    ("Rear/Side Delts", "Dumbbell Rear Lateral Raise", [], ["isolation", "dumbbell", "shoulder"], False, 5),
    ("Rear/Side Delts", "Dumbbell Upright Row", [("Traps", .5)], ["vertical pull", "dumbbell", "shoulder"], False, 5),
    ("Triceps", "Weighted Dips", [("Chest", .5), ("Front Delts", .25)], ["vertical push", "bodyweight", "shoulder", "elbow"], True, 5),
    ("Triceps", "Overhead EZ Extension", [], ["isolation", "barbell", "elbow"], False, 5),
    ("Biceps", "EZ Bar Curls", [], ["isolation", "barbell", "elbow", "wrist"], False, 5),
    ("Biceps", "Dumbbell Curls", [], ["isolation", "dumbbell", "elbow"], False, 5),
    ("Biceps", "Dumbbell Occlusion Curls", [], ["isolation", "dumbbell", "elbow"], False, 5),
    ("Traps", "Barbell Shrug", [], ["isolation", "barbell", "neck"], False, 5),
    ("Traps", "Dumbbell Bent Shrug", [], ["isolation", "dumbbell"], False, 5),
    ("Abs", "Machine Crunches", [], ["core", "machine"], False, 5),
    ("Abs", "Hanging Knee Raises", [], ["core", "bodyweight", "hip flexor"], True, 0),
]

# Cardio: (category, name, item_type, schema, metabolic, impact, lever, progression, tags)
CARDIO = [
    ("Running", "Zone 2 Easy Run", "steady_cardio", "distance_duration_hr", 1.0, 1.0, "distance", "Ramp weekly miles by 10% or less", ["locomotion", "knee", "achilles", "foot"]),
    ("Running", "Tempo / Threshold Run", "steady_cardio", "distance_duration_hr", 1.6, 1.1, "pace", "Hold distance, improve pace", ["locomotion", "knee", "achilles"]),
    ("Running", "Long Run", "steady_cardio", "distance_duration_hr", 1.1, 1.0, "distance", "Add 0.5-1 mile per week", ["locomotion", "knee", "achilles", "foot"]),
    ("Rucking", "Weighted Ruck", "ruck", "distance_duration_hr", 1.2, 1.3, "distance", "Increase distance before pack weight", ["carry", "ruck", "knee", "lower back", "foot"]),
    ("Cycling & Rowing", "Zone 2 Bike", "steady_cardio", "distance_duration_hr", 1.0, 0.1, "duration", "Add 5-10 min per week", ["bike"]),
    ("Cycling & Rowing", "Zone 2 Row", "steady_cardio", "distance_duration_hr", 1.0, 0.2, "duration", "Add 5-10 min per week", ["rower", "lower back"]),
    ("Swimming", "Easy Swim", "steady_cardio", "distance_duration_hr", 1.0, 0.0, "duration", "Add 5 min per week", ["shoulder"]),
    ("HIIT & VO2", "4x4 Min VO2 Intervals", "hiit_interval", "intervals_rounds", 1.8, 0.8, "rounds", "Add 1 round or trim rest", ["locomotion"]),
    ("HIIT & VO2", "30/30 Bike Intervals", "hiit_interval", "intervals_rounds", 1.7, 0.1, "rounds", "Add rounds, then power", ["bike"]),
    ("HIIT & VO2", "Hill Sprints", "hiit_interval", "intervals_rounds", 1.9, 1.5, "rounds", "Add 1 rep per week", ["locomotion", "plyometric", "achilles", "hamstring"]),
    ("Circuits & Metcons", "AMRAP Circuit", "circuit", "circuit_amrap", 1.6, 0.6, "rounds", "Add rounds/reps or trim rest", ["kettlebell"]),
    ("Circuits & Metcons", "For-Time Circuit", "circuit", "circuit_amrap", 1.6, 0.6, "pace", "Beat completion time by ~3%", ["kettlebell"]),
]

# Therapy: (category, name, item_type, progression, tags, unilateral)
THERAPY = [
    ("Side Stability", "Side Plank", "pt_drill", "Add 5-10 s per side once pain stays 3 or below", ["core", "hip", "lower back"], True),
    ("Side Stability", "Copenhagen Plank", "pt_drill", "Short lever before long lever", ["core", "groin", "hip"], True),
    ("Side Stability", "Banded Side Shuffle", "pt_drill", "Smooth controlled steps, then heavier band", ["hip", "band"], False),
    ("Hip Mobility", "90/90 Hip Switch", "stretch", "Slower, bigger range", ["hip"], False),
    ("Hip Mobility", "Couch Stretch", "stretch", "Longer holds", ["hip flexor", "knee"], True),
    ("Hip Mobility", "Pigeon Stretch", "stretch", "Longer holds", ["hip"], True),
    ("Shoulder Rehab", "Band External Rotation", "pt_drill", "More reps, then heavier band", ["rotator cuff", "shoulder", "band"], True),
    ("Shoulder Rehab", "Face Pulls", "pt_drill", "Controlled reps", ["rotator cuff", "shoulder", "cable"], False),
    ("Ankle & Calf", "Eccentric Calf Raise", "pt_drill", "Add load once pain stays 3 or below", ["achilles", "calf", "ankle"], True),
    ("Ankle & Calf", "Knee-to-Wall Ankle Mobility", "stretch", "More range", ["ankle"], True),
    ("Thoracic & Spine", "Open Book Rotation", "stretch", "More range", ["lower back"], True),
    ("Thoracic & Spine", "Cat-Cow", "stretch", "Slow controlled reps", ["lower back", "neck"], False),
]

KPIS = [
    ("Body Composition", "Body Weight", "lb"),
    ("Body Composition", "Body Fat %", "%"),
    ("Body Composition", "Waist", "in"),
    ("Benchmarks", "Resting Heart Rate", "bpm"),
    ("Benchmarks", "2-Mile Run Time", "min"),
    ("Benchmarks", "5K Time", "min"),
    ("Benchmarks", "Max Pullups", "reps"),
    ("Benchmarks", "Ruck Pace (min/mile)", "min/mi"),
]

DEFAULT_SETTINGS = {
    "weight_unit": "lb",
    "distance_unit": "mi",
    "aerobic_min_weekly": "150",     # minutes of aerobic work per week
    "aerobic_max_weekly": "",        # optional cap
    "hi_share_max": "20",            # % of endurance minutes that may be zone 4-5 (80/20 rule)
    "ramp_max_pct": "10",
    "max_hr": "",                    # your max heart rate, for HR zones on imported activities            # weekly mileage increase cap
    "training_goal": "",
    "ai_model": "claude-opus-5-5",
    "anthropic_api_key": "",
}


def _tag(db: Session, cache: dict, name: str) -> Tag:
    if name in cache:
        return cache[name]
    for kind, names in TAGS.items():
        if name in names:
            t = Tag(kind=kind, name=name)
            db.add(t)
            db.flush()
            cache[name] = t
            return t
    raise KeyError(name)


def seed_database(db: Session) -> None:
    for k, v in DEFAULT_SETTINGS.items():
        if db.get(Setting, k) is None:
            db.add(Setting(key=k, value=v))
    if db.query(Area).count() > 0:
        db.commit()
        return

    areas = {}
    for slug, name, desc, sort in AREAS:
        a = Area(slug=slug, name=name, description=desc, sort=sort)
        db.add(a)
        db.flush()
        areas[slug] = a

    cats = {}
    for area, name, mode, mn, mx, maint, unit in CATEGORIES:
        c = Category(area_id=areas[area].id, name=name, goal_mode=mode, weekly_min=mn,
                     weekly_max=mx, maintain_min=maint, target_unit=unit)
        db.add(c)
        db.flush()
        cats[name] = c

    tag_cache = {}
    for kind, names in TAGS.items():
        for n in names:
            _tag(db, tag_cache, n)

    def add_item(area, cat, name, tags, **kw):
        item = CatalogItem(area_id=areas[area].id, category_id=cats[cat].id, name=name, **kw)
        db.add(item)
        db.flush()
        for t in tags:
            db.add(ItemTag(item_id=item.id, tag_id=tag_cache[t].id))
        return item

    for cat, name, secondary, tags, bw, inc in LIFTS:
        item = add_item("weight_training", cat, name, tags, item_type="strength_lift",
                        metric_schema="weight_reps", is_bodyweight=bw, load_increment=inc or 5,
                        rounding_step=5, metabolic_factor=0.0, impact_factor=0.0,
                        fatigue_cost=3 if "barbell" in tags and inc == 10 else 2,
                        joint_stress=3 if inc == 10 else 2)
        for mcat, frac in secondary:
            db.add(ItemMuscle(item_id=item.id, category_id=cats[mcat].id, fraction=frac))

    for cat, name, itype, schema, met, imp, lever, prog, tags in CARDIO:
        add_item("cardiovascular", cat, name, tags, item_type=itype, metric_schema=schema,
                 metabolic_factor=met, impact_factor=imp, progression_lever=lever,
                 default_progression=prog, fatigue_cost=4 if itype in ("hiit_interval", "circuit") else 2,
                 joint_stress=4 if imp >= 1.3 else (3 if imp >= 1 else 1))

    for cat, name, itype, prog, tags, uni in THERAPY:
        add_item("therapeutics", cat, name, tags, item_type=itype, metric_schema="hold_side",
                 is_unilateral=uni, default_progression=prog, metabolic_factor=0.2,
                 impact_factor=0.0, fatigue_cost=1, joint_stress=1)

    for cat, name, unit in KPIS:
        add_item("kpis", cat, name, [], item_type="kpi_metric", metric_schema="numeric_value",
                 unit=unit, metabolic_factor=0.0, impact_factor=0.0)

    db.commit()
