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
  hash, so a database leak gives no one access.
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

PasteRoom runs on **one Linux server with Docker Compose**. Everything is in
[`deploy/`](deploy/):

```
Internet ──► Caddy :443 (automatic HTTPS) ─┬─ /api/*, /health, /ready ──► api (FastAPI, 2 workers)
                                          └─ everything else ─────────► web (Next.js)
             api ──► postgres (rooms, items, members) · redis (rate limits, live events)
             api ──► uploads volume (file bytes)
```

Only Caddy is reachable from outside. The site and the API share one domain, so
there is no CORS and the browser makes no extra preflight requests.

### First deploy

1. **A server:** Ubuntu 24.04 (or similar) with 2 GB RAM and 40 GB disk is
   plenty to start. Open only ports 22, 80 and 443 (e.g. `ufw allow OpenSSH`,
   `ufw allow 80`, `ufw allow 443`, `ufw enable`).
2. **DNS:** point an `A` record (and `AAAA` for IPv6) for your domain, and for
   `www.`, at the server. Caddy needs this to get the certificate.
3. **Docker:** install Docker Engine with the Compose plugin
   (`curl -fsSL https://get.docker.com | sh`).
4. **The code and settings:**

   ```bash
   git clone <this repository> /opt/pasteroom && cd /opt/pasteroom
   cp deploy/.env.example deploy/.env
   nano deploy/.env     # domain, two passwords (openssl rand -hex 32), contact email
   ```

5. **Start it:**

   ```bash
   docker compose -f deploy/compose.yaml --env-file deploy/.env up -d --build
   ```

   Compose starts Postgres and Redis, runs the migrations once (`migrate`), then
   the API, the web app and Caddy. Caddy gets the HTTPS certificate on the first
   request. Check with:

   ```bash
   docker compose -f deploy/compose.yaml --env-file deploy/.env ps
   curl https://pasteroom.app/ready
   ```

### Updating

```bash
cd /opt/pasteroom && git pull
docker compose -f deploy/compose.yaml --env-file deploy/.env up -d --build
```

Migrations run automatically before the new API starts; if one fails, the old
version keeps running. On restart, uvicorn gives open requests and live streams
30 s to finish; browsers reconnect by themselves.

`CONTACT_EMAIL` and the domain are baked into the web app at build time, so
change them in `deploy/.env` and run the same command to rebuild.

### Settings

`deploy/.env` holds everything that differs per server:

| Variable | Example |
|---|---|
| `SITE_ADDRESS` | `pasteroom.app` (the domain Caddy serves) |
| `SITE_URL` | `https://pasteroom.app` |
| `POSTGRES_PASSWORD`, `REDIS_PASSWORD` | `openssl rand -hex 32` each |
| `CONTACT_EMAIL` | shown on the Privacy and Terms pages |
| `API_WORKERS` | `2` (API processes; raise with CPU cores) |

The API's other settings (quotas, rate limits, timeouts) have production
defaults; see `backend/.env.example`. The API **refuses to start** in production
if `DEBUG=true`, if rate limiting is off, or if `REDIS_URL` is missing. There is
no signing key to manage: room keys are random and checked against their hashes.

### What runs where

- **Caddy** terminates HTTPS (Let's Encrypt, renewed automatically), adds HSTS,
  compresses pages, caps request bodies (105 MB for the API, 1 MB elsewhere), and
  passes live-update streams through without buffering. It keeps no access log.
- **api**: uvicorn with `API_WORKERS` processes, non-root, behind Caddy only, so
  it trusts Caddy's `X-Forwarded-For` and rate limits see real visitor IPs.
- **migrate**: runs `alembic upgrade head` and exits; the API waits for it.
- **postgres**: data in the `postgres` volume. **redis**: password-protected, in
  memory only, nothing saved to disk (nothing in it needs to survive).
- **Logs**: every container's log is rotated at 10 MB, 5 files.

Redis keeps rate-limit counters (shared by all API processes) and carries live
updates between them. If it goes down, rate limits fall back to each process's
own counts, live streams close until it's back (browsers fall back to plain
requests), and `/ready` returns 503.

The API can run as several processes on this one server. Several *servers*
would also need shared file storage, since uploads are on this server's disk
(swap `LocalStorage` for an S3-compatible store).

### Operating it

- **Health checks:** `GET /health` (process is up), `GET /ready` (database,
  storage and live updates work; 503 otherwise) and `GET /health/cleanup`. Point
  an uptime monitor at `/ready` and `/health/cleanup`.
- **Cleanup** runs inside the API every 60 s: expired rows go in batches of 500,
  each its own short transaction with a 15 s statement timeout, and a run stops
  after 20 s (a backlog continues 5 s later), so it never slows requests down.
  Orphaned files are swept every 30 min. Advisory locks keep it to one process
  at a time. A failing run is retried next round; after 3 failures in a row it
  logs an error, and `GET /health/cleanup` returns 503 (it also does if no run has
  succeeded for 10 minutes). `/ready` reports the cleanup state but stays 200, so
  a cleanup problem never takes a working server out of rotation.
- **Logs:** `docker compose -f deploy/compose.yaml --env-file deploy/.env logs -f api`.
  Every response has an `X-Request-ID`; unexpected errors are logged with it, and
  users see it as "Ref: …" in the error message, so a reported problem can be
  found in the logs.
- **Backups:** nothing needs backing up. Every room deletes itself within 24
  hours, and the Privacy Policy promises there are no backups of room contents.
- **Disk:** uploads stop (with a clear message) before the disk fills, and
  cleanup also removes upload folders left behind by crashes.

### Trying the production setup locally

With Docker running, use another env file with `SITE_ADDRESS=localhost`,
`SITE_URL=https://localhost:8443`, `HTTP_PORT=8080` and `HTTPS_PORT=8443`, then
open <https://localhost:8443> (Caddy uses a local, self-signed certificate).

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

PasteRoom is licensed under the [Apache License 2.0](LICENSE). You may use,
change and share the code, including commercially, as long as you keep the
license and the [NOTICE](NOTICE) file, which credits PasteRoom, with any copy
or work based on it. The PasteRoom name and logo are not covered by the license.
