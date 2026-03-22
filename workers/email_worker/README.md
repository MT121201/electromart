# Email Worker

## Business Overview
Sends all transactional emails asynchronously — order confirmations with payment QR codes, order status updates, and low-stock alerts to admins. Runs as a background ARQ worker so placing an order never waits for email delivery.

**If this goes down:** Customers won't receive payment instructions or order updates. Orders are still placed and saved — emails queue up and will be sent when the worker restarts.
**Users of this service:** Triggered by order placement and order status changes (internal, never called by customers directly).

---

## Engineering Guide

### Architecture
ARQ (async Redis queue) worker. Listens for jobs enqueued by the API service. Each job is retried up to 3 times with exponential backoff. Email rendered from Jinja2 HTML templates, sent via SMTP (SendGrid/Mailgun).

### Local Development
```bash
arq services.api.app.workers.email_worker.WorkerSettings
# Or via Docker:
docker compose -f infra/docker-compose.dev.yml up worker-email
```

### Environment Variables
| Variable | Required | Description |
|---|---|---|
| `REDIS_URL` | Yes | ARQ job queue |
| `DATABASE_URL` | Yes | For order data |
| `SMTP_HOST` | Yes | SMTP server |
| `SMTP_USER` | Yes | SMTP username |
| `SMTP_PASSWORD` | Yes | SMTP password |
| `SMTP_FROM` | Yes | Sender address |

### Known Gotchas
- Jobs are idempotent — the worker checks if an email was already sent before sending again (Redis flag)
- VietQR QR image is embedded as base64 in the email — not as an external URL
