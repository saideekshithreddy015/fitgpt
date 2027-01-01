from datetime import date, datetime
import logging
import secrets
import json
import re
import urllib.parse
import urllib.request
from fastapi import FastAPI, Depends, HTTPException, Request
from fastapi.responses import RedirectResponse
from starlette.middleware.sessions import SessionMiddleware
from authlib.integrations.starlette_client import OAuth
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy.orm import Session
from sqlalchemy import select, inspect, text
from pathlib import Path
from app.config import settings
from app.database import Base, engine, get_db
from app.models import User, FitnessProfile, FoodLog, WorkoutLog, CoachMessage, ChatConversation, DailyLog, WorkoutSession, WorkoutSet
from app.schemas import ProfileIn, FoodIn, WorkoutIn
from app.security import hash_password, create_token, current_user
from app.calculations import calculate_energy, estimate_workout_calories
from app.services import daily_nutrition, workout_history, get_weight, save_food_log, save_workout_log
from app.time_utils import india_today, india_day_utc_bounds
from app.ai import parse_food_estimate, estimate_recipe_portion
from app.unified_ai import interpret_message
from app.ml import train_personal_calorie_model

logger = logging.getLogger(__name__)

Base.metadata.create_all(bind=engine)
if "portion_label" not in {column["name"] for column in inspect(engine).get_columns("food_logs")}:
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE food_logs ADD COLUMN portion_label VARCHAR(80)"))
if "fibre_reported" not in {column["name"] for column in inspect(engine).get_columns("food_logs")}:
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE food_logs ADD COLUMN fibre_reported BOOLEAN NOT NULL DEFAULT FALSE"))
# Additive migration: keep old chat messages in a preserved legacy conversation.
if "conversation_id" not in {column["name"] for column in inspect(engine).get_columns("coach_messages")}:
    with engine.begin() as connection:
        connection.execute(text("ALTER TABLE coach_messages ADD COLUMN conversation_id INTEGER"))
with Session(engine) as migration_db:
    legacy_users = migration_db.scalars(select(CoachMessage.user_id).where(
        CoachMessage.conversation_id.is_(None)).distinct()).all()
    for legacy_user_id in legacy_users:
        legacy = ChatConversation(user_id=legacy_user_id, title="Previous conversation")
        migration_db.add(legacy)
        migration_db.flush()
        migration_db.query(CoachMessage).filter(
            CoachMessage.user_id == legacy_user_id,
            CoachMessage.conversation_id.is_(None)
        ).update({CoachMessage.conversation_id: legacy.id}, synchronize_session=False)
    migration_db.commit()
app = FastAPI(title=settings.app_name, version="1.0.0", description="Fitness and nutrition tracking API")
app.add_middleware(SessionMiddleware, secret_key=settings.secret_key, same_site="lax", https_only=True)
oauth = OAuth()
if settings.google_client_id and settings.google_client_secret:
    oauth.register(name="google", client_id=settings.google_client_id, client_secret=settings.google_client_secret,
        server_metadata_url="https://accounts.google.com/.well-known/openid-configuration",
        client_kwargs={"scope": "openid email profile"})
FRONTEND = Path(__file__).resolve().parents[1] / "frontend"

@app.get("/api/health")
def health():
    return {"status": "ok", "app": settings.app_name}

@app.get("/api/auth/google")
async def google_login(request: Request):
    if not settings.google_client_id or not settings.google_client_secret:
        raise HTTPException(503, "Google sign-in is not configured yet")
    redirect_uri = settings.oauth_redirect_url or str(request.url_for("google_callback"))
    return await oauth.google.authorize_redirect(request, redirect_uri)


@app.get("/api/auth/google/callback", name="google_callback")
async def google_callback(request: Request, db: Session = Depends(get_db)):
    if not settings.google_client_id or not settings.google_client_secret:
        raise HTTPException(503, "Google sign-in is not configured")
    try:
        token = await oauth.google.authorize_access_token(request)
        info = token.get("userinfo") or await oauth.google.parse_id_token(request, token)
    except Exception:
        raise HTTPException(401, "Google sign-in could not be verified. Please try again.")
    email = str(info.get("email", "")).lower().strip()
    if not email or not info.get("email_verified"):
        raise HTTPException(403, "Google must provide a verified email address")
    user = db.scalar(select(User).where(User.email == email))
    if not user:
        name = str(info.get("name") or email.split("@")[0])[:100]
        user = User(name=name, email=email, password_hash=hash_password(secrets.token_urlsafe(48)))
        db.add(user)
        db.commit()
        db.refresh(user)
    access_token = create_token(user.id)
    return RedirectResponse(url=f"/#access_token={access_token}", status_code=303)

