## BizTrack Production Runbook

This runbook covers what to do on the server to run BizTrack in production mode.

For **service-management** feature flags (catalog / job cards) and pilot enablement, see [SERVICE_MANAGEMENT_PILOT.md](SERVICE_MANAGEMENT_PILOT.md).

### 1) Prepare environment

- Python venv exists and dependencies are installed.
- PostgreSQL is reachable.
- Domain DNS points to server.

### 2) Required environment variables

Set these in your service (recommended) instead of shell:

- `BIZTRACK_ENV=production`
- `DATABASE_URL=postgresql+psycopg://user:pass@host:5432/biztrack?sslmode=require`

### 3) Preflight check

Run before starting service:

```bash
python scripts/preflight_prod.py
```

Expected output ends with:

```text
[READY] Preflight passed.
```

### 4) Install systemd service

1. Copy `deploy/systemd/biztrack.service.example` to:
   `/etc/systemd/system/biztrack.service`
2. Replace all `CHANGE_ME_*` placeholders.
3. Enable and start:

```bash
sudo systemctl daemon-reload
sudo systemctl enable biztrack
sudo systemctl start biztrack
sudo systemctl status biztrack --no-pager
```

### 5) Configure Nginx

1. Copy `deploy/nginx/biztrack.conf.example` to:
   `/etc/nginx/sites-available/biztrack`
2. Replace domain placeholders.
3. Enable site:

```bash
sudo ln -s /etc/nginx/sites-available/biztrack /etc/nginx/sites-enabled/biztrack
sudo nginx -t
sudo systemctl reload nginx
```

### 6) Enable HTTPS (Let's Encrypt)

```bash
sudo apt install certbot python3-certbot-nginx -y
sudo certbot --nginx -d yourdomain.com -d www.yourdomain.com
```

### 7) Backups

Make scripts executable:

```bash
chmod +x scripts/backup_postgres.sh scripts/restore_postgres.sh
```

Take a manual backup:

```bash
DATABASE_URL='postgresql+psycopg://user:pass@host:5432/biztrack?sslmode=require' ./scripts/backup_postgres.sh
```

Restore (careful, destructive):

```bash
DATABASE_URL='postgresql+psycopg://user:pass@host:5432/biztrack?sslmode=require' ./scripts/restore_postgres.sh ./backups/your_file.dump
```

### 8) Manual items still required

- Add firewall rules (`80`, `443`; restrict DB port)
- Set up scheduled backups (cron/systemd timer)
- Add uptime/error monitoring (health checks + alerts)
- Test disaster recovery (restore into clean DB and validate app login)
