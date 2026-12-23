# PasteRoom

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
   └──────HTTPS──► FastAPI ──► PostgreSQL (rooms, members, item metadata)
                      ├──────► disk: STORAGE_DIR (file contents)
                      └──────► Redis (production: rate limits, live-update fan-out)
```

- Creating or joining a room adds a **member** (a row in `room_members`) and returns
  a random **access token**; every room request sends it as
  `Authorization: Bearer <token>`. The database stores only the token's SHA-256
  hash, so neither a database leak nor a leaked `SECRET_KEY` gives anyone access.
- Each member has an id and knows whether it created the room. Items record their
  author's member id, so anyone can delete their own items and the room's creator
  can delete any; the server enforces this (403 otherwise).
- The browser remembers its token per room until the room expires, so closing the
  tab keeps your identity. **Leave Room** revokes the token on the server; joining
  again gives a new member.
- Devices stay in sync over **one live stream per open room** (Server-Sent Events,
  `GET /rooms/{code}/events`). It starts with a snapshot of the room, then pushes
  each new or deleted item as it happens, typically within ~50 ms. Sharing and
  deleting are ordinary POST/DELETE requests.
- Changes are announced right after their transaction commits (never for a
  rollback). In production the announcement goes through **Redis pub/sub**, so
  every API process on every server hears it and forwards it to the browsers
  connected to it. In development it's delivered in-process, no Redis needed.
  Open streams hold no database connection.
- Clients reconnect on their own (backoff 1–15 s), and every reconnect starts with
  a fresh snapshot, so nothing is missed. A stream that goes quiet for 35 s (the
  server pings every 15 s) counts as dead. If streams keep failing, the client
  also refreshes with plain requests while retrying.

### API

| Method | Path | Purpose |
|---|---|---|
| `POST` | `/api/v1/rooms` | Create a room → room + token |
| `GET` | `/api/v1/rooms/{code}` | Public details (name, is it protected?) |
| `POST` | `/api/v1/rooms/{code}/join` | Password (if any) → token |
| `POST` | `/api/v1/rooms/{code}/leave` | Revoke your token 🔒 |
| `GET` | `/api/v1/rooms/{code}/events` | Live updates (Server-Sent Events): `snapshot`, `item.created`, `item.deleted`, `member.revoked`, `room.gone` 🔒 |
| `GET` | `/api/v1/rooms/{code}/items` | List items, newest first 🔒 |
| `POST` | `/api/v1/rooms/{code}/items/text` | Share text 🔒 |
| `POST` | `/api/v1/rooms/{code}/items/file` | Upload a file (multipart) 🔒 |
| `GET` | `/api/v1/rooms/{code}/items/{id}/file` | Download a file 🔒 |
| `DELETE` | `/api/v1/rooms/{code}/items/{id}` | Delete for everyone: own items, or any for the room's creator 🔒 |
| `GET` | `/health`, `/ready` | Liveness / readiness (database) checks |
| `GET` | `/health/cleanup` | Cleanup job status; 503 when it keeps failing |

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
| `DATABASE_URL` | `postgresql+asyncpg://user:pass@db-host:5432/pasteroom` |
| `SECRET_KEY` | output of `python -c 'import secrets; print(secrets.token_urlsafe(48))'` |
| `REDIS_URL` | `redis://:password@redis-host:6379/0` (use `rediss://` for TLS) |
| `CORS_ORIGINS` | `https://pasteroom.app` |
| `STORAGE_DIR` | `/var/lib/pasteroom/uploads` (persistent disk) |

Quotas (`MAX_ROOM_ITEMS`, `MAX_ROOM_BYTES`, `MIN_FREE_DISK_BYTES`), pool sizes and
timeouts have sensible defaults; see `.env.example`.

The app **refuses to start** outside development if `SECRET_KEY` is weak, if
`DEBUG=true`, or if rate limiting is switched off. It also checks at startup that
`STORAGE_DIR` is writable.

```bash
pip install -r requirements.txt
alembic upgrade head          # run on every deploy, before starting the new version
uvicorn app.main:app --host 127.0.0.1 --port 8000 \
  --proxy-headers --forwarded-allow-ips=127.0.0.1 \
  --timeout-graceful-shutdown 30 --no-server-header
```

