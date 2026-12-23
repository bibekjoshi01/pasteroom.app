#!/usr/bin/env bash
# Sets up PasteRoom's nginx site from deploy/.env, so no domain is written in
# any file: fills in pasteroom.conf.template (domain from SITE_URL, extra names
# from SITE_ALIASES), gets or extends the certificate, installs the site and
# reloads nginx. Safe to run again, e.g. after changing the domain.
#
#   deploy/nginx/install.sh          # set up (uses sudo)
#   deploy/nginx/install.sh --print  # only print the config, change nothing
#
# ENV_FILE=path overrides deploy/.env.

set -euo pipefail

here="$(cd "$(dirname "$0")" && pwd)"
env_file="${ENV_FILE:-$here/../.env}"
template="$here/pasteroom.conf.template"

fail() { echo "install.sh: $*" >&2; exit 1; }

[ -f "$env_file" ] || fail "no $env_file (copy deploy/.env.example to deploy/.env and fill it in)"

# One setting from the env file: the last line for it, without surrounding
# quotes. The file is read, never sourced, so nothing in it runs as code.
setting() { sed -n "s/^$1=//p" "$env_file" | tail -n 1 | sed -e "s/^[\"']//" -e "s/[\"']\$//"; }

site_url="$(setting SITE_URL)"
domain="${site_url#https://}"
domain="${domain#http://}"
domain="${domain%%/*}"
aliases="$(setting SITE_ALIASES | tr ',' ' ' | xargs)"
web_port="$(setting WEB_PORT)"; web_port="${web_port:-3000}"
api_port="$(setting API_PORT)"; api_port="${api_port:-8000}"

[ -n "$domain" ] || fail "SITE_URL is missing from $env_file"
for name in $domain $aliases; do
    [[ "$name" =~ ^[a-z0-9]([a-z0-9.-]*[a-z0-9])?$ ]] || fail "not a domain name: '$name' (see SITE_URL and SITE_ALIASES)"
done
for port in "$web_port" "$api_port"; do
    [[ "$port" =~ ^[0-9]+$ ]] || fail "not a port: '$port' (see WEB_PORT and API_PORT)"
done
server_names="$domain${aliases:+ $aliases}"

render() {
    sed -e "s/__SERVER_NAMES__/$server_names/g" \
        -e "s/__DOMAIN__/$domain/g" \
        -e "s/__WEB_PORT__/$web_port/g" \
        -e "s/__API_PORT__/$api_port/g" \
        "$template"
}

if [ "${1:-}" = "--print" ]; then
    render
    exit 0
fi

command -v nginx >/dev/null || fail "nginx isn't installed (sudo apt install -y nginx)"
command -v certbot >/dev/null || fail "certbot isn't installed (sudo apt install -y certbot python3-certbot-nginx)"

# Debian/Ubuntu keep sites in sites-available + sites-enabled; others use conf.d.
if [ -d /etc/nginx/sites-enabled ]; then
    target=/etc/nginx/sites-available/pasteroom.conf
    link=/etc/nginx/sites-enabled/pasteroom.conf
else
    target=/etc/nginx/conf.d/pasteroom.conf
    link=""
fi

echo "==> Certificate for: $server_names"
cert_args=()
for name in $server_names; do cert_args+=(-d "$name"); done
# Gets one on the first run, extends it when SITE_ALIASES gains a name, and
# otherwise keeps the current one. certbot renews it by itself afterwards.
sudo certbot certonly --nginx --cert-name "$domain" "${cert_args[@]}" \
    --expand --keep-until-expiring --deploy-hook "systemctl reload nginx"

echo "==> Installing $target"
backup=""
if sudo test -f "$target"; then
    backup="$(mktemp)"
    sudo cp "$target" "$backup"
fi
rendered="$(mktemp)"
render > "$rendered"
sudo install -m 644 "$rendered" "$target"
rm -f "$rendered"
[ -z "$link" ] || sudo ln -sf "$target" "$link"

echo "==> Checking nginx's configuration"
if ! sudo nginx -t; then
    # Put back what was there, so nginx's other sites never run on a broken config.
    if [ -n "$backup" ]; then
        sudo install -m 644 "$backup" "$target"
    else
        sudo rm -f "$target" ${link:+"$link"}
    fi
    fail "nginx -t failed (see above); the previous configuration is back and nothing was reloaded"
fi
[ -z "$backup" ] || rm -f "$backup"

sudo systemctl reload nginx
echo "==> Done: https://$domain"
