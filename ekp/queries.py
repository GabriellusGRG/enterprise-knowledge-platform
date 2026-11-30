"""Branch-scoped queries implementing the Company API's resource boundary."""

from dataclasses import dataclass

from .db import original_key

BRANCHES = {
    "coast": ("coast",),
    "ridge": ("ridge",),
    "auditor": ("coast", "ridge"),
}
ORDERS = """FROM work_orders w JOIN assets a ON a.id = w.asset_id
            JOIN sites s ON s.id = a.site_id JOIN customers c ON c.id = s.customer_id"""
SOURCE_SCOPE = """
    FROM source_records r JOIN work_orders w ON w.id = r.work_order_id
    JOIN assets a ON a.id = w.asset_id JOIN sites s ON s.id = a.site_id
    JOIN customers c ON c.id = s.customer_id
    WHERE r.state = 'published' AND c.branch = ANY(%(scope)s)
"""
VISIBLE = f"""SELECT r.document_version_id,
       array_agg(DISTINCT r.work_order_id ORDER BY r.work_order_id) AS work_orders,
       count(*) AS source_count, min(r.payload->>'title') AS title {SOURCE_SCOPE} AND r.active GROUP BY r.document_version_id"""


@dataclass
class Knowledge:
    db: object
    role: str

    def get(self, query, **params):
        return list(self.db.execute(query, {"scope": list(BRANCHES[self.role]), **params}))

    def customers(self, q="", id=None):
        return self.get("""SELECT c.*, (SELECT count(*) FROM sites s WHERE s.customer_id = c.id) AS sites
            FROM customers c WHERE c.branch = ANY(%(scope)s)
            AND (%(id)s::text IS NULL OR c.id = %(id)s)
            AND strpos(lower(c.name || ' ' || c.id || ' ' || c.segment), lower(%(q)s)) > 0
            ORDER BY c.name""", q=q, id=id)

    def contacts(self, customer):
        return self.get("""SELECT t.id, t.label, t.responsibility FROM contacts t
            JOIN customers c ON c.id = t.customer_id
            WHERE c.id = %(id)s AND c.branch = ANY(%(scope)s) ORDER BY t.id""", id=customer)

    def sites(self, customer=None):
        return self.get("""SELECT s.*, c.name AS customer FROM sites s JOIN customers c ON c.id = s.customer_id
            WHERE c.branch = ANY(%(scope)s) AND (%(id)s::text IS NULL OR c.id = %(id)s) ORDER BY s.id""", id=customer)

    def assets(self, site=None, id=None):
        return self.get("""SELECT a.*, s.name AS site, c.name AS customer
            FROM assets a JOIN sites s ON s.id = a.site_id JOIN customers c ON c.id = s.customer_id
            WHERE c.branch = ANY(%(scope)s) AND (%(site)s::text IS NULL OR s.id = %(site)s)
              AND (%(id)s::text IS NULL OR a.id = %(id)s) ORDER BY a.id""", site=site, id=id)

    def orders(self, asset=None, id=None, status=None):
        return self.get(f"""SELECT w.*, a.label AS asset, s.name AS site, c.name AS customer
            {ORDERS} WHERE c.branch = ANY(%(scope)s)
              AND (%(id)s::text IS NULL OR w.id = %(id)s)
              AND (%(asset)s::text IS NULL OR w.asset_id = %(asset)s)
              AND (%(status)s::text IS NULL OR w.status = %(status)s) ORDER BY w.service_date DESC, w.id""",
                        asset=asset, id=id, status=status)

    def order_details(self, id):
        return {
            "assignments": self.get(f"""SELECT t.id, t.label, t.specialty, x.duty {ORDERS}
                JOIN assignments x ON x.work_order_id = w.id JOIN technicians t ON t.id = x.technician_id
                WHERE w.id = %(id)s AND c.branch = ANY(%(scope)s) ORDER BY x.duty, t.id""", id=id),
            "communications": self.get(f"""SELECT m.id, m.subject, m.body, m.channel, m.sent_at {ORDERS}
                JOIN communications m ON m.work_order_id = w.id WHERE w.id = %(id)s AND c.branch = ANY(%(scope)s)
                ORDER BY m.sent_at, m.id""", id=id),
            "documents": self.documents(order=id),
        }

    def documents(self, q=None, order=None, limit=100, id=None, format=None):
        return self.get(f"""WITH visible AS ({VISIBLE}), lookup AS (
              SELECT websearch_to_tsquery('english', coalesce(%(q)s::text, '')) AS term
            )
            SELECT v.id AS version_id, d.id AS document_id, visible.title, v.sha256, v.format, v.byte_count,
                   visible.work_orders, visible.source_count,
                   left(v.content, 420) AS excerpt,
                   CASE WHEN %(q)s::text IS NOT NULL THEN ts_rank_cd(v.search_vector, lookup.term) ELSE 0 END AS rank
            FROM visible JOIN document_versions v ON v.id = visible.document_version_id
            JOIN documents d ON d.id = v.document_id CROSS JOIN lookup
            WHERE (%(q)s::text IS NULL OR v.search_vector @@ lookup.term)
              AND (%(order)s::text IS NULL OR %(order)s = ANY(visible.work_orders))
              AND (%(id)s::bigint IS NULL OR v.id = %(id)s)
              AND (%(format)s::text IS NULL OR v.format = %(format)s)
            ORDER BY rank DESC, v.id DESC LIMIT %(limit)s""", q=q, order=order, limit=limit, id=id, format=format)

    def sources(self, version):
        return self.get(f"""SELECT r.id, r.system, r.external_id, r.revision, r.observed_at, r.job_id,
              r.work_order_id, r.payload->>'filename' AS filename, r.active, r.sha256
            {SOURCE_SCOPE} AND r.document_version_id = %(id)s ORDER BY r.system, r.external_id, r.revision""", id=version)

    def original(self, version, objects):
        item = self.documents(id=version)
        if not item:
            return None
        doc = item[0]
        return objects.read(original_key(doc["sha256"])), f"{doc['document_id']}-v{version}.{doc['format']}", doc["sha256"]

    def jobs(self):
        return self.get("""SELECT id, state, started_at, finished_at, counts, error_code FROM ingestion_jobs
            ORDER BY id DESC LIMIT 50""")

    def review(self):
        return self.get("""SELECT id, system, kind, external_id, revision, state, reason, sha256,
            candidates, job_id, observed_at FROM source_records
            WHERE active AND state IN ('review', 'quarantined', 'dismissed') ORDER BY id""")

    def events(self, limit=50):
        return self.get("""SELECT id, job_id, source_record_id, occurred_at, actor, event, detail FROM audit_events
            ORDER BY id DESC LIMIT %(limit)s""", limit=limit)

    def overview(self):
        return self.get(f"""WITH visible AS ({VISIBLE}) SELECT
            (SELECT count(*) FROM customers WHERE branch = ANY(%(scope)s)) AS customers,
            (SELECT count(*) FROM work_orders w JOIN assets a ON a.id=w.asset_id JOIN sites s ON s.id=a.site_id
              JOIN customers c ON c.id=s.customer_id WHERE c.branch = ANY(%(scope)s)) AS work_orders,
            (SELECT count(DISTINCT v.document_id) FROM visible JOIN document_versions v
              ON v.id = visible.document_version_id) AS documents,
            (SELECT count(*) FROM visible) AS searchable_versions""")[0]
