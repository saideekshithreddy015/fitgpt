from datetime import date, datetime
import secrets
import json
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
from app.schemas import ProfileIn, FoodIn, WorkoutIn, CoachIn
from app.security import hash_password, create_token, current_user
from app.calculations import calculate_energy, estimate_workout_calories
from app.services import daily_nutrition, workout_history, get_weight, save_food_log, save_workout_log
from app.time_utils import india_today, india_day_utc_bounds
from app.ai import parse_food_estimate, coach_reply
from app.unified_ai import interpret_message
from app.ml import train_personal_calorie_model

Base.metadata.create_all(bind=engine)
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

@app.post("/api/foods/estimate")
def estimate_food(payload: dict, user: User = Depends(current_user)):
    text = str(payload.get("text", "")).strip()
    if not text: raise HTTPException(400, "Enter a food description")
    return parse_food_estimate(text)

@app.post("/api/foods")
def add_food(data: FoodIn, user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = save_food_log(db, user.id, data.model_dump())
    db.commit(); db.refresh(row)
    return {"id":row.id,"food_name":row.food_name,"quantity_g":row.quantity_g,"calories":row.calories,"protein_g":row.protein_g,"carbs_g":row.carbs_g,"fat_g":row.fat_g,"fibre_g":row.fibre_g,"logged_at":row.logged_at}

@app.get("/api/foods/today")
def foods_today(user: User = Depends(current_user), db: Session = Depends(get_db)):
    result = daily_nutrition(db, user.id, india_today())
    return {"date":result["date"],"totals":result["totals"],"entries":[{"id":r.id,"food_name":r.food_name,"quantity_g":r.quantity_g,"calories":r.calories,"protein_g":r.protein_g,"carbs_g":r.carbs_g,"fat_g":r.fat_g,"fibre_g":r.fibre_g} for r in result["entries"]]}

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

@app.get("/api/conversations")
def list_conversations(user: User = Depends(current_user), db: Session = Depends(get_db)):
    rows = db.scalars(select(ChatConversation).where(ChatConversation.user_id == user.id)
        .order_by(ChatConversation.updated_at.desc()).limit(100)).all()
    return [{"id": row.id, "title": row.title, "updated_at": row.updated_at} for row in rows]


@app.post("/api/conversations")
def create_conversation(user: User = Depends(current_user), db: Session = Depends(get_db)):
    row = ChatConversation(user_id=user.id, title="New chat")
    db.add(row); db.commit(); db.refresh(row)
    return {"id": row.id, "title": row.title, "updated_at": row.updated_at}


@app.get("/api/coach/history")
def coach_history(conversation_id: int, limit: int = 50, user: User = Depends(current_user), db: Session = Depends(get_db)):
    limit = max(1, min(limit, 100))
    conversation = db.scalar(select(ChatConversation).where(
        ChatConversation.id == conversation_id, ChatConversation.user_id == user.id))
    if not conversation:
        raise HTTPException(404, "Conversation not found")
    rows = db.scalars(select(CoachMessage).where(
        CoachMessage.user_id == user.id, CoachMessage.conversation_id == conversation_id)
        .order_by(CoachMessage.created_at.desc()).limit(limit)).all()
    return [{"role":r.role,"content":r.content,"created_at":r.created_at}
        for r in reversed(rows)]


@app.post("/api/coach")
def coach(data: CoachIn, conversation_id: int, user: User = Depends(current_user), db: Session = Depends(get_db)):
    if not data.message.strip() or len(data.message) > 4000:
        raise HTTPException(400, "Enter a message up to 4,000 characters")
    profile_row = db.scalar(select(FitnessProfile).where(FitnessProfile.user_id == user.id))
    profile = ({"age":profile_row.age,"sex":profile_row.sex,"height_cm":profile_row.height_cm,
        "weight_kg":profile_row.weight_kg,"activity_level":profile_row.activity_level,"goal":profile_row.goal}
        if profile_row else {})
    today = daily_nutrition(db, user.id, india_today())
    conversation = db.scalar(select(ChatConversation).where(
        ChatConversation.id == conversation_id, ChatConversation.user_id == user.id))
    if not conversation:
        raise HTTPException(404, "Conversation not found")
    history_rows = db.scalars(select(CoachMessage).where(
        CoachMessage.user_id == user.id, CoachMessage.conversation_id == conversation_id)
        .order_by(CoachMessage.created_at.desc()).limit(12)).all()
    history = [{"role":r.role,"content":r.content} for r in reversed(history_rows)]
    context = {"date_ist":india_today().isoformat(),"nutrition_totals":today["totals"],
        "recent_workouts":[{"activity":w.activity,"duration_min":w.duration_min,
        "calories_burned":w.calories_burned} for w in workout_history(db,user.id)[:5]]}
    reply = coach_reply(data.message, profile=profile, history=history, context=context)
    db.add_all([CoachMessage(user_id=user.id,conversation_id=conversation_id,role="user",content=data.message),
        CoachMessage(user_id=user.id,conversation_id=conversation_id,role="assistant",content=reply)])
    if conversation.title == "New chat":
        conversation.title = data.message[:60]
    conversation.updated_at = datetime.utcnow()
    db.commit()
    return {"reply":reply}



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



@app.post("/api/ai/interpret")
def ai_interpret(payload: dict, user: User = Depends(current_user), db: Session = Depends(get_db)):
    message = str(payload.get("message", "")).strip()
    if not message or len(message) > 2000:
        raise HTTPException(400, "Enter a message up to 2,000 characters")
    conversation_id = payload.get("conversation_id")
    conversation = db.scalar(select(ChatConversation).where(
        ChatConversation.id == conversation_id, ChatConversation.user_id == user.id))
    if not conversation:
        raise HTTPException(404, "Conversation not found")
    recent = db.scalars(select(DailyLog).where(DailyLog.user_id == user.id).order_by(DailyLog.logged_at.desc()).limit(8)).all()
    context = {"recent_logs": [{"category": r.category, "summary": r.summary} for r in recent]}
    result = interpret_message(message, context)
    # Keep the main logbook conversation self-contained without calling a language model.
    if result.get("category") in ("note", "unknown"):
        reply = result.get("summary", "I couldn't identify that log yet.")
        if result.get("questions"):
            reply += " " + " ".join(result["questions"])
        db.add_all([
            CoachMessage(user_id=user.id, conversation_id=conversation_id, role="user", content=message),
            CoachMessage(user_id=user.id, conversation_id=conversation_id, role="assistant", content=reply)
        ])
        if conversation.title == "New chat":
            conversation.title = message[:60]
        conversation.updated_at = datetime.utcnow()
        db.commit()
    else:
        db.add_all([
            CoachMessage(user_id=user.id, conversation_id=conversation_id, role="user", content=message),
            CoachMessage(user_id=user.id, conversation_id=conversation_id, role="assistant", content=result.get("summary", "I reviewed your update."))
        ])
        if conversation.title == "New chat":
            conversation.title = message[:60]
        conversation.updated_at = datetime.utcnow()
        db.commit()
    return result


@app.post("/api/ai/confirm")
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
        items.append({"type":"food","id":r.id,"summary":r.food_name + " · " + str(r.quantity_g) + " g",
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
