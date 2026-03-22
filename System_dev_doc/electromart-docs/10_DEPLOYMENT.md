# ElectroMart — Deployment
> Version 1.0 | Target: Hetzner CX32 VPS + Docker Compose
> Philosophy: Simple enough to operate solo, designed to scale when needed

---

## 1. Infrastructure Overview

```
Internet
    │
    ▼
Cloudflare (DNS + CDN + DDoS protection — free tier)
    │
    ▼
Hetzner CX32 (4 vCPU, 8GB RAM, 80GB SSD, €22/mo)
├── Nginx (reverse proxy + SSL termination)
├── Docker network: electromart_net
│   ├── api            (FastAPI — port 8000 internal)
│   ├── worker-email   (ARQ worker)
│   ├── worker-agent   (ARQ worker — runs heavy agent jobs)
│   ├── worker-report  (Cron — daily reports)
│   ├── shop-frontend  (Next.js — port 3000 internal)
│   ├── admin-frontend (Next.js — port 3001 internal)
│   ├── postgres       (PostgreSQL 16 — port 5432 internal)
│   ├── redis          (Redis 7 — port 6379 internal)
│   └── minio          (MinIO — port 9000/9001 internal)
│
├── Block storage volume (100GB, €0.0598/GB — for MinIO data)
└── Automated Hetzner snapshots (daily, keep 7)
```

---

## 2. Docker Compose (Production)

```yaml
# docker-compose.prod.yml

version: '3.9'

networks:
  electromart_net:
    driver: bridge

volumes:
  postgres_data:
  redis_data:
  minio_data:
    driver: local
    driver_opts:
      type: none
      o: bind
      device: /mnt/blockstore/minio  # Hetzner block storage mount

services:

  # ─────────────────────────────────────────
  # API (FastAPI)
  # ─────────────────────────────────────────
  api:
    image: electromart/api:${IMAGE_TAG:-latest}
    build:
      context: ./services/api
      dockerfile: Dockerfile
    restart: unless-stopped
    env_file: /etc/electromart/secrets/.env
    environment:
      - DATABASE_URL=postgresql+asyncpg://em_user:${DB_PASSWORD}@postgres:5432/electromart
      - REDIS_URL=redis://redis:6379/0
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
    networks: [electromart_net]
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health"]
      interval: 30s
      timeout: 10s
      retries: 3

  # ─────────────────────────────────────────
  # Workers
  # ─────────────────────────────────────────
  worker-email:
    image: electromart/api:${IMAGE_TAG:-latest}
    command: arq app.workers.email_worker.WorkerSettings
    restart: unless-stopped
    env_file: /etc/electromart/secrets/.env
    depends_on: [redis, postgres]
    networks: [electromart_net]

  worker-agent:
    image: electromart/api:${IMAGE_TAG:-latest}
    command: arq app.workers.agent_worker.WorkerSettings
    restart: unless-stopped
    env_file: /etc/electromart/secrets/.env
    depends_on: [redis, postgres]
    networks: [electromart_net]
    deploy:
      resources:
        limits:
          memory: 2G  # Agent jobs are memory-intensive

  worker-report:
    image: electromart/api:${IMAGE_TAG:-latest}
    command: python -m app.workers.report_cron
    restart: unless-stopped
    env_file: /etc/electromart/secrets/.env
    depends_on: [redis, postgres]
    networks: [electromart_net]

  # ─────────────────────────────────────────
  # Frontends
  # ─────────────────────────────────────────
  shop-frontend:
    image: electromart/shop:${IMAGE_TAG:-latest}
    build:
      context: ./frontend/apps/shop
    restart: unless-stopped
    environment:
      - NEXT_PUBLIC_API_URL=https://api.electromart.vn
    networks: [electromart_net]

  admin-frontend:
    image: electromart/admin:${IMAGE_TAG:-latest}
    build:
      context: ./frontend/apps/admin
    restart: unless-stopped
    environment:
      - NEXT_PUBLIC_API_URL=https://api.electromart.vn
    networks: [electromart_net]

  # ─────────────────────────────────────────
  # Data Layer
  # ─────────────────────────────────────────
  postgres:
    image: pgvector/pgvector:pg16
    restart: unless-stopped
    environment:
      - POSTGRES_DB=electromart
      - POSTGRES_USER=em_user
      - POSTGRES_PASSWORD=${DB_PASSWORD}
    volumes:
      - postgres_data:/var/lib/postgresql/data
      - ./infra/postgres/init.sql:/docker-entrypoint-initdb.d/01_init.sql
    networks: [electromart_net]
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U em_user -d electromart"]
      interval: 10s
      timeout: 5s
      retries: 5
    command: >
      postgres
      -c shared_preload_libraries=pg_stat_statements
      -c max_connections=100
      -c shared_buffers=256MB
      -c effective_cache_size=1GB
      -c work_mem=4MB

  redis:
    image: redis:7-alpine
    restart: unless-stopped
    command: redis-server --appendonly yes --maxmemory 512mb --maxmemory-policy allkeys-lru
    volumes:
      - redis_data:/data
    networks: [electromart_net]
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 10s
      timeout: 5s
      retries: 3

  minio:
    image: minio/minio:latest
    restart: unless-stopped
    command: server /data --console-address ":9001"
    environment:
      - MINIO_ROOT_USER=${MINIO_ACCESS_KEY}
      - MINIO_ROOT_PASSWORD=${MINIO_SECRET_KEY}
    volumes:
      - minio_data:/data
    networks: [electromart_net]
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:9000/minio/health/live"]
      interval: 30s
      timeout: 10s
      retries: 3

  # ─────────────────────────────────────────
  # Nginx (reverse proxy)
  # ─────────────────────────────────────────
  nginx:
    image: nginx:alpine
    restart: unless-stopped
    ports:
      - "80:80"
      - "443:443"
    volumes:
      - ./infra/nginx/nginx.conf:/etc/nginx/nginx.conf:ro
      - ./infra/nginx/conf.d:/etc/nginx/conf.d:ro
      - /etc/letsencrypt:/etc/letsencrypt:ro
      - /var/www/certbot:/var/www/certbot:ro
    depends_on: [api, shop-frontend, admin-frontend]
    networks: [electromart_net]
```

