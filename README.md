# MacroFitGPT

**Your food. Your fitness. Your AI companion.**

MacroFitGPT is a free, web-first personal wellness companion for people who want one place to manage nutrition, workouts, and everyday healthy routines. It brings food tracking, fitness tracking, and an AI companion together in a single experience.

## What the name means

- **Macro** — food and nutrition: calories, protein, carbohydrates, fats, fibre, food logs, and support for calorie-deficit, maintenance, and surplus goals.
- **Fit** — movement and training: workout logs, activity, fitness profiles, and progress.
- **GPT** — an AI companion that lets people describe meals, workouts, and daily activity in natural language.

## Product experience

MacroFitGPT offers two complementary ways to manage daily information:

1. **Dedicated dashboards and forms** for manually logging food, workouts, profile details, water, steps, and sleep.
2. **An AI companion** for describing food, workouts, and daily activity conversationally. The AI prepares a structured entry for review; users confirm before it is saved.

Both experiences are designed to work with the same account and underlying records.

## Current features

- Google sign-in with automatic account creation for new users
- Fitness profile and estimated BMI, BMR, TDEE, calorie, and protein targets
- Food logging with editable nutrition estimates and daily macro totals
- Workout logging with transparent MET-based calorie estimates
- Unified AI logging preview for food, workouts, steps, water, sleep, and body weight
- Confirm-before-save workflow and daily activity logbook
- AI coach and natural-language interpretation, with optional Groq integration
- Responsive dashboard and history views
- Tests, Dockerfile, and deployment notes

> Nutrition values are estimates. Review portions and nutrition before saving. MacroFitGPT is a wellness tool, not a medical service.

## Technology

Built with **FastAPI, SQLite, SQLAlchemy, and plain HTML/CSS/JavaScript**, with optional AI integration.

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

Set `SECRET_KEY` to a long random value before deployment. Google OAuth requires `GOOGLE_CLIENT_ID`, `GOOGLE_CLIENT_SECRET`, and `OAUTH_REDIRECT_URL`. `GROQ_API_KEY` is optional; without it, the coach uses a rule-based fallback. Never commit `.env` or secrets.

## Project map

- `backend/app/` – API, database, models, schemas, and services
- `frontend/` – static web app served by FastAPI
- `backend/tests/` – automated tests

## Web-first roadmap

The current web milestone includes a unified AI log composer, review-before-save workflow, quick water/steps/sleep forms, and a daily logbook. Manual steps are clearly labelled; browser-only websites cannot reliably collect background pedometer data. Future milestones may include richer exercise/set tracking, history comparisons, weekly reports, nutrition estimates with provenance, and supported health-data integrations.

## Seven project phases

1. Foundation, configuration, database, and authentication
2. Fitness profile and BMR/TDEE calculations
3. Food logging and nutrition summaries
4. Workout logging and calorie estimation
5. AI coach and natural-language food parsing
6. Dashboard, history, and user experience
7. Tests, documentation, and deployment preparation

## Important modelling note

Workout calorie estimates initially use a transparent MET calculation. A personal `RandomForestRegressor` can be trained only after enough real workout records exist; the app does not claim accuracy from fabricated training data. Without sufficient data, it continues using the MET estimate.

## Run with Docker

From the project root:

```bash
docker build -t macrofitgpt .
docker run --env-file backend/.env -p 8000:8000 macrofitgpt
```

