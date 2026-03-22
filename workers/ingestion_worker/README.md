# Ingestion Worker

## Business Overview
Processes uploaded PDF manuals and datasheets. Extracts text, chunks it, classifies each chunk using Claude AI (wiring guide, code example, specs table, etc.), and stores the structured knowledge in the database with vector embeddings for semantic search.

**If this goes down:** New PDF uploads will queue up — existing knowledge base is unaffected. Manual knowledge entries can still be added via the admin API.
**Users of this service:** Triggered when admin uploads a PDF via `POST /admin/manuals`.

---

## Engineering Guide

### Architecture
ARQ worker. Pipeline: MinIO download → pdfplumber text extraction → chunking → Claude Sonnet classification per chunk → `kb_chunks` table → embedding generation → `vector_embeddings` table with pgvector.

### Local Development
```bash
arq services.api.app.workers.ingestion_worker.WorkerSettings
```

### Environment Variables
| Variable | Required | Description |
|---|---|---|
| `ANTHROPIC_API_KEY` | Yes | Claude Sonnet for chunk classification |
| `MINIO_ENDPOINT` | Yes | PDF file storage |
| `DATABASE_URL` | Yes | kb_chunks + vector_embeddings |

### Known Gotchas
- Extraction confidence < 0.5 flagged for manual review — not auto-discarded
- pgvector IVFFlat index must be rebuilt after crossing 10k rows (offline operation)