---

## 3. Nginx Configuration

```nginx
# infra/nginx/conf.d/electromart.conf

# ─── Shop Site ───────────────────────────────────────
server {
    listen 443 ssl http2;
    server_name electromart.vn www.electromart.vn;

    ssl_certificate /etc/letsencrypt/live/electromart.vn/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/electromart.vn/privkey.pem;

    include /etc/nginx/conf.d/security-headers.conf;

    location / {
        proxy_pass http://shop-frontend:3000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;

        # SSE (agent streaming) — disable buffering
        proxy_buffering off;
        proxy_cache off;
        proxy_read_timeout 300s;
    }
}

# ─── API ─────────────────────────────────────────────
server {
    listen 443 ssl http2;
    server_name api.electromart.vn;

    ssl_certificate /etc/letsencrypt/live/electromart.vn/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/electromart.vn/privkey.pem;

    include /etc/nginx/conf.d/security-headers.conf;

    # Rate limiting zones (defined in nginx.conf)
    limit_req_zone $binary_remote_addr zone=api_general:10m rate=100r/m;
    limit_req_zone $binary_remote_addr zone=api_orders:10m rate=5r/m;

    location / {
        limit_req zone=api_general burst=20 nodelay;
        proxy_pass http://api:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Request-ID $request_id;
    }

    location /api/v1/orders {
        limit_req zone=api_orders burst=2 nodelay;
        proxy_pass http://api:8000;
    }

    location /api/v1/agent/chat {
        # SSE needs different settings
        proxy_pass http://api:8000;
        proxy_buffering off;
        proxy_cache off;
        proxy_read_timeout 60s;
        proxy_set_header Connection '';
        proxy_http_version 1.1;
        chunked_transfer_encoding on;
    }

    # Admin endpoints — IP restricted
    location /api/v1/admin {
        allow 1.2.3.4;    # Configure your actual IPs
        deny all;
        proxy_pass http://api:8000;
    }
}

# ─── Admin Portal ────────────────────────────────────
server {
    listen 443 ssl http2;
    server_name admin.electromart.vn;

    ssl_certificate /etc/letsencrypt/live/electromart.vn/fullchain.pem;
    ssl_certificate_key /etc/letsencrypt/live/electromart.vn/privkey.pem;

    # IP restriction at Nginx level (additional security layer)
    allow 1.2.3.4;
    deny all;

    location / {
        proxy_pass http://admin-frontend:3001;
    }
}

# ─── HTTP redirect ───────────────────────────────────
server {
    listen 80;
    server_name _;
    return 301 https://$host$request_uri;
}
```

