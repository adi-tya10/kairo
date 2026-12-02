// Rollback for 001_initial_schema.cypher
DROP INDEX pr_state_idx IF EXISTS;
DROP INDEX task_status_idx IF EXISTS;
DROP INDEX person_email_idx IF EXISTS;

DROP CONSTRAINT file_path_unique IF EXISTS;
DROP CONSTRAINT service_id_unique IF EXISTS;
DROP CONSTRAINT decision_id_unique IF EXISTS;
DROP CONSTRAINT commit_sha_unique IF EXISTS;
DROP CONSTRAINT pr_key_unique IF EXISTS;
DROP CONSTRAINT task_key_unique IF EXISTS;
DROP CONSTRAINT person_key_unique IF EXISTS;
DROP CONSTRAINT org_id_unique IF EXISTS;
