# Relational model

```mermaid
erDiagram
    CUSTOMERS ||--o{ CONTACTS : has
    CUSTOMERS ||--o{ SITES : owns
    SITES ||--o{ ASSETS : hosts
    ASSETS ||--o{ WORK_ORDERS : serviced_by
    WORK_ORDERS ||--o{ ASSIGNMENTS : requires
    TECHNICIANS ||--o{ ASSIGNMENTS : receives
    WORK_ORDERS ||--o{ COMMUNICATIONS : receives
    DOCUMENTS ||--o{ DOCUMENT_VERSIONS : versions
    DOCUMENT_VERSIONS o|--o{ SOURCE_RECORDS : observed_as
    WORK_ORDERS o|--o{ SOURCE_RECORDS : associated_to
    INGESTION_JOBS ||--o{ SOURCE_RECORDS : observes
    INGESTION_JOBS o|--o{ AUDIT_EVENTS : emits
    SOURCE_RECORDS o|--o{ AUDIT_EVENTS : concerns
```

Unqualified IDs below are synthetic source identifiers. Keys and constraints are defined by the versioned [initial migration](../migrations/001_initial.sql) and role grants by the [permissions migration](../migrations/002_permissions.sql).

| Relation | Key and fields | Meaning and constraints |
| --- | --- | --- |
| `customers` | `id`, `name`, `branch`, `segment` | Branch is `coast` or `ridge` and is the API scope boundary. |
| `contacts` | `id`, `customer_id`, `label`, `responsibility` | Fictional desk roles linked to a customer. |
| `sites` | `id`, `customer_id`, `name`, `locality` | A customer can own several sites. |
| `assets` | `id`, `site_id`, `label`, `kind`, `model` | Labels can repeat across sites. An exact ID carries more evidence. |
| `technicians` | `id`, `label`, `specialty` | Synthetic technician labels. |
| `work_orders` | `id`, `asset_id`, `title`, `status`, `service_date` | Allowed states are scheduled, active and closed. |
| `assignments` | `(work_order_id, technician_id)`, `duty` | Many-to-many join. One row per technician and work order. |
| `communications` | `id`, `work_order_id`, `channel`, `subject`, `body`, `sent_at` | Dispatch evidence with a source timestamp. |
| `documents` | `id`, `title` | Stable document group. API title is derived from visible source metadata. |
| `document_versions` | `id`, `document_id`, `sha256`, `format`, `byte_count`, `derivative_key`, `content`, `search_vector`, `created_at` | Unique document/digest pair, generated English text vector, GIN index. |
| `source_records` | `id`, `system`, `kind`, `external_id`, `revision`, `payload`, `payload_sha256`, `job_id`, `observed_at`, `active`, `state`, `reason`, attachment metadata and `candidates` | Unique system/kind/external ID/revision. One active revision per identity. Valid attachments link to one version and one order. |
| `ingestion_jobs` | `id`, `state`, start/finish, `counts`, `error_code` | Outcomes from individual runs and recovery after interrupted work. |
| `audit_events` | `id`, optional job and source references, `occurred_at`, `actor`, `event`, `detail` | Operational event stream without tokens or document bodies. |
| `schema_migrations` | `version`, `applied_at` | Applied SQL revisions. |

Published attachment observations form the join between versions and orders. A version can have multiple source observations and can be visible through several authorized orders. Older observations stay available as provenance for a version if a current authorized observation still makes that version visible. An ambiguous candidate array is a review hint and never acts as a foreign-key association. Missing references and contradictory hints produce explicit error codes.
