from datetime import date, datetime

import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import sessionmaker

from app.database import Base
from app.models import FoodLog, FitnessProfile, User
from app.services import daily_nutrition, save_food_log, save_workout_log
from app.time_utils import india_day_utc_bounds


@pytest.fixture()
def db():
    engine = create_engine("sqlite:///:memory:")
    Base.metadata.create_all(engine)
    TestingSession = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    with TestingSession() as session:
        yield session
    Base.metadata.drop_all(engine)
    engine.dispose()


def make_user(db, email="athlete@example.com"):
    user = User(name="Test Athlete", email=email, password_hash="not-a-real-password-hash")
    db.add(user)
    db.commit()
    db.refresh(user)
    return user


def test_food_log_persists_validated_values(db):
    user = make_user(db)
    row = save_food_log(db, user.id, {
        "food_name": "Cooked rice", "quantity_g": 250, "calories": 325,
        "protein_g": 6.5, "carbs_g": 71, "fat_g": 0.7, "fibre_g": 1.0, "fibre_reported": True,
    })
    db.commit()
    saved = db.get(FoodLog, row.id)
    assert saved is not None
    assert saved.user_id == user.id
    assert saved.quantity_g == 250
    assert saved.calories == 325
    assert saved.fibre_reported is True


def test_food_log_rejects_negative_nutrition(db):
    user = make_user(db)
    with pytest.raises(ValueError, match="cannot be negative"):
        save_food_log(db, user.id, {
            "food_name": "Invalid entry", "quantity_g": 100, "calories": 100,
            "protein_g": -1, "carbs_g": 10, "fat_g": 2, "fibre_g": 0,
        })
    assert db.scalars(select(FoodLog)).all() == []


def test_daily_nutrition_uses_india_calendar_day_and_user_scope(db):
    first = make_user(db, "first@example.com")
    second = make_user(db, "second@example.com")
    day = date(2026, 1, 2)
    start, end = india_day_utc_bounds(day)

    db.add_all([
        FoodLog(user_id=first.id, food_name="Before midnight IST", quantity_g=100,
                calories=100, protein_g=5, carbs_g=10, fat_g=2,
                logged_at=datetime(2026, 1, 1, 18, 29, 59)),
        FoodLog(user_id=first.id, food_name="At start of IST day", quantity_g=100,
                calories=200, protein_g=10, carbs_g=20, fat_g=4,
                logged_at=start),
        FoodLog(user_id=first.id, food_name="At end boundary", quantity_g=100,
                calories=400, protein_g=20, carbs_g=40, fat_g=8,
                logged_at=end),
        FoodLog(user_id=second.id, food_name="Another user's food", quantity_g=100,
                calories=900, protein_g=90, carbs_g=90, fat_g=90,
                logged_at=start),
    ])
    db.commit()

    result = daily_nutrition(db, first.id, day)
    assert result["totals"] == {
        "calories": 200, "protein_g": 10, "carbs_g": 20, "fat_g": 4, "fibre_g": None, "fibre_reported_entries": 0
    }
    assert [entry.food_name for entry in result["entries"]] == ["At start of IST day"]


def test_unknown_fibre_is_not_reported_as_zero(db):
    user = make_user(db)
    row = save_food_log(db, user.id, {
        "food_name": "Food with unreported fibre", "quantity_g": 100, "calories": 120,
        "protein_g": 4, "carbs_g": 20, "fat_g": 2, "fibre_g": 0,
        "fibre_reported": False,
    })
    row.logged_at = datetime(2026, 1, 2, 10, 0)
    db.commit()
    result = daily_nutrition(db, user.id, date(2026, 1, 2))
    assert row.fibre_reported is False
    assert result["totals"]["fibre_g"] is None
    assert result["totals"]["fibre_reported_entries"] == 0


def test_workout_estimate_uses_saved_profile_weight(db):
    user = make_user(db)
    db.add(FitnessProfile(
        user_id=user.id, age=25, sex="male", height_cm=175, weight_kg=80,
        activity_level="moderate", goal="maintenance",
    ))
    db.commit()

    workout = save_workout_log(db, user.id, {
        "activity": "Running", "duration_min": 30, "intensity": "moderate"
    })
    assert workout.user_id == user.id
    assert workout.calories_burned > 0
    assert workout.duration_min == 30
