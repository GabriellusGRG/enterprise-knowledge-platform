# Integration contracts

## Synthetic sources

One FastAPI process simulates four read-only systems. The generated [source OpenAPI contract](openapi-source.json) covers `GET /v1/{system}/records` and the attachment download. Every manifest row provides a `kind`, `external_id`, positive `revision` and object-shaped `data`. Attachment metadata includes filename, document identity, SHA-256 and any explicit work-order and asset hints. Archive and mailbox preserve their own external IDs. Source identity is stable within system and kind. Only the lab simulator uses `X-Lab-Attempt` to reproduce two HTTP 503s followed by a success. Each imported run records those retries.

The generator uses seed `48175`. The initial corpus includes 12 customers, 12 contacts, 12 sites, 24 assets, 24 orders, six technicians and 48 assignments. The phases exercise a new report revision, a missing relationship subsequently corrected, a same-byte archive/mailbox duplicate, a corrupt PDF, an incomplete ERP row, an ambiguous asset label, a contradiction and instruction-like content.

## Company API

See the generated [Company OpenAPI contract](openapi-company.json) and local Swagger UI at `/docs`. Business reads require a laboratory bearer token. Missing/invalid credentials return 401. A valid token without an operation grant receives 403. Absent or out-of-scope resources return 404. Invalid typed parameters return 422.

```sh
# Load the private lab config in your own shell first.
curl -fsS -H "Authorization: Bearer $EKP_TOKEN_COAST" \
  "$EKP_COMPANY_URL/v1/customers?q=Aster"
curl -fsS -G -H "Authorization: Bearer $EKP_TOKEN_COAST" \
  --data-urlencode 'q=cavitation' --data-urlencode 'work_order=wo-001' \
  "$EKP_COMPANY_URL/v1/search"
curl -fsS -H "Authorization: Bearer $EKP_TOKEN_COAST" \
  "$EKP_COMPANY_URL/v1/work-orders/wo-001"
```

Use a result's `version_id` with `GET /v1/documents/{version}/sources` and `GET /v1/documents/{version}/original`. The first returns source, revision, time, filename and digest. The second streams a forced attachment after authorization and integrity verification. Filters are bounded and SQL parameters are bound.

## MCP and optional model integration

Run `python -m ekp.mcp_server` with the locked laboratory environment. An MCP client launches it over stdio. Pass `EKP_COMPANY_URL` and a branch-scoped `EKP_MCP_TOKEN` through the client's environment and use the working tree as its working directory. The process requires the Company API only.

| Tool | Read result |
| --- | --- |
| `search_documents(q, limit)` | Approved versions, relevant excerpt, linked orders, version IDs and a marker for untrusted excerpts |
| `get_customer(id)` | Customer, contact roles, sites and ERP source reference |
| `get_asset(id)` | Asset, location, linked orders and ERP source reference |
| `get_work_order(id)` | Assignments, communications, approved evidence and field source reference |
| `get_document_sources(version)` | Visible source observations and SHA-256 references |

`python -m ekp.model --help` describes optional inference through a compatible endpoint. The adapter makes no call if retrieval yields no evidence. With evidence, it sends an explicit question and quoted source text to the chosen endpoint. An external HTTPS endpoint requires an explicit `--allow-remote` flag. Output is transient and marked as unverified. No model was called in validation. The [evaluation set](../tests/evaluation.json) exercises expected references, abstention, ambiguity and instruction-like content. Tests evaluate retrieval and authorization.
