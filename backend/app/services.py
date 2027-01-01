from datetime import date
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import FoodLog, WorkoutLog, FitnessProfile
from app.calculations import estimate_workout_calories
from app.time_utils import india_day_utc_bounds


def save_food_log(db: Session, user_id: int, data: dict) -> FoodLog:
    """Single persistence path for manual and AI-confirmed food entries."""
    row = FoodLog(
        user_id=user_id,
        food_name=str(data["food_name"]).strip()[:180],
        quantity_g=float(data["quantity_g"]),
        portion_label=(str(data.get("portion_label") or "").strip()[:80] or None),
        calories=float(data["calories"]),
        protein_g=float(data["protein_g"]),
        carbs_g=float(data["carbs_g"]),
        fat_g=float(data["fat_g"]),
        fibre_g=float(data.get("fibre_g", 0) or 0),
        fibre_reported=bool(data.get("fibre_reported", data.get("fibre_g") is not None)),
    )
    if not row.food_name or row.quantity_g <= 0:
        raise ValueError("Food name and a positive quantity are required")
    if any(value < 0 for value in (row.calories, row.protein_g, row.carbs_g, row.fat_g, row.fibre_g)):
        raise ValueError("Nutrition values cannot be negative")
    db.add(row)
    db.flush()
    return row


def save_workout_log(db: Session, user_id: int, data: dict) -> WorkoutLog:
    """Single persistence and calorie-estimation path for manual and AI logs."""
    activity = str(data["activity"]).strip()[:120]
    duration = float(data["duration_min"])
    intensity = str(data.get("intensity", "moderate"))
    if not activity or duration <= 0 or intensity not in ("light", "moderate", "vigorous"):
        raise ValueError("A valid activity, duration and intensity are required")
    profile = db.scalar(select(FitnessProfile).where(FitnessProfile.user_id == user_id))
    weight = profile.weight_kg if profile else 70.0
    row = WorkoutLog(user_id=user_id, activity=activity, duration_min=duration,
        intensity=intensity, calories_burned=estimate_workout_calories(activity, duration, intensity, weight))
    db.add(row)
    db.flush()
    return row


def daily_nutrition(db: Session, user_id: int, day: date):
    start, end = india_day_utc_bounds(day)
    rows = db.scalars(select(FoodLog).where(
        FoodLog.user_id == user_id, FoodLog.logged_at >= start, FoodLog.logged_at < end
    ).order_by(FoodLog.logged_at.desc())).all()
    keys = ["calories", "protein_g", "carbs_g", "fat_g", "fibre_g"]
    totals = {k: round(sum(getattr(r, k) for r in rows), 1) for k in keys if k != "fibre_g"}
    totals["fibre_g"] = round(sum(r.fibre_g for r in rows), 1) if rows and all(r.fibre_reported for r in rows) else None
    totals["fibre_reported_entries"] = sum(1 for r in rows if r.fibre_reported)
    return {"date": day.isoformat(), "totals": totals, "entries": rows}


def workout_history(db: Session, user_id: int):
    return db.scalars(select(WorkoutLog).where(
        WorkoutLog.user_id == user_id
    ).order_by(WorkoutLog.logged_at.desc()).limit(50)).all()


def get_weight(db: Session, user_id: int):
    p = db.scalar(select(FitnessProfile).where(FitnessProfile.user_id == user_id))
    return p.weight_kg if p else 70.0
