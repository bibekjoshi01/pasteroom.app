# Deploying PasteRoom

PasteRoom runs on one Linux server: the app in **Docker Compose**, behind the
server's **nginx**, which can keep serving other sites next to it. The domain
lives in one place, `deploy/.env`; nothing else names it.

```
https://<SITE_URL> ──► nginx :443 ─┬─ /api/*, /health*, /ready ──► api  127.0.0.1:8000
                                   └─ everything else ───────────► web  127.0.0.1:3000
                       api ──► postgres · redis · uploads volume
```

Only nginx faces the internet: the containers listen on `127.0.0.1`.

| File                                                             | What it is                                                  |
| ---------------------------------------------------------------- | ----------------------------------------------------------- |
| [`.env.example`](.env.example)                                   | Settings, domain included: copy to `deploy/.env`            |
| [`compose.yaml`](compose.yaml)                                   | The app: web, api, migrate, postgres, redis                 |
| [`nginx/install.sh`](nginx/install.sh)                           | Sets up the nginx site and certificate from `deploy/.env`   |
| [`nginx/pasteroom.conf.template`](nginx/pasteroom.conf.template) | The nginx site, filled in by `install.sh`                   |
| [`nginx/00-catch-all.conf`](nginx/00-catch-all.conf)             | Refuses hostnames the server doesn't host (once per server) |

## First deploy

**You need:** a server with Docker (with Compose), nginx and certbot
(`sudo apt install -y nginx certbot python3-certbot-nginx`), ports 80 and 443
open, and a DNS `A` record for your domain, and each alias such as `www.`,
pointing at the server (in Cloudflare: "DNS only"). Run everything from the
project folder, e.g. `/var/www/projects/pasteroom.app`.

### 1. Code and settings

```bash
git clone https://github.com/bibekjoshi01/pasteroom.app.git /var/www/projects/pasteroom.app
cd /var/www/projects/pasteroom.app
cp deploy/.env.example deploy/.env
nano deploy/.env    # SITE_URL, SITE_ALIASES, two passwords (openssl rand -hex 32), contact email
```

### 2. Start the app

```bash
docker compose -f deploy/compose.yaml --env-file deploy/.env up -d --build --remove-orphans
curl http://127.0.0.1:8000/health        # {"status":"ok",...}
curl -sI http://127.0.0.1:3000 | head -1 # HTTP/1.1 200 OK
```

### 3. Refuse unknown hostnames (once per server)

Without this, nginx shows its first site for any name pointed at the server,
and for the bare IP. Only one config may be the `default_server`:

```bash
grep -rn default_server /etc/nginx/sites-enabled/ /etc/nginx/conf.d/
```

If that lists Ubuntu's stock site, disable it with
`sudo rm /etc/nginx/sites-enabled/default`. If it lists any other site, remove
the word `default_server` from that site's `listen` lines. Then:

```bash
sudo cp deploy/nginx/00-catch-all.conf /etc/nginx/sites-available/
sudo ln -sf /etc/nginx/sites-available/00-catch-all.conf /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

### 4. nginx site and certificate

```bash
deploy/nginx/install.sh
```

It reads `SITE_URL` and `SITE_ALIASES` from `deploy/.env`, gets the
certificate (certbot asks for an email the first time), installs the site and
reloads nginx. If `nginx -t` fails, it puts the previous configuration back
and reloads nothing, so other sites keep running. certbot renews the
certificate by itself (`sudo certbot renew --dry-run` tests that).
`deploy/nginx/install.sh --print` shows the config without changing anything.

### 5. Check

```bash
curl https://your.domain/ready              # "status":"ready"
curl -sI https://www.your.domain | head -3  # 301 to https://your.domain/ (if an alias)
```

Then point an uptime monitor at `/ready` and `/health/cleanup` on your domain.

## Updating

```bash
cd /var/www/projects/pasteroom.app && git pull
docker compose -f deploy/compose.yaml --env-file deploy/.env up -d --build --remove-orphans
deploy/nginx/install.sh   # only if the nginx template or the domain changed
```

Migrations run before the new API starts; if one fails, the old version keeps
running. Open requests and live streams get 30 s to finish; browsers reconnect
by themselves.

## Changing the domain

Point the new domain's DNS at the server, change `SITE_URL` (and
`SITE_ALIASES`) in `deploy/.env`, then rebuild and reinstall:

```bash
docker compose -f deploy/compose.yaml --env-file deploy/.env up -d --build
deploy/nginx/install.sh
```

The old domain stops being served. To keep it working as a redirect, add it to
`SITE_ALIASES` instead.

## Troubleshooting

| What you see                                      | Why, and the fix                                                                                                  |
| ------------------------------------------------- | ----------------------------------------------------------------------------------------------------------------- |
| Another site, or a certificate for another domain | nginx has no site for the name yet: steps 3 and 4                                                                 |
| `install.sh: not a domain name`                   | Check `SITE_URL` and `SITE_ALIASES` in `deploy/.env`                                                              |
| certbot fails                                     | DNS for every name must point at this server, and port 80 must be open                                            |
| `nginx -t` fails                                  | Nothing was reloaded and other sites keep running. "duplicate default server": step 3                             |
| `502 Bad Gateway`                                 | The containers aren't running: `docker compose -f deploy/compose.yaml --env-file deploy/.env ps` and `… logs api` |
| `/ready` answers 503                              | Its message says which part (database, storage, live updates); see `… logs api`                                   |

**Cloudflare proxy (orange cloud)**: everything above assumes "DNS only". With
the proxy on, every visitor appears to come from Cloudflare, so the rate limits
would lump them together. Add Cloudflare's addresses
(https://www.cloudflare.com/ips) as `set_real_ip_from …;` lines plus
`real_ip_header CF-Connecting-IP;` to the main `server` block of the template,
set SSL/TLS to "Full (strict)", and note that its free plan refuses uploads
over 100 MB.

## Settings

`deploy/.env` holds everything that differs per server:

| Variable                              | Example                                                         |
| ------------------------------------- | --------------------------------------------------------------- |
| `SITE_URL`                            | `https://pasteroom.app` (the domain nginx serves)               |
| `SITE_ALIASES`                        | `www.pasteroom.app` (redirect to it; comma-separated, or empty) |
| `POSTGRES_PASSWORD`, `REDIS_PASSWORD` | `openssl rand -hex 32` each                                     |
| `CONTACT_EMAIL`                       | shown on the Privacy and Terms pages                            |
| `API_WORKERS`                         | `2` (API processes; raise with CPU cores)                       |
| `WEB_PORT`, `API_PORT`                | `3000`, `8000` (on 127.0.0.1; change only if taken)             |

The API's other settings (quotas, rate limits, timeouts) have production
defaults; see `backend/.env.example`. The API **refuses to start** in production
if `DEBUG=true`, if rate limiting is off, or if `REDIS_URL` is missing. There is
no signing key to manage: room keys are random and checked against their hashes.

## What runs where

- **nginx** (on the server, not in Docker) does HTTPS, redirects `www.` and
  `http://`, caps request bodies (105 MB for the API, 1 MB elsewhere), streams
  uploads and live updates without buffering, adds HSTS and keeps no access log.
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

## Operating it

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