`--proxy-headers` matters: rate limits are per client IP, and without it every
request appears to come from Nginx.

Live updates are long-lived responses. In Nginx, don't buffer them and let them
stay open longer than the 15-second keep-alive pings:

```nginx
location /api/ {
    proxy_pass http://127.0.0.1:8000;
    proxy_http_version 1.1;
    proxy_set_header Connection "";
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_buffering off;          # the API also sends X-Accel-Buffering: no
    proxy_read_timeout 1h;
    client_max_body_size 101m;
}
```

Each stream ends after 15 minutes and the client reconnects at once, so
connections spread out across servers after scaling or a deploy. On shutdown,
uvicorn waits up to `--timeout-graceful-shutdown` for open requests (streams
included) and then closes them; browsers reconnect to the new process.
`/ready` returns 503 if the realtime listener isn't connected.

**Redis is required outside development** (`REDIS_URL`; the app refuses to start
without it). It holds the rate-limit counters, shared by every process and kept
across restarts, and carries live updates between processes. Everything in it
is short-lived: rooms and items live in Postgres. If Redis goes down:

- rate limits fall back to each process's own counts (still on, just per
  process), and a warning is logged;
- live streams close and can't reopen until it's back; browsers keep their
  rooms up to date with plain requests meanwhile, then resync;
- `/ready` returns 503, so a load balancer can route around the instance.

Any Redis 6+ works (a small managed instance is plenty). Keys start with
`pasteroom:` and connections are named `pasteroom`, so a shared Redis stays tidy.

With Redis you can run **several processes** on one server, e.g. `--workers 4`.
Several *servers* also need shared file storage, since uploads are on this
server's disk (swap `LocalStorage` for an S3-compatible store). Cleanup is
already safe with several processes: a database lock lets only one run it at a time.

Run it under systemd so it starts on boot and restarts on failure:

```ini
# /etc/systemd/system/pasteroom-api.service
[Unit]
Description=PasteRoom API
After=network-online.target postgresql.service redis-server.service

[Service]
User=pasteroom
WorkingDirectory=/opt/pasteroom/backend
EnvironmentFile=/opt/pasteroom/backend/.env
ExecStart=/opt/pasteroom/backend/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips=127.0.0.1 --timeout-graceful-shutdown 30 --no-server-header
Restart=always
RestartSec=3
NoNewPrivileges=true
ProtectSystem=strict
ReadWritePaths=/var/lib/pasteroom/uploads

[Install]
WantedBy=multi-user.target
```

### Operating it

- **Health checks:** `GET /health` (process is up) and `GET /ready` (database
  answers and storage is writable; 503 otherwise). Point uptime monitoring at `/ready`.
- **Cleanup** runs inside the API every 60 s: expired rows go in batches of 500,
  each its own short transaction with a 15 s statement timeout, and a run stops
  after 20 s (a backlog continues 5 s later), so it never slows requests down.
  Orphaned files are swept every 30 min. Advisory locks keep it to one process
  at a time. A failing run is retried next round; after 3 failures in a row it
  logs an error, and `GET /health/cleanup` returns 503 (it also does if no run has
  succeeded for 10 minutes). Add that URL to your uptime monitor. `/ready` reports
  the cleanup state but stays 200, so a cleanup problem never takes a working
  server out of rotation.
- **Logs** go to stdout (`journalctl -u pasteroom-api`). Every response has an
  `X-Request-ID`; unexpected errors are logged with it, and users see it as
  "Ref: …" in the error message, so a reported problem can be found in the logs.
- **Backups:** nothing needs backing up. Every room deletes itself within 24 hours.
- **Disk:** uploads stop (with a clear message) before the disk fills, and
  cleanup also removes upload folders left behind by crashes.

### Frontend

The API address and the site's own address are baked in at build time (the
site address makes link previews in chats show the right image):

```bash
NEXT_PUBLIC_API_BASE_URL=https://api.pasteroom.app \
NEXT_PUBLIC_SITE_URL=https://pasteroom.app npm run build
npm start                             # serves on port 3000
```