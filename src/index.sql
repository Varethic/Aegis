CREATE EXTENSION IF NOT EXISTS pg_trgm;

CREATE INDEX IF NOT EXISTS projects_search ON projects USING gin ((name || ' ' || summary) gin_trgm_ops);