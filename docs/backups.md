# Backups and restore

Audit step 0.3 (finding B1-02). Scripts live in `backend/scripts/`.

## What runs

`backup.sh`, every night at 02:30 from `/etc/cron.d/bizloop-backup` (installed by `setup-vps.sh --deploy`;
on an existing server, run that part by hand, see below). Each run writes `backend/backups/<YYYY-MM-DD-HHMM>/`:

| File | Content |
|---|---|
| `db.dump` | `pg_dump -Fc` of the CRM database, checked with `pg_restore --list` before the run counts |
| `media.tar.gz` | the `media` volume: receipts and uploads |
| `SHA256SUMS` | checksums, verified by `restore.sh` before it touches anything |

Folders older than `BACKUP_KEEP_DAYS` (default 21) are deleted. The whole `backups/` folder is then mirrored with
rsync to `BACKUP_REMOTE` (an SSH target with key login). `backups/LAST_STATUS` holds one line: `OK`, `LOCAL-ONLY`
(no remote set, exit code 2) or `FAILED` (exit code 1, partial folder removed). `backups/cron.log` keeps the history.

A copy on the same disk is not a backup. Until `BACKUP_REMOTE` is set, every run says `LOCAL-ONLY`.

## Set up on the current VPS (not done yet)

```bash
cd /opt/bizloop-crm/backend
# 1. Off-server target: a second machine or storage box reachable over SSH from the VPS.
ssh-keygen -t ed25519 -N '' -f /root/.ssh/bizloop_backup
#    add /root/.ssh/bizloop_backup.pub to the target's authorized_keys, then in /root/.ssh/config:
#    Host backup-target / HostName ... / User ... / IdentityFile /root/.ssh/bizloop_backup
echo 'BACKUP_REMOTE=backup-target:/srv/bizloop' >> .env
# 2. First run by hand, then the cron file (same lines setup-vps.sh writes).
./scripts/backup.sh && cat backups/LAST_STATUS
cat > /etc/cron.d/bizloop-backup <<CRON
SHELL=/bin/sh
PATH=/usr/local/sbin:/usr/local/bin:/usr/sbin:/usr/bin:/sbin:/bin
30 2 * * * root cd $(pwd) && ./scripts/backup.sh >> backups/cron.log 2>&1
CRON
```

Check `backups/LAST_STATUS` once a week until there is alerting for it.

## Restore

```bash
cd backend
./scripts/restore.sh backups/2026-11-13-0230      # asks you to type RESTORE
```

It verifies the checksums, stops `api` and `scheduler`, drops and recreates the database, restores the dump,
replaces the media volume contents, and starts the services again. To restore from the remote copy on a new
server: install with `setup-vps.sh`, copy one dated folder back into `backend/backups/`, then run `restore.sh`.

## Drill log

The plan asks for one real restore, written down. Record each drill here.

| Date | Where | Backup used | Result | By |
|---|---|---|---|---|
| 2026-11-13 | local throwaway stack (postgres 16.6 + media volume), not the real app | made by `backup.sh` a minute before | table row and receipt file came back after `down -v` and restore into the empty stack | Claude (scripts only) |
| _pending_ | copy of the production stack | last night's backup | log in, open yesterday's invoice and a receipt | _owner_ |

## Data check before repairs (audit step 0.9)

Read-only report over invoices, payments and commissions. Take a backup first, then:

```bash
cd backend
./scripts/backup.sh
docker compose -f docker-compose.prod.yml exec -T api python manage.py data_check          # text
docker compose -f docker-compose.prod.yml exec -T api python manage.py data_check --json > data-check-$(date +%F).json
```

Exit 0 means clean, 3 means findings. Commissions paid before the approval step existed (step 0.5) all show
as `commission_paid_without_approval`; that is expected history, review the list rather than treating each as
an error. Repairs are done by hand with the owner, one record at a time, never by script.
