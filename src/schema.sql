CREATE TABLE IF NOT EXISTS projects (
    id BIGSERIAL PRIMARY KEY,
    source TEXT NOT NULL,
    source_id TEXT NOT NULL,
    project_type TEXT NOT NULL DEFAULT 'mod',
    slug TEXT NOT NULL DEFAULT '',
    name TEXT NOT NULL,
    summary TEXT NOT NULL DEFAULT '',
    icon_url TEXT,
    downloads BIGINT NOT NULL DEFAULT 0,
    loaders TEXT[] NOT NULL DEFAULT '{}',
    game_versions TEXT[] NOT NULL DEFAULT '{}',
    raw_metadata JSONB,
    cached_at TIMESTAMPTZ NOT NULL DEFAULT now(),
    CONSTRAINT projects_unique UNIQUE (source, source_id)
);

CREATE INDEX IF NOT EXISTS projects_slice ON projects (project_type, downloads DESC);
CREATE INDEX IF NOT EXISTS projects_slug ON projects (source, slug);