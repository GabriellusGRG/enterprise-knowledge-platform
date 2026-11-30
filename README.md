# Enterprise Knowledge Platform

**Independent Reference Implementation** · Field service and maintenance

Fieldwork connects a simulated legacy ERP, dispatch system, archive and mailbox to one searchable view. A technician can find a report, open its work order, trace copies to their sources and download the original for SHA-256 verification. The project uses synthetic customers, documents and transactions throughout.

![Fieldwork overview showing the evidence search, work orders, documents and ingestion status](docs/screenshots/01-overview.png)

| Run the live lab | Explore the static demo |
| --- | --- |
| Authenticated FastAPI application with real persistence, ingestion, review and recovery. | Nine interactive views powered by synthetic snapshots exported from the lab. |
| PostgreSQL full-text search, scope by branch and five read-only MCP tools. | In-browser matching, filters, provenance and original PDF downloads. |
| [Local startup](#run-the-lab) | [Preview instructions](#preview-the-static-demo) · [Planned GitHub Pages URL](https://gabriellusgrg.github.io/enterprise-knowledge-platform/) (pending activation) |

## What was verified

| Result | Observed in the Linux lab |
| --- | --- |
| Initial data load | 154 observations, 12 customers, 24 work orders and 34 searchable versions |
| Idempotency and change tracking | 154 observations unchanged on replay, with 36 searchable versions after the upstream update |
| Isolated recovery | 14 tables, 566 rows and 75 stored objects matched the backup |
| Acceptance testing | 24 automated tests, plus browser checks in both modes from 320 to 1440 px |

The evidence trail to try is **Knowledge Search → cavitation → WO-001 → Sources → Download original**. The archive and mailbox observations share one original. The ingestion and review views show the duplicate, failed extraction, ambiguous association, retry and later upstream correction. [Verification evidence](docs/test-evidence.md) · [Screenshot gallery](docs/screenshots/README.md)

## Architecture

```mermaid
flowchart LR
    sources["Simulated ERP, dispatch, archive and mailbox"] -->|"REST manifests and originals"| ingest["Ingestion and review"]
    ingest -->|"Provenance, work orders and text index"| db[("PostgreSQL")]
    ingest -->|"Originals and derivatives"| s3[("S3-compatible storage")]
    db --> api["FastAPI Company API"]
    s3 --> api
    api --> ui["Live browser workspace"]
    api --> mcp["Read-only MCP tools"]
    db --> export["Synthetic snapshot export"]
    s3 --> export
    export --> demo["Standalone static demo"]
```

**Stack** · Python 3.13, FastAPI and OpenAPI, PostgreSQL 17, Versity S3 Gateway, Docker Compose, vanilla JavaScript and CSS, MCP over stdio, pytest, Playwright and GitHub Actions.

**Core capabilities** · Read-only ingestion with revision tracking, digest-based deduplication, scoped search and original downloads, an operator review queue, audit evidence, and checked backup and recovery. [Architecture and decisions](docs/architecture.md) · [Data model](docs/data-model.md) · [Integration contracts](docs/integrations.md)

## Engineering case studies

1. [Legacy system integration](docs/case-studies.md#legacy-system-integration)
2. [Document ingestion and data provenance](docs/case-studies.md#document-ingestion-and-data-provenance)
3. [Knowledge retrieval and MCP](docs/case-studies.md#knowledge-retrieval-and-mcp)
4. [Data quality, failure handling and recovery](docs/case-studies.md#data-quality-failure-handling-and-recovery)
5. [Security and access control](docs/case-studies.md#security-and-access-control)

## Run the lab

Use Python 3, Docker Engine and the Compose plugin on a native filesystem. The API binds to loopback. Store the generated configuration outside the working tree and retain it while its named volumes exist.

```sh
labroot=$(mktemp -d)
python3 scripts/make_env.py "$labroot/lab.env"
docker compose --env-file "$labroot/lab.env" up -d --wait --build db objects source
docker compose --env-file "$labroot/lab.env" run --rm maintenance
docker compose --env-file "$labroot/lab.env" run --rm --no-deps ingest
docker compose --env-file "$labroot/lab.env" up -d --wait api
```

Open [the local workspace](http://127.0.0.1:8765/) and use the generated `EKP_TOKEN_AUDITOR` from the private configuration. The [interactive API documentation](http://127.0.0.1:8765/docs) is available while the lab runs. Stop the stack with `docker compose --env-file "$labroot/lab.env" down`. For branch roles, SSH forwarding, operator review and recovery, see the [operations guide](docs/operations.md).

### Preview the static demo

```sh
python3 -m http.server 8780 --bind 127.0.0.1 --directory demo
```

Open [the local static preview](http://127.0.0.1:8780/). The frontend reads the vetted fixture files served alongside it. This mode needs only a browser and static hosting.

## Limits and publication status

This is a synthetic laboratory. The verification covers the Company API, full-text search, MCP retrieval, recovery and representative browser states. Model inference and answer quality remain unverified. Production identity, OCR and multilingual or hybrid retrieval are outside the current scope. Review the [threat model](docs/security.md), [Debian image findings](docs/residual-vulnerabilities.md) and [licenses and attributions](docs/attributions.md) before reusing or distributing the project.

## Licenses

Original software is MIT. Original documentation, diagrams, screenshots and synthetic data are CC BY 4.0 where applicable. Third-party assets and dependencies retain their upstream terms. [MIT license](LICENSE) · [CC BY 4.0 legal text](demo/LICENSE-CC-BY-4.0.txt) · [Scope and third-party attributions](docs/attributions.md)
