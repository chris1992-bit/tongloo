-- Keep existing rows, including expired and withdrawn ones. Only the projection changes.
CREATE TABLE IF NOT EXISTS quiet_opportunities(
 owner TEXT NOT NULL, source TEXT NOT NULL, PRIMARY KEY(owner,source));
CREATE TABLE IF NOT EXISTS listing_receipts(
 owner TEXT NOT NULL, request TEXT NOT NULL, item TEXT NOT NULL, PRIMARY KEY(owner,request));
CREATE TABLE IF NOT EXISTS item_versions(item TEXT PRIMARY KEY, version INTEGER NOT NULL);
CREATE INDEX IF NOT EXISTS listings_by_owner ON intents(user_id,status,visibility);
CREATE INDEX IF NOT EXISTS summaries_by_owner ON summaries(user_id,until_s);
-- Time cannot appear in a partial unique index. Check current rows in the triggers below.
DROP INDEX IF EXISTS uq_network_intent_canonical;
DROP VIEW IF EXISTS live_offers;
DROP VIEW IF EXISTS active_listings;
DROP VIEW IF EXISTS home_items;
CREATE VIEW home_items AS
 SELECT x.*,coalesce(v.version,0) revision,
 CASE WHEN lower(trim(kind)) IN ('服务','商品','供给','提供','出售','转让','offer','supply','service','product','sell','goods') THEN 'offer'
 WHEN lower(trim(kind)) IN ('已解决','能力','经历','经验','技能','机会','档案','草稿','capability','experience','skill','opportunity','profile','draft','solved') THEN 'personal'
 ELSE 'need' END area
 FROM (
 SELECT i.id,i.user_id,i.kind,i.statement,i.created_at,t.until_s,'intent' origin,
 coalesce(nullif(i.canonical_statement,''),lower(trim(i.statement))) canonical,
 CASE WHEN i.visibility IN ('network','public') THEN 1 ELSE 0 END shared
 FROM intents i LEFT JOIN validity t ON t.intent_id=i.id
 WHERE i.status='active' AND (t.until_s IS NULL OR t.until_s>unixepoch())
 UNION ALL SELECT id,user_id,kind,statement,created_at,until_s,'summary',lower(trim(statement)),1
 FROM summaries WHERE until_s>unixepoch()
 ) x LEFT JOIN item_versions v ON v.item=x.id;
CREATE VIEW active_listings AS SELECT * FROM home_items WHERE shared=1 AND area<>'personal';
CREATE VIEW live_offers AS
 SELECT id,user_id,kind,statement,created_at,until_s FROM active_listings i
 WHERE NOT EXISTS(SELECT 1 FROM user_bans WHERE user_id=i.user_id AND active=1)
 AND NOT EXISTS(SELECT 1 FROM user_settings WHERE user_id=i.user_id AND deleted_at IS NOT NULL);

-- Validate the final state of each statement, including UPSERT, restore and changes of owner.
CREATE VIEW IF NOT EXISTS check_listing AS SELECT id FROM active_listings WHERE 0;
CREATE TRIGGER IF NOT EXISTS enforce_limit INSTEAD OF INSERT ON check_listing BEGIN
 SELECT RAISE(ABORT,'listing_duplicate') WHERE EXISTS(
   SELECT 1 FROM active_listings a JOIN active_listings b ON a.user_id=b.user_id
   AND a.area=b.area AND a.canonical=b.canonical AND a.id<>b.id WHERE a.id=NEW.id);
 SELECT RAISE(ABORT,'listing_full') WHERE
  (SELECT count(*) FROM active_listings WHERE user_id=(SELECT user_id FROM active_listings WHERE id=NEW.id))>5;
END;
CREATE TRIGGER IF NOT EXISTS listed_insert AFTER INSERT ON intents BEGIN
 INSERT INTO check_listing VALUES(NEW.id);
END;
CREATE TRIGGER IF NOT EXISTS listed_modify AFTER UPDATE ON intents BEGIN
 INSERT INTO item_versions VALUES(NEW.id,1) ON CONFLICT(item) DO UPDATE SET version=version+1;
 INSERT INTO check_listing VALUES(NEW.id);
 UPDATE proposals SET state='expired' WHERE state='pending' AND source=OLD.id
 AND (NEW.status<>'active' OR NEW.visibility='private' OR NEW.statement<>OLD.statement OR NEW.kind<>OLD.kind);
END;
CREATE TRIGGER IF NOT EXISTS summary_insert AFTER INSERT ON summaries BEGIN
 INSERT INTO check_listing VALUES(NEW.id);
