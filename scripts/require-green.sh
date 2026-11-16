#!/bin/sh
# Deploy guard (audit B9-03): refuse to deploy a commit whose checks are red.
# Uses the GitHub Actions result for HEAD when `gh` is available, otherwise runs scripts/check.sh.
# Emergency override: SKIP_CHECKS=1 (prints a warning; say why in the deploy notes).
set -e
# In GitHub Actions the deploy job already needs the backend and frontend jobs to pass.
if [ -n "${GITHUB_CI_GREEN:-}" ]; then exit 0; fi
root=$(cd "$(dirname "$0")/.." && pwd)
if [ "${SKIP_CHECKS:-}" = "1" ]; then
  echo "WARNING: deploying without checks (SKIP_CHECKS=1)." >&2
  exit 0
fi
if ! git -C "$root" diff --quiet HEAD; then
  echo "Refusing to deploy: uncommitted changes. Commit them so the deployed code is the tested code." >&2
  exit 1
fi
sha=$(git -C "$root" rev-parse HEAD)
if command -v gh >/dev/null 2>&1 && gh auth status >/dev/null 2>&1; then
  result=$(cd "$root" && gh run list --workflow ci-cd.yml --commit "$sha" --json conclusion --jq '.[0].conclusion' 2>/dev/null || true)
  case "$result" in
    success) echo "CI is green for $sha."; exit 0 ;;
    "") echo "No CI run for $sha yet; running checks locally." >&2 ;;
    *) echo "Refusing to deploy: CI for $sha is '$result'." >&2; exit 1 ;;
  esac
fi
"$root/scripts/check.sh"