---

## 4. CI/CD Pipeline

```yaml
# .github/workflows/deploy.yml

name: Deploy to Production

on:
  push:
    branches: [main]

jobs:
  test:
    runs-on: ubuntu-latest
    services:
      postgres:
        image: pgvector/pgvector:pg16
        env:
          POSTGRES_DB: electromart_test
          POSTGRES_PASSWORD: test
    steps:
      - uses: actions/checkout@v4
      - name: Set up Python
        uses: actions/setup-python@v5
        with: { python-version: '3.12' }
      - name: Install dependencies
        run: pip install -r requirements.dev.txt
      - name: Run security scan
        run: bandit -r services/ -ll
      - name: Run tests
        run: pytest services/ -v --cov=services
      - name: Check dependency vulnerabilities
        run: pip-audit -r requirements.txt

  build:
    needs: test
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - name: Build Docker images
        run: |
          docker build -t electromart/api:${{ github.sha }} ./services/api
          docker build -t electromart/shop:${{ github.sha }} ./frontend/apps/shop
          docker build -t electromart/admin:${{ github.sha }} ./frontend/apps/admin
      - name: Push to registry
        run: |
          echo "${{ secrets.REGISTRY_PASSWORD }}" | docker login registry.hetzner.com -u ${{ secrets.REGISTRY_USER }} --password-stdin
          docker push electromart/api:${{ github.sha }}
          docker push electromart/shop:${{ github.sha }}
          docker push electromart/admin:${{ github.sha }}

  deploy:
    needs: build
    runs-on: ubuntu-latest
    steps:
      - name: Deploy to Hetzner
        uses: appleboy/ssh-action@master
        with:
          host: ${{ secrets.HETZNER_HOST }}
          username: deploy
          key: ${{ secrets.HETZNER_SSH_KEY }}
          script: |
            cd /opt/electromart
            export IMAGE_TAG=${{ github.sha }}
            docker compose -f docker-compose.prod.yml pull
            docker compose -f docker-compose.prod.yml up -d --remove-orphans
            docker compose -f docker-compose.prod.yml exec api alembic upgrade head
            docker system prune -f
```

---

## 5. Server Initial Setup

