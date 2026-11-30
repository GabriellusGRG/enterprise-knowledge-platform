GRANT USAGE ON SCHEMA public TO ekp_reader, ekp_worker;
GRANT SELECT ON ALL TABLES IN SCHEMA public TO ekp_reader, ekp_worker;
GRANT INSERT ON audit_events TO ekp_worker;
GRANT INSERT, UPDATE ON customers, contacts, sites, assets, technicians, work_orders,
    communications, ingestion_jobs, source_records TO ekp_worker;
GRANT INSERT, DELETE ON assignments TO ekp_worker;
GRANT INSERT ON documents, document_versions TO ekp_worker;
GRANT USAGE ON ALL SEQUENCES IN SCHEMA public TO ekp_worker;
