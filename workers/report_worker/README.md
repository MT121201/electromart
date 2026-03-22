# Report Worker

## Business Overview
Generates daily business intelligence reports at 00:01 ICT every day. Aggregates sales, inventory, and code service data, then uses Claude Haiku to write a plain-English narrative summary for the admin dashboard.

**If this goes down:** Daily reports won't be auto-generated. Admins can trigger manual generation via `POST /admin/reports/generate`. Historical data is unaffected.
**Users of this service:** Admin staff (reads report via admin portal).

---

## Engineering Guide

### Architecture
Python cron script — not an ARQ worker. Scheduled via cron job on the server (`0 1 * * * python -m services.api.app.workers.report_cron`). Runs once, writes to `daily_reports` table, exits.

### Local Development
```bash
python -m services.api.app.workers.report_cron
```

### Environment Variables
| Variable | Required | Description |
|---|---|---|
| `ANTHROPIC_API_KEY` | Yes | Claude Haiku for narrative summary |
| `DATABASE_URL` | Yes | Reads all domains, writes daily_reports |
| `SMTP_*` | Yes | Low-stock alert email |

### Known Gotchas
- Reports are idempotent — re-running for the same date overwrites the existing record (safe for reruns)
- Claude Haiku used here (not Sonnet) — cost is ~$0.5/month for daily reports
