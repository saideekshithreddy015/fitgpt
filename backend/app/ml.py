from sqlalchemy import select
from sqlalchemy.orm import Session
from sklearn.ensemble import RandomForestRegressor
from app.models import WorkoutLog, FitnessProfile

def train_personal_calorie_model(db: Session, user_id: int):
    # Only learn from this user's own logged examples; no synthetic records or invented metrics.
    rows = db.scalars(select(WorkoutLog).where(WorkoutLog.user_id == user_id)).all()
    if len(rows) < 20:
        return {"trained": False, "samples": len(rows), "message": "At least 20 real workout logs are needed. MET estimate remains active."}
    profile = db.scalar(select(FitnessProfile).where(FitnessProfile.user_id == user_id))
    weight = profile.weight_kg if profile else 70
    intensity_map = {"light": 0, "moderate": 1, "vigorous": 2}
    X = [[r.duration_min, intensity_map.get(r.intensity, 1), weight, len(r.activity)] for r in rows]
    y = [r.calories_burned for r in rows]
    model = RandomForestRegressor(n_estimators=100, random_state=42, min_samples_leaf=2)
    model.fit(X, y)
    return {"trained": True, "samples": len(rows), "message": "Model trained on your logged workout history. Predictions remain estimates."}
