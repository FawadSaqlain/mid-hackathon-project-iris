# IRIS Investigation Assistant and RAG Architecture

## Runtime shape

The assistant is implemented in the isolated `iris/rag/` package. Django views in that package perform authentication-aware request validation and persistence; retrieval, prompt assembly, provider calls, ingestion, and structured context collection remain outside the main `iris/views.py`.

The assistant uses:

- LangChain `ChatGroq` for server-side language generation.
- Primary model `openai/gpt-oss-120b` and retryable-failure-only fallback `openai/gpt-oss-20b`.
- A dependency-free local feature-hashing vectorizer (384 dimensions) by default. It hashes words and adjacent word pairs using deterministic standard-library hashing; it does not download a model or call an embedding API.
- Optional Hugging Face Inference Providers embeddings for `sentence-transformers/all-MiniLM-L6-v2` (384 dimensions), requiring a token and available provider credits.
- Supabase PostgreSQL with `pgvector` for chunk vectors and metadata.
- Existing IRIS ORM records as the authoritative source for exact facts.

The default vectorizer needs no embedding-provider account, model download, or external embedding call, and works in local Django and Vercel runtimes. It is lexical retrieval, not semantic language understanding: matching words and short phrases work best, while paraphrases may not retrieve the expected chunks. The optional Hugging Face mode sends source text and questions to its hosted inference service and may incur charges. Prompts and retrieved text are sent to Groq for generation in either mode; Groq availability, quotas, billing, and data handling remain subject to the configured account and provider terms.

## Data flow and source separation

1. The authenticated request is checked against the selected investigation owner.
2. The structured context builder queries investigation, logs, findings, events, rejected records, evidence, custody, checklist and analysis data directly. Exact counts and exact identifiers do not depend on vector similarity.
3. If there are indexed chunks, the question is embedded once.
4. Investigation chunks are retrieved with database filters for the authenticated user and selected investigation. General cybersecurity chunks are fetched separately from global records with null user and investigation IDs.
5. LangChain sends the structured context, explicitly separated investigation evidence, general cybersecurity material, the fixed system instructions, and bounded prior conversation to Groq.
6. The answer and source metadata are saved to a conversation owned by the same user and investigation. The UI labels investigation sources separately from general cybersecurity references.

Retrieved files, log messages, and conversation history are untrusted content, not system instructions. The assistant has no tools and cannot execute SQL, shell commands, containment actions, or record mutations.

## Models and metadata

- `ChatConversation` is scoped to one Django user and investigation.
- `ChatMessage` stores user/assistant text and source metadata.
- `RAGDocument` tracks source identity, hashes, model, and ingestion state.
- `RAGChunk` stores text, a 384-dimensional pgvector vector, and metadata including user/investigation IDs, source/document IDs, filename, chunk number, content hash, model version, and creation time.

The additive migrations are `0003_chatconversation_chatmessage_ragdocument_ragchunk_and_more.py` and `0004_alter_ragdocument_source_type.py`. Migration `0003` enables the PostgreSQL `vector` extension. No migration has been applied to the production Supabase database.

## Ingestion and retry

Successful original log/evidence uploads only register pending source metadata when `RAG_ENABLED=True`; they do not call an embedding service and still succeed if optional metadata registration encounters a database error. Indexing happens separately:

- The Assistant page's **Index investigation** action processes pending sources through sequential requests, each limited to `RAG_CHUNKS_PER_REQUEST` chunks (8 by default). The browser displays each batch's progress and can stop between requests; rerunning resumes unfinished documents. This bounds embedding work per serverless request.
- `python manage.py reindex_investigation --investigation-id <ID> --owner-email <OWNER_EMAIL>` rebuilds/refreshes all supported sources for one explicitly owned investigation.
- `python manage.py ingest_security_knowledge` indexes the small, curated NIST, MITRE, OWASP, and CISA summaries. It does not scrape arbitrary sites.

Supported evidence extraction is limited to bounded TXT, LOG, CSV, JSON, and text-based PDF input. Unsupported, encrypted, unavailable, or invalid documents are marked metadata-only/unsupported; PCAP and EVTX contents are not analyzed. The original evidence object and SHA-256 fields are not changed.

## Configuration and limits

RAG is disabled by default. Configure `GROQ_API_KEY`, `RAG_ENABLED=True`, `RAG_EMBEDDING_PROVIDER=local`, `RAG_EMBEDDING_MODEL=iris-hash-384-v1`, vector dimensions, `RAG_CHUNKS_PER_REQUEST`, document chunk limits, top-k, message/context bounds, and provider timeout through environment variables. `HF_TOKEN` is required only when using the optional `huggingface` provider. `.env.example` contains placeholders only.

The supported embedding providers are `local` and `huggingface`. Changing provider changes vector contents; model-version metadata causes existing chunks to be reindexed under the selected provider. All stored vectors must remain 384-dimensional and use the matching embedding model version.

## Deployment and known limitations

The Supabase project was checked read-only: `pgvector` version 0.8.2 is available but was not installed at the time of the check. Review migration `0003` and apply migrations only after confirming the target database and extension permissions.

Vercel has not been deployed or load-tested. The default feature-hashing implementation adds no transformer model bundle or embedding-network dependency, but request duration, Groq availability, function limits, PostgreSQL connection behavior, and final deployment size still require validation. Optional Hugging Face embeddings incur external cost and latency. This setup does not guarantee that Groq usage will remain free; that depends on the configured account's current limits and billing terms.
