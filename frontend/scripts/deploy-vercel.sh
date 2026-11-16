#!/bin/sh
# Builds the web app locally and deploys it to Vercel production (https://bizloop-crm.vercel.app).
# Prefer serving the app from the VPS behind Caddy (audit D3); this path stays for the transition.
#
#   API_ORIGIN=https://crm.example.dz frontend/scripts/deploy-vercel.sh
#
# /api is proxied to API_ORIGIN, which must be HTTPS (audit B1-05: no plain-HTTP hop for tokens).
# Receipts are served through /api (X-Accel-Redirect), so there is no /media rewrite.
# Requires `vercel login` once. The upload runs from a folder outside git: on the Hobby plan Vercel blocks
# deployments whose git commit author is not a member of the Vercel account.
# In CI, set VERCEL_TOKEN, VERCEL_ORG_ID, VERCEL_PROJECT_ID and API_ORIGIN instead of logging in.
set -e
cd "$(dirname "$0")/.."
case "${API_ORIGIN:-}" in
  https://*) ;;
  *) echo "Set API_ORIGIN to the VPS HTTPS origin, e.g. API_ORIGIN=https://crm.example.dz" >&2; exit 1 ;;
esac
API_ORIGIN=${API_ORIGIN%/}
../scripts/require-green.sh
VC="vercel${VERCEL_TOKEN:+ --token $VERCEL_TOKEN}"
[ -f .vercel/project.json ] || [ -n "${VERCEL_PROJECT_ID:-}" ] || $VC link --yes --project frontend
$VC pull --yes --environment=production >/dev/null
# Fill the origin into vercel.json for this build only; the committed file keeps the placeholder.
cp vercel.json vercel.json.orig
tmp=
trap 'mv -f vercel.json.orig vercel.json; [ -z "$tmp" ] || rm -rf "$tmp"' EXIT
sed -i "s#__API_ORIGIN__#$API_ORIGIN#" vercel.json
$VC build --prod --yes
tmp=$(mktemp -d)
cp -r .vercel "$tmp/"
(cd "$tmp" && $VC deploy --prebuilt --prod --yes)
