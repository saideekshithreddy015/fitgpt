# MacroFit

MacroFit is an AI-centred fitness and nutrition tracker built with **FastAPI, SQLite, SQLAlchemy, and plain HTML/CSS/JavaScript**.

## Features
- User registration, login, and JWT authentication
- Fitness profile, BMI, BMR, TDEE, calorie and protein targets
- Food logging with editable nutrition estimates and daily macro totals
- Workout logging with MET-based calorie estimates
- Optional personal workout-calorie model that trains only after enough real user logs exist
- Unified AI logging preview for food, workouts, steps, water, sleep and body weight
- Daily activity logbook with confirm-before-save workflow
- AI coach and structured natural-language interpretation with optional Groq integration
- Responsive dashboard and history views
- Tests, Dockerfile, and deployment notes

> Nutrition values are estimates. Confirm food portions and nutrition before saving. MacroFit is not a medical service.

## Run locally (Windows PowerShell)
```powershell
cd backend
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```
Open http://127.0.0.1:8000. API docs: http://127.0.0.1:8000/docs.

## Environment
Set `SECRET_KEY` to a long random value before deployment. `GROQ_API_KEY` is optional; without it, the coach uses a rule-based fallback. Never commit `.env`.

## Project map
- `backend/app/` – API, database, models, schemas, services
- `frontend/` – static web app served by FastAPI
- `backend/tests/` – automated tests

## MacroFit web-first roadmap

The current web milestone adds a unified AI log composer, review-before-save workflow, quick water/steps/sleep forms, and a daily logbook. Manual steps are clearly labelled; browser-only websites cannot reliably collect background pedometer data. Future milestones include richer exercise/set tracking, history comparisons, weekly reports, nutrition estimates with provenance, and supported health-data integrations.

## Seven project phases
1. Foundation, configuration, database, authentication
2. Fitness profile and BMR/TDEE calculations
3. Food logging and nutrition summaries
4. Workout logging and calorie estimation
5. AI coach and natural-language food parsing
6. Dashboard, history, and user experience
7. Tests, documentation, and deployment preparation

## Important modelling note
Workout calorie estimates initially use a transparent MET calculation. FitGPT can train a `RandomForestRegressor` only when enough real workout records are available; it does not claim accuracy from fabricated training data. If there is not enough data, it continues using the MET estimate.

## Run with Docker
From the project root:
```bash
docker build -t fitgpt .
docker run --env-file backend/.env -p 8000:8000 fitgpt
```
