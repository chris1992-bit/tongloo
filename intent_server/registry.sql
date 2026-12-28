-- Public numbers are separate from private database keys.
CREATE TABLE IF NOT EXISTS user_registry (user_id TEXT PRIMARY KEY, public_user_id TEXT NOT NULL UNIQUE, created_at TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS user_number_sequence (id INTEGER PRIMARY KEY CHECK (id=1), next_number INTEGER NOT NULL CHECK (next_number BETWEEN 1 AND 1000000000));
INSERT OR IGNORE INTO user_number_sequence(id,next_number) VALUES(1,1);
CREATE UNIQUE INDEX IF NOT EXISTS uq_user_registry_public_number ON user_registry(public_user_id);

CREATE TRIGGER IF NOT EXISTS registry_fixed BEFORE UPDATE ON user_registry BEGIN SELECT RAISE(ABORT,'immutable number'); END;
CREATE TRIGGER IF NOT EXISTS registry_retained BEFORE DELETE ON user_registry BEGIN SELECT RAISE(ABORT,'reserved number'); END;
CREATE TRIGGER IF NOT EXISTS registry_valid BEFORE INSERT ON user_registry
WHEN NEW.user_id IS NULL OR length(NEW.public_user_id)<>9 OR NEW.public_user_id GLOB '*[^0-9]*' OR NEW.public_user_id='000000000'
BEGIN SELECT RAISE(ABORT,'invalid public number'); END;
CREATE TRIGGER IF NOT EXISTS registry_advance AFTER INSERT ON user_registry BEGIN
 UPDATE user_number_sequence SET next_number=max(next_number,CAST(NEW.public_user_id AS INTEGER)+1) WHERE id=1;
END;
UPDATE user_number_sequence SET next_number=max(next_number,coalesce((SELECT max(CAST(public_user_id AS INTEGER))+1 FROM user_registry),1));
CREATE TABLE IF NOT EXISTS registration_history(k TEXT,t TEXT);
INSERT INTO registration_history SELECT user_id,created_at FROM profiles WHERE user_id IS NOT NULL;
INSERT INTO registration_history SELECT user_id,created_at FROM intents WHERE user_id IS NOT NULL;
INSERT INTO registration_history SELECT user_id,created_at FROM outcomes WHERE user_id IS NOT NULL;
INSERT INTO registration_history SELECT user_id,NULL FROM capabilities WHERE user_id IS NOT NULL;
INSERT INTO registration_history SELECT user_id,NULL FROM experiences WHERE user_id IS NOT NULL;
INSERT INTO registration_history SELECT requester_id,created_at FROM connections WHERE requester_id IS NOT NULL;
INSERT INTO registration_history SELECT target_user_id,created_at FROM connections WHERE target_user_id IS NOT NULL;
INSERT INTO registration_history SELECT user_id,created_at FROM audit_log WHERE user_id IS NOT NULL AND user_id<>'anon';
WITH missing AS MATERIALIZED (
 SELECT k,min(t) first_seen FROM registration_history WHERE k<>'' AND NOT EXISTS(SELECT 1 FROM user_registry WHERE user_id=k) GROUP BY k
), numbered AS MATERIALIZED (
 SELECT k,first_seen,(SELECT next_number FROM user_number_sequence)+row_number() OVER(ORDER BY first_seen IS NULL,first_seen,k)-1 n FROM missing
)
INSERT INTO user_registry SELECT k,printf('%09d',n),coalesce(first_seen,'') FROM numbered ORDER BY n;
DROP TABLE registration_history;
