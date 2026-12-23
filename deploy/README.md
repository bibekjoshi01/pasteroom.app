## Deploying

PasteRoom runs on **one Linux server**: the app in **Docker Compose**, behind
**nginx** on the server itself. Everything is in [`deploy/`](./):

```
Visitor ──► (Cloudflare) ──► nginx :443 (HTTPS) ─┬─ /api/*, /health, /ready ──► api  127.0.0.1:8000 (FastAPI)
                                                 └─ everything else ─────────► web  127.0.0.1:3000 (Next.js)
             api ──► postgres (rooms, items, members) · redis (rate limits, live events)
             api ──► uploads volume (file bytes)
```

Only nginx is reachable from outside: the containers listen on `127.0.0.1`.
The site and the API share one domain, so there is no CORS and the browser makes
no extra preflight requests. nginx can keep serving other sites on the same
server; PasteRoom is one more `server` block.

### First deploy

1. **A server:** Ubuntu 24.04 (or similar) with 2 GB RAM and 40 GB disk is
   plenty to start. Open only ports 22, 80 and 443 (e.g. `ufw allow OpenSSH`,
   `ufw allow 80`, `ufw allow 443`, `ufw enable`).
2. **DNS:** point an `A` record (and `AAAA` for IPv6) for the domain at the
   server.
3. **Docker and nginx:** Docker Engine with the Compose plugin
   (`curl -fsSL https://get.docker.com | sh`), and `sudo apt install nginx`.
4. **The code and settings:**

   ```bash
   git clone <this repository> /opt/pasteroom && cd /opt/pasteroom
   cp deploy/.env.example deploy/.env
   nano deploy/.env     # site URL, two passwords (openssl rand -hex 32), contact email
   ```

5. **Start the app:**

   ```bash
   docker compose -f deploy/compose.yaml --env-file deploy/.env up -d --build
   curl http://127.0.0.1:8000/health     # {"status":"ok",...}
   curl -sI http://127.0.0.1:3000 | head -1
   ```

   Compose starts Postgres and Redis, runs the migrations once (`migrate`), then
   the API and the web app.

6. **Certificate** (before the nginx config, which refuses to load without it).
   certbot answers Let's Encrypt's check through the running nginx, without
   touching other sites:

   ```bash
   sudo apt install certbot python3-certbot-nginx
   sudo certbot certonly --nginx -d your.domain --deploy-hook "systemctl reload nginx"
   ```

   It renews the certificate by itself (a systemd timer) and reloads nginx each
   time. `sudo certbot renew --dry-run` checks that renewal works.

7. **Refuse unknown hostnames** (once per server, for all its sites). Without
   this, nginx answers any name pointed at the server, and the bare IP, with
   whichever site it loaded first. [`nginx/00-catch-all.conf`](nginx/00-catch-all.conf)
   becomes the default and refuses them. Only one config may say
   `default_server`, so check first and remove it anywhere else:

   ```bash
   grep -rn default_server /etc/nginx/sites-enabled/ /etc/nginx/conf.d/
   sudo rm /etc/nginx/sites-enabled/default      # Ubuntu's stock site, if enabled
   sudo cp deploy/nginx/00-catch-all.conf /etc/nginx/sites-available/
   sudo ln -s /etc/nginx/sites-available/00-catch-all.conf /etc/nginx/sites-enabled/
   ```

8. **Add the site to nginx** with [`nginx/pasteroom.conf`](nginx/pasteroom.conf)
   (set `server_name` and the domain in the two certificate paths first):

   ```bash
   sudo cp deploy/nginx/pasteroom.conf /etc/nginx/sites-available/pasteroom.conf
   sudo ln -s /etc/nginx/sites-available/pasteroom.conf /etc/nginx/sites-enabled/
   sudo nginx -t && sudo systemctl reload nginx
   ```

Then `curl https://your.domain/ready` should answer `"status":"ready"`.

### Updating

```bash
cd /opt/pasteroom && git pull
docker compose -f deploy/compose.yaml --env-file deploy/.env up -d --build
```

Migrations run automatically before the new API starts; if one fails, the old
version keeps running. On restart, uvicorn gives open requests and live streams
30 s to finish; browsers reconnect by themselves. If `deploy/nginx/pasteroom.conf`
changed, copy it again and reload nginx.

`CONTACT_EMAIL` and `SITE_URL` are baked into the web app at build time, so
change them in `deploy/.env` and run the same command to rebuild.

### Adding a domain

To serve PasteRoom on another domain too (e.g. `pasteroom.app` next to a
temporary subdomain): point its DNS at the server, add it to both `server_name`
lines in the nginx config, add it to the certificate
(`sudo certbot certonly --nginx -d old.domain -d new.domain --expand`), reload nginx, then
set `SITE_URL` to the main address in `deploy/.env` and rebuild. Nothing in
Docker changes.

### nginx's part

The nginx config sets `X-Forwarded-For` rather than appending to it, so a
visitor can't fake their address. It streams uploads and live updates through
without buffering, caps request bodies (105 MB for the API, 1 MB elsewhere),
adds HSTS, and keeps no access log.

Cloudflare: with DNS only, visitors reach nginx directly. If you turn
Cloudflare's proxy on later, the config already takes visitors' real IPs from
`CF-Connecting-IP` (trusted only from Cloudflare's addresses), so rate limits
keep working per visitor. Then set SSL/TLS to **Full (strict)**. Note that its
free plan refuses request bodies over 100 MB, so files right at our 100 MB
limit get Cloudflare's error page instead of ours.

### Settings

`deploy/.env` holds everything that differs per server:

| Variable                              | Example                                   |
| ------------------------------------- | ----------------------------------------- |
| `SITE_URL`                            | `https://pasteroom.app`                   |
| `POSTGRES_PASSWORD`, `REDIS_PASSWORD` | `openssl rand -hex 32` each               |
| `CONTACT_EMAIL`                       | shown on the Privacy and Terms pages      |
| `API_WORKERS`                         | `2` (API processes; raise with CPU cores) |

The API's other settings (quotas, rate limits, timeouts) have production
defaults; see `backend/.env.example`. The API **refuses to start** in production
if `DEBUG=true`, if rate limiting is off, or if `REDIS_URL` is missing. There is
no signing key to manage: room keys are random and checked against their hashes.

### What runs where

- **nginx** (on the server, not in Docker) does HTTPS and passes requests to
  web and api; see "nginx's part" above.
- **web**: the Next.js server, non-root, on `127.0.0.1:3000`. It compresses its
  own responses.
- **api**: uvicorn with `API_WORKERS` processes, non-root, on `127.0.0.1:8000`.
  Only nginx on the same machine can reach it, so it trusts nginx's
  `X-Forwarded-For` and rate limits see real visitor IPs.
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
