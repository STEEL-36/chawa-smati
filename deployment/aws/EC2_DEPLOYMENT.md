# Chawa Smati — AWS EC2 deployment

## 1. EC2 instance

- Ubuntu 22.04 LTS, t3.medium or larger
- Security groups: 22 (SSH), 80, 443
- Attach Elastic IP

## 2. Install dependencies

```bash
sudo apt update && sudo apt install -y docker.io docker-compose-plugin nginx certbot python3-certbot-nginx git
sudo usermod -aG docker $USER
```

## 3. Clone and configure

```bash
git clone https://github.com/STEEL-36/chawa-smati.git
cd chawa-smati
cp .env.example .env
# Edit: DATABASE_URL, JWT_SECRET, POSTGRES_PASSWORD, S3_*, PUBLIC_APP_URL
```

## 4. Start stack

```bash
docker compose -f docker-compose.saas.yml up -d --build
```

## 5. SSL (Let's Encrypt)

```bash
sudo certbot --nginx -d app.yourdomain.com
sudo cp deployment/nginx/production.conf.example /etc/nginx/sites-available/chawa-smati
sudo ln -s /etc/nginx/sites-available/chawa-smati /etc/nginx/sites-enabled/
sudo nginx -t && sudo systemctl reload nginx
```

## 6. Health checks

- API: `curl https://app.yourdomain.com/api/health`
- Frontend: open `https://app.yourdomain.com/`

## 7. Backups

- PostgreSQL: `scripts/backup_postgres.sh`
- Uploads volume: snapshot EBS or `scripts/backup_volumes.sh`

## Environment variables (production)

| Variable | Purpose |
|----------|---------|
| `DATABASE_URL` | PostgreSQL connection |
| `JWT_SECRET` | Token signing (rotate regularly) |
| `BIZTRACK_ENV` | `production` |
| `CORS_ORIGINS` | `https://app.yourdomain.com` |
| `PUBLIC_APP_URL` | Public HTTPS base URL |
| `REDIS_URL` | Rate limiting / cache |
| `S3_*` | Object storage |
