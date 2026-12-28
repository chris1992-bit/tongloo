
CREATE TABLE IF NOT EXISTS user_settings (user_id TEXT PRIMARY KEY,blocked_users TEXT DEFAULT '[]',contact_stage INTEGER DEFAULT 0,deleted_at TEXT);
CREATE TABLE IF NOT EXISTS user_bans(user_id TEXT PRIMARY KEY,reason TEXT DEFAULT '',banned_at TEXT NOT NULL,active INTEGER DEFAULT 1);
CREATE TABLE IF NOT EXISTS preferences(owner TEXT PRIMARY KEY, muted TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS validity(intent_id TEXT PRIMARY KEY,until_s INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS proposals(
 id TEXT PRIMARY KEY,actor TEXT NOT NULL,peer TEXT NOT NULL,source TEXT NOT NULL,
 relation TEXT NOT NULL,state TEXT NOT NULL DEFAULT 'pending',deadline INTEGER NOT NULL,
 UNIQUE(actor,source));
CREATE INDEX IF NOT EXISTS proposal_inbox ON proposals(peer,state,deadline);
CREATE TRIGGER IF NOT EXISTS consent_link AFTER UPDATE OF state ON proposals
WHEN OLD.state='pending' AND NEW.state='accepted' BEGIN
 INSERT INTO connections VALUES(NEW.id,NEW.actor,NEW.peer,NEW.source,NEW.relation,'accepted',datetime('now'),datetime('now'));
END;
CREATE TABLE IF NOT EXISTS summaries(id TEXT PRIMARY KEY, user_id TEXT NOT NULL, ref TEXT NOT NULL,
 kind TEXT NOT NULL, statement TEXT NOT NULL, created_at TEXT NOT NULL, until_s INTEGER NOT NULL, UNIQUE(user_id,ref));
CREATE VIEW IF NOT EXISTS live_offers AS
 SELECT i.id,i.user_id,i.kind,i.statement,i.created_at,v.until_s FROM intents i LEFT JOIN validity v ON i.id=v.intent_id
 WHERE i.status='active' AND i.visibility IN ('public','network') AND (v.until_s IS NULL OR v.until_s>unixepoch())
 AND NOT EXISTS(SELECT 1 FROM user_bans WHERE user_id=i.user_id AND active=1)
 AND NOT EXISTS(SELECT 1 FROM user_settings WHERE user_id=i.user_id AND deleted_at IS NOT NULL)
 UNION ALL SELECT id,user_id,kind,statement,created_at,until_s FROM summaries m
 WHERE until_s>unixepoch() AND NOT EXISTS(SELECT 1 FROM user_bans WHERE user_id=m.user_id AND active=1)
 AND NOT EXISTS(SELECT 1 FROM user_settings WHERE user_id=m.user_id AND deleted_at IS NOT NULL);
