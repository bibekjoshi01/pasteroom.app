# PasteRoom

Share text, code and files between devices in seconds, with no accounts.
Create a room, share its short code (or link), and everything dropped in
appears on every device in that room. Rooms and everything in them delete
themselves after 5 minutes to 24 hours.

<img width="1092" height="770" alt="Screenshot 2026-12-23 at 22 49 23" src="https://github.com/user-attachments/assets/c7db80e3-b746-4f1d-aa94-f82b658355af" />


## Features

- **Rooms** with a name, a short code (generated or chosen) and a lifetime of 5 min to 24 h
- **Public or password-protected** rooms (passwords are stored only as scrypt hashes)
- **Text and files** (up to 100 MB each), with copy, download and delete-for-everyone
- **Auto-delete**: expired rooms, items and files are removed by a background job
- **Abuse limits** on room creation, join attempts and uploads
- Light and dark themes, keyboard and screen-reader friendly, works on phones

## Architecture

```
pasteroom/
├── frontend/
└── backend/
```

```
Browser ──HTTPS──► Next.js (static UI)
   │
   └──────HTTPS──► FastAPI ──► PostgreSQL
                      ├──────► disk: STORAGE_DIR
                      └──────► Redis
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

## Local development

### With Docker (one command)

```bash
docker compose up --build
```

Open http://localhost:3000 (the API is on http://localhost:8000). This starts
PostgreSQL, the API (it runs the migrations first) and the web app, from
[`compose.yml`](compose.yml). Your code is mounted in, so edits reload at once.

- Ports taken? `WEB_PORT=3001 API_PORT=8001 docker compose up`
- Changed `package-lock.json` or `requirements.txt`? `docker compose up --build --renew-anon-volumes`
- A new page doesn't show up? `docker compose restart web`
- Empty database: `docker compose down -v`
- Database from your machine: `psql postgresql://pasteroom:pasteroom@localhost:5433/pasteroom`

It's for development only: fixed passwords, and no Redis (live updates and
rate limits run in memory). Production is in [`deploy/`](deploy/README.md).

### Without Docker

Prerequisites: Node.js 20.9+, Python 3.12+, PostgreSQL 14+.

#### 1. Database (once)

```bash
psql -d postgres <<'SQL'
CREATE ROLE localshare LOGIN PASSWORD 'localshare';
CREATE DATABASE localshare OWNER localshare;
CREATE DATABASE localshare_test OWNER localshare;
SQL
```

#### 2. Backend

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

#### 3. Frontend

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

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

This project is source available: the code is public so that you can learn from
it, contribute, and check how it handles your data. You may use it for learning
and personal use. Selling it, or any
commercial use, needs written permission from the owner. See [LICENSE](LICENSE).

Earlier versions were released under the Apache License 2.0. See [NOTICE](NOTICE).
