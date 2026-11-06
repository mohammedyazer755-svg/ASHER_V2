"""Fixed transactional upgrade of existing memory/preferences, preserving IDs."""


def migrate_memory(connection):
    columns = {row['name'] for row in connection.execute('PRAGMA table_info(memory_records)')}
    if 'project_id' not in columns:
        connection.execute('''CREATE TABLE memory_records_v6 (
            memory_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL, project_id TEXT NOT NULL DEFAULT '',
            memory_type TEXT NOT NULL, memory_key TEXT NOT NULL, value TEXT NOT NULL,
            source TEXT NOT NULL, confidence REAL NOT NULL CHECK(confidence>=0 AND confidence<=1),
            sensitivity TEXT NOT NULL CHECK(sensitivity IN ('normal','sensitive')),
            consented INTEGER NOT NULL DEFAULT 0, created_at TEXT NOT NULL, updated_at TEXT NOT NULL,
            expires_at TEXT, deleted_at TEXT, owner_session_id TEXT NOT NULL DEFAULT '',
            source_type TEXT NOT NULL DEFAULT 'legacy', source_id TEXT NOT NULL DEFAULT '', review_at TEXT,
            UNIQUE(owner_id,project_id,memory_type,memory_key))''')
        connection.execute('''INSERT INTO memory_records_v6
            (memory_id,owner_id,memory_type,memory_key,value,source,confidence,sensitivity,consented,
             created_at,updated_at,expires_at,deleted_at)
            SELECT memory_id,owner_id,memory_type,memory_key,value,source,confidence,sensitivity,consented,
                   created_at,updated_at,expires_at,deleted_at FROM memory_records''')
        connection.execute('DROP TABLE memory_records')
        connection.execute('ALTER TABLE memory_records_v6 RENAME TO memory_records')
    connection.execute('CREATE INDEX IF NOT EXISTS memory_scope_active ON memory_records(owner_id,project_id,deleted_at,updated_at)')
    preferences = {row['name'] for row in connection.execute('PRAGMA table_info(preference_events)')}
    if 'project_id' not in preferences:
        connection.execute("ALTER TABLE preference_events ADD COLUMN project_id TEXT NOT NULL DEFAULT ''")
    if 'expires_at' not in preferences:
        connection.execute('ALTER TABLE preference_events ADD COLUMN expires_at TEXT')
    connection.execute('CREATE INDEX IF NOT EXISTS preference_scope_active ON preference_events(owner_id,project_id,deleted_at,expires_at)')