END;
CREATE TRIGGER IF NOT EXISTS summary_modify AFTER UPDATE ON summaries BEGIN
 INSERT INTO item_versions VALUES(NEW.id,1) ON CONFLICT(item) DO UPDATE SET version=version+1;
 INSERT INTO check_listing VALUES(NEW.id);
END;
CREATE TRIGGER IF NOT EXISTS validity_insert AFTER INSERT ON validity BEGIN
 INSERT INTO item_versions VALUES(NEW.intent_id,1) ON CONFLICT(item) DO UPDATE SET version=version+1;
 INSERT INTO check_listing VALUES(NEW.intent_id);
 UPDATE proposals SET state='expired' WHERE state='pending' AND source=NEW.intent_id AND NEW.until_s<=unixepoch();
END;
CREATE TRIGGER IF NOT EXISTS validity_modify AFTER UPDATE ON validity BEGIN
 SELECT RAISE(ABORT,'invalid_expiry') WHERE NEW.intent_id<>OLD.intent_id;
 INSERT INTO item_versions VALUES(NEW.intent_id,1) ON CONFLICT(item) DO UPDATE SET version=version+1;
 INSERT INTO check_listing VALUES(NEW.intent_id);
 UPDATE proposals SET state='expired' WHERE state='pending' AND source=NEW.intent_id AND NEW.until_s<=unixepoch();
END;
CREATE TRIGGER IF NOT EXISTS validity_remove AFTER DELETE ON validity BEGIN
 INSERT INTO item_versions VALUES(OLD.intent_id,1) ON CONFLICT(item) DO UPDATE SET version=version+1;
 INSERT INTO check_listing VALUES(OLD.intent_id);
END;

-- One SQLite statement, also on D1. Any failure rolls back retirement, draft and receipt.
CREATE VIEW IF NOT EXISTS change_listing AS SELECT NULL owner,NULL request,NULL item,
 NULL action,NULL kind,NULL statement,NULL canonical,NULL days,NULL target,NULL revision,
 NULL draft,NULL draft_revision WHERE 0;
CREATE TRIGGER IF NOT EXISTS apply_listing INSTEAD OF INSERT ON change_listing BEGIN
 SELECT RAISE(IGNORE) WHERE EXISTS(SELECT 1 FROM listing_receipts WHERE owner=NEW.owner AND request=NEW.request);
 SELECT RAISE(ABORT,'listing_stale') WHERE NEW.action IN ('replace','withdraw','complete')
 AND NOT EXISTS(SELECT 1 FROM active_listings WHERE id=NEW.target AND user_id=NEW.owner AND revision=NEW.revision);
 SELECT RAISE(ABORT,'listing_stale') WHERE (NEW.draft IS NOT NULL OR NEW.action='discard')
 AND NOT EXISTS(SELECT 1 FROM home_items WHERE id=NEW.draft AND user_id=NEW.owner AND shared=0 AND revision=NEW.draft_revision);
 SELECT RAISE(ABORT,'listing_bad_action') WHERE NEW.action NOT IN ('publish','replace','save','withdraw','complete','discard')
 OR (NEW.action IN ('publish','replace') AND (NEW.days IS NULL OR NEW.days NOT BETWEEN 1 AND 90));
 SELECT RAISE(ABORT,'listing_duplicate') WHERE NEW.action IN ('publish','replace') AND EXISTS(
 SELECT 1 FROM active_listings WHERE user_id=NEW.owner AND canonical=NEW.canonical AND
 area=CASE WHEN NEW.kind IN ('服务','商品','供给','提供','出售','转让','offer','supply','service','product','sell','goods') THEN 'offer' ELSE 'need' END AND id IS NOT NEW.target);
 UPDATE intents SET status=CASE WHEN NEW.action='complete' THEN 'completed' ELSE 'retracted' END
 WHERE user_id=NEW.owner AND id=NEW.target AND NEW.action IN ('replace','withdraw','complete');
 UPDATE summaries SET until_s=unixepoch()
 WHERE user_id=NEW.owner AND id=NEW.target AND NEW.action IN ('replace','withdraw','complete');
 UPDATE intents SET status='retracted' WHERE user_id=NEW.owner AND id=NEW.draft AND NEW.action IN ('save','publish','replace','discard');
 INSERT INTO validity SELECT NEW.item,unixepoch()+86400*NEW.days WHERE NEW.action IN ('publish','replace');
 INSERT INTO intents SELECT NEW.item,NEW.owner,NEW.kind,NEW.statement,'active',
 CASE WHEN NEW.action='save' THEN 'private' ELSE 'network' END,datetime('now'),NEW.canonical
 WHERE NEW.action IN ('save','publish','replace');
 INSERT INTO listing_receipts VALUES(NEW.owner,NEW.request,NEW.item);
END;
