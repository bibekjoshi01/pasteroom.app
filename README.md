# LocalShare

Share text, code and files between devices in seconds, with no accounts.
Create a room, share its short code (or link), and everything dropped in
appears on every device in that room. Rooms and everything in them delete
themselves after 5 minutes to 24 hours.

## Features

- **Rooms** with a name, a short code (generated or chosen) and a lifetime of 5 min to 24 h
- **Public or password-protected** rooms (passwords are stored only as scrypt hashes)
- **Text and files** (up to 100 MB each), with copy, download and delete-for-everyone
- **Auto-delete**: expired rooms, items and files are removed by a background job
- **Abuse limits** on room creation, join attempts and uploads
- Light and dark themes, keyboard and screen-reader friendly, works on phones

## Architecture

```
localshare/
├── frontend/   Next.js + TypeScript + Tailwind CSS   (browser UI)
└── backend/    Python + FastAPI + PostgreSQL         (REST API, file storage)
```

```
Browser ──HTTPS──► Next.js (static UI)
   │
   └──────HTTPS──► FastAPI ──► PostgreSQL (rooms, item metadata)
                      └──────► disk: STORAGE_DIR (file contents)
```

- Joining a room returns a signed **access token**; every room request sends it
  as `Authorization: Bearer <token>`. No cookies, no server-side sessions.
- Devices stay in sync by fetching the room's items every 3 seconds while the
  tab is visible. (Planned: WebSocket push.)

### API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/v1/rooms` | Create a room → room + token |
| `GET` | `/api/v1/rooms/{code}` | Public details (name, is it protected?) |
| `POST` | `/api/v1/rooms/{code}/join` | Password (if any) → token |
| `GET` | `/api/v1/rooms/{code}/items` | List items, newest first 🔒 |
| `POST` | `/api/v1/rooms/{code}/items/text` | Share text 🔒 |
| `POST` | `/api/v1/rooms/{code}/items/file` | Upload a file (multipart) 🔒 |
| `GET` | `/api/v1/rooms/{code}/items/{id}/file` | Download a file 🔒 |
| `DELETE` | `/api/v1/rooms/{code}/items/{id}` | Delete for everyone 🔒 |
| `GET` | `/health`, `/ready` | Liveness / readiness (database) checks |

🔒 needs the room token. In development the interactive docs are at
http://localhost:8000/docs.

## Local development

Prerequisites: Node.js 20.9+, Python 3.12+, PostgreSQL 14+.

### 1. Database (once)

```bash
psql -d postgres <<'SQL'
CREATE ROLE localshare LOGIN PASSWORD 'localshare';
CREATE DATABASE localshare OWNER localshare;
CREATE DATABASE localshare_test OWNER localshare;
SQL
```

### 2. Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate            # Windows: .venv\Scripts\activate
pip install -r requirements-dev.txt
cp .env.example .env                 # optional; defaults work locally
alembic upgrade head                 # create/upgrade tables
uvicorn app.main:app --reload --port 8000
```

Tests (use the `localshare_test` database): `pytest`

### 3. Frontend

```bash
cd frontend
npm install
cp .env.example .env.local           # optional; defaults to http://localhost:8000
npm run dev                          # http://localhost:3000
```

Checks: `npm run lint`, `npx tsc --noEmit`, `npm run build`.

### Migrations

After changing a model in `backend/app/models/`:

```bash
alembic revision --autogenerate -m "describe the change"   # then review the file
alembic upgrade head
```

## Deploying

You need: a server (or two) that can run Python and Node.js, a PostgreSQL
database, a domain, and **HTTPS** (browsers only allow clipboard access on
secure pages).

### Backend

Set these environment variables (see `backend/.env.example` for all of them):

| Variable | Example |
|---|---|
| `ENVIRONMENT` | `production` |
| `DATABASE_URL` | `postgresql+asyncpg://user:pass@db-host:5432/localshare` |
| `SECRET_KEY` | output of `python -c 'import secrets; print(secrets.token_urlsafe(48))'` |
| `CORS_ORIGINS` | `https://localshare.example.com` |
| `STORAGE_DIR` | `/var/lib/localshare/uploads` (persistent disk) |

The app refuses to start outside development without a strong `SECRET_KEY`.

```bash
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips=127.0.0.1
```

Run it under a process manager (systemd, supervisord) so it restarts on failure.
Use **one** process for now: rate-limit counters live in memory, and uploads
are stored on this server's disk.

### Frontend

The API address is baked in at build time:

```bash
NEXT_PUBLIC_API_BASE_URL=https://api.localshare.example.com npm run build
npm start                             # serves on port 3000
```

### Reverse proxy (Nginx example)

```nginx
server {
    server_name api.localshare.example.com;
    client_max_body_size 105m;          # must exceed MAX_UPLOAD_BYTES
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
server {
    server_name localshare.example.com;
    location / { proxy_pass http://127.0.0.1:3000; }
}
```

Add HTTPS with Let's Encrypt (`certbot --nginx`).

## Known limitations

- Sync is polling (≈3 s delay). WebSockets are planned.
- Single backend process: in-memory rate limits and local-disk file storage.
  Scaling out needs Redis for limits and object storage (S3/R2) for files.
- Anyone with a public room's code can join it, so use a password for anything sensitive.
