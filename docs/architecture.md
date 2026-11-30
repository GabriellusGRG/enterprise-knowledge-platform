# Architecture, requirements and decisions

## Context and acceptance

The reference company services equipment across two branches. Customer and asset master data live in the ERP. Dispatch schedules work and technicians. The archive retains filed reports, and the mailbox carries operational notes and copies. Staff need an evidence trail without changing the systems that own each transaction.

| Requirement | Acceptance criterion |
| --- | --- |
| Read-only source integration | Pull independently shaped records and attachments from the four simulated routes. Preserve authority and external identity. |
| Reproducible information projection | Use versioned SQL and deterministic synthetic input. Keep work-order, asset and customer links queryable. |
| Trustworthy documents | Preserve original bytes and digest. Quarantine malformed files, hold uncertain links for review and demonstrate replay and revisions. |
| Retrieval and access | Search approved versions in PostgreSQL. Trace results to work orders and source observations. Enforce branch and operation scopes. |
| Tool interoperability | Run the five MCP tools with the laboratory offline from model providers. Return provenance and label untrusted excerpts. |
| Demonstration and recovery | Provide a browser-only export, executable lab, and verified isolated database and object restore. |

## Components and data flow

```mermaid
flowchart LR
    ERP[Synthetic legacy ERP] --> IN[Ingestion worker]
    FIELD[Synthetic field service] --> IN
    ARCHIVE[Synthetic archive] --> IN
    MAIL[Synthetic mailbox] --> IN
    IN -->|bounded bytes and hashes| S3[S3 originals and text derivatives]
    IN -->|source observations and validation state| DB[(PostgreSQL)]
    OP[Review CLI] --> DB
    OP --> S3
    DB -->|branch-scoped projection and FTS| API[Company API]
    S3 -->|verified approved original| API
    API --> UI[Live browser workspace]
    API --> MCP[Authenticated MCP tools]
    DB --> EXP[Synthetic fixture exporter]
    S3 --> EXP
    EXP --> DEMO[Standalone static demo]
    DB --> BA[Consistent logical backup]
    S3 --> BA
```

1. The worker pulls bounded HTTP manifests, orders records by dependencies and projects validated master data and relationships using constrained IDs.
2. Attachment processing verifies the claimed digest against received bytes. Original keys are content-addressed. Parsers identify the expected format, normalize text and reject unsupported or malformed content.
3. Explicit work-order IDs and corroborating asset hints drive association. Missing, ambiguous and contradictory references enter the review queue. Unreadable files remain in quarantine with their source observation and, when fetched, their bytes.
4. A published observation references a version and work order. PostgreSQL indexes the normalized text. A repeated source revision performs no data or object write. Reuse of bytes across channels retains both observations.
5. The Company API provides resource-scoped records and verifies originals before download. The exporter packages only approved synthetic originals and a curated operational projection.

## Architecture decision records

| Decision | Chosen design and motivation | Alternatives, costs and limits |
| --- | --- | --- |
| ADR-01 · Source ownership | Read-only pull from four routes in one simulator. The ERP owns master entities, field service owns orders and dispatch owns communications. | Separate services and a broker could reproduce more integration failure modes. One simulator reduces local overhead. The worker has no write-back. |
| ADR-02 · Storage and provenance | PostgreSQL for relational state and FTS, Versity S3 for original and normalized bytes. A trusted fixture external ID plus revision identifies each observation. SHA-256 identifies bytes. | A database-only store would simplify recovery. S3 demonstrates a portable object contract at the cost of coordinated backup and orphan handling. |
| ADR-03 · Publication and failures | A database advisory lock serializes ingestion, review and backup. Observations publish transactionally. Use bounded retries and explicit review states. | A durable queue and concurrent workers add throughput. The single-writer workflow keeps recovery understandable. A crash between S3 write and commit can leave an unreferenced object. |
| ADR-04 · Retrieval | PostgreSQL English full-text search uses a stored vector and GIN index. Browser fixtures use simple client-side matching. | Embeddings could improve semantic recall and require a separate evaluation and dependency. Browser ranking differs on purpose. |
| ADR-05 · Interface and authentication | A small browser UI shares code across two modes. Server grants are role- and branch-scoped. MCP uses stdio with a Company API bearer token. | Separate frontends and managed identity offer richer workflows. Lab tokens keep reproduction affordable and provide coarse subject attribution. |
| ADR-06 · Recovery | Take a logical PostgreSQL dump with manifest and referenced objects while writers are locked. Restore into a separate Compose project and verify content. | Storage snapshots or point-in-time recovery require more infrastructure. The drill verifies a discrete checkpoint and no recovery SLA. |
| ADR-07 · Isolation | Use native Linux, dedicated Compose project names, limited containers and a loopback port. The Mac handles SSH and browser checks. | A workstation VM adds local disk and memory pressure. Hosted CI is prepared for portability and awaits an authorized Git repository. |

## Limits and roadmap

The snapshot adapter has no upstream deletion/tombstone contract or incremental cursor. Production identity, multiple concurrent writers, OCR, DOCX/XLSX, multilingual search, tamper-evident logs and external backup schedules are outside the current scope. Evaluate corpus size, retrieval quality and independently scoped parsing before expanding formats. Use the five retrieval cases as a starting point before comparing embeddings or hybrid search.
