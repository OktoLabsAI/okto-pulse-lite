CREATE TABLE installation (
    singleton INTEGER PRIMARY KEY CHECK (singleton = 1),
    product TEXT NOT NULL CHECK (product = 'okto-pulse-lite'),
    token TEXT NOT NULL
);

CREATE TABLE entity (
    id TEXT PRIMARY KEY,
    project_id TEXT NOT NULL REFERENCES entity(id),
    kind TEXT NOT NULL,
    ref TEXT NOT NULL UNIQUE,
    spec_id TEXT REFERENCES entity(id),
    body TEXT NOT NULL CHECK (json_valid(body))
);
CREATE INDEX entity_scope ON entity(project_id, kind, spec_id);

CREATE TABLE entity_revision (
    entity_id TEXT NOT NULL REFERENCES entity(id),
    revision INTEGER NOT NULL,
    snapshot TEXT NOT NULL CHECK (json_valid(snapshot)),
    PRIMARY KEY (entity_id, revision)
);
CREATE TABLE resource_revision (
    entity_id TEXT NOT NULL REFERENCES entity(id),
    revision INTEGER NOT NULL,
    snapshot TEXT NOT NULL CHECK (json_valid(snapshot)),
    PRIMARY KEY (entity_id, revision)
);
CREATE TABLE replay (
    scope TEXT NOT NULL,
    tool TEXT NOT NULL,
    request_id TEXT NOT NULL,
    request TEXT NOT NULL,
    response TEXT NOT NULL,
    PRIMARY KEY (scope, tool, request_id)
);
CREATE TABLE canonical (
    spec_id TEXT NOT NULL REFERENCES entity(id),
    revision INTEGER NOT NULL,
    snapshot TEXT NOT NULL CHECK (json_valid(snapshot)),
    PRIMARY KEY (spec_id, revision)
);
CREATE VIRTUAL TABLE knowledge_fts USING fts5(project_id UNINDEXED, layer UNINDEXED, source UNINDEXED, text);
PRAGMA user_version = 1;
