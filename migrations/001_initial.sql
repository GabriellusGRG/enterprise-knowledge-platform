CREATE TABLE IF NOT EXISTS schema_migrations (
    version text PRIMARY KEY, applied_at timestamptz NOT NULL DEFAULT now()
);

CREATE TABLE customers (
    id text PRIMARY KEY, name text NOT NULL, branch text NOT NULL CHECK (branch IN ('coast', 'ridge')),
    segment text NOT NULL
);
CREATE TABLE contacts (
    id text PRIMARY KEY, customer_id text NOT NULL REFERENCES customers,
    label text NOT NULL, responsibility text NOT NULL
);
CREATE TABLE sites (
    id text PRIMARY KEY, customer_id text NOT NULL REFERENCES customers,
    name text NOT NULL, locality text NOT NULL
);
CREATE TABLE assets (
    id text PRIMARY KEY, site_id text NOT NULL REFERENCES sites,
    label text NOT NULL, kind text NOT NULL, model text NOT NULL
);
CREATE INDEX assets_label_idx ON assets(label);
CREATE TABLE technicians (
    id text PRIMARY KEY, label text NOT NULL, specialty text NOT NULL
);
CREATE TABLE work_orders (
    id text PRIMARY KEY, asset_id text NOT NULL REFERENCES assets,
    title text NOT NULL, status text NOT NULL CHECK (status IN ('scheduled', 'active', 'closed')),
    service_date date NOT NULL
);
CREATE TABLE assignments (
    work_order_id text REFERENCES work_orders, technician_id text REFERENCES technicians,
    duty text NOT NULL, PRIMARY KEY (work_order_id, technician_id)
);
CREATE TABLE communications (
    id text PRIMARY KEY, work_order_id text NOT NULL REFERENCES work_orders,
    channel text NOT NULL, subject text NOT NULL, body text NOT NULL, sent_at timestamptz NOT NULL
);

CREATE TABLE ingestion_jobs (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    state text NOT NULL CHECK (state IN ('running', 'completed', 'failed', 'interrupted')),
    started_at timestamptz NOT NULL DEFAULT now(), finished_at timestamptz,
    counts jsonb NOT NULL DEFAULT '{}', error_code text
);
CREATE TABLE documents (
    id text PRIMARY KEY, title text NOT NULL
);
CREATE TABLE document_versions (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    document_id text NOT NULL REFERENCES documents,
    sha256 text NOT NULL CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    format text NOT NULL CHECK (format IN ('pdf', 'csv', 'txt')),
    byte_count integer NOT NULL CHECK (byte_count > 0),
    derivative_key text NOT NULL, content text NOT NULL,
    search_vector tsvector GENERATED ALWAYS AS (to_tsvector('english', content)) STORED,
    created_at timestamptz NOT NULL DEFAULT now(),
    UNIQUE (document_id, sha256)
);
CREATE INDEX document_search_idx ON document_versions USING gin(search_vector);

CREATE TABLE source_records (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    system text NOT NULL CHECK (system IN ('erp', 'field', 'archive', 'mailbox')),
    kind text NOT NULL, external_id text NOT NULL, revision integer NOT NULL CHECK (revision > 0),
    payload jsonb NOT NULL, payload_sha256 text NOT NULL CHECK (payload_sha256 ~ '^[0-9a-f]{64}$'),
    job_id bigint NOT NULL REFERENCES ingestion_jobs, observed_at timestamptz NOT NULL DEFAULT now(),
    active boolean NOT NULL, state text NOT NULL CHECK (state IN ('published', 'quarantined', 'review', 'dismissed')),
    reason text, sha256 text CHECK (sha256 ~ '^[0-9a-f]{64}$'),
    byte_count integer CHECK (byte_count >= 0), format text,
    document_version_id bigint REFERENCES document_versions,
    work_order_id text REFERENCES work_orders, candidates text[] NOT NULL DEFAULT '{}',
    CHECK ((sha256 IS NULL) = (byte_count IS NULL)),
    CHECK ((state = 'published' AND kind = 'attachment') =
           (document_version_id IS NOT NULL AND work_order_id IS NOT NULL)),
    UNIQUE (system, kind, external_id, revision)
);
CREATE UNIQUE INDEX source_current_idx ON source_records(system, kind, external_id) WHERE active;
CREATE INDEX source_document_idx ON source_records(document_version_id) WHERE active;
CREATE INDEX source_order_idx ON source_records(work_order_id) WHERE active;

CREATE TABLE audit_events (
    id bigint GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    job_id bigint REFERENCES ingestion_jobs, source_record_id bigint REFERENCES source_records,
    occurred_at timestamptz NOT NULL DEFAULT now(), actor text NOT NULL, event text NOT NULL,
    detail jsonb NOT NULL DEFAULT '{}'
);
