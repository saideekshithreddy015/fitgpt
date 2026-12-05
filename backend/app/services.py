from datetime import datetime, date, time
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import FoodLog, WorkoutLog, FitnessProfile

def daily_nutrition(db: Session, user_id: int, day: date):
    start = datetime.combine(day, time.min)
    end = datetime.combine(day, time.max)
    rows = db.scalars(select(FoodLog).where(FoodLog.user_id == user_id, FoodLog.logged_at >= start, FoodLog.logged_at <= end)).all()
    keys = ["calories", "protein_g", "carbs_g", "fat_g", "fibre_g"]
    totals = {k: round(sum(getattr(r, k) for r in rows), 1) for k in keys}
    return {"date": day.isoformat(), "totals": totals, "entries": rows}

def workout_history(db: Session, user_id: int):
    return db.scalars(select(WorkoutLog).where(WorkoutLog.user_id == user_id).order_by(WorkoutLog.logged_at.desc()).limit(50)).all()

def get_weight(db: Session, user_id: int):
    p = db.scalar(select(FitnessProfile).where(FitnessProfile.user_id == user_id))
    return p.weight_kg if p else 70.0