```bash
#!/bin/bash
# scripts/server_setup.sh — run once on fresh Hetzner CX32

# ─── System ───────────────────────────────────────────
apt update && apt upgrade -y
apt install -y docker.io docker-compose-plugin nginx certbot python3-certbot-nginx curl unzip

# ─── Non-root deploy user ─────────────────────────────
useradd -m -s /bin/bash deploy
usermod -aG docker deploy
# Copy SSH public key to /home/deploy/.ssh/authorized_keys

# ─── Firewall ─────────────────────────────────────────
ufw default deny incoming
ufw default allow outgoing
ufw allow ssh
ufw allow http
ufw allow https
ufw enable

# ─── Block storage mount ──────────────────────────────
# Attach Hetzner block storage in web console first
mkfs.ext4 /dev/sdb
mkdir -p /mnt/blockstore
echo "/dev/sdb /mnt/blockstore ext4 defaults 0 2" >> /etc/fstab
mount -a
mkdir -p /mnt/blockstore/minio

# ─── App directory ────────────────────────────────────
mkdir -p /opt/electromart
chown deploy:deploy /opt/electromart

# ─── Secrets directory (root-owned, 700) ──────────────
mkdir -p /etc/electromart/secrets
chmod 700 /etc/electromart/secrets
# Edit /etc/electromart/secrets/.env with all values

# ─── SSL certificates ─────────────────────────────────
certbot certonly --standalone \
  -d electromart.vn \
  -d www.electromart.vn \
  -d api.electromart.vn \
  -d admin.electromart.vn \
  --email admin@electromart.vn \
  --agree-tos --non-interactive

# Auto-renew
echo "0 12 * * * /usr/bin/certbot renew --quiet" | crontab -

# ─── Backup cron ──────────────────────────────────────
cat > /etc/cron.d/electromart-backup << 'EOF'
0 2 * * * deploy /opt/electromart/scripts/backup_postgres.sh
EOF
```

---

## 6. Backup Script

```bash
#!/bin/bash
# scripts/backup_postgres.sh

BACKUP_DATE=$(date +%Y%m%d_%H%M%S)
BACKUP_FILE="/tmp/electromart_${BACKUP_DATE}.sql.gz"
MINIO_PATH="s3://backups/postgres/${BACKUP_DATE}.sql.gz"

# Dump and compress
docker exec electromart-postgres-1 pg_dump -U em_user electromart \
  | gzip > "$BACKUP_FILE"

# Upload to MinIO (using mc client)
docker run --rm --network electromart_net \
  -v /tmp:/tmp \
  minio/mc:latest \
  mc cp "$BACKUP_FILE" "myminio/$MINIO_PATH"

# Clean up local file
rm "$BACKUP_FILE"

# Keep only last 30 days of backups
docker run --rm --network electromart_net \
  minio/mc:latest \
  mc rm --recursive --force --older-than 30d "myminio/backups/postgres/"

echo "Backup completed: $MINIO_PATH"
```

---

## 7. Monitoring & Alerting (Lightweight)

At this scale, we don't need Prometheus + Grafana. We use:

```python
# Simple uptime monitoring via betteruptime.com or UptimeRobot (free)
# Monitors:
#   https://electromart.vn (shop)
#   https://api.electromart.vn/health (API)
#   https://admin.electromart.vn (admin)
# Alert: Email + Telegram bot on downtime

# Structured logging → ship to Papertrail or Logtail (free tiers)
# All services log JSON to stdout → Docker captures → log shipper

# Disk usage alert (add to cron):
DISK_USAGE=$(df -h / | awk '/\// {print $5}' | sed 's/%//')
if [ "$DISK_USAGE" -gt 80 ]; then
  curl -X POST "https://api.telegram.org/bot{TOKEN}/sendMessage" \
    -d "chat_id={CHAT_ID}&text=⚠️ ElectroMart disk usage: ${DISK_USAGE}%"
fi
```

---

## 8. Environment Summary

| Environment | URL | Branch | How to deploy |
|---|---|---|---|
| **Development** | localhost | feature/* | `docker compose up` |
| **Staging** | staging.electromart.vn | develop | Push to develop branch |
| **Production** | electromart.vn | main | Push to main (auto) |

Development uses `docker-compose.dev.yml` with:
- Hot reload for API (uvicorn --reload)
- Hot reload for Next.js (next dev)
- MinIO console accessible on localhost:9001
- No SSL (plain HTTP)
- `.env.local` for local secrets

---

*Next: [11_CLAUDE_CODE_RULES.md](./11_CLAUDE_CODE_RULES.md)*
