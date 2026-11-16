# CI/CD

Workflow: `.github/workflows/ci-cd.yml`

| Trigger | Jobs |
|---|---|
| Every push and pull request | **Backend tests** (Django checks, missing-migration check, full test suite) · **Frontend lint and build** |
| Push to `main`, after both pass | **Deploy API to VPS** (rsync code → `docker compose up -d --build` → health check) · **Deploy web app to Vercel** (build → deploy → smoke test) |

A deploy job is skipped (with a notice) until its secrets exist. `backend/.env`, the voice models,
backups and uploaded media stay on the server and are never overwritten.
Run it by hand from GitHub → Actions → CI/CD → *Run workflow*.

## One-time setup

### VPS deploy key (secrets `VPS_SSH_KEY`, `VPS_KNOWN_HOSTS`, `VPS_HOST`, `VPS_PORT`)

A dedicated key used only by GitHub Actions. Run from the repository folder:

```bash
ssh-keygen -t ed25519 -N "" -C github-actions-deploy@bizloop-crm -f /tmp/bizloop_deploy
ssh -p 9200 root@ssh.alpha.openscaler.net "cat >> ~/.ssh/authorized_keys" < /tmp/bizloop_deploy.pub
ssh-keyscan -p 9200 -t ed25519 ssh.alpha.openscaler.net > /tmp/bizloop_known_hosts
gh secret set VPS_SSH_KEY < /tmp/bizloop_deploy
gh secret set VPS_KNOWN_HOSTS < /tmp/bizloop_known_hosts
gh secret set VPS_HOST --body ssh.alpha.openscaler.net
gh secret set VPS_PORT --body 9200
rm /tmp/bizloop_deploy /tmp/bizloop_deploy.pub /tmp/bizloop_known_hosts
```

To revoke it later, delete the `github-actions-deploy@bizloop-crm` line from `/root/.ssh/authorized_keys` on the VPS.

### Vercel token (secret `VERCEL_TOKEN`)

Create a token at https://vercel.com/account/tokens (scope: your account, any expiry), then:

```bash
gh secret set VERCEL_TOKEN
```

The project and team ids are in the workflow file (they are not secret).

### Vercel API origin (repository variable `API_ORIGIN`)

`/api` is proxied from Vercel to the VPS. The proxy target must be HTTPS (no plain-HTTP hop for tokens), and
`vercel.json` keeps the placeholder `__API_ORIGIN__`, which `frontend/scripts/deploy-vercel.sh` fills in at build time.
The Vercel deploy job is skipped until both the `VERCEL_TOKEN` secret and the `API_ORIGIN` variable exist:

```bash
gh variable set API_ORIGIN --body https://crm.example.dz
```
