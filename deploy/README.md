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

| Variable                              | Example                                   |
| ------------------------------------- | ----------------------------------------- |
| `SITE_ADDRESS`                        | `pasteroom.app` (the domain Caddy serves) |
| `SITE_URL`                            | `https://pasteroom.app`                   |
| `POSTGRES_PASSWORD`, `REDIS_PASSWORD` | `openssl rand -hex 32` each               |
| `CONTACT_EMAIL`                       | shown on the Privacy and Terms pages      |
| `API_WORKERS`                         | `2` (API processes; raise with CPU cores) |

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

The API can run as several processes on this one server. Several _servers_
would also need shared file storage, since uploads are on this server's disk
(swap `LocalStorage` for an S3-compatible store).

### Operating it

- **Health checks:** `GET /health` (process is up), `GET /ready` (database,
  storage and live updates work; 503 otherwise) and `GET /health/cleanup`. Point
  an uptime monitor at `/ready` and `/health/cleanup`. They're public, and
  share a limit of 20 requests a minute per IP (`429` beyond that), so check
  every minute or so. Docker's own health check isn't counted.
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
