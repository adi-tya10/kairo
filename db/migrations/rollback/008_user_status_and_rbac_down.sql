-- Rollback for 008_user_status_and_rbac.sql
DROP INDEX IF EXISTS idx_users_org_status;
ALTER TABLE users DROP COLUMN IF EXISTS status;
