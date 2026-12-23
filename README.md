# LocalShare

A browser-based, cross-device clipboard. Open the site on several devices and
share text (and later files) in real time, without creating an account.

> **Status:** Stage 02, the database foundation. PostgreSQL, SQLAlchemy and
> Alembic are set up with a first `Workspace` model and REST endpoints. There is
> no application UI yet.

## Repository layout

```
localshare/
├── frontend/   Next.js + TypeScript + Tailwind CSS   (http://localhost:3000)
└── backend/    Python + FastAPI                      (http://localhost:8000)
```

The two services are independent. Each has its own dependencies, config and
`.gitignore`, and they communicate only over HTTP (and later, WebSockets).

## Prerequisites

| Tool    | Version |
|---------|---------|
| Node.js | 20.9+ (developed on 24) |
| npm     | 10+     |
| Python  | 3.12+ (developed on 3.13) |
| PostgreSQL | 14+ (developed on 16) |

## Database setup (once)

Create a role and two databases (development and test). Using `psql`:

```bash
psql -d postgres <<'SQL'
CREATE ROLE localshare LOGIN PASSWORD 'localshare';
CREATE DATABASE localshare OWNER localshare;
CREATE DATABASE localshare_test OWNER localshare;
SQL
```

The password above is for local development only. Use a strong secret anywhere else.

## Backend

```bash
cd backend

# 1. Create and activate a virtual environment
python3 -m venv .venv
source .venv/bin/activate          # Windows: .venv\Scripts\activate

# 2. Install dependencies (runtime + test tooling)
pip install -r requirements-dev.txt

# 3. Optional: create a local config (defaults match the database setup above)
cp .env.example .env

# 4. Create the database tables
alembic upgrade head

# 5. Run the dev server with auto-reload
uvicorn app.main:app --reload --port 8000
```

Check it:

```bash
curl http://localhost:8000/health        # process is up
curl http://localhost:8000/ready         # database is reachable
curl -X POST http://localhost:8000/api/v1/workspaces        # create a workspace
curl http://localhost:8000/api/v1/workspaces/<code>         # fetch it
```

### Migrations

After changing a model in `app/models/`:

```bash
alembic revision --autogenerate -m "describe the change"   # review the generated file!
alembic upgrade head                                       # apply it
alembic downgrade -1                                       # undo the last one
```

The interactive API docs are at http://localhost:8000/docs.

Run the tests with `pytest`, from `backend/` with the virtual environment active.
They use the `localshare_test` database and empty it between tests. Override its
location with `TEST_DATABASE_URL`.

## Frontend

```bash
cd frontend

# 1. Install dependencies
npm install

# 2. Optional: create a local config
cp .env.example .env.local

# 3. Run the dev server
npm run dev
```

Open http://localhost:3000.

Other scripts: `npm run build` (production build), `npm start` (serve the
build), `npm run lint`.

## Configuration

| File                    | Purpose |
|-------------------------|---------|
| `backend/.env.example`  | App name/version, environment, debug flag, allowed CORS origins, `DATABASE_URL` |
| `frontend/.env.example` | `NEXT_PUBLIC_API_BASE_URL`, the backend URL the browser will call |

Copy each example to `.env` (backend) or `.env.local` (frontend). Real env
files are git-ignored. Only the examples are committed.
