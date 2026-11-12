#!/bin/sh
# Builds the web app locally and deploys it to Vercel production (https://bizloop-crm.vercel.app).
# /api and /media are proxied to the VPS by vercel.json. Requires `vercel login` once.
# The upload runs from a folder outside git: on the Hobby plan Vercel blocks deployments whose
# git commit author is not a member of the Vercel account.
# In CI, set VERCEL_TOKEN, VERCEL_ORG_ID and VERCEL_PROJECT_ID instead of logging in.
set -e
cd "$(dirname "$0")/.."
VC="vercel${VERCEL_TOKEN:+ --token $VERCEL_TOKEN}"
[ -f .vercel/project.json ] || [ -n "${VERCEL_PROJECT_ID:-}" ] || $VC link --yes --project frontend
$VC pull --yes --environment=production >/dev/null
$VC build --prod --yes
tmp=$(mktemp -d); trap 'rm -rf "$tmp"' EXIT
cp -r .vercel "$tmp/"
(cd "$tmp" && $VC deploy --prebuilt --prod --yes)
