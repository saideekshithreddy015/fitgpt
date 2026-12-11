# MacroFit

**A full-stack nutrition and training tracker built with FastAPI.**

MacroFit is a web application for recording food, tracking daily nutrition, logging training sessions, and reviewing progress. The product deliberately prioritises structured, reviewable records over an AI chat-first workflow.

## Live application

- Production: https://fitgpt-1.onrender.com
- API health: https://fitgpt-1.onrender.com/api/health
- Interactive API documentation: append `/docs` to the deployed base URL

> The hosted application is a portfolio deployment. Do not enter sensitive medical information. Nutrition and exercise calculations are estimates, not medical advice.

## Product capabilities

- **Authentication:** Google OAuth sign-in and automatic account creation.
- **Fitness profile:** age, height, weight, activity level, and goal-based calorie/protein estimates.
- **Nutrition tracking:** food entries, editable macro values, daily calorie/protein/carbohydrate/fat/fibre totals, and food estimate lookup.
- **Food data lookup:** local reference estimates with an Open Food Facts fallback; matched packaged-food data is marked for user confirmation.
- **Training:** workout logs, MET-based energy estimates, timed activity sessions, exercise/set records, route-distance calculation, and workout history.
- **Daily tracking:** water, steps, sleep, weight, and notes through structured log entries.
- **Progress:** dashboard summaries and paginated history.
- **Training library:** educational guides covering common splits, hypertrophy, strength, athletic, hybrid, and HYROX training.

## Architecture

```text
Browser (HTML, CSS, JavaScript)
          |
          | HTTPS / JSON
          v
FastAPI application
  |       |        |
  |       |        +-- Calculation and nutrition services
  |       +----------- OAuth and JWT authentication
  +------------------- Pydantic request validation
          |
          v
SQLAlchemy ORM
          |
          v
SQLite (local) / PostgreSQL (configured by DATABASE_URL)
```

### Technology

| Layer | Technology |
|---|---|
| Frontend | HTML, CSS, vanilla JavaScript |
| Backend | Python, FastAPI |
| Validation | Pydantic |
| Persistence | SQLAlchemy |
| Database | SQLite locally; PostgreSQL URL supported |
| Authentication | Authlib Google OAuth, JWT, bcrypt |
| Nutrition data | MacroFit reference data, Open Food Facts lookup |
| Calculations | Mifflin–St Jeor energy estimates, MET-based workout estimates |
| Testing | pytest, SQLite in-memory test database |
| Hosting | Render |
| CI | GitHub Actions |

## Run locally

Requirements: Python 3.12+.

### Windows PowerShell

```powershell
cd backend
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
Copy-Item .env.example .env
uvicorn app.main:app --reload
```

### macOS / Linux

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
uvicorn app.main:app --reload
```

Open http://127.0.0.1:8000. API documentation is available at http://127.0.0.1:8000/docs.

## Configuration

Configure these values in the backend environment. Never commit real secrets.

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Signs application access tokens and sessions; use a long random value |
| `DATABASE_URL` | SQLAlchemy database connection URL |
| `GOOGLE_CLIENT_ID` | Google OAuth client ID |
| `GOOGLE_CLIENT_SECRET` | Google OAuth client secret |
| `OAUTH_REDIRECT_URL` | Exact registered OAuth callback URL |
| `ACCESS_TOKEN_EXPIRE_MINUTES` | Access-token lifetime |
| `GEMINI_API_KEY`, `GROQ_API_KEY` | Optional integrations retained for future/legacy experiments |

For production, use a managed PostgreSQL database or a correctly configured persistent disk for SQLite. A container's writable filesystem should not be assumed to survive replacement or redeployment.

## Run tests

From the repository root:

```bash
cd backend
pip install -r requirements.txt
pytest -q
```

GitHub Actions runs the backend test suite on pushes and pull requests to `main`.

## Engineering notes and limitations

- Food matches from public/community food databases can be incomplete or incorrect. Users should verify the item, serving size, and label values before saving.
- BMR, TDEE, and workout energy expenditure are estimates, not measurements.
- Browser-based route tracking depends on device permission, GPS availability, and the page remaining active.
- The personal calorie model should only be used after sufficient real, representative user data is available; it must not be presented as accurate when training data is inadequate.
- Do not use this application for diagnosis, treatment, or emergency decisions.

## Roadmap

1. Harden authentication and session handling; add account-level security tests.
2. Add explicit database migrations and production backup/restore procedures.
3. Improve nutrition matching with confidence, source, serving-unit, and provenance handling.
4. Expand integration tests for authorization, validation, and data isolation.
5. Add structured workout progression analytics and exportable user data.
6. Add observability, rate limiting, and deployment health checks.
7. Improve accessibility, responsive UI quality, and end-to-end browser testing.

## Repository structure

```text
backend/
  app/          FastAPI routes, models, schemas, calculations, services
  tests/        Unit and service tests
frontend/       Static browser application
.github/
  workflows/    Continuous integration
Dockerfile      Container build
```

## Resume description

**MacroFit — Full-Stack Nutrition & Training Tracker**  
Built a deployed full-stack wellness tracking application using FastAPI, SQLAlchemy, and vanilla JavaScript. Implemented Google OAuth authentication, validated REST APIs, nutrition and workout logging, macro aggregation, MET-based activity estimates, Open Food Facts lookup, and persistent user-scoped history. Added automated backend tests and GitHub Actions CI.

Only list features you have personally tested and can confidently explain in an interview.
