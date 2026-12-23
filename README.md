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

- Creating or joining a room returns a signed **access token**; every room request
  sends it as `Authorization: Bearer <token>`. No cookies, no server-side sessions.
- The token also carries a random **member id** for that device and whether it
  created the room. Items record their author's member id, so anyone can delete
  their own items and the room's creator can delete any; the server enforces this
  (403 otherwise). Closing the tab forgets the identity: joining again gives a new one.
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
| `DELETE` | `/api/v1/rooms/{code}/items/{id}` | Delete for everyone: own items, or any for the room's creator 🔒 |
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

Use **one** process for now: rate-limit counters live in memory, and uploads
are stored on this server's disk. (Cleanup is already safe with several
processes: a database lock lets only one run it at a time.)

Run it under systemd so it starts on boot and restarts on failure:

```ini
# /etc/systemd/system/localshare-api.service
[Unit]
Description=LocalShare API
After=network-online.target postgresql.service

[Service]
User=localshare
WorkingDirectory=/opt/localshare/backend
EnvironmentFile=/opt/localshare/backend/.env
ExecStart=/opt/localshare/backend/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --proxy-headers --forwarded-allow-ips=127.0.0.1 --timeout-graceful-shutdown 30 --no-server-header
Restart=always
RestartSec=3
NoNewPrivileges=true
ProtectSystem=strict
ReadWritePaths=/var/lib/localshare/uploads

[Install]
WantedBy=multi-user.target
```

### Operating it

- **Health checks:** `GET /health` (process is up) and `GET /ready` (database
  answers and storage is writable; 503 otherwise). Point uptime monitoring at `/ready`.
- **Logs** go to stdout (`journalctl -u localshare-api`). Every response has an
  `X-Request-ID`; unexpected errors are logged with it, and users see it as
  "Ref: …" in the error message, so a reported problem can be found in the logs.
- **Backups:** nothing needs backing up. Every room deletes itself within 24 hours.
- **Disk:** uploads stop (with a clear message) before the disk fills, and
  cleanup also removes upload folders left behind by crashes.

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
    client_body_timeout 120s;           # slow phones on lab Wi-Fi
    location / {
        proxy_pass http://127.0.0.1:8000;
        proxy_read_timeout 120s;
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
- A device's identity (what it may delete) lasts while its browser tab is open.
- Files are stored as uploaded, unencrypted, and not virus-scanned; they're always
  downloaded as attachments, never opened in the browser on our domain.
