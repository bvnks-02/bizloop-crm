#!/bin/sh
# One-shot setup for a fresh Ubuntu/Debian VPS. Run as root from backend/:
#   ./scripts/setup-vps.sh                 install essentials only (Docker, compose, git, curl, rsync…)
#   ./scripts/setup-vps.sh --deploy ADDR   also download voice models, create .env and start the CRM
# ADDR is a domain (HTTPS via Caddy, voice works) or a server IP (plain HTTP, no voice recording).
# Safe to run again. It does not touch the firewall or SSH settings.
set -eu
cd "$(dirname "$0")/.."
[ "$(id -u)" = 0 ] || { echo "Run as root (sudo $0 $*)."; exit 1; }

say() { printf '\n==> %s\n' "$1"; }
export DEBIAN_FRONTEND=noninteractive

say "Base packages"
apt-get update -q
apt-get install -y -q ca-certificates curl gnupg git rsync htop unattended-upgrades

say "Docker Engine + Compose (official repository)"
if ! docker compose version >/dev/null 2>&1; then
  . /etc/os-release
  install -m 0755 -d /etc/apt/keyrings
  curl -fsSL "https://download.docker.com/linux/$ID/gpg" -o /etc/apt/keyrings/docker.asc
  chmod a+r /etc/apt/keyrings/docker.asc
  echo "deb [arch=$(dpkg --print-architecture) signed-by=/etc/apt/keyrings/docker.asc] https://download.docker.com/linux/$ID ${VERSION_CODENAME} stable" \
    > /etc/apt/sources.list.d/docker.list
  apt-get update -q
  apt-get install -y -q docker-ce docker-ce-cli containerd.io docker-buildx-plugin docker-compose-plugin
fi
systemctl enable --now docker
# Keep container logs from filling the disk.
if [ ! -f /etc/docker/daemon.json ]; then
  printf '{\n  "log-driver": "json-file",\n  "log-opts": { "max-size": "20m", "max-file": "5" }\n}\n' > /etc/docker/daemon.json
  systemctl restart docker
fi
docker --version; docker compose version

say "Automatic security updates"
dpkg-reconfigure -f noninteractive unattended-upgrades >/dev/null 2>&1 || true

# Swap helps the image builds on small servers (skipped when 8 GB+ RAM or swap already exists).
mem_kb=$(awk '/MemTotal/{print $2}' /proc/meminfo)
if [ "$mem_kb" -lt 8000000 ] && ! swapon --show | grep -q .; then
  say "Adding 2 GB swap"
  fallocate -l 2G /swapfile && chmod 600 /swapfile && mkswap /swapfile && swapon /swapfile
  grep -q '^/swapfile' /etc/fstab || echo '/swapfile none swap sw 0 0' >> /etc/fstab
fi

[ "${1:-}" = "--deploy" ] || { say "Essentials installed. Deploy with: $0 --deploy <domain-or-ip>"; exit 0; }
ADDRESS=${2:?Usage: $0 --deploy <domain-or-ip>}

say "Voice models"
./scripts/download-voice-models.sh

say "Configuration (.env)"
if [ ! -f .env ]; then
  CEO_USERNAME=${CEO_USERNAME:-ceo}
  CEO_PASSWORD=${CEO_PASSWORD:-$(head -c 48 /dev/urandom | base64 | tr -dc 'A-Za-z0-9' | head -c 20)}
  ADDRESS=$ADDRESS CEO_USERNAME=$CEO_USERNAME CEO_PASSWORD=$CEO_PASSWORD \
    TELEGRAM_BOT_TOKEN=${TELEGRAM_BOT_TOKEN:-} TELEGRAM_BOT_USERNAME=${TELEGRAM_BOT_USERNAME:-} \
    ./scripts/init-env.sh </dev/null
  umask 077
  printf 'Bizloop CRM first login\nURL: %s\nUsername: %s\nPassword: %s\n' \
    "$(grep '^APP_PUBLIC_URL=' .env | cut -d= -f2-)" "$CEO_USERNAME" "$CEO_PASSWORD" > /root/bizloop-credentials.txt
  echo "First CEO login saved to /root/bizloop-credentials.txt (root only)."
else
  echo ".env already exists, keeping it."
fi

say "Build and start"
PROFILES="--profile voice"
[ -n "$(grep '^DOMAIN=' .env | cut -d= -f2-)" ] && PROFILES="--profile tls $PROFILES"
docker compose -f docker-compose.prod.yml $PROFILES build
docker compose -f docker-compose.prod.yml $PROFILES up -d

say "Waiting for the API"
port=$(grep '^HTTP_PORT=' .env | cut -d= -f2-)
i=0; until curl -fs "http://127.0.0.1:${port:-80}/api/health/" >/dev/null; do
  i=$((i+1)); [ $i -gt 60 ] && { echo "API did not become healthy; see: docker compose -f docker-compose.prod.yml logs api"; exit 1; }
  sleep 5
done
docker compose -f docker-compose.prod.yml $PROFILES ps

say "Nightly backup (02:30, scripts/backup.sh)"
mkdir -p backups
cat > /etc/cron.d/bizloop-backup <<CRON
SHELL=/bin/sh
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
30 2 * * * root cd $(pwd) && ./scripts/backup.sh >> backups/cron.log 2>&1
CRON
chmod 644 /etc/cron.d/bizloop-backup
grep -q '^BACKUP_REMOTE=.' .env || echo "WARNING: BACKUP_REMOTE is empty in .env; backups stay on this server only."
say "Done: $(grep '^APP_PUBLIC_URL=' .env | cut -d= -f2-)"