@app.get("/api/users/me")
def me(user: User = Depends(current_user)):
    return {"id": user.id, "name": user.name, "email": user.email}

@app.get("/api/profile")
def get_profile(user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = db.scalar(select(FitnessProfile).where(FitnessProfile.user_id == user.id))
    if not p: return {"profile": None, "targets": None}
    return {"profile": {"age":p.age,"sex":p.sex,"height_cm":p.height_cm,"weight_kg":p.weight_kg,"activity_level":p.activity_level,"goal":p.goal}, "targets": calculate_energy(p.age,p.sex,p.height_cm,p.weight_kg,p.activity_level,p.goal)}

@app.put("/api/profile")
def save_profile(data: ProfileIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    p = db.scalar(select(FitnessProfile).where(FitnessProfile.user_id == user.id))
    if not p:
        p = FitnessProfile(user_id=user.id, **data.model_dump()); db.add(p)
    else:
        for k,v in data.model_dump().items(): setattr(p,k,v)
    db.commit()
    return {"profile": data.model_dump(), "targets": calculate_energy(data.age,data.sex,data.height_cm,data.weight_kg,data.activity_level,data.goal)}

@app.get("/api/foods/search")
def search_foods(q: str, user: User = Depends(current_user)):
    query = str(q or "").strip()[:120]
    if len(query) < 2:
        raise HTTPException(400, "Enter at least 2 letters to search.")
    if not settings.usda_fdc_api_key:
        raise HTTPException(503, "USDA nutrition search is not configured. Add USDA_FDC_API_KEY in Render.")
    params = urllib.parse.urlencode({"api_key": settings.usda_fdc_api_key, "query": query, "pageSize": 12,
        "pageNumber": 1, "dataType": ["Foundation", "SR Legacy", "Survey (FNDDS)", "Branded"]}, doseq=True)
    request = urllib.request.Request("https://api.nal.usda.gov/fdc/v1/foods/search?" + params,
        headers={"User-Agent": "MacroFit/1.0 (nutrition search)"})
    try:
        with urllib.request.urlopen(request, timeout=12) as response:
            result = json.loads(response.read().decode("utf-8"))
    except Exception as exc:
        logger.warning("USDA food search failed (%s)", type(exc).__name__)
        raise HTTPException(502, "USDA food search is temporarily unavailable. Please try again.")
    foods = []
    for item in result.get("foods") or []:
        foods.append({"fdc_id": item.get("fdcId"), "description": str(item.get("description") or "")[:180],
            "data_type": item.get("dataType") or "", "brand_owner": str(item.get("brandOwner") or "")[:100],
            "food_category": str(item.get("foodCategory") or "")[:100],
            "food_portions": [{"amount": p.get("amount"), "modifier": p.get("modifier") or "",
                "gram_weight": p.get("gramWeight"), "unit": (p.get("measureUnit") or {}).get("name") or ""}
                for p in (item.get("foodPortions") or [])[:8] if p.get("gramWeight")]})
    return {"query": query, "source": "USDA FoodData Central", "foods": foods}

@app.post("/api/foods/estimate")
def estimate_food(payload: dict, user: User = Depends(current_user)):
    text_value = str(payload.get("text", "")).strip()
    if not text_value and not payload.get("fdc_id"):
        raise HTTPException(400, "Choose a food and enter a portion.")
    portion_match = re.search(r"(\d+(?:\.\d+)?)\s*(?:g|grams?)\b", text_value, re.I)
    requested_portion = float(portion_match.group(1)) if portion_match else float(payload.get("quantity_g") or 100)
    if requested_portion <= 0 or requested_portion > 100000:
        raise HTTPException(400, "Enter a valid portion weight.")
    recipe_details = str(payload.get("recipe_details", "") or "").strip()
    if recipe_details:
        recipe_result = estimate_recipe_portion(recipe_details, requested_portion,
            float(payload.get("cooked_weight_g")) if payload.get("cooked_weight_g") not in (None, "") else None)
        if recipe_result:
            recipe_result["food_name"] = text_value.split(str(requested_portion))[0].strip() or "Homemade recipe"
            return recipe_result
    fdc_id = payload.get("fdc_id")
    if fdc_id:
        if not settings.usda_fdc_api_key:
            raise HTTPException(503, "USDA nutrition search is not configured.")
        if not str(fdc_id).isdigit():
            raise HTTPException(400, "Invalid USDA food selection.")
        url = "https://api.nal.usda.gov/fdc/v1/food/" + str(fdc_id) + "?" + urllib.parse.urlencode({"api_key": settings.usda_fdc_api_key})
        request = urllib.request.Request(url, headers={"User-Agent": "MacroFit/1.0 (nutrition details)"})
        try:
            with urllib.request.urlopen(request, timeout=12) as response:
                food = json.loads(response.read().decode("utf-8"))
        except Exception as exc:
            logger.warning("USDA food details failed (%s)", type(exc).__name__)
            raise HTTPException(502, "Could not retrieve nutrition details for that food. Please select another match.")
        nutrients = {}
        for item in food.get("foodNutrients") or []:
            nutrient = item.get("nutrient") or {}
            try:
                if nutrient.get("id") is not None and item.get("amount") is not None:
                    nutrients[int(nutrient["id"])] = float(item["amount"])
            except (TypeError, ValueError):
                continue
        macro_ids = {"calories":1008, "protein_g":1003, "carbs_g":1005, "fat_g":1004, "fibre_g":1079}
        required_macro_ids = {key: nid for key, nid in macro_ids.items() if key != "fibre_g"}
        missing = [key for key, nid in required_macro_ids.items() if nid not in nutrients]
        if missing:
            raise HTTPException(422, "This USDA match is missing core nutrition values. Please choose another result.")
        factor = requested_portion / 100.0
        micro_ids = {"calcium_mg":1087, "iron_mg":1089, "magnesium_mg":1090, "potassium_mg":1092,
            "phosphorus_mg":1091, "sodium_mg":1093, "zinc_mg":1095, "vitamin_a_ug":1106,
            "vitamin_c_mg":1162, "vitamin_d_ug":1114, "vitamin_e_mg":1109, "vitamin_b6_mg":1175,
            "vitamin_b12_ug":1178, "thiamin_mg":1165, "riboflavin_mg":1166, "niacin_mg":1167, "folate_ug":1177}
        micros = {name: round(nutrients[nid] * factor, 2) for name, nid in micro_ids.items() if nid in nutrients}
        return {"food_name": str(food.get("description") or text_value)[:180], "quantity_g": requested_portion,
            **{key: round(nutrients[nid] * factor, 1) if nid in nutrients else 0 for key, nid in macro_ids.items()},
            "micronutrients": micros, "source": "USDA FoodData Central",
            "basis": "USDA nutrient values per 100 g, scaled to your entered portion",
            "data_type": food.get("dataType"), "fdc_id": food.get("fdcId"),
            "needs_confirmation": True,
            "note": "Values are scaled from the selected USDA food record. Confirm that the preparation and food description match what you ate." + (" Fibre is not reported for this record." if 1079 not in nutrients else "")}
    recipe_details = str(payload.get("recipe_details", "") or "").strip()
    if recipe_details:
        recipe_result = estimate_recipe_portion(recipe_details, requested_portion,
            float(payload.get("cooked_weight_g")) if payload.get("cooked_weight_g") not in (None, "") else None)
        if recipe_result:
            recipe_result["food_name"] = text_value.split(str(requested_portion))[0].strip() or "Homemade recipe"
            return recipe_result
    local = parse_food_estimate(text_value)
    if "calories" in local:
        local["source"] = "MacroFit reference database"
        return local
    local["note"] = "Search for the food and choose the closest USDA match before calculating."
    local["source"] = "No match"
    return {**local, "micronutrients": {}}

@app.post("/api/foods")
def add_food(data: FoodIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = save_food_log(db, user.id, data.model_dump())
    db.commit(); db.refresh(row)
    return {"id":row.id,"food_name":row.food_name,"quantity_g":row.quantity_g,"portion_label":row.portion_label,"calories":row.calories,"protein_g":row.protein_g,"carbs_g":row.carbs_g,"fat_g":row.fat_g,"fibre_g":row.fibre_g if row.fibre_reported else None,"fibre_reported":row.fibre_reported,"logged_at":row.logged_at}

@app.get("/api/foods/today")
def foods_today(user: User = Depends(current_user), db: Session = Depends(get_db)):
    result = daily_nutrition(db, user.id, india_today())
    return {"date":result["date"],"totals":result["totals"],"entries":[{"id":r.id,"food_name":r.food_name,"quantity_g":r.quantity_g,"portion_label":r.portion_label,"calories":r.calories,"protein_g":r.protein_g,"carbs_g":r.carbs_g,"fat_g":r.fat_g,"fibre_g":r.fibre_g if r.fibre_reported else None,"fibre_reported":r.fibre_reported,"logged_at":r.logged_at} for r in result["entries"]]}

@app.post("/api/workouts")
def add_workout(data: WorkoutIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = save_workout_log(db, user.id, data.model_dump())
    db.commit(); db.refresh(row)
    return {"id":row.id,"activity":row.activity,"duration_min":row.duration_min,"intensity":row.intensity,"calories_burned":row.calories_burned,"logged_at":row.logged_at}

@app.get("/api/workouts")
def workouts(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return [{"id":r.id,"activity":r.activity,"duration_min":r.duration_min,"intensity":r.intensity,"calories_burned":r.calories_burned,"logged_at":r.logged_at} for r in workout_history(db,user.id)]

@app.post("/api/workouts/train-model")
def train_model(user: User = Depends(current_user), db: Session = Depends(get_db)):
    return train_personal_calorie_model(db,user.id)

@app.post("/api/train/start")
def start_training_session(payload: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Start a timed workout session; only one active session per user is allowed."""
    activity = str(payload.get("activity", "Walking")).strip()[:120] or "Walking"
    active = db.scalar(select(WorkoutSession).where(
        WorkoutSession.user_id == user.id, WorkoutSession.status == "active"
    ).order_by(WorkoutSession.started_at.desc()))
    if active:
        raise HTTPException(409, "You already have an active workout. End it before starting another.")
    row = WorkoutSession(user_id=user.id, activity=activity, intensity=str(payload.get("intensity", "moderate")))
    db.add(row); db.commit(); db.refresh(row)
    return {"id": row.id, "activity": row.activity, "status": row.status, "started_at": row.started_at}



@app.post("/api/train/{session_id}/exercises")
def add_training_exercise(session_id: int, payload: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.scalar(select(WorkoutSession).where(
        WorkoutSession.id == session_id, WorkoutSession.user_id == user.id,
        WorkoutSession.status == "active"
    ))
    if not row:
        raise HTTPException(404, "Active workout session not found")
    exercise = str(payload.get("exercise", "")).strip()[:120]
    sets = int(payload.get("sets", 1))
    reps = int(payload.get("reps", 1))
    weight_kg = float(payload.get("weight_kg", 0) or 0)
    if not exercise or not 1 <= sets <= 100 or not 1 <= reps <= 1000 or not 0 <= weight_kg <= 1000:
        raise HTTPException(400, "Enter a valid exercise, sets, reps and weight")
    item = WorkoutSet(session_id=row.id, exercise=exercise, sets=sets, reps=reps, weight_kg=weight_kg)
    db.add(item); db.commit(); db.refresh(item)
    return {"id": item.id, "exercise": item.exercise, "sets": item.sets, "reps": item.reps, "weight_kg": item.weight_kg}


@app.post("/api/train/{session_id}/finish")
def finish_training_session(session_id: int, payload: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Finish a timed session, calculate distance/pace/calories, and sync it to workouts."""
    row = db.scalar(select(WorkoutSession).where(
        WorkoutSession.id == session_id, WorkoutSession.user_id == user.id
    ))
    if not row:
        raise HTTPException(404, "Workout session not found")
    if row.status != "active":
        raise HTTPException(409, "This workout has already been finished")
    now = datetime.utcnow()
    duration = max(0.1, (now - row.started_at).total_seconds() / 60)
    route = payload.get("route") or []
    if not isinstance(route, list):
        raise HTTPException(400, "Route data must be a list")
    safe_route = []
    for point in route[:5000]:
        if isinstance(point, dict) and isinstance(point.get("lat"), (int, float)) and isinstance(point.get("lng"), (int, float)):
            lat, lng = float(point["lat"]), float(point["lng"])
            if -90 <= lat <= 90 and -180 <= lng <= 180:
                safe_route.append({"lat": lat, "lng": lng, "at": str(point.get("at", ""))[:40]})
    from math import radians, sin, cos, asin, sqrt
    distance = 0.0
    for first, second in zip(safe_route, safe_route[1:]):
        dlat = radians(second["lat"] - first["lat"])
        dlng = radians(second["lng"] - first["lng"])
        a = sin(dlat / 2) ** 2 + cos(radians(first["lat"])) * cos(radians(second["lat"])) * sin(dlng / 2) ** 2
        distance += 6371000 * 2 * asin(sqrt(a))
    profile = db.scalar(select(FitnessProfile).where(FitnessProfile.user_id == user.id))
    weight = profile.weight_kg if profile else 70.0
    intensity = row.intensity if row.intensity in ("light", "moderate", "vigorous") else "moderate"
    calories = estimate_workout_calories(row.activity, duration, intensity, weight)
    row.ended_at = now
    row.duration_min = round(duration, 2)
    row.distance_m = round(distance, 1)
    row.avg_pace_sec_per_km = round(duration * 60 / (distance / 1000), 1) if distance >= 50 else None
    row.calories_burned = calories
    row.route_json = json.dumps(safe_route)
    row.status = "completed"
    # Keep existing workout dashboard and history in sync through the shared workout log.
    workout = save_workout_log(db, user.id, {
        "activity": row.activity, "duration_min": row.duration_min, "intensity": intensity
    })
    db.commit(); db.refresh(row)
    return {"id": row.id, "activity": row.activity, "status": row.status,
        "started_at": row.started_at, "ended_at": row.ended_at, "duration_min": row.duration_min,
        "distance_m": row.distance_m, "avg_pace_sec_per_km": row.avg_pace_sec_per_km,
        "calories_burned": row.calories_burned, "route": safe_route, "workout_log_id": workout.id}


@app.get("/api/train/sessions")
def training_sessions(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(WorkoutSession).where(
        WorkoutSession.user_id == user.id
    ).order_by(WorkoutSession.started_at.desc()).limit(100)).all()
    return [{"id": r.id, "activity": r.activity, "status": r.status,
        "started_at": r.started_at, "ended_at": r.ended_at, "duration_min": r.duration_min,
        "distance_m": r.distance_m, "avg_pace_sec_per_km": r.avg_pace_sec_per_km,
        "calories_burned": r.calories_burned,
        "exercises": [{"exercise": x.exercise, "sets": x.sets, "reps": x.reps, "weight_kg": x.weight_kg}
            for x in db.scalars(select(WorkoutSet).where(WorkoutSet.session_id == r.id)).all()]}
        for r in rows]


@app.get("/api/train/active")
def active_training_session(user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = db.scalar(select(WorkoutSession).where(
        WorkoutSession.user_id == user.id, WorkoutSession.status == "active"
    ).order_by(WorkoutSession.started_at.desc()))
    if not row:
        return None
    exercises = db.scalars(select(WorkoutSet).where(WorkoutSet.session_id == row.id)).all()
    return {"id": row.id, "activity": row.activity, "started_at": row.started_at, "status": row.status,
        "exercises": [{"exercise": x.exercise, "sets": x.sets, "reps": x.reps, "weight_kg": x.weight_kg} for x in exercises]}


@app.get("/api/dashboard")
def dashboard(user: User = Depends(current_user), db: Session = Depends(get_db)):
    nutrition = daily_nutrition(db,user.id,india_today())
    p = db.scalar(select(FitnessProfile).where(FitnessProfile.user_id == user.id))
    targets = calculate_energy(p.age,p.sex,p.height_cm,p.weight_kg,p.activity_level,p.goal) if p else None
    recent = workout_history(db,user.id)[:5]
    return {"name":user.name,"nutrition":nutrition["totals"],"targets":targets,"recent_workouts":[{"activity":w.activity,"duration_min":w.duration_min,"calories_burned":w.calories_burned} for w in recent]}



@app.post("/api/logs/confirm")
def ai_confirm(payload: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    category = str(payload.get("category", ""))
    summary = str(payload.get("summary", "")).strip()[:500]
    data = payload.get("data") or {}
    allowed = {"food", "workout", "steps", "water", "sleep", "weight", "note"}
    if category not in allowed or not summary or not isinstance(data, dict):
        raise HTTPException(400, "Invalid log confirmation")
    try:
        if category == "food":
            required = ("food_name", "quantity_g", "calories", "protein_g", "carbs_g", "fat_g")
            if not all(k in data for k in required):
                raise HTTPException(400, "Food details are incomplete; please clarify the portion and nutrition")
            save_food_log(db, user.id, data)
        elif category == "workout":
            if "activity" not in data or "duration_min" not in data:
                raise HTTPException(400, "Workout activity and duration are required")
            save_workout_log(db, user.id, data)
        row = DailyLog(user_id=user.id, category=category, summary=summary, data_json=json.dumps(data))
        db.add(row)
        db.commit()
    except Exception:
        db.rollback()
        raise
    return {"saved": True, "id": row.id, "category": category, "summary": summary}


@app.get("/api/logs/today")
def logs_today(user: User = Depends(current_user), db: Session = Depends(get_db)):
    start, end = india_day_utc_bounds(india_today())
    rows = db.scalars(select(DailyLog).where(
        DailyLog.user_id == user.id,
        DailyLog.logged_at >= start,
        DailyLog.logged_at < end
    ).order_by(DailyLog.logged_at.desc())).all()
    return [{"id": r.id, "category": r.category, "summary": r.summary,
             "data": json.loads(r.data_json or "{}"), "logged_at": r.logged_at}
            for r in rows]

@app.get("/api/history")
def history(day: date | None = None, limit: int = 200, offset: int = 0,
            user: User = Depends(current_user), db: Session = Depends(get_db)):
    """Persistent, paginated history; optionally filter by an India calendar day."""
    limit = max(1, min(limit, 500))
    offset = max(0, offset)
    foods_q = select(FoodLog).where(FoodLog.user_id == user.id)
    workouts_q = select(WorkoutLog).where(WorkoutLog.user_id == user.id)
    logs_q = select(DailyLog).where(DailyLog.user_id == user.id,
        DailyLog.category.notin_(("food", "workout")))
    if day:
        start, end = india_day_utc_bounds(day)
        foods_q = foods_q.where(FoodLog.logged_at >= start, FoodLog.logged_at < end)
        workouts_q = workouts_q.where(WorkoutLog.logged_at >= start, WorkoutLog.logged_at < end)
        logs_q = logs_q.where(DailyLog.logged_at >= start, DailyLog.logged_at < end)
    items = []
    for r in db.scalars(foods_q.order_by(FoodLog.logged_at.desc()).limit(limit + offset)).all():
        items.append({"type":"food","id":r.id,"summary":r.food_name + " · " + (r.portion_label or (str(r.quantity_g) + " g")),
            "logged_at":r.logged_at.isoformat(),"data":{"calories":r.calories,"protein_g":r.protein_g,
            "carbs_g":r.carbs_g,"fat_g":r.fat_g,"fibre_g":r.fibre_g}})
    for r in db.scalars(workouts_q.order_by(WorkoutLog.logged_at.desc()).limit(limit + offset)).all():
        items.append({"type":"workout","id":r.id,"summary":r.activity + " · " + str(r.duration_min) + " min",
            "logged_at":r.logged_at.isoformat(),"data":{"intensity":r.intensity,"calories_burned":r.calories_burned}})
    for r in db.scalars(logs_q.order_by(DailyLog.logged_at.desc()).limit(limit + offset)).all():
        items.append({"type":r.category,"id":r.id,"summary":r.summary,
            "logged_at":r.logged_at.isoformat(),"data":json.loads(r.data_json or "{}")})
    items.sort(key=lambda item: item["logged_at"], reverse=True)
    return {"items":items[offset:offset+limit],"limit":limit,"offset":offset,
        "has_more":len(items)>offset+limit}

if FRONTEND.exists():
    app.mount("/", StaticFiles(directory=FRONTEND, html=True), name="frontend")
