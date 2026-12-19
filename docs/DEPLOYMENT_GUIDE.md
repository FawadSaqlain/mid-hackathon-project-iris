# IRIS Deployment Guide

## Before enabling the assistant

IRIS continues to use Django, Supabase PostgreSQL, and the existing private Supabase Storage bucket. RAG is opt-in and disabled by default. The chatbot does not replace existing detection, evidence, custody, or report flows.

The default `local` embedding provider uses deterministic feature hashing in Python's standard library, so it needs no embedding API, token, or model download and works in both local Django and Vercel environments. Its retrieval is lexical rather than semantic. Groq still receives the prompt and retrieved context for answer generation; confirm data-handling terms and check account quotas/billing before enabling `RAG_ENABLED=True`. Do not put investigation data or provider keys into browser code or public deployment variables.

## Environment configuration

Copy `iris_project/.env.example` to a local `.env` and replace placeholders using the project's private configuration. Do not commit `.env`. Existing required settings include:

- `DJANGO_SECRET_KEY`, `DATABASE_URL`, `DJANGO_DEBUG`.
- Supabase Auth: `SUPABASE_URL`, `SUPABASE_ANON_KEY`.
- Supabase Storage: `SUPABASE_S3_ENDPOINT`, `SUPABASE_S3_REGION`, `SUPABASE_S3_ACCESS_KEY_ID`, `SUPABASE_S3_SECRET_ACCESS_KEY`, and `SUPABASE_STORAGE_BUCKET`.
- Deployment host and CSRF settings required by the existing Django configuration.

For the optional assistant:

```text
RAG_ENABLED=True
GROQ_API_KEY=<server-side Groq key>
GROQ_MODEL=openai/gpt-oss-120b
GROQ_FALLBACK_MODEL=openai/gpt-oss-20b
RAG_EMBEDDING_PROVIDER=local
RAG_EMBEDDING_MODEL=iris-hash-384-v1
RAG_EMBEDDING_DIMENSIONS=384
RAG_TOP_K=5
RAG_CHUNK_SIZE=1000
RAG_CHUNK_OVERLAP=150
RAG_MAX_CHUNKS_PER_DOCUMENT=250
RAG_CHUNKS_PER_REQUEST=8
IRIS_CHAT_MAX_MESSAGE_CHARS=2000
IRIS_CHAT_MAX_CONTEXT_CHARS=18000
IRIS_CHAT_MAX_PROMPT_CHARS=12000
IRIS_CHAT_REQUEST_TIMEOUT_SECONDS=30
```

For optional hosted Hugging Face embeddings, set `RAG_EMBEDDING_PROVIDER=huggingface`, `RAG_EMBEDDING_MODEL=sentence-transformers/all-MiniLM-L6-v2`, and `HF_TOKEN` with provider access and available credits. This is not required for local embeddings.

Set secrets only in local private environment configuration or Vercel's encrypted server-side environment settings. Never commit actual credentials or paste them into source files.

## Database rollout

1. Confirm `DATABASE_URL` points to the intended Supabase project.
2. Confirm the `vector` extension is available and the migration role can enable it.
3. Review the additive migrations `iris/migrations/0003_chatconversation_chatmessage_ragdocument_ragchunk_and_more.py` and `0004_alter_ragdocument_source_type.py`.
4. Back up the database and apply with `python manage.py migrate`.
5. Run `python manage.py check` and the test suite against an isolated test database. Do not point test setup at production.

The migrations add chat/index tables and enable pgvector; they do not reassign existing investigations or recalculate existing findings. Legacy unowned cases still require the existing explicit owner-assignment workflow.

## Initial knowledge indexing

With the required credentials configured and RAG enabled, run:

```powershell
python manage.py ingest_security_knowledge
```

To index all current data for a specific investigation:

```powershell
python manage.py reindex_investigation --investigation-id 12 --owner-email analyst@example.com
```

The command verifies that the local Django user owns the requested investigation. For new uploads, the Assistant page processes at most `RAG_CHUNKS_PER_REQUEST` chunks in one request and resumes partial documents on the next action. Uploads themselves do not depend on successful embeddings.

## Vercel verification and constraints

No Vercel configuration or production deployment is included or verified here. Before rollout, verify:

- Python runtime and Django WSGI entry point compatibility.
- Environment-variable availability and secure-cookie behavior over HTTPS.
- Supabase database extension privileges, connection limits, and cold connection latency.
- Groq provider availability, rate limits, timeout behavior, billing/quota, and server-side secret scoping.
- Function execution duration, memory, cold starts, and final uncompressed deployment bundle size.
- End-to-end auth, owner isolation, assistant response, indexing retry, original evidence upload/download, hash verification, and PDF generation.

The default feature-hashing implementation adds no transformer model or embedding client to the Vercel bundle. This does not prove that the complete Django deployment meets Vercel runtime limits. Measure the produced deployment artifact and verify function duration, memory, and database behavior. The optional Hugging Face embedding provider adds external cost and latency. Groq remains an external dependency, and zero-cost access is not guaranteed by this application.

## Testing

From `iris_project/`, run:

```powershell
python manage.py check
python manage.py makemigrations --check --dry-run
$env:DATABASE_URL = "sqlite:///:memory:"
python manage.py test
Remove-Item Env:DATABASE_URL
```

The automated suite uses test-only local storage and does not call real Groq or Hugging Face services. Provider credentials, Groq account quota/billing, and live Vercel/Supabase behavior must be verified separately in a non-production environment.
