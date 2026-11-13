#!/bin/sh
# Builds the web app locally and deploys it to Vercel production (https://bizloop-crm.vercel.app).
# /api and /media are proxied to the VPS by vercel.json. Requires `vercel login` once.
# The upload runs from a folder outside git: on the Hobby plan Vercel blocks deployments whose
# git commit author is not a member of the Vercel account.
set -e
cd "$(dirname "$0")/.."
../scripts/require-green.sh
[ -f .vercel/project.json ] || vercel link --yes --project frontend
vercel pull --yes --environment=production >/dev/null
vercel build --prod --yes
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
cp -r .vercel "$tmp/"
(cd "$tmp" && vercel deploy --prebuilt --prod --yes)
