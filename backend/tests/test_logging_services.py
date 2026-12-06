import pytest
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from app.database import Base
from app.models import User, FoodLog, WorkoutLog
from app.services import save_food_log, save_workout_log
from app.ai import parse_food_estimate


@pytest.fixture
def db():
    engine = create_engine("sqlite://", connect_args={"check_same_thread": False}, poolclass=StaticPool)
    Base.metadata.create_all(engine)
    with Session(engine) as session:
        user = User(name="Test User", email="test@example.com", password_hash="unused")
        session.add(user)
        session.flush()
        yield session, user.id
    engine.dispose()


def test_manual_and_ai_food_can_share_same_persistence_service(db):
    session, user_id = db
    payload = {"food_name":"cooked rice","quantity_g":200,"calories":260,
        "protein_g":5.4,"carbs_g":56.4,"fat_g":0.6,"fibre_g":0.8}
    manual_record = save_food_log(session, user_id, payload)
    ai_record = save_food_log(session, user_id, payload)
    rows = session.scalars(select(FoodLog).where(FoodLog.user_id == user_id)).all()
    assert len(rows) == 2
    assert manual_record.calories == ai_record.calories == 260


def test_workout_service_estimates_calories_and_saves(db):
    session, user_id = db
    row = save_workout_log(session, user_id, {
        "activity":"walking","duration_min":30,"intensity":"moderate"
    })
    assert row.calories_burned > 0
    assert session.scalar(select(WorkoutLog).where(WorkoutLog.user_id == user_id)) is row


def test_food_estimator_scales_from_reference_for_stated_grams():
    result = parse_food_estimate("I ate 250 g cooked rice")
    assert result["quantity_g"] == 250
    assert result["calories"] == 325
    assert result["protein_g"] == 6.8


def test_unknown_food_does_not_receive_invented_macros():
    result = parse_food_estimate("I ate a bowl of biryani")
    assert "calories" not in result
