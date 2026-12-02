-- Migration 008: Enforce explicit member status column on users table for offboarding/deactivation enforcement
-- Forward migration (safe additive expand step)

ALTER TABLE users
    ADD COLUMN IF NOT EXISTS status VARCHAR(32) NOT NULL DEFAULT 'ACTIVE';

CREATE INDEX IF NOT EXISTS idx_users_org_status
    ON users (organization_id, status);
