"""Non-secret device metadata only; schema joins the existing SQLite migration."""
COMPANION_SCHEMA = '''
CREATE TABLE IF NOT EXISTS companion_settings (
 singleton INTEGER PRIMARY KEY CHECK(singleton=1), enabled INTEGER NOT NULL DEFAULT 0 CHECK(enabled IN (0,1))
);
INSERT OR IGNORE INTO companion_settings(singleton,enabled) VALUES(1,0);
CREATE TABLE IF NOT EXISTS companion_devices (
 device_id TEXT PRIMARY KEY, owner_id TEXT NOT NULL,
 public_key_hash TEXT NOT NULL, scope TEXT NOT NULL CHECK(scope='status.read'),
 expires REAL NOT NULL, revoked INTEGER NOT NULL DEFAULT 0 CHECK(revoked IN (0,1))
);
'''
