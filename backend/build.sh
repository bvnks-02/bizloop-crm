#!/bin/sh
# One-command production install. Requires Docker.
set -e
cd "$(dirname "$0")"
[ -f .env ] || { cp .env.example .env; echo "Created .env from .env.example — edit it, then run ./build.sh again."; exit 1; }
docker compose -f docker-compose.prod.yml up -d --build
echo "Bizloop CRM is starting. Check: docker compose -f docker-compose.prod.yml ps"
